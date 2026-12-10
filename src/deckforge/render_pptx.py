"""Native PowerPoint (.pptx) renderer built on python-pptx."""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Pt

from deckforge.colors import hex_to_rgb
from deckforge.layout import (
    ACCENT_BAR_HEIGHT_PT,
    CONTENT_WIDTH_PT,
    MARGIN_X_PT,
    SLIDE_HEIGHT_PT,
    SLIDE_WIDTH_PT,
    Box,
    compute_slide_layout,
)
from deckforge.schema import (
    CalloutSpec,
    ChartSpec,
    DeckSpec,
    SlideSpec,
    TableSpec,
    ThemeSpec,
)

TONE_DELTA_COLORS: dict[str, str] = {
    "neutral": "#334155",
    "positive": "#0F766E",
    "warning": "#B45309",
    "critical": "#BE123C",
}

CHART_TYPE_MAP = {
    "column": XL_CHART_TYPE.COLUMN_CLUSTERED,
    "bar": XL_CHART_TYPE.BAR_CLUSTERED,
    "line": XL_CHART_TYPE.LINE_MARKERS,
    "pie": XL_CHART_TYPE.PIE,
}


def _rgb(hex_color: str) -> RGBColor:
    r, g, b = hex_to_rgb(hex_color)
    return RGBColor(r, g, b)


def format_metric_value(value: float, unit: str = "") -> str:
    """Format a chart or KPI numeric value with its unit string."""
    num_str = str(int(value)) if float(value).is_integer() else f"{round(value, 2):g}"
    if not unit:
        return num_str
    if unit.startswith("$"):
        return f"${num_str}{unit[1:]}"
    if unit in ("%", "x", "X", "bps", "pt"):
        return f"{num_str}{unit}"
    return f"{num_str} {unit}"


def _add_textbox(
    slide_obj,
    box: Box,
    name: str,
    text: str,
    font_family: str,
    font_size_pt: float,
    color_hex: str,
    *,
    bold: bool = False,
    align: PP_ALIGN = PP_ALIGN.LEFT,
) -> None:
    shape = slide_obj.shapes.add_textbox(Pt(box.x), Pt(box.y), Pt(box.width), Pt(box.height))
    shape.name = name
    tf = shape.text_frame
    tf.word_wrap = True
    tf.margin_left = Pt(0)
    tf.margin_right = Pt(0)
    tf.margin_top = Pt(0)
    tf.margin_bottom = Pt(0)
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.name = font_family
    run.font.size = Pt(font_size_pt)
    run.font.bold = bold
    run.font.color.rgb = _rgb(color_hex)


def _add_callout_card(
    slide_obj,
    box: Box,
    idx: int,
    callout: CalloutSpec,
    theme: ThemeSpec,
) -> None:
    card = slide_obj.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Pt(box.x),
        Pt(box.y),
        Pt(box.width),
        Pt(box.height),
    )
    card.name = f"callout-card-{idx}"
    card.adjustments[0] = 0.06
    bg_hex = callout.background_color or theme.surface_color
    fg_hex = callout.text_color or theme.text_color
    card.fill.solid()
    card.fill.fore_color.rgb = _rgb(bg_hex)
    card.line.color.rgb = _rgb(theme.border_color)
    card.line.width = Pt(1.0)

    tf = card.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Pt(12)
    tf.margin_right = Pt(12)
    tf.margin_top = Pt(8)
    tf.margin_bottom = Pt(8)

    label_size = callout.label_size_pt or theme.callout_label_size_pt
    value_size = callout.value_size_pt or theme.callout_value_size_pt

    p_label = tf.paragraphs[0]
    p_label.space_after = Pt(2)
    r_label = p_label.add_run()
    r_label.text = callout.label
    r_label.font.name = theme.font_family
    r_label.font.size = Pt(label_size)
    r_label.font.bold = False
    r_label.font.color.rgb = _rgb(callout.text_color or theme.muted_text_color)

    p_val = tf.add_paragraph()
    p_val.space_after = Pt(2) if callout.delta else Pt(0)
    r_val = p_val.add_run()
    r_val.text = callout.value
    r_val.font.name = theme.font_family
    r_val.font.size = Pt(value_size)
    r_val.font.bold = True
    r_val.font.color.rgb = _rgb(fg_hex)

    if callout.delta:
        p_delta = tf.add_paragraph()
        r_delta = p_delta.add_run()
        r_delta.text = callout.delta
        r_delta.font.name = theme.font_family
        r_delta.font.size = Pt(label_size)
        r_delta.font.bold = True
        delta_hex = callout.text_color or TONE_DELTA_COLORS.get(
            callout.tone, theme.muted_text_color
        )
        r_delta.font.color.rgb = _rgb(delta_hex)


def _add_bullets_panel(
    slide_obj,
    box: Box,
    bullets: list[str],
    slide: SlideSpec,
    theme: ThemeSpec,
) -> None:
    panel = slide_obj.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Pt(box.x),
        Pt(box.y),
        Pt(box.width),
        Pt(box.height),
    )
    panel.name = "bullets-panel"
    panel.adjustments[0] = 0.03
    panel.fill.solid()
    panel.fill.fore_color.rgb = _rgb(theme.surface_color)
    panel.line.color.rgb = _rgb(theme.border_color)
    panel.line.width = Pt(1.0)

    tf = panel.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = Pt(16)
    tf.margin_right = Pt(16)
    tf.margin_top = Pt(14)
    tf.margin_bottom = Pt(14)

    body_pt = slide.body_size_pt or theme.body_size_pt
    body_hex = slide.body_color or theme.text_color

    for idx, bullet in enumerate(bullets):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(8)
        p.line_spacing = 1.25
        run = p.add_run()
        run.text = f"- {bullet}"
        run.font.name = theme.font_family
        run.font.size = Pt(body_pt)
        run.font.color.rgb = _rgb(body_hex)


def _add_native_table(
    slide_obj,
    box: Box,
    table_spec: TableSpec,
    theme: ThemeSpec,
) -> None:
    table_y = box.y
    table_h = box.height
    font_pt = table_spec.font_size_pt or theme.table_size_pt

    if table_spec.title:
        title_h = 22.0
        _add_textbox(
            slide_obj,
            Box(box.x, box.y, box.width, title_h),
            "table-title",
            table_spec.title,
            theme.font_family,
            max(font_pt, 13.0),
            theme.text_color,
            bold=True,
        )
        table_y += title_h + 4.0
        table_h = max(40.0, box.height - title_h - 4.0)

    total_rows = 1 + len(table_spec.rows)
    total_cols = len(table_spec.headers)
    row_h = max(22.0, min(34.0, table_h / total_rows))
    rendered_table_h = row_h * total_rows

    graphic_frame = slide_obj.shapes.add_table(
        total_rows,
        total_cols,
        Pt(box.x),
        Pt(table_y),
        Pt(box.width),
        Pt(rendered_table_h),
    )
    graphic_frame.name = "data-table"
    table = graphic_frame.table

    col_w = box.width / total_cols
    for col_idx in range(total_cols):
        table.columns[col_idx].width = Pt(col_w)

    header_fill = table_spec.header_fill_color or theme.primary_color
    header_text = table_spec.header_text_color or "#FFFFFF"

    for col_idx, header_str in enumerate(table_spec.headers):
        cell = table.cell(0, col_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = _rgb(header_fill)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT if col_idx == 0 else PP_ALIGN.RIGHT
        run = p.add_run()
        run.text = str(header_str)
        run.font.name = theme.font_family
        run.font.size = Pt(font_pt)
        run.font.bold = True
        run.font.color.rgb = _rgb(header_text)

    for row_idx, row_vals in enumerate(table_spec.rows, start=1):
        bg_hex = theme.background_color if row_idx % 2 == 1 else theme.surface_color
        for col_idx, cell_val in enumerate(row_vals):
            cell = table.cell(row_idx, col_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(bg_hex)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if col_idx == 0 else PP_ALIGN.RIGHT
            run = p.add_run()
            run.text = str(cell_val)
            run.font.name = theme.font_family
            run.font.size = Pt(font_pt)
            run.font.bold = col_idx == 0
            run.font.color.rgb = _rgb(theme.text_color)


def _add_native_chart(
    slide_obj,
    box: Box,
    chart_spec: ChartSpec,
    theme: ThemeSpec,
) -> None:
    chart_data = CategoryChartData()
    chart_data.categories = chart_spec.categories
    for s in chart_spec.series:
        chart_data.add_series(s.name, s.values)

    xl_type = CHART_TYPE_MAP[chart_spec.type]
    graphic_frame = slide_obj.shapes.add_chart(
        xl_type,
        Pt(box.x),
        Pt(box.y),
        Pt(box.width),
        Pt(box.height),
        chart_data,
    )
    graphic_frame.name = "data-chart"
    chart = graphic_frame.chart
    label_pt = chart_spec.label_font_size_pt or theme.chart_label_size_pt

    if chart_spec.title:
        chart.has_title = True
        tf = chart.chart_title.text_frame
        tf.text = chart_spec.title
        for p in tf.paragraphs:
            for r in p.runs:
                r.font.name = theme.font_family
                r.font.size = Pt(max(label_pt, 13.0))
                r.font.bold = True
                r.font.color.rgb = _rgb(theme.text_color)
    else:
        chart.has_title = False

    show_legend = len(chart_spec.series) > 1 or chart_spec.type == "pie"
    chart.has_legend = show_legend
    if show_legend:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
        chart.legend.font.name = theme.font_family
        chart.legend.font.size = Pt(label_pt)
        chart.legend.font.color.rgb = _rgb(theme.text_color)

    plot = chart.plots[0]
    if chart_spec.show_data_labels:
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.font.name = theme.font_family
        dl.font.size = Pt(label_pt)
        dl.font.color.rgb = _rgb(theme.text_color)

    for idx, s_spec in enumerate(chart_spec.series):
        color_hex = s_spec.color or theme.palette[idx % len(theme.palette)]
        series_obj = plot.series[idx]
        if chart_spec.type == "line":
            series_obj.format.line.color.rgb = _rgb(color_hex)
            series_obj.format.line.width = Pt(2.5)
        elif chart_spec.type != "pie":
            series_obj.format.fill.solid()
            series_obj.format.fill.fore_color.rgb = _rgb(color_hex)

    if chart_spec.type != "pie":
        cat_axis = chart.category_axis
        cat_axis.tick_labels.font.name = theme.font_family
        cat_axis.tick_labels.font.size = Pt(label_pt)
        cat_axis.tick_labels.font.color.rgb = _rgb(theme.muted_text_color)

        val_axis = chart.value_axis
        val_axis.has_major_gridlines = True
        val_axis.tick_labels.font.name = theme.font_family
        val_axis.tick_labels.font.size = Pt(label_pt)
        val_axis.tick_labels.font.color.rgb = _rgb(theme.muted_text_color)


def render_pptx(deck: DeckSpec, output_path: str | Path) -> Path:
    """Render a validated DeckSpec into a native widescreen .pptx file."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    prs = Presentation()
    prs.slide_width = Pt(SLIDE_WIDTH_PT)
    prs.slide_height = Pt(SLIDE_HEIGHT_PT)
    blank_layout = prs.slide_layouts[6]

    if deck.author:
        prs.core_properties.author = deck.author
    prs.core_properties.title = deck.title

    total_slides = len(deck.slides)
    theme = deck.theme

    for slide_idx, slide in enumerate(deck.slides, start=1):
        slide_obj = prs.slides.add_slide(blank_layout)
        bg_hex = slide.background_color or theme.background_color
        bg_fill = slide_obj.background.fill
        bg_fill.solid()
        bg_fill.fore_color.rgb = _rgb(bg_hex)

        # Decorative top accent bar
        bar = slide_obj.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            Pt(0),
            Pt(0),
            Pt(SLIDE_WIDTH_PT),
            Pt(ACCENT_BAR_HEIGHT_PT),
        )
        bar.name = "accent-bar"
        bar.fill.solid()
        bar.fill.fore_color.rgb = _rgb(theme.primary_color)
        bar.line.fill.background()

        plan = compute_slide_layout(slide, theme)

        if plan.kicker_box and slide.kicker:
            _add_textbox(
                slide_obj,
                plan.kicker_box,
                "kicker",
                slide.kicker.upper(),
                theme.font_family,
                max(theme.callout_label_size_pt, 12.0),
                theme.primary_color,
                bold=True,
            )

        default_title_pt = (
            34.0
            if slide.layout == "title"
            else (30.0 if slide.layout == "section" else theme.title_size_pt)
        )
        title_pt = slide.title_size_pt or default_title_pt
        title_hex = slide.title_color or theme.text_color
        _add_textbox(
            slide_obj,
            plan.title_box,
            "slide-title",
            slide.title,
            theme.font_family,
            title_pt,
            title_hex,
            bold=True,
        )

        if plan.subtitle_box and slide.subtitle:
            sub_pt = 16.0 if slide.layout in ("title", "section") else theme.subtitle_size_pt
            _add_textbox(
                slide_obj,
                plan.subtitle_box,
                "slide-subtitle",
                slide.subtitle,
                theme.font_family,
                sub_pt,
                theme.muted_text_color,
            )

        if plan.divider_y_pt is not None:
            div = slide_obj.shapes.add_shape(
                MSO_SHAPE.RECTANGLE,
                Pt(MARGIN_X_PT),
                Pt(plan.divider_y_pt),
                Pt(CONTENT_WIDTH_PT),
                Pt(1.0),
            )
            div.name = "header-divider"
            div.fill.solid()
            div.fill.fore_color.rgb = _rgb(theme.border_color)
            div.line.fill.background()

        for c_idx, (c_box, callout) in enumerate(
            zip(plan.callout_boxes, slide.callouts, strict=True)
        ):
            _add_callout_card(slide_obj, c_box, c_idx, callout, theme)

        if plan.bullets_box and slide.bullets:
            _add_bullets_panel(slide_obj, plan.bullets_box, slide.bullets, slide, theme)

        if plan.table_box and slide.table:
            _add_native_table(slide_obj, plan.table_box, slide.table, theme)

        if plan.chart_box and slide.chart:
            _add_native_chart(slide_obj, plan.chart_box, slide.chart, theme)

        # Footer (footnote + slide counter)
        foot_pt = slide.footnote_size_pt or theme.footnote_size_pt
        if slide.footnote:
            _add_textbox(
                slide_obj,
                Box(plan.footer_box.x, plan.footer_box.y, plan.footer_box.width - 90.0, 20.0),
                "footer-note",
                slide.footnote,
                theme.font_family,
                foot_pt,
                theme.muted_text_color,
            )

        _add_textbox(
            slide_obj,
            Box(plan.footer_box.right - 80.0, plan.footer_box.y, 80.0, 20.0),
            "slide-number",
            f"{slide_idx} / {total_slides}",
            theme.font_family,
            max(theme.footnote_size_pt, 12.0),
            theme.muted_text_color,
            align=PP_ALIGN.RIGHT,
        )

        if slide.speaker_notes:
            notes_slide = slide_obj.notes_slide
            if notes_slide is not None:
                notes_tf = notes_slide.notes_text_frame
                if notes_tf is not None:
                    notes_tf.text = slide.speaker_notes

    prs.save(str(out))
    return out

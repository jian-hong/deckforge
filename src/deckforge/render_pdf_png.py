"""HTML/SVG builder, WeasyPrint PDF renderer, and pypdfium2 PNG exporter."""

from __future__ import annotations

import html
import math
from pathlib import Path

import pypdfium2 as pdfium
import weasyprint

from deckforge.layout import (
    ACCENT_BAR_HEIGHT_PT,
    CONTENT_WIDTH_PT,
    MARGIN_X_PT,
    SLIDE_HEIGHT_PT,
    SLIDE_WIDTH_PT,
    Box,
    compute_slide_layout,
)
from deckforge.render_pptx import TONE_DELTA_COLORS, format_metric_value
from deckforge.schema import (
    CalloutSpec,
    ChartSpec,
    DeckSpec,
    SlideSpec,
    TableSpec,
    ThemeSpec,
)


def _esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def _box_style(box: Box) -> str:
    return (
        f"left:{box.x:.1f}pt;top:{box.y:.1f}pt;width:{box.width:.1f}pt;height:{box.height:.1f}pt;"
    )


def _render_svg_chart(box: Box, chart: ChartSpec, theme: ThemeSpec) -> str:
    """Build a crisp inline SVG chart matching the slide box in points."""
    # Use 1:1 coordinate system in points with viewBox
    w = box.width
    h = box.height
    label_pt = chart.label_font_size_pt or theme.chart_label_size_pt
    title_pt = max(label_pt, 13.5)

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.1f}pt" height="{h:.1f}pt" '
        f'viewBox="0 0 {w:.1f} {h:.1f}">',
        f'<rect x="0.5" y="0.5" width="{w - 1:.1f}" height="{h - 1:.1f}" rx="8" '
        f'fill="{theme.surface_color}" stroke="{theme.border_color}" stroke-width="1"/>',
    ]

    top_pad = 16.0
    if chart.title:
        parts.append(
            f'<text x="16" y="{top_pad + title_pt:.1f}" '
            f'font-family="{_esc(theme.font_family)}, sans-serif" '
            f'font-size="{title_pt:.1f}" font-weight="700" fill="{theme.text_color}">'
            f"{_esc(chart.title)}</text>"
        )
        top_pad += title_pt + 16.0
    else:
        top_pad += 8.0

    show_legend = len(chart.series) > 1 or chart.type == "pie"
    bottom_pad = 44.0 if show_legend else 28.0

    if chart.type == "pie":
        series = chart.series[0]
        total = sum(series.values)
        cx = w * 0.36
        cy = top_pad + (h - top_pad - 16.0) / 2.0
        radius = min(w * 0.24, (h - top_pad - 24.0) * 0.42)
        angle = -math.pi / 2.0

        for idx, (cat, val) in enumerate(zip(chart.categories, series.values, strict=True)):
            frac = val / total if total > 0 else 0.0
            sweep = frac * 2.0 * math.pi
            color = theme.palette[idx % len(theme.palette)]
            if frac >= 0.9999:
                parts.append(
                    f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius:.1f}" fill="{color}"/>'
                )
            elif frac > 0:
                x1 = cx + radius * math.cos(angle)
                y1 = cy + radius * math.sin(angle)
                x2 = cx + radius * math.cos(angle + sweep)
                y2 = cy + radius * math.sin(angle + sweep)
                large_arc = 1 if sweep > math.pi else 0
                parts.append(
                    f'<path d="M {cx:.2f} {cy:.2f} L {x1:.2f} {y1:.2f} '
                    f'A {radius:.2f} {radius:.2f} 0 {large_arc} 1 {x2:.2f} {y2:.2f} Z" '
                    f'fill="{color}" stroke="{theme.surface_color}" stroke-width="1.5"/>'
                )
            angle += sweep

            leg_x = w * 0.64
            leg_y = top_pad + 18.0 + idx * (label_pt + 10.0)
            formatted = format_metric_value(val, chart.unit)
            parts.append(
                f'<rect x="{leg_x:.1f}" y="{leg_y - label_pt + 2:.1f}" width="10" height="10" '
                f'rx="2" fill="{color}"/>'
                f'<text x="{leg_x + 16:.1f}" y="{leg_y:.1f}" '
                f'font-family="{_esc(theme.font_family)}, sans-serif" '
                f'font-size="{label_pt:.1f}" fill="{theme.text_color}">'
                f"{_esc(cat)}: {_esc(formatted)}</text>"
            )

        parts.append("</svg>")
        return "".join(parts)

    if chart.type == "bar":
        left_pad = 96.0
        right_pad = 54.0
        plot_x = left_pad
        plot_y = top_pad
        plot_w = max(60.0, w - left_pad - right_pad)
        plot_h = max(60.0, h - top_pad - bottom_pad)

        all_vals = [v for s in chart.series for v in s.values]
        max_val = max(max(all_vals), 0.0)
        scale_max = max_val * 1.15 if max_val > 0 else 1.0

        n_cats = len(chart.categories)
        n_ser = len(chart.series)
        group_h = plot_h / n_cats
        bar_h = min(22.0, (group_h * 0.68) / n_ser)

        parts.append(
            f'<line x1="{plot_x:.1f}" y1="{plot_y:.1f}" x2="{plot_x:.1f}" '
            f'y2="{plot_y + plot_h:.1f}" stroke="{theme.border_color}" stroke-width="1"/>'
        )
        for c_idx, cat in enumerate(chart.categories):
            gy = plot_y + c_idx * group_h + group_h / 2.0
            parts.append(
                f'<text x="{plot_x - 8:.1f}" y="{gy + label_pt * 0.35:.1f}" text-anchor="end" '
                f'font-family="{_esc(theme.font_family)}, sans-serif" '
                f'font-size="{label_pt:.1f}" fill="{theme.muted_text_color}">{_esc(cat)}</text>'
            )
            cluster_start = gy - (n_ser * bar_h) / 2.0
            for s_idx, s in enumerate(chart.series):
                val = max(0.0, s.values[c_idx])
                bw = (val / scale_max) * plot_w
                by = cluster_start + s_idx * bar_h
                color = s.color or theme.palette[s_idx % len(theme.palette)]
                parts.append(
                    f'<rect x="{plot_x:.1f}" y="{by:.1f}" width="{bw:.1f}" '
                    f'height="{max(2.0, bar_h - 2.0):.1f}" rx="3" fill="{color}"/>'
                )
                if chart.show_data_labels:
                    lbl = format_metric_value(s.values[c_idx], chart.unit)
                    parts.append(
                        f'<text x="{plot_x + bw + 6:.1f}" y="{by + bar_h * 0.72:.1f}" '
                        f'font-family="{_esc(theme.font_family)}, sans-serif" '
                        f'font-size="{label_pt:.1f}" font-weight="600" fill="{theme.text_color}">'
                        f"{_esc(lbl)}</text>"
                    )
    else:
        # Column or Line chart
        left_pad = 48.0
        right_pad = 22.0
        plot_x = left_pad
        plot_y = top_pad + 14.0
        plot_w = max(60.0, w - left_pad - right_pad)
        plot_h = max(60.0, h - plot_y - bottom_pad)

        all_vals = [v for s in chart.series for v in s.values]
        max_val = max(max(all_vals), 0.0)
        scale_max = max_val * 1.18 if max_val > 0 else 1.0

        # Horizontal gridlines (4 steps)
        for step in range(4):
            frac = step / 3.0
            gy = plot_y + plot_h - frac * plot_h
            gval = scale_max * frac
            glbl = format_metric_value(round(gval, 1) if scale_max < 20 else round(gval), "")
            parts.append(
                f'<line x1="{plot_x:.1f}" y1="{gy:.1f}" x2="{plot_x + plot_w:.1f}" y2="{gy:.1f}" '
                f'stroke="{theme.border_color}" stroke-width="0.8" stroke-dasharray="3,3"/>'
                f'<text x="{plot_x - 6:.1f}" y="{gy + 4:.1f}" text-anchor="end" '
                f'font-family="{_esc(theme.font_family)}, sans-serif" '
                f'font-size="{label_pt:.1f}" fill="{theme.muted_text_color}">{_esc(glbl)}</text>'
            )

        n_cats = len(chart.categories)
        n_ser = len(chart.series)
        group_w = plot_w / n_cats

        for c_idx, cat in enumerate(chart.categories):
            gx = plot_x + c_idx * group_w + group_w / 2.0
            parts.append(
                f'<text x="{gx:.1f}" y="{plot_y + plot_h + label_pt + 6:.1f}" text-anchor="middle" '
                f'font-family="{_esc(theme.font_family)}, sans-serif" '
                f'font-size="{label_pt:.1f}" fill="{theme.muted_text_color}">{_esc(cat)}</text>'
            )

        if chart.type == "column":
            bar_w = min(38.0, (group_w * 0.66) / n_ser)
            for c_idx in range(n_cats):
                gx = plot_x + c_idx * group_w + group_w / 2.0
                cluster_x = gx - (n_ser * bar_w) / 2.0
                for s_idx, s in enumerate(chart.series):
                    val = max(0.0, s.values[c_idx])
                    bh = (val / scale_max) * plot_h
                    bx = cluster_x + s_idx * bar_w
                    by = plot_y + plot_h - bh
                    color = s.color or theme.palette[s_idx % len(theme.palette)]
                    parts.append(
                        f'<rect x="{bx + 1:.1f}" y="{by:.1f}" width="{max(4.0, bar_w - 2.0):.1f}" '
                        f'height="{bh:.1f}" rx="3" fill="{color}"/>'
                    )
                    if chart.show_data_labels:
                        lbl = format_metric_value(s.values[c_idx], chart.unit)
                        parts.append(
                            f'<text x="{bx + bar_w / 2.0:.1f}" y="{by - 5:.1f}" '
                            f'text-anchor="middle" '
                            f'font-family="{_esc(theme.font_family)}, sans-serif" '
                            f'font-size="{label_pt:.1f}" font-weight="600" '
                            f'fill="{theme.text_color}">'
                            f"{_esc(lbl)}</text>"
                        )
        else:
            # Line chart
            for s_idx, s in enumerate(chart.series):
                color = s.color or theme.palette[s_idx % len(theme.palette)]
                pts: list[tuple[float, float, float]] = []
                for c_idx, val in enumerate(s.values):
                    px = plot_x + c_idx * group_w + group_w / 2.0
                    py = plot_y + plot_h - (max(0.0, val) / scale_max) * plot_h
                    pts.append((px, py, val))
                poly = " ".join(f"{px:.1f},{py:.1f}" for px, py, _ in pts)
                parts.append(
                    f'<polyline points="{poly}" fill="none" stroke="{color}" stroke-width="2.5"/>'
                )
                for px, py, val in pts:
                    parts.append(
                        f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="{color}" '
                        f'stroke="{theme.surface_color}" stroke-width="1.5"/>'
                    )
                    if chart.show_data_labels:
                        lbl = format_metric_value(val, chart.unit)
                        parts.append(
                            f'<text x="{px:.1f}" y="{py - 8:.1f}" text-anchor="middle" '
                            f'font-family="{_esc(theme.font_family)}, sans-serif" '
                            f'font-size="{label_pt:.1f}" font-weight="600" '
                            f'fill="{theme.text_color}">'
                            f"{_esc(lbl)}</text>"
                        )

    if show_legend:
        leg_y = h - 10.0
        total_leg_w = sum(len(s.name) * (label_pt * 0.55) + 28.0 for s in chart.series)
        cur_x = max(16.0, (w - total_leg_w) / 2.0)
        for s_idx, s in enumerate(chart.series):
            color = s.color or theme.palette[s_idx % len(theme.palette)]
            parts.append(
                f'<rect x="{cur_x:.1f}" y="{leg_y - label_pt + 2:.1f}" width="10" height="10" '
                f'rx="2" fill="{color}"/>'
                f'<text x="{cur_x + 14:.1f}" y="{leg_y:.1f}" '
                f'font-family="{_esc(theme.font_family)}, sans-serif" '
                f'font-size="{label_pt:.1f}" fill="{theme.text_color}">{_esc(s.name)}</text>'
            )
            cur_x += len(s.name) * (label_pt * 0.55) + 28.0

    parts.append("</svg>")
    return "".join(parts)


def _render_callout_html(box: Box, callout: CalloutSpec, theme: ThemeSpec) -> str:
    bg = callout.background_color or theme.surface_color
    fg = callout.text_color or theme.text_color
    lbl_color = callout.text_color or theme.muted_text_color
    lbl_pt = callout.label_size_pt or theme.callout_label_size_pt
    val_pt = callout.value_size_pt or theme.callout_value_size_pt
    delta_html = ""
    if callout.delta:
        delta_color = callout.text_color or TONE_DELTA_COLORS.get(
            callout.tone, theme.muted_text_color
        )
        delta_html = (
            f'<div class="callout-delta" style="font-size:{lbl_pt:.1f}pt;'
            f'color:{delta_color};font-weight:700;margin-top:2pt;">{_esc(callout.delta)}</div>'
        )

    return (
        f'<div class="region callout-card" data-region="callout" '
        f'style="{_box_style(box)}background-color:{bg};border:1pt solid {theme.border_color};'
        f'border-radius:6pt;padding:8pt 12pt;box-sizing:border-box;">'
        f'<div class="callout-label" style="font-size:{lbl_pt:.1f}pt;color:{lbl_color};">'
        f"{_esc(callout.label)}</div>"
        f'<div class="callout-value" style="font-size:{val_pt:.1f}pt;color:{fg};'
        f'font-weight:700;line-height:1.15;margin-top:2pt;">{_esc(callout.value)}</div>'
        f"{delta_html}</div>"
    )


def _render_table_html(box: Box, table: TableSpec, theme: ThemeSpec) -> str:
    font_pt = table.font_size_pt or theme.table_size_pt
    header_bg = table.header_fill_color or theme.primary_color
    header_fg = table.header_text_color or "#FFFFFF"

    title_html = ""
    if table.title:
        title_html = (
            f'<div class="table-title" style="font-size:{max(font_pt, 13.0):.1f}pt;'
            f'font-weight:700;color:{theme.text_color};margin-bottom:6pt;">'
            f"{_esc(table.title)}</div>"
        )

    ths: list[str] = []
    for c_idx, h_text in enumerate(table.headers):
        align = "left" if c_idx == 0 else "right"
        ths.append(
            f'<th style="background-color:{header_bg};color:{header_fg};font-size:{font_pt:.1f}pt;'
            f"font-weight:700;text-align:{align};padding:6pt 8pt;"
            f'border-bottom:1pt solid {theme.border_color};">{_esc(h_text)}</th>'
        )

    trs: list[str] = []
    for r_idx, row in enumerate(table.rows, start=1):
        row_bg = theme.background_color if r_idx % 2 == 1 else theme.surface_color
        tds: list[str] = []
        for c_idx, cell_val in enumerate(row):
            align = "left" if c_idx == 0 else "right"
            weight = "600" if c_idx == 0 else "400"
            tds.append(
                f'<td style="background-color:{row_bg};color:{theme.text_color};'
                f"font-size:{font_pt:.1f}pt;font-weight:{weight};text-align:{align};"
                f'padding:6pt 8pt;border-bottom:0.6pt solid {theme.border_color};">'
                f"{_esc(str(cell_val))}</td>"
            )
        trs.append(f"<tr>{''.join(tds)}</tr>")

    return (
        f'<div class="region table-region" data-region="table" '
        f'style="{_box_style(box)}box-sizing:border-box;">'
        f"{title_html}"
        f'<table style="width:100%;border-collapse:collapse;'
        f'border:1pt solid {theme.border_color};">'
        f"<thead><tr>{''.join(ths)}</tr></thead>"
        f"<tbody>{''.join(trs)}</tbody></table></div>"
    )


def _render_slide_html(
    slide: SlideSpec,
    slide_idx: int,
    total_slides: int,
    theme: ThemeSpec,
) -> str:
    bg_hex = slide.background_color or theme.background_color
    plan = compute_slide_layout(slide, theme)

    blocks: list[str] = [
        f'<section class="slide" data-slide-index="{slide_idx}" '
        f'style="width:{SLIDE_WIDTH_PT:.1f}pt;height:{SLIDE_HEIGHT_PT:.1f}pt;'
        f"background-color:{bg_hex};position:relative;overflow:hidden;"
        f'page-break-after:always;break-after:page;">',
        f'<div class="accent-bar" style="position:absolute;left:0;top:0;'
        f"width:{SLIDE_WIDTH_PT:.1f}pt;height:{ACCENT_BAR_HEIGHT_PT:.1f}pt;"
        f'background-color:{theme.primary_color};"></div>',
    ]

    if plan.kicker_box and slide.kicker:
        kicker_pt = max(theme.callout_label_size_pt, 12.0)
        blocks.append(
            f'<div class="region kicker" data-region="kicker" '
            f'style="{_box_style(plan.kicker_box)}font-size:{kicker_pt:.1f}pt;'
            f'font-weight:700;letter-spacing:0.6pt;color:{theme.primary_color};">'
            f"{_esc(slide.kicker.upper())}</div>"
        )

    default_title_pt = (
        34.0
        if slide.layout == "title"
        else (30.0 if slide.layout == "section" else theme.title_size_pt)
    )
    title_pt = slide.title_size_pt or default_title_pt
    title_hex = slide.title_color or theme.text_color
    blocks.append(
        f'<h1 class="region slide-title" data-region="title" data-role="title" '
        f'style="{_box_style(plan.title_box)}margin:0;font-size:{title_pt:.1f}pt;'
        f'font-weight:700;line-height:1.15;color:{title_hex};">'
        f"{_esc(slide.title)}</h1>"
    )

    if plan.subtitle_box and slide.subtitle:
        sub_pt = 16.0 if slide.layout in ("title", "section") else theme.subtitle_size_pt
        blocks.append(
            f'<div class="region slide-subtitle" data-region="subtitle" '
            f'style="{_box_style(plan.subtitle_box)}font-size:{sub_pt:.1f}pt;'
            f'line-height:1.3;color:{theme.muted_text_color};">'
            f"{_esc(slide.subtitle)}</div>"
        )

    if plan.divider_y_pt is not None:
        blocks.append(
            f'<div class="header-divider" style="position:absolute;left:{MARGIN_X_PT:.1f}pt;'
            f"top:{plan.divider_y_pt:.1f}pt;width:{CONTENT_WIDTH_PT:.1f}pt;height:1pt;"
            f'background-color:{theme.border_color};"></div>'
        )

    for c_box, callout in zip(plan.callout_boxes, slide.callouts, strict=True):
        blocks.append(_render_callout_html(c_box, callout, theme))

    if plan.bullets_box and slide.bullets:
        body_pt = slide.body_size_pt or theme.body_size_pt
        body_hex = slide.body_color or theme.text_color
        items = "".join(
            f'<li style="margin-bottom:7pt;line-height:1.32;">{_esc(b)}</li>' for b in slide.bullets
        )
        blocks.append(
            f'<div class="region bullets-panel" data-region="bullets" '
            f'style="{_box_style(plan.bullets_box)}background-color:{theme.surface_color};'
            f"border:1pt solid {theme.border_color};border-radius:6pt;"
            f'padding:12pt 16pt 12pt 28pt;box-sizing:border-box;">'
            f'<ul style="margin:0;padding:0;font-size:{body_pt:.1f}pt;color:{body_hex};">'
            f"{items}</ul></div>"
        )

    if plan.table_box and slide.table:
        blocks.append(_render_table_html(plan.table_box, slide.table, theme))

    if plan.chart_box and slide.chart:
        svg_str = _render_svg_chart(plan.chart_box, slide.chart, theme)
        blocks.append(
            f'<div class="region chart-region" data-region="chart" '
            f'style="{_box_style(plan.chart_box)}">{svg_str}</div>'
        )

    foot_pt = slide.footnote_size_pt or theme.footnote_size_pt
    if slide.footnote:
        foot_box = Box(plan.footer_box.x, plan.footer_box.y, plan.footer_box.width - 90.0, 20.0)
        blocks.append(
            f'<div class="region footer-note" data-region="footnote" '
            f'style="{_box_style(foot_box)}font-size:{foot_pt:.1f}pt;'
            f'color:{theme.muted_text_color};">{_esc(slide.footnote)}</div>'
        )

    num_box = Box(plan.footer_box.right - 80.0, plan.footer_box.y, 80.0, 20.0)
    num_pt = max(theme.footnote_size_pt, 12.0)
    blocks.append(
        f'<div class="slide-number" style="position:absolute;{_box_style(num_box)}'
        f'font-size:{num_pt:.1f}pt;color:{theme.muted_text_color};text-align:right;">'
        f"{slide_idx} / {total_slides}</div>"
    )

    blocks.append("</section>")
    return "".join(blocks)


def build_deck_html(deck: DeckSpec) -> str:
    """Compile a DeckSpec into a self-contained HTML5 document ready for WeasyPrint."""
    theme = deck.theme
    slides_html = "".join(
        _render_slide_html(slide, idx, len(deck.slides), theme)
        for idx, slide in enumerate(deck.slides, start=1)
    )
    return (
        "<!doctype html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{_esc(deck.title)}</title>\n"
        "<style>\n"
        f"@page {{ size: {SLIDE_WIDTH_PT:.1f}pt {SLIDE_HEIGHT_PT:.1f}pt; margin: 0; }}\n"
        "html, body { margin: 0; padding: 0; "
        f'font-family: "{_esc(theme.font_family)}", "Liberation Sans", '
        '"DejaVu Sans", Arial, sans-serif; '
        "-webkit-print-color-adjust: exact; print-color-adjust: exact; }\n"
        ".region { position: absolute; overflow: visible; }\n"
        ".slide:last-child { page-break-after: auto; break-after: auto; }\n"
        "</style>\n</head>\n"
        f"<body>\n{slides_html}\n</body>\n</html>\n"
    )


def render_pdf(deck: DeckSpec, output_path: str | Path) -> Path:
    """Render a DeckSpec to a multi-page widescreen PDF via WeasyPrint."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    html_str = build_deck_html(deck)
    weasyprint.HTML(string=html_str).write_pdf(str(out))
    return out


def render_pngs_from_pdf(
    pdf_path: str | Path,
    output_dir: str | Path,
    *,
    scale: float = 2.0,
    prefix: str = "slide_",
) -> list[Path]:
    """Rasterize each page of a rendered PDF into crisp PNG slide images."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    pdf_doc = pdfium.PdfDocument(str(pdf_path))
    written: list[Path] = []
    try:
        for page_idx in range(len(pdf_doc)):
            page = pdf_doc[page_idx]
            bitmap = page.render(scale=max(1, int(round(scale))))
            pil_image = bitmap.to_pil()
            png_path = out_dir / f"{prefix}{page_idx + 1:02d}.png"
            pil_image.save(png_path, format="PNG")
            written.append(png_path)
            page.close()
    finally:
        pdf_doc.close()

    return written


def render_pngs(
    deck: DeckSpec,
    output_dir: str | Path,
    *,
    scale: float = 2.0,
    prefix: str = "slide_",
) -> list[Path]:
    """Render a DeckSpec directly to per-slide PNG files via in-memory PDF."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html_str = build_deck_html(deck)
    pdf_bytes = weasyprint.HTML(string=html_str).write_pdf()

    pdf_doc = pdfium.PdfDocument(pdf_bytes)
    written: list[Path] = []
    try:
        for page_idx in range(len(pdf_doc)):
            page = pdf_doc[page_idx]
            bitmap = page.render(scale=max(1, int(round(scale))))
            pil_image = bitmap.to_pil()
            png_path = out_dir / f"{prefix}{page_idx + 1:02d}.png"
            pil_image.save(png_path, format="PNG")
            written.append(png_path)
            page.close()
    finally:
        pdf_doc.close()

    return written

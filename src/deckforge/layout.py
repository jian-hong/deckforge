"""Deterministic 16:9 slide geometry calculator shared by PPTX, PDF/PNG, and governance."""

from __future__ import annotations

from dataclasses import dataclass, field

from deckforge.schema import SlideSpec, ThemeSpec

SLIDE_WIDTH_PT = 960.0
SLIDE_HEIGHT_PT = 540.0
MARGIN_X_PT = 48.0
CONTENT_WIDTH_PT = SLIDE_WIDTH_PT - 2 * MARGIN_X_PT
ACCENT_BAR_HEIGHT_PT = 5.0
FOOTER_Y_PT = 504.0
FOOTER_HEIGHT_PT = 22.0


@dataclass(frozen=True)
class Box:
    """Bounding box in points (1 pt = 1/72 inch) on a 960x540 widescreen canvas."""

    x: float
    y: float
    width: float
    height: float

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height


@dataclass(frozen=True)
class SlideLayoutPlan:
    """Computed element regions for one slide."""

    kicker_box: Box | None = None
    title_box: Box = field(default_factory=lambda: Box(48.0, 28.0, 864.0, 56.0))
    subtitle_box: Box | None = None
    divider_y_pt: float | None = None
    callout_boxes: list[Box] = field(default_factory=list)
    bullets_box: Box | None = None
    chart_box: Box | None = None
    table_box: Box | None = None
    footer_box: Box = field(
        default_factory=lambda: Box(MARGIN_X_PT, FOOTER_Y_PT, CONTENT_WIDTH_PT, FOOTER_HEIGHT_PT)
    )


def compute_slide_layout(slide: SlideSpec, theme: ThemeSpec) -> SlideLayoutPlan:
    """Compute non-overlapping bounding boxes for all active regions on a slide."""
    footer_box = Box(MARGIN_X_PT, FOOTER_Y_PT, CONTENT_WIDTH_PT, FOOTER_HEIGHT_PT)

    if slide.layout == "title":
        kicker_box = Box(64.0, 126.0, 832.0, 20.0) if slide.kicker else None
        title_box = Box(64.0, 152.0, 832.0, 96.0)
        subtitle_box = Box(64.0, 256.0, 780.0, 56.0) if slide.subtitle else None
        callout_boxes: list[Box] = []
        if slide.callouts:
            n = len(slide.callouts)
            gap = 16.0
            card_w = (832.0 - gap * (n - 1)) / n
            callout_boxes = [Box(64.0 + i * (card_w + gap), 350.0, card_w, 88.0) for i in range(n)]
        return SlideLayoutPlan(
            kicker_box=kicker_box,
            title_box=title_box,
            subtitle_box=subtitle_box,
            callout_boxes=callout_boxes,
            footer_box=footer_box,
        )

    if slide.layout == "section":
        kicker_box = Box(64.0, 172.0, 832.0, 20.0) if slide.kicker else None
        title_box = Box(64.0, 198.0, 832.0, 88.0)
        subtitle_box = Box(64.0, 294.0, 780.0, 52.0) if slide.subtitle else None
        return SlideLayoutPlan(
            kicker_box=kicker_box,
            title_box=title_box,
            subtitle_box=subtitle_box,
            footer_box=footer_box,
        )

    # Executive or two-column content slide
    cursor_y = 22.0
    kicker_box = None
    if slide.kicker:
        kicker_box = Box(MARGIN_X_PT, cursor_y, CONTENT_WIDTH_PT, 16.0)
        cursor_y += 18.0

    title_size = slide.title_size_pt or theme.title_size_pt
    title_h = max(36.0, round(title_size * 2.25, 1))
    title_box = Box(MARGIN_X_PT, cursor_y, CONTENT_WIDTH_PT, title_h)
    cursor_y += title_h + 2.0

    subtitle_box = None
    if slide.subtitle:
        sub_h = max(20.0, round(theme.subtitle_size_pt * 1.65, 1))
        subtitle_box = Box(MARGIN_X_PT, cursor_y, CONTENT_WIDTH_PT, sub_h)
        cursor_y += sub_h + 4.0

    divider_y_pt = cursor_y + 4.0
    workspace_top = divider_y_pt + 12.0

    callout_boxes = []
    if slide.callouts:
        n = len(slide.callouts)
        gap = 14.0
        card_w = (CONTENT_WIDTH_PT - gap * (n - 1)) / n
        card_h = 78.0
        callout_boxes = [
            Box(MARGIN_X_PT + i * (card_w + gap), workspace_top, card_w, card_h) for i in range(n)
        ]
        workspace_top += card_h + 14.0

    workspace_bottom = FOOTER_Y_PT - 10.0
    workspace_h = max(60.0, workspace_bottom - workspace_top)

    has_bullets = bool(slide.bullets)
    has_chart = slide.chart is not None
    has_table = slide.table is not None
    active_count = int(has_bullets) + int(has_chart) + int(has_table)

    bullets_box: Box | None = None
    chart_box: Box | None = None
    table_box: Box | None = None

    if active_count == 1:
        full_box = Box(MARGIN_X_PT, workspace_top, CONTENT_WIDTH_PT, workspace_h)
        if has_bullets:
            bullets_box = full_box
        elif has_chart:
            chart_box = full_box
        elif has_table:
            table_box = full_box
    elif active_count == 2:
        gutter = 20.0
        col_w = (CONTENT_WIDTH_PT - gutter) / 2.0
        left_box = Box(MARGIN_X_PT, workspace_top, col_w, workspace_h)
        right_box = Box(MARGIN_X_PT + col_w + gutter, workspace_top, col_w, workspace_h)
        if has_bullets and has_chart:
            bullets_box = left_box
            chart_box = right_box
        elif has_bullets and has_table:
            bullets_box = left_box
            table_box = right_box
        elif has_chart and has_table:
            chart_box = left_box
            table_box = right_box
    elif active_count == 3:
        gutter = 20.0
        col_w = (CONTENT_WIDTH_PT - gutter) / 2.0
        row_gap = 12.0
        top_h = round((workspace_h - row_gap) * 0.45, 1)
        bot_h = workspace_h - row_gap - top_h
        bullets_box = Box(MARGIN_X_PT, workspace_top, col_w, top_h)
        table_box = Box(MARGIN_X_PT, workspace_top + top_h + row_gap, col_w, bot_h)
        chart_box = Box(MARGIN_X_PT + col_w + gutter, workspace_top, col_w, workspace_h)

    return SlideLayoutPlan(
        kicker_box=kicker_box,
        title_box=title_box,
        subtitle_box=subtitle_box,
        divider_y_pt=divider_y_pt,
        callout_boxes=callout_boxes,
        bullets_box=bullets_box,
        chart_box=chart_box,
        table_box=table_box,
        footer_box=footer_box,
    )

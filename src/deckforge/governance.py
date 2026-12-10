"""Layout governance checks for DeckSpec, HTML fixtures, and PPTX files."""

from __future__ import annotations

import math
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Literal, cast

import weasyprint
from pptx import Presentation
from pptx.enum.dml import MSO_COLOR_TYPE, MSO_FILL
from pptx.shapes.autoshape import Shape
from pptx.shapes.graphfrm import GraphicFrame
from pydantic import BaseModel, ConfigDict

from deckforge.colors import contrast_ratio, hex_to_rgb, rgb_to_hex
from deckforge.render_pdf_png import build_deck_html
from deckforge.render_pptx import TONE_DELTA_COLORS
from deckforge.schema import DeckSpec, GovernanceConfig

RuleCode = Literal["overflow", "min_font_size", "contrast", "title_number_grounding"]
Severity = Literal["error", "warning"]

_CALENDAR_TAG_RE = re.compile(r"\b(?:Q[1-4]|H[1-2]|FY\d{2,4})\b", re.IGNORECASE)
_NUMBER_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])[+-]?[$€£¥]?\d[\d,]*(?:\.\d+)?"
    r"(?:[%xX]|(?:bps|pts|pt|ms|ipm|hrs|[KMBTkmbts])\b)?(?![A-Za-z0-9])"
)
_CORE_DIGITS_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


class GovernanceIssue(BaseModel):
    """Single governance rule violation on a slide."""

    model_config = ConfigDict(extra="forbid")

    code: RuleCode
    severity: Severity
    slide_index: int
    element: str
    message: str


class GovernanceReport(BaseModel):
    """Aggregated governance outcome for a deck, HTML document, or PPTX file."""

    model_config = ConfigDict(extra="forbid")

    target: str
    strict: bool
    passed: bool
    shippable: bool
    issues: list[GovernanceIssue]


def extract_number_tokens(
    text: str, *, strip_calendar_tags: bool = False
) -> list[tuple[str, float]]:
    """Extract (raw_token, numeric_value) pairs from text."""
    cleaned = _CALENDAR_TAG_RE.sub(" ", text) if strip_calendar_tags else text
    results: list[tuple[str, float]] = []
    for match in _NUMBER_TOKEN_RE.finditer(cleaned):
        raw = match.group(0)
        core_match = _CORE_DIGITS_RE.search(raw)
        if not core_match:
            continue
        num_val = float(core_match.group(0).replace(",", ""))
        results.append((raw, num_val))
    return results


def _number_is_grounded(
    raw_token: str,
    target_val: float,
    body_texts: list[str],
    chart_values: list[float],
) -> bool:
    for text in body_texts:
        for _, candidate_val in extract_number_tokens(text, strip_calendar_tags=False):
            if math.isclose(target_val, candidate_val, rel_tol=1e-6, abs_tol=1e-6):
                return True

    is_pct = raw_token.endswith("%")
    for c_val in chart_values:
        if math.isclose(target_val, abs(c_val), rel_tol=1e-6, abs_tol=1e-6):
            return True
        if is_pct and math.isclose(target_val, abs(c_val) * 100.0, rel_tol=1e-6, abs_tol=1e-6):
            return True

    return False


def _contrast_threshold(font_pt: float, *, bold: bool, config: GovernanceConfig) -> float:
    is_large = font_pt >= 18.0 or (font_pt >= 14.0 and bold)
    return config.min_contrast_large if is_large else config.min_contrast_normal


def _build_report(
    target: str,
    raw_issues: list[tuple[RuleCode, int, str, str]],
    *,
    strict: bool,
) -> GovernanceReport:
    severity: Severity = "error" if strict else "warning"
    seen: set[tuple[RuleCode, int, str]] = set()
    issues: list[GovernanceIssue] = []
    for code, slide_idx, element, msg in raw_issues:
        key = (code, slide_idx, element)
        if key in seen:
            continue
        seen.add(key)
        issues.append(
            GovernanceIssue(
                code=code,
                severity=severity,
                slide_index=slide_idx,
                element=element,
                message=msg,
            )
        )

    passed = len(issues) == 0
    shippable = passed if strict else True
    return GovernanceReport(
        target=target,
        strict=strict,
        passed=passed,
        shippable=shippable,
        issues=issues,
    )


class _SlideHTMLCollector(HTMLParser):
    """Collect per-slide title and non-title visible text from HTML."""

    def __init__(self) -> None:
        super().__init__()
        self.slides: list[dict[str, object]] = []
        self._stack: list[tuple[str, dict[str, str]]] = []
        self._current_slide: dict[str, object] | None = None
        self._in_ignored_depth = 0
        self._in_title_depth = 0
        self._fallback_titles: list[str] = []

    def _ensure_default_slide(self) -> dict[str, object]:
        if self._current_slide is None:
            slide_data: dict[str, object] = {
                "title_parts": [],
                "heading_parts": [],
                "body_parts": [],
                "svg_texts": [],
            }
            self.slides.append(slide_data)
            self._current_slide = slide_data
        return self._current_slide

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        classes = set(attr_map.get("class", "").split())
        role = attr_map.get("data-role", "")

        if tag in ("style", "script") or role == "notes" or "notes" in classes:
            self._in_ignored_depth += 1

        if tag in ("section", "div") and "slide" in classes:
            slide_data: dict[str, object] = {
                "title_parts": [],
                "heading_parts": [],
                "body_parts": [],
                "svg_texts": [],
            }
            self.slides.append(slide_data)
            self._current_slide = slide_data

        is_explicit_title = role == "title" or "slide-title" in classes
        if is_explicit_title or self._in_title_depth > 0:
            self._in_title_depth += 1

        if tag == "text" and self._current_slide is not None:
            svg_list = self._current_slide["svg_texts"]
            assert isinstance(svg_list, list)
            svg_list.append(attr_map)

        self._stack.append((tag, attr_map))

    def handle_endtag(self, tag: str) -> None:
        if not self._stack:
            return
        popped_tag, attr_map = self._stack.pop()
        classes = set(attr_map.get("class", "").split())
        role = attr_map.get("data-role", "")

        if popped_tag in ("style", "script") or role == "notes" or "notes" in classes:
            self._in_ignored_depth = max(0, self._in_ignored_depth - 1)

        is_explicit_title = role == "title" or "slide-title" in classes
        if self._in_title_depth > 0 and (is_explicit_title or self._in_title_depth > 1):
            self._in_title_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._in_ignored_depth > 0:
            return
        stripped = data.strip()
        if not stripped:
            return
        if not self._stack:
            return
        current_tag, attr_map = self._stack[-1]
        if current_tag in ("html", "head", "title", "meta"):
            return

        slide = self._ensure_default_slide()
        classes = set(attr_map.get("class", "").split())
        if "slide-number" in classes:
            return

        if self._in_title_depth > 0:
            title_parts = slide["title_parts"]
            assert isinstance(title_parts, list)
            title_parts.append(stripped)
            return

        # Fallback: first h1/h2 if no explicit slide-title was tagged
        in_h1_h2 = any(t in ("h1", "h2") for t, _ in self._stack)
        heading_parts = slide["heading_parts"]
        body_parts = slide["body_parts"]
        assert isinstance(heading_parts, list)
        assert isinstance(body_parts, list)

        if in_h1_h2 and not heading_parts and not slide["title_parts"]:
            heading_parts.append(stripped)
        else:
            body_parts.append(stripped)


def _weasy_color_to_rgb(color_obj) -> tuple[tuple[int, int, int], float]:
    alpha = float(getattr(color_obj, "alpha", 1.0))
    srgb = color_obj.to("srgb")
    r, g, b = (max(0, min(255, round(float(c) * 255.0))) for c in srgb.coordinates)
    return (r, g, b), alpha


def _is_bold_weight(weight_val: object) -> bool:
    if isinstance(weight_val, (int, float)):
        return weight_val >= 600
    return str(weight_val).lower() in ("bold", "bolder", "600", "700", "800", "900")


def _walk_boxes_with_ancestors(box, ancestors: tuple = ()):
    actual = getattr(box, "_box", box)
    yield actual, ancestors
    next_ancestors = (*ancestors, actual)
    for child in getattr(actual, "children", ()):
        yield from _walk_boxes_with_ancestors(child, next_ancestors)


def _max_content_extent(box) -> tuple[float, float]:
    max_r = float(box.border_box_x())
    max_b = float(box.border_box_y())
    for child, _ in _walk_boxes_with_ancestors(box):
        if child is box:
            continue
        cls_name = child.__class__.__name__
        if cls_name == "TextBox":
            if not getattr(child, "text", "").strip():
                continue
            w = float(getattr(child, "width", 0.0) or 0.0)
            h = float(getattr(child, "height", 0.0) or 0.0)
            if w > 0 and h > 0:
                max_r = max(max_r, float(child.position_x) + w)
                max_b = max(max_b, float(child.position_y) + h)
        elif cls_name in ("ReplacedBox", "TableBox"):
            bx = float(child.border_box_x())
            by = float(child.border_box_y())
            bw = float(child.border_width())
            bh = float(child.border_height())
            if bw > 0 and bh > 0:
                max_r = max(max_r, bx + bw)
                max_b = max(max_b, by + bh)
    return max_r, max_b


def _inspect_weasyprint_layout(
    html_str: str,
    config: GovernanceConfig,
    *,
    expected_slides: int,
    check_typography_and_contrast: bool,
) -> list[tuple[RuleCode, int, str, str]]:
    issues: list[tuple[RuleCode, int, str, str]] = []
    doc = weasyprint.HTML(string=html_str).render()

    if config.check_overflow and expected_slides > 0 and len(doc.pages) > expected_slides:
        issues.append(
            (
                "overflow",
                expected_slides,
                "slide-canvas",
                f"Content spilled across {len(doc.pages)} PDF pages for {expected_slides} slides",
            )
        )

    checked_overflow_elements: set[int] = set()
    checked_font_elements: set[int] = set()
    checked_contrast_elements: set[int] = set()

    for page_idx, page in enumerate(doc.pages):
        slide_idx = min(page_idx + 1, max(1, expected_slides))
        page_box = page._page_box
        page_w = float(page_box.width)
        page_h = float(page_box.height)

        for box, ancestors in _walk_boxes_with_ancestors(page_box):
            cls_name = box.__class__.__name__
            el = getattr(box, "element", None)

            if config.check_overflow and cls_name == "BlockBox" and el is not None:
                el_id = id(el)
                if el_id not in checked_overflow_elements:
                    classes = set((el.get("class") or "").split())
                    region_name = el.get("data-region")
                    inline_style = (el.get("style") or "").lower()
                    has_explicit_height = bool(
                        re.search(r"(?<![a-z-])(?:max-)?height\s*:", inline_style)
                    )
                    is_bounded = (
                        region_name is not None
                        or bool(classes & {"panel", "card", "bounded", "box"})
                        or (has_explicit_height and "slide" not in classes)
                    )
                    if is_bounded and float(box.border_height()) > 0:
                        checked_overflow_elements.add(el_id)
                        max_r, max_b = _max_content_extent(box)
                        box_r = float(box.border_box_x()) + float(box.border_width())
                        box_b = float(box.border_box_y()) + float(box.border_height())
                        label = region_name or el.get("id") or next(iter(classes), el.tag)
                        if max_b > box_b + 2.5:
                            overflow_pt = (max_b - box_b) * 0.75
                            issues.append(
                                (
                                    "overflow",
                                    slide_idx,
                                    str(label),
                                    f"Region '{label}' overflows vertically by {overflow_pt:.1f}pt",
                                )
                            )
                        elif max_r > box_r + 2.5:
                            overflow_pt = (max_r - box_r) * 0.75
                            issues.append(
                                (
                                    "overflow",
                                    slide_idx,
                                    str(label),
                                    f"Region '{label}' overflows horizontally "
                                    f"by {overflow_pt:.1f}pt",
                                )
                            )

            if cls_name == "TextBox":
                text_str = getattr(box, "text", "").strip()
                if not text_str:
                    continue

                if config.check_overflow and (
                    float(box.position_y) + float(box.height) > page_h + 2.0
                    or float(box.position_x) + float(box.width) > page_w + 2.0
                ):
                    issues.append(
                        (
                            "overflow",
                            slide_idx,
                            "slide-canvas",
                            f"Text '{text_str[:32]}' extends outside the slide boundary",
                        )
                    )

                if not check_typography_and_contrast:
                    continue

                owner_el = next(
                    (
                        getattr(anc, "element", None)
                        for anc in reversed(ancestors)
                        if getattr(anc, "element", None) is not None
                    ),
                    None,
                )
                owner_key = id(owner_el) if owner_el is not None else id(box)
                owner_label = (
                    (
                        owner_el.get("data-region")
                        or owner_el.get("id")
                        or owner_el.get("class")
                        or owner_el.tag
                    )
                    if owner_el is not None
                    else "text"
                )

                font_pt = float(box.style["font_size"]) * 0.75
                if (
                    font_pt + 0.05 < config.min_font_size_pt
                    and owner_key not in checked_font_elements
                ):
                    checked_font_elements.add(owner_key)
                    issues.append(
                        (
                            "min_font_size",
                            slide_idx,
                            str(owner_label),
                            f"Font size {font_pt:.1f}pt in '{owner_label}' is below "
                            f"minimum {config.min_font_size_pt:.1f}pt",
                        )
                    )

                if owner_key not in checked_contrast_elements:
                    fg_rgb, _ = _weasy_color_to_rgb(box.style["color"])
                    bg_rgb = (255, 255, 255)
                    for anc in reversed(ancestors):
                        bg_color_obj = (
                            anc.style.get("background_color") if hasattr(anc, "style") else None
                        )
                        if bg_color_obj is not None:
                            cand_rgb, cand_alpha = _weasy_color_to_rgb(bg_color_obj)
                            if cand_alpha > 0.05:
                                bg_rgb = cand_rgb
                                break

                    ratio = contrast_ratio(fg_rgb, bg_rgb)
                    bold = _is_bold_weight(box.style["font_weight"])
                    threshold = _contrast_threshold(font_pt, bold=bold, config=config)
                    if ratio + 0.02 < threshold:
                        checked_contrast_elements.add(owner_key)
                        issues.append(
                            (
                                "contrast",
                                slide_idx,
                                str(owner_label),
                                f"Contrast ratio {ratio:.2f}:1 ({rgb_to_hex(fg_rgb)} on "
                                f"{rgb_to_hex(bg_rgb)}) in '{owner_label}' "
                                f"is below {threshold:.1f}:1",
                            )
                        )

    return issues


def audit_deck(deck: DeckSpec, *, strict: bool | None = None) -> GovernanceReport:
    """Run all layout governance rules against a validated DeckSpec."""
    config = deck.governance
    effective_strict = config.strict if strict is None else strict
    theme = deck.theme
    raw_issues: list[tuple[RuleCode, int, str, str]] = []

    for s_idx, slide in enumerate(deck.slides, start=1):
        slide_bg = slide.background_color or theme.background_color
        default_title_pt = (
            34.0
            if slide.layout == "title"
            else (30.0 if slide.layout == "section" else theme.title_size_pt)
        )
        title_pt = slide.title_size_pt or default_title_pt
        title_fg = slide.title_color or theme.text_color

        # 1. Minimum font size checks
        font_targets: list[tuple[str, float]] = [("title", title_pt)]
        if slide.kicker:
            font_targets.append(("kicker", max(theme.callout_label_size_pt, 12.0)))
        if slide.subtitle:
            sub_pt = 16.0 if slide.layout in ("title", "section") else theme.subtitle_size_pt
            font_targets.append(("subtitle", sub_pt))
        if slide.bullets:
            font_targets.append(("bullets", slide.body_size_pt or theme.body_size_pt))
        for c_idx, callout in enumerate(slide.callouts):
            font_targets.append(
                (f"callout[{c_idx}].label", callout.label_size_pt or theme.callout_label_size_pt)
            )
            font_targets.append(
                (f"callout[{c_idx}].value", callout.value_size_pt or theme.callout_value_size_pt)
            )
        if slide.table:
            font_targets.append(("table", slide.table.font_size_pt or theme.table_size_pt))
        if slide.chart:
            font_targets.append(
                ("chart.labels", slide.chart.label_font_size_pt or theme.chart_label_size_pt)
            )
        if slide.footnote:
            font_targets.append(("footnote", slide.footnote_size_pt or theme.footnote_size_pt))

        for el_name, pt_val in font_targets:
            if pt_val + 0.05 < config.min_font_size_pt:
                raw_issues.append(
                    (
                        "min_font_size",
                        s_idx,
                        el_name,
                        f"Font size {pt_val:.1f}pt on '{el_name}' is below minimum "
                        f"{config.min_font_size_pt:.1f}pt",
                    )
                )

        # 2. WCAG contrast checks
        contrast_targets: list[tuple[str, str, str, float, bool]] = [
            ("title", title_fg, slide_bg, title_pt, True),
        ]
        if slide.kicker:
            contrast_targets.append(
                (
                    "kicker",
                    theme.primary_color,
                    slide_bg,
                    max(theme.callout_label_size_pt, 12.0),
                    True,
                )
            )
        if slide.subtitle:
            sub_pt = 16.0 if slide.layout in ("title", "section") else theme.subtitle_size_pt
            contrast_targets.append(("subtitle", theme.muted_text_color, slide_bg, sub_pt, False))
        if slide.bullets:
            b_pt = slide.body_size_pt or theme.body_size_pt
            b_fg = slide.body_color or theme.text_color
            contrast_targets.append(("bullets", b_fg, theme.surface_color, b_pt, False))
        for c_idx, callout in enumerate(slide.callouts):
            c_bg: str = callout.background_color or theme.surface_color
            c_fg: str = callout.text_color or theme.text_color
            c_lbl_fg: str = callout.text_color or theme.muted_text_color
            lbl_pt = callout.label_size_pt or theme.callout_label_size_pt
            val_pt = callout.value_size_pt or theme.callout_value_size_pt
            contrast_targets.append((f"callout[{c_idx}].label", c_lbl_fg, c_bg, lbl_pt, False))
            contrast_targets.append((f"callout[{c_idx}].value", c_fg, c_bg, val_pt, True))
            if callout.delta:
                d_fg: str = callout.text_color or TONE_DELTA_COLORS.get(
                    callout.tone, theme.muted_text_color
                )
                contrast_targets.append((f"callout[{c_idx}].delta", d_fg, c_bg, lbl_pt, True))
        if slide.table:
            t_pt = slide.table.font_size_pt or theme.table_size_pt
            h_bg = slide.table.header_fill_color or theme.primary_color
            h_fg = slide.table.header_text_color or "#FFFFFF"
            contrast_targets.append(("table.header", h_fg, h_bg, t_pt, True))
            contrast_targets.append(("table.cells", theme.text_color, slide_bg, t_pt, False))
            contrast_targets.append(
                ("table.zebra", theme.text_color, theme.surface_color, t_pt, False)
            )
        if slide.chart:
            ch_pt = slide.chart.label_font_size_pt or theme.chart_label_size_pt
            contrast_targets.append(
                ("chart.labels", theme.text_color, theme.surface_color, ch_pt, False)
            )
        if slide.footnote:
            f_pt = slide.footnote_size_pt or theme.footnote_size_pt
            contrast_targets.append(("footnote", theme.muted_text_color, slide_bg, f_pt, False))

        for el_name, fg_hex, bg_hex, pt_val, is_bold in contrast_targets:
            ratio = contrast_ratio(fg_hex, bg_hex)
            threshold = _contrast_threshold(pt_val, bold=is_bold, config=config)
            if ratio + 0.02 < threshold:
                raw_issues.append(
                    (
                        "contrast",
                        s_idx,
                        el_name,
                        f"Contrast ratio {ratio:.2f}:1 ({fg_hex} on {bg_hex}) on '{el_name}' "
                        f"is below {threshold:.1f}:1",
                    )
                )

        # 3. Title number grounding
        if config.require_title_numbers_on_slide:
            title_nums = extract_number_tokens(slide.title, strip_calendar_tags=True)
            if title_nums:
                body_texts: list[str] = []
                if slide.kicker:
                    body_texts.append(slide.kicker)
                if slide.subtitle:
                    body_texts.append(slide.subtitle)
                body_texts.extend(slide.bullets)
                for callout in slide.callouts:
                    body_texts.append(callout.label)
                    body_texts.append(callout.value)
                    if callout.delta:
                        body_texts.append(callout.delta)
                if slide.table:
                    if slide.table.title:
                        body_texts.append(slide.table.title)
                    body_texts.extend(slide.table.headers)
                    for row in slide.table.rows:
                        body_texts.extend(str(c) for c in row)
                chart_values: list[float] = []
                if slide.chart:
                    if slide.chart.title:
                        body_texts.append(slide.chart.title)
                    body_texts.extend(slide.chart.categories)
                    for s in slide.chart.series:
                        body_texts.append(s.name)
                        chart_values.extend(s.values)
                if slide.footnote:
                    body_texts.append(slide.footnote)

                for raw_tok, num_val in title_nums:
                    if not _number_is_grounded(raw_tok, num_val, body_texts, chart_values):
                        raw_issues.append(
                            (
                                "title_number_grounding",
                                s_idx,
                                f"title:{raw_tok}",
                                f"Title number '{raw_tok}' does not appear "
                                f"anywhere on slide {s_idx}",
                            )
                        )

    # 4. Real Pango/WeasyPrint box layout overflow check
    if config.check_overflow:
        html_str = build_deck_html(deck)
        layout_issues = _inspect_weasyprint_layout(
            html_str,
            config,
            expected_slides=len(deck.slides),
            check_typography_and_contrast=False,
        )
        raw_issues.extend(layout_issues)

    return _build_report(deck.title, raw_issues, strict=effective_strict)


def audit_html(
    html_input: str | Path,
    config: GovernanceConfig | None = None,
    *,
    strict: bool | None = None,
) -> GovernanceReport:
    """Audit an HTML slide fixture (file path or HTML string) against governance rules."""
    cfg = config or GovernanceConfig()
    effective_strict = cfg.strict if strict is None else strict

    if isinstance(html_input, Path):
        html_str = html_input.read_text(encoding="utf-8")
        target = str(html_input)
    elif "\n" not in html_input and "<" not in html_input and Path(html_input).exists():
        p = Path(html_input)
        html_str = p.read_text(encoding="utf-8")
        target = str(p)
    else:
        html_str = html_input
        target = "inline-html"

    collector = _SlideHTMLCollector()
    collector.feed(html_str)
    num_slides = max(1, len(collector.slides))

    raw_issues = _inspect_weasyprint_layout(
        html_str,
        cfg,
        expected_slides=num_slides,
        check_typography_and_contrast=True,
    )

    if cfg.require_title_numbers_on_slide:
        for s_idx, slide_data in enumerate(collector.slides, start=1):
            title_parts = slide_data["title_parts"] or slide_data["heading_parts"]
            assert isinstance(title_parts, list)
            body_parts = slide_data["body_parts"]
            assert isinstance(body_parts, list)
            title_str = " ".join(str(x) for x in title_parts)
            if not title_str:
                continue
            for raw_tok, num_val in extract_number_tokens(title_str, strip_calendar_tags=True):
                if not _number_is_grounded(raw_tok, num_val, [str(x) for x in body_parts], []):
                    raw_issues.append(
                        (
                            "title_number_grounding",
                            s_idx,
                            f"title:{raw_tok}",
                            f"Title number '{raw_tok}' does not appear anywhere on slide {s_idx}",
                        )
                    )

    return _build_report(target, raw_issues, strict=effective_strict)


def _pptx_fill_rgb(fill_obj, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    try:
        if fill_obj.type == MSO_FILL.SOLID:
            fc = fill_obj.fore_color
            if fc.type == MSO_COLOR_TYPE.RGB and fc.rgb is not None:
                rgb = fc.rgb
                return (rgb[0], rgb[1], rgb[2])
    except Exception:
        pass
    return fallback


def _pptx_font_rgb(font_obj) -> tuple[int, int, int] | None:
    try:
        if font_obj.color is not None and font_obj.color.type == MSO_COLOR_TYPE.RGB:
            rgb = font_obj.color.rgb
            if rgb is not None:
                return (rgb[0], rgb[1], rgb[2])
    except Exception:
        pass
    return None


def _identify_pptx_title_shape(slide_obj, slide_h_pt: float):
    for shape in slide_obj.shapes:
        if shape.name == "slide-title" and shape.has_text_frame and shape.text_frame.text.strip():
            return shape

    try:
        if slide_obj.shapes.title is not None and slide_obj.shapes.title.text_frame.text.strip():
            return slide_obj.shapes.title
    except Exception:
        pass

    for shape in slide_obj.shapes:
        lower = shape.name.lower()
        if (
            "title" in lower
            and "subtitle" not in lower
            and "table-title" not in lower
            and shape.has_text_frame
            and shape.text_frame.text.strip()
        ):
            return shape

    candidates = [
        shape
        for shape in slide_obj.shapes
        if shape.has_text_frame
        and shape.text_frame.text.strip()
        and shape.top.pt < slide_h_pt * 0.35
    ]
    if candidates:
        candidates.sort(key=lambda s: s.top.pt)
        return candidates[0]
    return None


def audit_pptx(
    pptx_path: str | Path,
    config: GovernanceConfig | None = None,
    *,
    strict: bool | None = None,
) -> GovernanceReport:
    """Audit a PowerPoint (.pptx) file directly against governance rules."""
    cfg = config or GovernanceConfig()
    effective_strict = cfg.strict if strict is None else strict
    path = Path(pptx_path)
    prs = Presentation(str(path))

    if prs.slide_width is None or prs.slide_height is None:
        raise ValueError(f"PPTX has no slide dimensions: {path}")
    slide_w_pt = float(prs.slide_width.pt)
    slide_h_pt = float(prs.slide_height.pt)
    raw_issues: list[tuple[RuleCode, int, str, str]] = []

    for s_idx, slide_obj in enumerate(prs.slides, start=1):
        slide_bg_rgb = _pptx_fill_rgb(slide_obj.background.fill, (255, 255, 255))
        title_shape = _identify_pptx_title_shape(slide_obj, slide_h_pt)
        title_text = title_shape.text_frame.text.strip() if title_shape is not None else ""

        non_title_texts: list[str] = []
        chart_numbers: list[float] = []

        for shape in slide_obj.shapes:
            label = shape.name or f"shape-{shape.shape_id}"
            left_pt = float(shape.left.pt)
            top_pt = float(shape.top.pt)
            w_pt = float(shape.width.pt)
            h_pt = float(shape.height.pt)

            if cfg.check_overflow and (
                left_pt < -1.5
                or top_pt < -1.5
                or left_pt + w_pt > slide_w_pt + 1.5
                or top_pt + h_pt > slide_h_pt + 1.5
            ):
                raw_issues.append(
                    (
                        "overflow",
                        s_idx,
                        label,
                        f"Shape '{label}' ({left_pt + w_pt:.1f}x{top_pt + h_pt:.1f}pt) "
                        f"exceeds slide bounds ({slide_w_pt:.1f}x{slide_h_pt:.1f}pt)",
                    )
                )

            if shape.has_text_frame:
                text_shape = cast(Shape, shape)
                tf = text_shape.text_frame
                full_text = tf.text.strip()
                if (
                    full_text
                    and (title_shape is None or shape.shape_id != title_shape.shape_id)
                    and shape.name != "slide-number"
                ):
                    non_title_texts.append(full_text)

                shape_bg_rgb = _pptx_fill_rgb(text_shape.fill, slide_bg_rgb)
                margin_l = float(tf.margin_left.pt) if tf.margin_left is not None else 7.2
                margin_r = float(tf.margin_right.pt) if tf.margin_right is not None else 7.2
                margin_t = float(tf.margin_top.pt) if tf.margin_top is not None else 3.6
                margin_b = float(tf.margin_bottom.pt) if tf.margin_bottom is not None else 3.6
                usable_w = max(20.0, w_pt - margin_l - margin_r)
                est_height = margin_t + margin_b

                for p in tf.paragraphs:
                    p_text = p.text
                    if not p_text.strip():
                        continue
                    runs_with_text = [r for r in p.runs if r.text.strip()]
                    first_pt: float | None = None
                    for r in runs_with_text:
                        r_pt = (
                            float(r.font.size.pt)
                            if r.font.size is not None
                            else (float(p.font.size.pt) if p.font.size is not None else None)
                        )
                        if first_pt is None and r_pt is not None:
                            first_pt = r_pt
                        if r_pt is not None and r_pt + 0.05 < cfg.min_font_size_pt:
                            raw_issues.append(
                                (
                                    "min_font_size",
                                    s_idx,
                                    label,
                                    f"Font size {r_pt:.1f}pt in '{label}' is below "
                                    f"minimum {cfg.min_font_size_pt:.1f}pt",
                                )
                            )
                        fg_rgb = _pptx_font_rgb(r.font) or _pptx_font_rgb(p.font)
                        if fg_rgb is not None:
                            eff_pt = r_pt or 14.0
                            is_bold = bool(r.font.bold or p.font.bold)
                            ratio = contrast_ratio(fg_rgb, shape_bg_rgb)
                            threshold = _contrast_threshold(eff_pt, bold=is_bold, config=cfg)
                            if ratio + 0.02 < threshold:
                                raw_issues.append(
                                    (
                                        "contrast",
                                        s_idx,
                                        label,
                                        f"Contrast ratio {ratio:.2f}:1 ({rgb_to_hex(fg_rgb)} on "
                                        f"{rgb_to_hex(shape_bg_rgb)}) in '{label}' is below "
                                        f"{threshold:.1f}:1",
                                    )
                                )

                    eff_line_pt = first_pt or (
                        24.0
                        if (title_shape is not None and shape.shape_id == title_shape.shape_id)
                        else 14.0
                    )
                    chars_per_line = max(1, int(usable_w / (eff_line_pt * 0.52)))
                    wrapped_lines = sum(
                        max(1, math.ceil(len(seg) / chars_per_line)) for seg in p_text.split("\n")
                    )
                    spacing_mult = (
                        float(p.line_spacing) if isinstance(p.line_spacing, (int, float)) else 1.24
                    )
                    space_after = float(p.space_after.pt) if p.space_after is not None else 0.0
                    est_height += wrapped_lines * eff_line_pt * spacing_mult + space_after

                if cfg.check_overflow and full_text and est_height > h_pt * 1.12 + 4.0:
                    raw_issues.append(
                        (
                            "overflow",
                            s_idx,
                            label,
                            f"Estimated text height ({est_height:.1f}pt) exceeds shape '{label}' "
                            f"height ({h_pt:.1f}pt)",
                        )
                    )

            if shape.has_table:
                tbl = cast(GraphicFrame, shape).table
                total_row_h = 0.0
                col_count = len(tbl.columns)
                col_w_fallback = w_pt / max(1, col_count)

                for r_idx in range(len(tbl.rows)):
                    row = tbl.rows[r_idx]
                    row_h_pt = float(row.height.pt) if row.height is not None else 22.0
                    max_cell_est = row_h_pt
                    for c_idx, cell in enumerate(row.cells):
                        c_text = cell.text.strip()
                        if c_text:
                            non_title_texts.append(c_text)
                        cell_bg_rgb = _pptx_fill_rgb(cell.fill, slide_bg_rgb)
                        col_w = (
                            float(tbl.columns[c_idx].width.pt)
                            if tbl.columns[c_idx].width is not None
                            else col_w_fallback
                        )
                        cell_pt = 12.0
                        for p in cell.text_frame.paragraphs:
                            for r in p.runs:
                                if not r.text.strip():
                                    continue
                                r_pt = float(r.font.size.pt) if r.font.size is not None else None
                                if r_pt is not None:
                                    cell_pt = r_pt
                                    if r_pt + 0.05 < cfg.min_font_size_pt:
                                        raw_issues.append(
                                            (
                                                "min_font_size",
                                                s_idx,
                                                f"{label}[{r_idx},{c_idx}]",
                                                f"Table cell font size {r_pt:.1f}pt is below "
                                                f"minimum {cfg.min_font_size_pt:.1f}pt",
                                            )
                                        )
                                fg_rgb = _pptx_font_rgb(r.font) or _pptx_font_rgb(p.font)
                                if fg_rgb is not None:
                                    is_bold = bool(r.font.bold or p.font.bold)
                                    ratio = contrast_ratio(fg_rgb, cell_bg_rgb)
                                    threshold = _contrast_threshold(
                                        cell_pt, bold=is_bold, config=cfg
                                    )
                                    if ratio + 0.02 < threshold:
                                        raw_issues.append(
                                            (
                                                "contrast",
                                                s_idx,
                                                f"{label}[{r_idx},{c_idx}]",
                                                f"Table cell contrast {ratio:.2f}:1 is below "
                                                f"{threshold:.1f}:1",
                                            )
                                        )
                        if c_text:
                            cpl = max(1, int(max(16.0, col_w - 12.0) / (cell_pt * 0.54)))
                            lines = max(1, math.ceil(len(c_text) / cpl))
                            max_cell_est = max(max_cell_est, lines * cell_pt * 1.3 + 8.0)
                    total_row_h += max_cell_est

                if cfg.check_overflow and top_pt + total_row_h > slide_h_pt + 2.0:
                    raw_issues.append(
                        (
                            "overflow",
                            s_idx,
                            label,
                            f"Table '{label}' content height ({total_row_h:.1f}pt) overflows slide",
                        )
                    )

            if shape.has_chart:
                chart = cast(GraphicFrame, shape).chart
                if chart.has_title and chart.chart_title.has_text_frame:
                    ct = chart.chart_title.text_frame.text.strip()
                    if ct:
                        non_title_texts.append(ct)
                for plot in chart.plots:
                    try:
                        cats = [str(c) for c in plot.categories]
                        non_title_texts.extend(cats)
                    except Exception:
                        pass
                    for ser in plot.series:
                        try:
                            if ser.name:
                                non_title_texts.append(str(ser.name))
                            chart_numbers.extend(float(v) for v in ser.values if v is not None)
                        except Exception:
                            pass

        if cfg.require_title_numbers_on_slide and title_text:
            for raw_tok, num_val in extract_number_tokens(title_text, strip_calendar_tags=True):
                if not _number_is_grounded(raw_tok, num_val, non_title_texts, chart_numbers):
                    raw_issues.append(
                        (
                            "title_number_grounding",
                            s_idx,
                            f"title:{raw_tok}",
                            f"Title number '{raw_tok}' does not appear anywhere on slide {s_idx}",
                        )
                    )

    # Suppress redundant hex_to_rgb unused import warning by keeping colors API clean
    _ = hex_to_rgb
    return _build_report(str(path), raw_issues, strict=effective_strict)

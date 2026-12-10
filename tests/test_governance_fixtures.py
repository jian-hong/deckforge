"""Governance unit tests directly against fixture HTML and fixture PPTX files."""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Pt

from deckforge.governance import audit_html, audit_pptx

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_audit_html_passes_clean_slide() -> None:
    clean_html = """<!doctype html>
    <html><head><style>@page { size: 960pt 540pt; margin: 0; }</style></head>
    <body>
      <section class="slide" style="width:960pt;height:540pt;background:#FFFFFF;">
        <h1 class="slide-title" style="font-size:24pt;color:#0F172A;">
          Latency dropped 35% to 82ms
        </h1>
        <div class="card"
             style="height:120pt;padding:12pt;background:#F8FAFC;font-size:14pt;color:#0F172A;">
          Median cluster upgrades lowered p95 latency by 35% down to 82ms.
        </div>
      </section>
    </body></html>
    """
    report = audit_html(clean_html)
    assert report.shippable is True
    assert report.issues == []


def test_audit_html_detects_all_four_rules_on_fixture_file() -> None:
    fixture_path = FIXTURES_DIR / "sample_slides.html"
    report = audit_html(fixture_path)
    assert report.shippable is False

    # Slide 1 in sample_slides.html is clean; all violations come from Slide 2
    assert all(issue.slide_index == 2 for issue in report.issues)
    codes = {issue.code for issue in report.issues}
    assert codes == {"overflow", "min_font_size", "contrast", "title_number_grounding"}


def test_audit_pptx_passes_clean_fixture_presentation(tmp_path: Path) -> None:
    pptx_file = tmp_path / "clean_fixture.pptx"
    prs = Presentation()
    prs.slide_width = Pt(960)
    prs.slide_height = Pt(540)
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    title_box = slide.shapes.add_textbox(Pt(48), Pt(32), Pt(864), Pt(54))
    title_box.name = "slide-title"
    r_title = title_box.text_frame.paragraphs[0].add_run()
    r_title.text = "Gross retention held at 95% across 140 accounts"
    r_title.font.size = Pt(24)
    r_title.font.bold = True
    r_title.font.color.rgb = RGBColor(15, 23, 42)

    body_box = slide.shapes.add_textbox(Pt(48), Pt(110), Pt(800), Pt(180))
    body_box.name = "body"
    r_body = body_box.text_frame.paragraphs[0].add_run()
    r_body.text = "Fictional cohort retained 95% of logos across 140 active accounts."
    r_body.font.size = Pt(14)
    r_body.font.color.rgb = RGBColor(15, 23, 42)

    prs.save(str(pptx_file))
    report = audit_pptx(pptx_file)
    assert report.shippable is True
    assert report.issues == []


def test_audit_pptx_detects_canvas_and_textbox_overflow(tmp_path: Path) -> None:
    pptx_file = tmp_path / "overflow_fixture.pptx"
    prs = Presentation()
    prs.slide_width = Pt(960)
    prs.slide_height = Pt(540)
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    # Shape extending past 960pt slide width
    off_canvas = slide.shapes.add_textbox(Pt(780), Pt(40), Pt(260), Pt(50))
    off_canvas.name = "off-canvas-box"
    r1 = off_canvas.text_frame.paragraphs[0].add_run()
    r1.text = "clean title"
    r1.font.size = Pt(20)

    # Tiny height box stuffed with long wrapped text
    stuffed = slide.shapes.add_textbox(Pt(48), Pt(140), Pt(220), Pt(36))
    stuffed.name = "stuffed-box"
    r2 = stuffed.text_frame.paragraphs[0].add_run()
    r2.text = " ".join(["Synthetic paragraph overflowing tight 36pt box."] * 8)
    r2.font.size = Pt(14)

    prs.save(str(pptx_file))
    report = audit_pptx(pptx_file)
    assert report.shippable is False
    overflow_elements = {i.element for i in report.issues if i.code == "overflow"}
    assert "off-canvas-box" in overflow_elements
    assert "stuffed-box" in overflow_elements


def test_audit_pptx_detects_font_size_and_contrast_in_shapes_and_tables(tmp_path: Path) -> None:
    pptx_file = tmp_path / "style_violations.pptx"
    prs = Presentation()
    prs.slide_width = Pt(960)
    prs.slide_height = Pt(540)
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    title = slide.shapes.add_textbox(Pt(48), Pt(28), Pt(800), Pt(50))
    title.name = "slide-title"
    rt = title.text_frame.paragraphs[0].add_run()
    rt.text = "Style audit slide"
    rt.font.size = Pt(24)
    rt.font.color.rgb = RGBColor(210, 215, 225)  # Low contrast on white

    tbl_frame = slide.shapes.add_table(2, 2, Pt(48), Pt(120), Pt(400), Pt(80))
    tbl_frame.name = "tiny-table"
    cell = tbl_frame.table.cell(0, 0)
    rc = cell.text_frame.paragraphs[0].add_run()
    rc.text = "Tiny cell"
    rc.font.size = Pt(8)
    rc.font.color.rgb = RGBColor(15, 23, 42)

    prs.save(str(pptx_file))
    report = audit_pptx(pptx_file)
    assert report.shippable is False
    codes = {i.code for i in report.issues}
    assert "contrast" in codes
    assert "min_font_size" in codes


def test_audit_pptx_grounds_title_numbers_against_native_charts(tmp_path: Path) -> None:
    pptx_file = tmp_path / "chart_grounding.pptx"
    prs = Presentation()
    prs.slide_width = Pt(960)
    prs.slide_height = Pt(540)
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    title = slide.shapes.add_textbox(Pt(48), Pt(28), Pt(864), Pt(50))
    title.name = "slide-title"
    rt = title.text_frame.paragraphs[0].add_run()
    rt.text = "Bookings reached $31.5M while churn fell to 4%"
    rt.font.size = Pt(24)
    rt.font.color.rgb = RGBColor(15, 23, 42)

    chart_data = CategoryChartData()
    chart_data.categories = ["Q1", "Q2"]
    chart_data.add_series("Bookings", (27.0, 31.5))
    slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED, Pt(48), Pt(110), Pt(500), Pt(280), chart_data
    )

    prs.save(str(pptx_file))
    report = audit_pptx(pptx_file)
    # 31.5 is grounded by the chart series, whereas 4% is missing from the slide
    assert report.shippable is False
    grounding_errors = [i for i in report.issues if i.code == "title_number_grounding"]
    assert len(grounding_errors) == 1
    assert "4%" in grounding_errors[0].element

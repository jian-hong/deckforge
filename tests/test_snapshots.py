"""Deterministic structural snapshot and repository hygiene tests for example decks."""

from __future__ import annotations

from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image
from pptx import Presentation

from deckforge.governance import audit_deck
from deckforge.render_pdf_png import render_pdf, render_pngs_from_pdf
from deckforge.render_pptx import render_pptx
from deckforge.schema import DeckSpec

REPO_ROOT = Path(__file__).resolve().parents[1]


def _summarize_pptx(pptx_path: Path) -> dict[str, object]:
    prs = Presentation(str(pptx_path))
    slides_summary: list[dict[str, object]] = []
    for slide in prs.slides:
        title_shapes = [s for s in slide.shapes if s.name == "slide-title"]
        callouts = [s for s in slide.shapes if s.name.startswith("callout-card-")]
        tables = [(len(s.table.rows), len(s.table.columns)) for s in slide.shapes if s.has_table]
        charts = [
            {
                "series_count": len(s.chart.plots[0].series),
                "values": [list(ser.values) for ser in s.chart.plots[0].series],
            }
            for s in slide.shapes
            if s.has_chart
        ]
        slides_summary.append(
            {
                "title": title_shapes[0].text_frame.text if title_shapes else "",
                "callout_count": len(callouts),
                "has_bullets": any(s.name == "bullets-panel" for s in slide.shapes),
                "tables": tables,
                "charts": charts,
            }
        )
    return {
        "slide_size_pt": (round(prs.slide_width.pt, 1), round(prs.slide_height.pt, 1)),
        "slides": slides_summary,
    }


def test_snapshot_board_deck(tmp_path: Path) -> None:
    deck = DeckSpec.from_file(REPO_ROOT / "examples" / "board.json")
    report = audit_deck(deck)
    assert report.model_dump() == {
        "target": "Northstar Cloud Q3 FY26 Board Deck",
        "strict": True,
        "passed": True,
        "shippable": True,
        "issues": [],
    }

    pptx_path = render_pptx(deck, tmp_path / "board.pptx")
    pdf_path = render_pdf(deck, tmp_path / "board.pdf")
    pngs = render_pngs_from_pdf(pdf_path, tmp_path / "slides", scale=1.0)

    assert _summarize_pptx(pptx_path) == {
        "slide_size_pt": (960.0, 540.0),
        "slides": [
            {
                "title": "Northstar Cloud: Q3 FY26 Operating Review",
                "callout_count": 3,
                "has_bullets": False,
                "tables": [],
                "charts": [],
            },
            {
                "title": "Q3 ARR grew 28% YoY to $48.4M with 114% net retention",
                "callout_count": 3,
                "has_bullets": True,
                "tables": [],
                "charts": [{"series_count": 1, "values": [[37.8, 40.6, 44.1, 48.4]]}],
            },
            {
                "title": "Expansion across 4 regions lifted quarterly new bookings to $6.8M",
                "callout_count": 3,
                "has_bullets": True,
                "tables": [(5, 4)],
                "charts": [],
            },
            {
                "title": "Storage tiering lifted gross margin to 76% and cut p95 latency to 84ms",
                "callout_count": 0,
                "has_bullets": False,
                "tables": [(5, 4)],
                "charts": [{"series_count": 1, "values": [[71.0, 73.0, 74.0, 76.0]]}],
            },
        ],
    }

    pdf_doc = pdfium.PdfDocument(str(pdf_path))
    assert len(pdf_doc) == 4
    pdf_doc.close()

    assert len(pngs) == 4
    with Image.open(pngs[0]) as first_png:
        assert first_png.size == (960, 540)


def test_snapshot_product_review_deck(tmp_path: Path) -> None:
    deck = DeckSpec.from_file(REPO_ROOT / "examples" / "product_review.json")
    report = audit_deck(deck)
    assert report.shippable is True
    assert report.issues == []

    pptx_path = render_pptx(deck, tmp_path / "product_review.pptx")
    assert _summarize_pptx(pptx_path) == {
        "slide_size_pt": (960.0, 540.0),
        "slides": [
            {
                "title": "Autonomous pick rate rose 22% to 610ipm across 3 fulfillment hubs",
                "callout_count": 2,
                "has_bullets": True,
                "tables": [],
                "charts": [{"series_count": 1, "values": [[640.0, 610.0, 580.0]]}],
            },
            {
                "title": "Order picking accounted for 55% of Q2 robot operating hours",
                "callout_count": 0,
                "has_bullets": True,
                "tables": [],
                "charts": [{"series_count": 1, "values": [[55.0, 25.0, 12.0, 8.0]]}],
            },
        ],
    }


def test_snapshot_board_overflow_governance_failures() -> None:
    deck = DeckSpec.from_file(REPO_ROOT / "examples" / "board_overflow.json")
    report = audit_deck(deck)
    assert report.shippable is False
    snapshot_pairs = [(i.code, i.element) for i in report.issues]
    assert snapshot_pairs == [
        ("min_font_size", "footnote"),
        ("contrast", "callout[2].label"),
        ("contrast", "callout[2].value"),
        ("contrast", "callout[2].delta"),
        ("title_number_grounding", "title:34%"),
        ("title_number_grounding", "title:$52.0M"),
        ("overflow", "bullets"),
    ]


def test_docs_and_examples_hygiene() -> None:
    doc_paths = [
        REPO_ROOT / "README.md",
        REPO_ROOT / "CONTRIBUTING.md",
        REPO_ROOT / "ROADMAP.md",
        *sorted((REPO_ROOT / "examples").glob("*.json")),
    ]
    for path in doc_paths:
        content = path.read_text(encoding="utf-8")
        assert "\u2014" not in content, f"Found forbidden em dash in {path.name}"

    license_text = (REPO_ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in license_text

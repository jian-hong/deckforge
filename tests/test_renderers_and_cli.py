"""Integration tests for PPTX/PDF/PNG renderers and the deckforge CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image
from pptx import Presentation

from deckforge.cli import EXIT_GOVERNANCE_FAILED, EXIT_OK
from deckforge.cli import main as cli_main
from deckforge.render_pdf_png import render_pdf, render_pngs
from deckforge.render_pptx import render_pptx
from deckforge.schema import DeckSpec

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_render_pptx_creates_native_tables_charts_and_notes(tmp_path: Path) -> None:
    deck = DeckSpec.from_file(REPO_ROOT / "examples" / "board.json")
    pptx_path = render_pptx(deck, tmp_path / "board.pptx")
    assert pptx_path.exists()

    prs = Presentation(str(pptx_path))
    assert len(prs.slides) == 4

    # Slide 2 has a native chart and speaker notes
    slide_2 = prs.slides[1]
    assert any(s.has_chart for s in slide_2.shapes)
    assert "bundle attach" in slide_2.notes_slide.notes_text_frame.text

    # Slide 3 has a native table with header + 4 data rows
    slide_3 = prs.slides[2]
    tables = [s.table for s in slide_3.shapes if s.has_table]
    assert len(tables) == 1
    assert len(tables[0].rows) == 5
    assert len(tables[0].columns) == 4


def test_render_pdf_and_pngs_dimensions(tmp_path: Path) -> None:
    deck = DeckSpec.from_file(REPO_ROOT / "examples" / "product_review.json")
    pdf_path = render_pdf(deck, tmp_path / "product.pdf")
    assert pdf_path.exists()

    pdf_doc = pdfium.PdfDocument(str(pdf_path))
    assert len(pdf_doc) == 2
    pdf_doc.close()

    png_paths = render_pngs(deck, tmp_path / "pngs", scale=2.0)
    assert len(png_paths) == 2
    with Image.open(png_paths[0]) as img:
        assert img.size == (1920, 1080)


def test_cli_render_board_example_end_to_end(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    code = cli_main(["render", str(REPO_ROOT / "examples" / "board.json"), "--out", str(out_dir)])
    assert code == EXIT_OK
    assert (out_dir / "board.pptx").exists()
    assert (out_dir / "board.pdf").exists()
    assert (out_dir / "slides" / "slide_01.png").exists()
    assert (out_dir / "slides" / "slide_04.png").exists()

    report = json.loads((out_dir / "governance_report.json").read_text(encoding="utf-8"))
    assert report["shippable"] is True
    assert report["issues"] == []


def test_cli_render_strict_blocks_overflow_deck_while_no_strict_exports(tmp_path: Path) -> None:
    strict_dir = tmp_path / "strict"
    strict_code = cli_main(
        ["render", str(REPO_ROOT / "examples" / "board_overflow.json"), "--out", str(strict_dir)]
    )
    assert strict_code == EXIT_GOVERNANCE_FAILED
    assert not (strict_dir / "board_overflow.pptx").exists()
    strict_report = json.loads((strict_dir / "governance_report.json").read_text(encoding="utf-8"))
    assert strict_report["shippable"] is False

    advisory_dir = tmp_path / "advisory"
    adv_code = cli_main(
        [
            "render",
            str(REPO_ROOT / "examples" / "board_overflow.json"),
            "--out",
            str(advisory_dir),
            "--no-strict",
        ]
    )
    assert adv_code == EXIT_OK
    assert (advisory_dir / "board_overflow.pptx").exists()
    assert (advisory_dir / "slides" / "slide_01.png").exists()


def test_cli_check_supports_json_pptx_and_html(tmp_path: Path, capsys) -> None:
    pptx_dir = tmp_path / "rendered"
    cli_main(
        [
            "render",
            str(REPO_ROOT / "examples" / "board.json"),
            "--out",
            str(pptx_dir),
            "--formats",
            "pptx",
        ]
    )
    capsys.readouterr()

    code_pptx = cli_main(["check", str(pptx_dir / "board.pptx"), "--json"])
    assert code_pptx == EXIT_OK
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["shippable"] is True

    code_html = cli_main(["check", str(REPO_ROOT / "tests" / "fixtures" / "sample_slides.html")])
    assert code_html == EXIT_GOVERNANCE_FAILED


def test_cli_schema_command_writes_file(tmp_path: Path) -> None:
    schema_file = tmp_path / "deckforge.schema.json"
    code = cli_main(["schema", "--out", str(schema_file)])
    assert code == EXIT_OK
    schema_data = json.loads(schema_file.read_text(encoding="utf-8"))
    assert schema_data["title"] == "DeckSpec"

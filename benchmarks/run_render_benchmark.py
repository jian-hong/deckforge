#!/usr/bin/env python3
"""Measure offline render and governance timings for documented README benchmarks."""

from __future__ import annotations

import json
import platform
import resource
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

import pypdfium2 as pdfium  # noqa: E402
from PIL import Image  # noqa: E402

from deckforge.governance import audit_deck  # noqa: E402
from deckforge.render_pdf_png import render_pdf, render_pngs  # noqa: E402
from deckforge.render_pptx import render_pptx  # noqa: E402
from deckforge.schema import DeckSpec  # noqa: E402

RESULTS_DIR = REPO_ROOT / "benchmarks" / "results"
BOARD_SPEC = REPO_ROOT / "examples" / "board.json"
PNG_SCALE = 2.0


def _peak_rss_mb() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # Linux reports kilobytes; macOS reports bytes.
    if sys.platform == "darwin":
        return round(usage / (1024 * 1024), 2)
    return round(usage / 1024, 2)


def _timed(callable_obj):
    start = time.perf_counter()
    result = callable_obj()
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    return elapsed_ms, result


def main() -> int:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    deck = DeckSpec.from_file(BOARD_SPEC)
    out_dir = REPO_ROOT / "benchmarks" / ".tmp_render"
    out_dir.mkdir(parents=True, exist_ok=True)

    audit_ms, report = _timed(lambda: audit_deck(deck))
    pptx_ms, pptx_path = _timed(lambda: render_pptx(deck, out_dir / "board.pptx"))
    pdf_ms, pdf_path = _timed(lambda: render_pdf(deck, out_dir / "board.pdf"))
    png_ms, png_paths = _timed(lambda: render_pngs(deck, out_dir / "slides", scale=PNG_SCALE))

    with Image.open(png_paths[0]) as png_img:
        png_width, png_height = png_img.size

    pdf_doc = pdfium.PdfDocument(str(pdf_path))
    pdf_page_count = len(pdf_doc)
    pdf_doc.close()

    captured_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    date_stamp = datetime.now(UTC).strftime("%Y-%m-%d")
    payload = {
        "benchmark": "deckforge_render_board",
        "captured_at": captured_at,
        "hardware_note": (
            f"{platform.system()} {platform.release()} ({platform.machine()}); "
            f"Python {platform.python_version()}; measured locally/CI via time.perf_counter()"
        ),
        "input": {
            "spec": "examples/board.json",
            "slide_count": len(deck.slides),
            "png_scale": PNG_SCALE,
        },
        "commands": [
            "python benchmarks/run_render_benchmark.py",
        ],
        "results": {
            "governance_audit_ms": round(audit_ms, 2),
            "pptx_render_ms": round(pptx_ms, 2),
            "pdf_render_ms": round(pdf_ms, 2),
            "png_render_ms": round(png_ms, 2),
            "total_render_pipeline_ms": round(pptx_ms + pdf_ms + png_ms, 2),
            "peak_rss_mb": _peak_rss_mb(),
            "png_first_slide_width_px": png_width,
            "png_first_slide_height_px": png_height,
            "pdf_page_count": pdf_page_count,
            "governance_shippable": report.shippable,
            "governance_issue_count": len(report.issues),
        },
        "artifacts": {
            "pptx_bytes": pptx_path.stat().st_size,
            "pdf_bytes": pdf_path.stat().st_size,
            "png_count": len(png_paths),
        },
    }

    out_json = RESULTS_DIR / f"render_board_{date_stamp}.json"
    out_json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    latest = RESULTS_DIR / "render_board_latest.json"
    latest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    print(f"Wrote {out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

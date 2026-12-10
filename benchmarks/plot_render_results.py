#!/usr/bin/env python3
"""Plot render benchmark timings from committed JSON results."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt

REPO_ROOT = Path(__file__).resolve().parents[1]
RESULTS = REPO_ROOT / "benchmarks" / "results" / "render_board_latest.json"
OUT_PNG = REPO_ROOT / "docs" / "images" / "benchmark_render_times.png"


def main() -> int:
    if not RESULTS.exists():
        print(f"Missing results file: {RESULTS}", file=sys.stderr)
        return 1

    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    timings = data["results"]
    labels = ["Governance", "PPTX", "PDF", "PNG"]
    values = [
        timings["governance_audit_ms"],
        timings["pptx_render_ms"],
        timings["pdf_render_ms"],
        timings["png_render_ms"],
    ]

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = ax.bar(labels, values, color=["#334155", "#1D4ED8", "#0F766E", "#7C3AED"])
    ax.set_ylabel("Milliseconds")
    ax.set_title("deckforge render benchmark (examples/board.json, 4 slides)")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    for bar, val in zip(bars, values, strict=True):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + max(values) * 0.02,
            f"{val:.1f}",
            ha="center",
            va="bottom",
            fontsize=10,
        )
    fig.tight_layout()
    fig.savefig(OUT_PNG, dpi=144)
    print(f"Wrote {OUT_PNG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

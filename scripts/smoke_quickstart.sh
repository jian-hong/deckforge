#!/usr/bin/env bash
# Mirrors the README "60-second quickstart" render command exactly.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ -x "$ROOT/.venv/bin/deckforge" ]; then
  export PATH="$ROOT/.venv/bin:$PATH"
fi

if ! command -v deckforge >/dev/null 2>&1; then
  echo "deckforge CLI not found on PATH (run: pip install -e '.[dev]')" >&2
  exit 127
fi

OUT_DIR="${SMOKE_OUT_DIR:-out}"
rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR"

deckforge render examples/board.json --out "$OUT_DIR/"

test -f "$OUT_DIR/board.pptx"
test -f "$OUT_DIR/board.pdf"
test -f "$OUT_DIR/slides/slide_01.png"
test -f "$OUT_DIR/slides/slide_04.png"
test -f "$OUT_DIR/governance_report.json"

deckforge check "$OUT_DIR/board.pptx"

echo "smoke_quickstart: OK ($OUT_DIR)"
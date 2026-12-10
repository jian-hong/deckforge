# deckforge

[![CI](https://github.com/jian-hong/deckforge/actions/workflows/ci.yml/badge.svg)](https://github.com/jian-hong/deckforge/actions/workflows/ci.yml)

A CLI that turns a JSON slide spec into PowerPoint, PDF and PNG with layout governance checks.

`deckforge` compiles structured JSON slide specs into editable native `.pptx` decks (native text frames, tables, and charts), vector `.pdf` handouts, and high-resolution `.png` slide previews using an offline WeasyPrint + PDFium pipeline. Before exporting artifacts, its governance gate verifies layout bounds, minimum font sizes, WCAG color contrast, and headline number grounding.

## Demo

### `deckforge render` producing PPTX, PDF, and PNG

![deckforge render workflow demo](docs/assets/demo_render.gif)

### Before (Overflow + Ungrounded Claims) vs After (Governed Pass)

| Before: `examples/board_overflow.json` (`NOT SHIPPABLE`) | After: `examples/board.json` (`SHIPPABLE`) |
| --- | --- |
| ![Before slide failing overflow and governance checks](docs/assets/before_overflow.png) | ![After slide passing all governance checks](docs/assets/after_pass.png) |
| Bullet list spills out of its card into a 9pt footnote, third KPI card fails WCAG contrast (`1.42:1`), and headline claims (`34%`, `$52.0M`) contradict slide data (`+28%`, `$48.4M`). Blocked with exit code `2` in strict mode. | Concise bullets fit cleanly inside their panel, typography stays `>= 12pt`, contrast exceeds `4.5:1`, and every number in the title (`28%`, `$48.4M`, `114%`) is grounded on the slide. |

## Install

Requires **Python 3.11+** and standard Pango shared libraries for WeasyPrint (preinstalled on most Linux desktops; no headless Chromium download needed).

```bash
# Ubuntu / Debian system libraries (if not already present)
sudo apt-get update && sudo apt-get install -y \
  libpango-1.0-0 libpangocairo-1.0-0 libpangoft2-1.0-0 \
  libharfbuzz-subset0 libgdk-pixbuf-2.0-0 fonts-liberation fonts-dejavu-core

# Clone and install
git clone https://github.com/jian-hong/deckforge.git
cd deckforge
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Quickstart

Render the fictional 4-slide executive board deck to PowerPoint, PDF, and 1920x1080 PNGs:

```bash
deckforge render examples/board.json --out out/
```

Output written to `out/`:

```text
Governance (strict): SHIPPABLE | issues: 0
Rendered 4 slide(s) -> out/
  wrote out/board.pptx
  wrote out/board.pdf
  wrote out/slides/slide_01.png
  wrote out/slides/slide_02.png
  wrote out/slides/slide_03.png
  wrote out/slides/slide_04.png
  wrote out/governance_report.json
```

### Reproduce the Strict Governance Demo

Run `deckforge` against the intentionally broken draft spec to see strict mode block an unshippable deck:

```bash
# Exits with code 2 (NOT SHIPPABLE) and writes out_broken/governance_report.json
deckforge render examples/board_overflow.json --out out_broken/

# Render anyway in advisory mode (--no-strict) to inspect visual defects
deckforge render examples/board_overflow.json --out out_preview/ --no-strict

# Audit an existing .pptx, .html, or .json file directly
deckforge check out/board.pptx
deckforge check out/board.pptx --json

# Export the JSON Schema for editor validation
deckforge schema --out deckforge.schema.json
```

To regenerate the README screenshots and animated GIF from source specs:

```bash
python scripts/generate_demo_assets.py
```

## Layout Governance Checks

In default **strict mode**, any governance violation marks `"shippable": false` in `governance_report.json` and exits with status `2` before exporting broken slides. Pass `--no-strict` (or `"governance": {"strict": false}` in JSON) to downgrade violations to warnings.

| Rule Code | What It Verifies | Default Threshold |
| --- | --- | --- |
| `overflow` | Bounded slide regions (bullets, callouts, tables, titles) do not overflow their containers or the `960x540pt` widescreen canvas (measured via Pango box layout in HTML and shape geometry in PPTX). | `0pt` overflow |
| `min_font_size` | Every visible text element (including table cells, chart labels, and footnotes) meets minimum slide legibility. | `>= 12.0pt` |
| `contrast` | Foreground vs background luminance contrast meets WCAG 2.1 AA across slides, cards, and table headers. | `>= 4.5:1` normal, `>= 3.0:1` large (`>= 18pt` or `>= 14pt` bold) |
| `title_number_grounding` | Every quantitative claim in an action title (e.g. `28%`, `$48.4M`, `84ms`) appears visibly in a callout, bullet, table cell, or chart series on that same slide (speaker notes do not count). | 100% grounded |

## JSON Slide Spec

All bundled example specs (`examples/board.json`, `examples/product_review.json`, `examples/board_overflow.json`) use synthetic company names and fictional numbers.

```json
{
  "title": "Northstar Cloud Q3 FY26 Board Deck",
  "slides": [
    {
      "layout": "executive",
      "kicker": "REVENUE PERFORMANCE",
      "title": "Q3 ARR grew 28% YoY to $48.4M with 114% net retention",
      "subtitle": "Multi-product adoption lifted enterprise expansion",
      "callouts": [
        { "label": "Ending ARR", "value": "$48.4M", "delta": "+28% YoY", "tone": "positive" },
        { "label": "Net Retention", "value": "114%", "delta": "Target: 110%", "tone": "positive" }
      ],
      "bullets": [
        "Ending ARR reached $48.4M (+28% YoY), adding $4.3M net new ARR in Q3.",
        "Gross logo retention held at 94% while expansion drove 114% net retention."
      ],
      "chart": {
        "type": "column",
        "title": "Quarterly Ending ARR ($M)",
        "categories": ["Q4 FY25", "Q1 FY26", "Q2 FY26", "Q3 FY26"],
        "unit": "$M",
        "series": [{ "name": "Ending ARR", "values": [37.8, 40.6, 44.1, 48.4] }]
      },
      "footnote": "Fictional demo dataset."
    }
  ]
}
```

Supported chart types: `column`, `bar`, `line`, `pie`. Supported slide layouts: `title`, `executive`, `two_column`, `section`.

## Development

```bash
ruff check .
ruff format --check .
pytest -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for contributor guidelines, [ROADMAP.md](ROADMAP.md) for planned post-MVP enhancements, and [LICENSE](LICENSE) for MIT license terms.

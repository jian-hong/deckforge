# deckforge

Turn a versioned JSON slide spec into editable PowerPoint, PDF, and PNG with automated layout governance.

![deckforge render quickstart](docs/images/hero_quickstart.gif)

[![CI](https://github.com/jian-hong/deckforge/actions/workflows/ci.yml/badge.svg)](https://github.com/jian-hong/deckforge/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/github/license/jian-hong/deckforge)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)

## Why

Executive decks fail in predictable ways: titles claim numbers that never appear on the slide, bullets overflow their panels, and low-contrast KPI cards fail accessibility checks. Spreadsheets and LLM drafts do not ship with slide-safe layout rules. `deckforge` compiles a strict JSON `DeckSpec` into native `.pptx`, vector `.pdf`, and preview `.png` files, and blocks export in strict mode until overflow, typography, contrast, and title-number grounding rules pass.

## 60-second quickstart

Requires Python 3.11+ and Pango libraries for WeasyPrint (installed on Ubuntu runners in CI).

```bash
git clone https://github.com/jian-hong/deckforge.git
cd deckforge
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

deckforge render examples/board.json --out out/
```

Expected stdout (abridged):

```text
Governance (strict): SHIPPABLE | issues: 0
Rendered 4 slide(s) -> out/
  wrote out/board.pptx
  wrote out/board.pdf
  wrote out/slides/slide_01.png
  ...
```

CI runs the same render command via [`scripts/smoke_quickstart.sh`](scripts/smoke_quickstart.sh).

## Features

- **Multi-format export:** Native PowerPoint (editable text, tables, charts), WeasyPrint PDF, and 1920x1080 PNG previews via PDFium.
- **Strict governance gate:** Overflow, minimum font size, WCAG contrast, and action-title number grounding with `governance_report.json`.
- **Offline CLI:** No API keys, browsers, or paid GPUs required for render or test.
- **`deckforge check`:** Audit an existing `.pptx`, rendered HTML, or JSON spec.
- **`deckforge fix`:** Actionable hints for governance violations (advisory).
- **`deckforge diff`:** Summary of slide, metric, and governance changes between two JSON specs.
- **`deckforge schema`:** Export [`schema/deckforge.schema.json`](schema/deckforge.schema.json) for editor validation.
- **Fictional fixtures:** `examples/board.json`, `product_review.json`, and `board_overflow.json` use synthetic data only.

## Architecture

```mermaid
flowchart LR
  JSON["DeckSpec JSON"] --> Validate["Pydantic schema"]
  Validate --> Gov["Governance engine"]
  Gov -->|strict pass| PPTX["python-pptx render"]
  Gov -->|strict pass| HTML["WeasyPrint HTML/PDF"]
  HTML --> PNG["pypdfium2 PNG raster"]
  PPTX --> Out["out/ artifacts"]
  HTML --> Out
  PNG --> Out
  Gov --> Report["governance_report.json"]
```

## Benchmarks and test metrics

Measured on Linux (x86_64), Python 3.12.3, `examples/board.json` (4 slides). Reproduce with the committed scripts; raw JSON lives under [`benchmarks/results/`](benchmarks/results/).

| Metric | Value | Reproduce |
| --- | ---: | --- |
| Governance audit | 194 ms | [`benchmarks/run_render_benchmark.py`](benchmarks/run_render_benchmark.py) |
| PPTX render | 63.92 ms | same script |
| PDF render | 368.17 ms | same script |
| PNG render (scale 2) | 598.73 ms | same script |
| End-to-end render pipeline | 1030.82 ms | [`benchmarks/results/render_board_latest.json`](benchmarks/results/render_board_latest.json) |
| First slide PNG size | 1920 x 1080 px | same result file |
| Peak RSS | 136 MB | same result file |
| Test cases collected | 37 | [`benchmarks/run_test_metrics.py`](benchmarks/run_test_metrics.py) |
| Tests passed | 37 | [`benchmarks/results/test_metrics_latest.json`](benchmarks/results/test_metrics_latest.json) |
| Line coverage (`deckforge`) | 92.76% | same script / result file |

![Render phase timings](docs/images/benchmark_render_times.png)  
Chart source: [`benchmarks/plot_render_results.py`](benchmarks/plot_render_results.py) (reads `render_board_latest.json`).

### Governance before / after

| Failing spec (`board_overflow.json`) | Passing spec (`board.json`) |
| --- | --- |
| ![Overflow and contrast failures](docs/images/governance_before.png) | ![Governance pass](docs/images/governance_after.png) |

Regenerate stills: render both examples with `deckforge render` or see [`scripts/generate_demo_assets.py`](scripts/generate_demo_assets.py).

## Comparison (honest)

| Tool | Structured JSON spec | Native PPTX | PDF/PNG | Automated layout governance |
| --- | --- | --- | --- | --- |
| **deckforge** | Yes (`DeckSpec`) | Yes | Yes (offline) | Yes (strict mode) |
| [python-pptx](https://github.com/scanny/python-pptx) | No (API code) | Yes | No | No |
| [Marp](https://marp.app/) | Markdown slides | Export only | Yes | No deck-wide rules |
| [python-presentation](https://github.com/efremale/present) / deck builders | Varies | Varies | Varies | Rarely WCAG + grounding |

`deckforge` is narrower than full presentation suites: it optimizes for governed, testable JSON-to-deck pipelines in CI and agent workflows, not WYSIWYG editing.

## Roadmap

Planned work is listed in [ROADMAP.md](ROADMAP.md). Track progress in [GitHub Issues](https://github.com/jian-hong/deckforge/issues); use labels **`good first issue`** and **`help wanted`** for community-friendly items (see [`docs/REPO_SETTINGS.md`](docs/REPO_SETTINGS.md) for suggested repo topics and labels).

Shipped in v0.1.0: `deckforge fix`, `deckforge diff`, JSON Schema export, and benchmark scripts.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), and [SECURITY.md](SECURITY.md). New contributors: pick a [`good first issue`](https://github.com/jian-hong/deckforge/issues?q=label%3A%22good+first+issue%22) or file a bug with the issue template. Changelog: [CHANGELOG.md](CHANGELOG.md).

## License

MIT License. Copyright (c) 2026 Jian Hong (Gerald) Oo. See [LICENSE](LICENSE).
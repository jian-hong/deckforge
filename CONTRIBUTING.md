# Contributing to deckforge

Thanks for your interest in contributing to `deckforge`.

## Development Setup

`deckforge` targets Python 3.11+ and uses WeasyPrint + pypdfium2 for offline PDF/PNG rendering (no headless browser required).

On Ubuntu or Debian, ensure Pango and standard fonts are installed:

```bash
sudo apt-get update
sudo apt-get install -y libpango-1.0-0 libpangocairo-1.0-0 libpangoft2-1.0-0 libgdk-pixbuf-2.0-0 fonts-liberation fonts-dejavu-core
```

Create a virtual environment and install `deckforge` in editable mode with dev dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Quality Checks

Before opening a pull request, run the same gates as CI:

```bash
ruff check .
ruff format --check .
pyright src/deckforge
python -m build
pytest
bash scripts/smoke_quickstart.sh
```

## README numbers and benchmarks

Any performance or test-count figure in the README must come from committed scripts and result files under `benchmarks/`:

```bash
python benchmarks/run_render_benchmark.py
python benchmarks/run_test_metrics.py
python benchmarks/plot_render_results.py
```

Update `benchmarks/results/*_latest.json` when re-measuring, then adjust the README table.

## Hero terminal GIF

Record the quickstart GIF with [vhs](https://github.com/charmbracelet/vhs) after installing project deps locally:

```bash
vhs docs/images/quickstart.tape
```

Commit `docs/images/hero_quickstart.gif` with the tape file.

## Contribution Guidelines

1. **Keep data fictional:** Never include real company metrics, customer names, credentials, or internal material in examples, fixtures, or tests.
2. **Test new rules and render paths:** Every new schema feature or governance rule should include unit tests covering both passing and failing inputs.
3. **Offline-first CI:** Core tests must run offline on standard Linux runners without paid GPUs or external API keys.
4. **ASCII punctuation in docs:** Use standard hyphens (`-` or `--`) in documentation rather than typographic em dashes.
5. **Focused pull requests:** Keep each PR scoped to one clear feature or bug fix, referencing the relevant GitHub Issue when applicable.

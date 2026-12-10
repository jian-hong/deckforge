# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-10

### Added

- `deckforge render` JSON `DeckSpec` to `.pptx`, `.pdf`, and per-slide `.png`.
- Governance gate: overflow, minimum font size, WCAG contrast, title number grounding.
- `deckforge check`, `deckforge fix`, `deckforge diff`, and `deckforge schema` commands.
- Example specs under `examples/` and committed `schema/deckforge.schema.json`.
- CI: Ruff, Pyright, pytest with >= 80% coverage gate, README quickstart smoke test.
- Benchmark scripts, committed results, and matplotlib chart under `benchmarks/` and `docs/images/`.

[0.1.0]: https://github.com/jian-hong/deckforge/releases/tag/v0.1.0
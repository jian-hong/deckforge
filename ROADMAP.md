# Roadmap

`deckforge` focuses on deterministic, governed slide generation from structured JSON specs. Below is the planned post-MVP backlog, tracked in GitHub Issues.

## Output Formats and Fast Paths

1. **Word (DOCX) output** - Render deck narratives and tables into structured `.docx` executive memos alongside slides.
2. **PNG-only fast path without PPTX** - Skip `.pptx` construction when users only need quick visual previews or CI thumbnails.

## Data Visualization and Styling

3. **Heat tables and waterfall charts** - Add conditional cell shading for financial/cohort tables and native bridge/waterfall charts.
4. **Theme packs (dark, corporate, academic)** - Ship built-in curated color and typography presets selectable via a single `theme.preset` key.
5. **Chinese / CJK font support** - Add font fallback chains and accurate CJK character width estimation in layout governance.
6. **Template marketplace layout (folder convention)** - Standardize a directory convention for sharing custom themes, logos, and slide layouts.

## Governance, Accessibility, and CLI Ergonomics

7. **`--fix` mode that only prints governance report** - Add an inspection/advisory mode that prints actionable fix suggestions and governance diagnostics without failing or writing artifacts.
8. **Accessibility: alt text and reading order** - Enforce alt text on charts/callouts and verify deterministic shape reading order in PPTX and PDF.
9. **Diff two deck JSON specs** - Provide `deckforge diff old.json new.json` to summarize slide, metric, and governance changes between revisions.

## Developer Experience, Ecosystem, and Quality

10. **VS Code schema for autocomplete** - Publish a static JSON Schema file and editor configuration instructions for instant IDE validation.
11. **GitHub Action that renders decks on PR** - Provide a reusable composite action that renders slide previews and posts governance summaries on pull requests.
12. **LLM assist: natural language -> JSON spec (optional, off by default)** - Offer an opt-in plugin/command that drafts valid `DeckSpec` JSON from plain-text notes.
13. **Benchmark: render time for 30-slide decks** - Track PPTX, PDF, and PNG throughput and memory footprint on large multi-chart decks in CI.
14. **Docs: consulting-grade layout tips** - Document action-title writing, visual hierarchy, callout density, and table design patterns.
15. **Fuzzer for the schema** - Add property-based fuzzing over `DeckSpec` inputs to harden validation and renderer edge cases.

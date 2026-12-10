"""Create the 15 post-MVP backlog GitHub Issues (dry-run unless --apply is passed)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

BACKLOG_ISSUES: list[tuple[str, str]] = [
    (
        "Word (DOCX) output",
        "Add a `docx` export target (`--formats docx`) that turns a `DeckSpec` into a structured "
        "Word executive memo with headings, KPI summary tables, and embedded chart visuals.",
    ),
    (
        "Heat tables and waterfall charts",
        "Support conditional background shading scales for numeric table columns (heat tables) "
        "and native bridge/waterfall charts for ARR and margin walk slides.",
    ),
    (
        "Theme packs (dark, corporate, academic)",
        "Provide built-in curated theme presets (`dark`, `corporate`, `academic`) selectable via "
        "a single theme preset field while preserving WCAG contrast guarantees.",
    ),
    (
        "--fix mode that only prints governance report",
        "Add a `--fix` CLI flag that inspects a deck spec, prints the governance report with "
        "concrete remediation suggestions (font size bumps, contrast adjustments, split hints), "
        "and exits without writing slide artifacts.",
    ),
    (
        "LLM assist: natural language -> JSON spec (optional, off by default)",
        "Add an optional, off-by-default helper command that converts plain-text notes or markdown "
        "outlines into a validated `DeckSpec` JSON file using a user-supplied model endpoint.",
    ),
    (
        "VS Code schema for autocomplete",
        "Publish a versioned static JSON Schema artifact (`schema/deckforge.schema.json`) and "
        "document `$schema` usage for instant autocomplete and hover docs in VS Code.",
    ),
    (
        "GitHub Action that renders decks on PR",
        "Create a reusable GitHub Action (`action.yml`) that renders modified deck specs on pull "
        "requests, uploads PPTX/PDF/PNG artifacts, and posts governance status summaries.",
    ),
    (
        "Accessibility: alt text and reading order",
        "Add optional `alt_text` fields on charts, tables, and callouts, enforce alt-text presence "
        "under an accessibility governance flag, and verify deterministic shape reading order.",
    ),
    (
        "Chinese / CJK font support",
        "Bundle or configure CJK-safe font fallback chains (such as Noto Sans CJK) and refine "
        "wide-glyph width estimation in PPTX and HTML layout governance.",
    ),
    (
        "Template marketplace layout (folder convention)",
        "Define a portable folder convention (`templates/<name>/theme.json` + assets) for sharing "
        "and loading reusable slide templates.",
    ),
    (
        "Diff two deck JSON specs",
        "Implement `deckforge diff before.json after.json` to report added/removed slides, changed "
        "KPI numbers, and governance delta between two revisions.",
    ),
    (
        "Benchmark: render time for 30-slide decks",
        "Add a repeatable benchmark script and CI performance check measuring PPTX, PDF, and PNG "
        "render latency and peak RSS for 30-slide multi-chart decks.",
    ),
    (
        "PNG-only fast path without PPTX",
        "Optimize `--formats png` to skip PPTX construction and intermediate disk writes, "
        "providing sub-second slide thumbnail generation for local watch loops.",
    ),
    (
        "Docs: consulting-grade layout tips",
        "Write a concise layout guide covering action-title phrasing, callout density, chart "
        "selection, and numeric grounding best practices.",
    ),
    (
        "Fuzzer for the schema",
        "Add property-based schema fuzz tests (e.g. Hypothesis) exercising arbitrary valid and "
        "boundary `DeckSpec` payloads across governance and renderers.",
    ),
]


def _github_request(
    method: str,
    url: str,
    token: str,
    payload: dict | None = None,
) -> object:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "deckforge-backlog-seeder",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Seed the 15 deckforge backlog GitHub Issues with label 'enhancement'."
    )
    parser.add_argument("--repo", default="jian-hong/deckforge", help="owner/repo")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually create missing issues on GitHub (requires GITHUB_TOKEN in environment)",
    )
    args = parser.parse_args(argv)

    if not args.apply:
        print(f"Dry run: {len(BACKLOG_ISSUES)} backlog issues prepared for {args.repo}:")
        for idx, (title, _) in enumerate(BACKLOG_ISSUES, start=1):
            print(f"  {idx:2d}. [enhancement] {title}")
        print("\nPass --apply with GITHUB_TOKEN set to create missing issues.")
        return 0

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("Error: GITHUB_TOKEN environment variable is required with --apply", file=sys.stderr)
        return 1

    base_url = f"https://api.github.com/repos/{args.repo}"
    existing_raw = _github_request("GET", f"{base_url}/issues?state=all&per_page=100", token)
    assert isinstance(existing_raw, list)
    existing_titles = {
        str(item.get("title", "")).strip().lower()
        for item in existing_raw
        if isinstance(item, dict) and "pull_request" not in item
    }

    created = 0
    for title, body in BACKLOG_ISSUES:
        if title.strip().lower() in existing_titles:
            print(f"Skipping existing issue: {title}")
            continue
        try:
            resp = _github_request(
                "POST",
                f"{base_url}/issues",
                token,
                {"title": title, "body": body, "labels": ["enhancement"]},
            )
            assert isinstance(resp, dict)
            print(f"Created #{resp.get('number')}: {title} ({resp.get('html_url')})")
            created += 1
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            print(f"Failed creating '{title}': HTTP {exc.code} {detail}", file=sys.stderr)
            return 1

    print(f"Done. Created {created} new issue(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

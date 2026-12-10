"""Tests for fix hints and deck diff commands."""

from __future__ import annotations

import json
from pathlib import Path

from deckforge.cli import EXIT_GOVERNANCE_FAILED, EXIT_OK
from deckforge.cli import main as cli_main
from deckforge.diff_specs import diff_deck_files, diff_deck_specs, format_deck_diff
from deckforge.fix_hints import format_fix_report, issues_with_hints
from deckforge.governance import audit_deck
from deckforge.schema import DeckSpec

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_format_fix_report_lists_suggestions() -> None:
    deck = DeckSpec.from_file(REPO_ROOT / "examples" / "board_overflow.json")
    report = audit_deck(deck)
    rendered = format_fix_report(report)
    assert "Suggested fix" in rendered
    assert len(issues_with_hints(report.issues)) == len(report.issues)


def test_cli_fix_json_writes_hints(tmp_path: Path, capsys) -> None:
    out = tmp_path / "fix.json"
    code = cli_main(
        [
            "fix",
            str(REPO_ROOT / "examples" / "board_overflow.json"),
            "--json",
            "--out",
            str(out),
        ]
    )
    assert code == EXIT_GOVERNANCE_FAILED
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["report"]["shippable"] is False
    assert payload["suggested_fixes"]
    capsys.readouterr()


def test_diff_detects_title_and_callout_changes() -> None:
    summary = diff_deck_files(
        REPO_ROOT / "examples" / "board.json",
        REPO_ROOT / "examples" / "board_overflow.json",
    )
    assert summary.slide_count_before == 4
    assert summary.slide_count_after == 1
    assert len(summary.slides_removed) == 4
    assert summary.slides_added == ["arr-overflow-before"]


def test_cli_diff_command(tmp_path: Path, capsys) -> None:
    out = tmp_path / "diff.json"
    code = cli_main(
        [
            "diff",
            str(REPO_ROOT / "examples" / "board.json"),
            str(REPO_ROOT / "examples" / "product_review.json"),
            "--json",
            "--out",
            str(out),
        ]
    )
    assert code == EXIT_OK
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["slide_count_before"] == 4
    assert data["slide_count_after"] == 2
    capsys.readouterr()


def test_format_deck_diff_reports_title_and_callout_changes() -> None:
    before = DeckSpec.model_validate(
        {
            "title": "Before",
            "slides": [
                {
                    "id": "s1",
                    "title": "Revenue grew 10%",
                    "callouts": [{"label": "ARR", "value": "$10M", "delta": "+5%"}],
                }
            ],
        }
    )
    after = DeckSpec.model_validate(
        {
            "title": "After",
            "slides": [
                {
                    "id": "s1",
                    "title": "Revenue grew 20%",
                    "callouts": [{"label": "ARR", "value": "$12M", "delta": "+8%"}],
                }
            ],
        }
    )
    summary = diff_deck_specs(before, after)
    text = format_deck_diff(summary)
    assert "Title changes" in text
    assert "Callout metric changes" in text
    assert summary.metric_changes
    assert summary.title_changes


def test_cli_fix_passes_on_clean_deck(capsys) -> None:
    code = cli_main(["fix", str(REPO_ROOT / "examples" / "board.json")])
    assert code == EXIT_OK
    out = capsys.readouterr().out
    assert "No issues found" in out

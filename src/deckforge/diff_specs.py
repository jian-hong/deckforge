"""Compare two DeckSpec JSON documents."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from deckforge.schema import DeckSpec


@dataclass
class DeckDiffSummary:
    """Structured summary of differences between two deck specs."""

    before_title: str
    after_title: str
    slide_count_before: int
    slide_count_after: int
    slides_added: list[str] = field(default_factory=list)
    slides_removed: list[str] = field(default_factory=list)
    title_changes: list[tuple[int, str, str]] = field(default_factory=list)
    metric_changes: list[tuple[int, str, str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "before_title": self.before_title,
            "after_title": self.after_title,
            "slide_count_before": self.slide_count_before,
            "slide_count_after": self.slide_count_after,
            "slides_added": self.slides_added,
            "slides_removed": self.slides_removed,
            "title_changes": [
                {"slide_index": idx, "before": b, "after": a} for idx, b, a in self.title_changes
            ],
            "metric_changes": [
                {
                    "slide_index": idx,
                    "element": element,
                    "before": b,
                    "after": a,
                }
                for idx, element, b, a in self.metric_changes
            ],
        }


def _slide_key(slide, index: int) -> str:
    return slide.id or f"slide-{index}"


def diff_deck_specs(before: DeckSpec, after: DeckSpec) -> DeckDiffSummary:
    """Compute a concise diff summary between two validated deck specs."""
    summary = DeckDiffSummary(
        before_title=before.title,
        after_title=after.title,
        slide_count_before=len(before.slides),
        slide_count_after=len(after.slides),
    )

    before_keys = {_slide_key(s, i): s for i, s in enumerate(before.slides, start=1)}
    after_keys = {_slide_key(s, i): s for i, s in enumerate(after.slides, start=1)}

    summary.slides_removed = sorted(set(before_keys) - set(after_keys))
    summary.slides_added = sorted(set(after_keys) - set(before_keys))

    shared = sorted(set(before_keys) & set(after_keys))
    for key in shared:
        b_slide = before_keys[key]
        a_slide = after_keys[key]
        b_idx = next(i for i, s in enumerate(before.slides, start=1) if _slide_key(s, i) == key)
        if b_slide.title != a_slide.title:
            summary.title_changes.append((b_idx, b_slide.title, a_slide.title))

        b_callouts = {c.label: c.value for c in b_slide.callouts}
        a_callouts = {c.label: c.value for c in a_slide.callouts}
        for label in sorted(set(b_callouts) | set(a_callouts)):
            if b_callouts.get(label) != a_callouts.get(label):
                summary.metric_changes.append(
                    (
                        b_idx,
                        f"callout:{label}",
                        b_callouts.get(label, "(missing)"),
                        a_callouts.get(label, "(missing)"),
                    )
                )

    return summary


def format_deck_diff(summary: DeckDiffSummary) -> str:
    """Format a DeckDiffSummary for terminal output."""
    lines = [
        f"Deck diff: {summary.before_title!r} -> {summary.after_title!r}",
        (
            f"Slides: {summary.slide_count_before} -> {summary.slide_count_after} "
            f"(+{len(summary.slides_added)} / -{len(summary.slides_removed)})"
        ),
        "",
    ]
    if summary.slides_added:
        lines.append("Added slide ids:")
        lines.extend(f"  + {sid}" for sid in summary.slides_added)
        lines.append("")
    if summary.slides_removed:
        lines.append("Removed slide ids:")
        lines.extend(f"  - {sid}" for sid in summary.slides_removed)
        lines.append("")
    if summary.title_changes:
        lines.append("Title changes:")
        for idx, before, after in summary.title_changes:
            lines.append(f"  slide {idx}:")
            lines.append(f"    - {before}")
            lines.append(f"    + {after}")
        lines.append("")
    if summary.metric_changes:
        lines.append("Callout metric changes:")
        for idx, element, before, after in summary.metric_changes:
            lines.append(f"  slide {idx} {element}: {before} -> {after}")
        lines.append("")
    if not any(
        [
            summary.slides_added,
            summary.slides_removed,
            summary.title_changes,
            summary.metric_changes,
        ]
    ):
        lines.append("No structural or metric differences detected on shared slide ids.")
    return "\n".join(lines) + "\n"


def diff_deck_files(before_path: Path, after_path: Path) -> DeckDiffSummary:
    """Load two JSON deck files and return their diff summary."""
    before = DeckSpec.from_file(before_path)
    after = DeckSpec.from_file(after_path)
    return diff_deck_specs(before, after)


def write_diff_json(summary: DeckDiffSummary, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary.to_dict(), indent=2) + "\n", encoding="utf-8")

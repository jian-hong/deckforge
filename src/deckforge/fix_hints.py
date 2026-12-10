"""Actionable remediation hints for governance failures."""

from __future__ import annotations

from deckforge.governance import GovernanceIssue, GovernanceReport

_SUGGESTIONS: dict[str, str] = {
    "overflow": (
        "Trim bullets, shorten subtitles, reduce callout count, or split content "
        "onto a second slide. Increase bounded region height only if the canvas allows."
    ),
    "min_font_size": (
        "Raise the element font size to at least the governance minimum "
        "(theme defaults or per-slide overrides such as footnote_size_pt)."
    ),
    "contrast": (
        "Use darker body text on light backgrounds or lighten card surfaces. "
        "Avoid pale gray text (#CBD5E1) on near-white panels (#F8FAFC)."
    ),
    "title_number_grounding": (
        "Repeat every headline metric in a visible callout, bullet, table cell, "
        "or chart value on the same slide, or rewrite the title to match on-slide data."
    ),
}


def format_fix_report(report: GovernanceReport) -> str:
    """Render a human-readable fix report with one remediation hint per issue."""
    lines: list[str] = [
        f"Governance fix report for: {report.target}",
        f"Mode: {'strict' if report.strict else 'advisory'}",
        f"Shippable: {report.shippable}",
        f"Issues: {len(report.issues)}",
        "",
    ]
    if not report.issues:
        lines.append("No issues found. Deck is ready to render.")
        return "\n".join(lines) + "\n"

    for idx, issue in enumerate(report.issues, start=1):
        lines.append(
            f"{idx}. [{issue.severity.upper()}] slide {issue.slide_index} | "
            f"{issue.code} ({issue.element})"
        )
        lines.append(f"   Finding: {issue.message}")
        hint = _SUGGESTIONS.get(issue.code, "Review the element and adjust layout or content.")
        lines.append(f"   Suggested fix: {hint}")
        lines.append("")
    return "\n".join(lines)


def issues_with_hints(issues: list[GovernanceIssue]) -> list[dict[str, str]]:
    """Serialize issues with paired remediation hints for JSON output."""
    rows: list[dict[str, str]] = []
    for issue in issues:
        rows.append(
            {
                "code": issue.code,
                "severity": issue.severity,
                "slide_index": str(issue.slide_index),
                "element": issue.element,
                "message": issue.message,
                "suggested_fix": _SUGGESTIONS.get(
                    issue.code, "Review the element and adjust layout or content."
                ),
            }
        )
    return rows

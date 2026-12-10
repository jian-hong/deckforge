"""Unit tests for layout governance rules on DeckSpec models."""

from __future__ import annotations

from deckforge.governance import audit_deck
from deckforge.schema import DeckSpec


def test_clean_deck_passes_strict_governance() -> None:
    deck = DeckSpec.model_validate(
        {
            "title": "Clean Governance Deck",
            "slides": [
                {
                    "title": "Q2 gross margin reached 74% on $22.0M revenue",
                    "callouts": [
                        {"label": "Revenue", "value": "$22.0M", "delta": "+18% YoY"},
                        {"label": "Gross Margin", "value": "74%", "delta": "+2pt QoQ"},
                    ],
                    "bullets": ["Margin improved to 74% on lower cloud egress spend."],
                }
            ],
        }
    )
    report = audit_deck(deck)
    assert report.passed is True
    assert report.shippable is True
    assert report.issues == []


def test_overflow_rule_flags_overstuffed_bullets() -> None:
    deck = DeckSpec.model_validate(
        {
            "title": "Overflow Test",
            "slides": [
                {
                    "title": "Operational retrospective",
                    "callouts": [{"label": "Sites", "value": "12"}],
                    "bullets": [
                        f"Bullet {i}: Synthetic multi-clause operational commentary designed to "
                        "consume vertical height inside the bounded bullets region."
                        for i in range(1, 11)
                    ],
                    "chart": {
                        "type": "column",
                        "categories": ["A", "B"],
                        "series": [{"name": "Sites", "values": [10.0, 12.0]}],
                    },
                }
            ],
        }
    )
    report = audit_deck(deck)
    assert report.shippable is False
    codes = {issue.code for issue in report.issues}
    assert "overflow" in codes


def test_min_font_size_rule_flags_small_text() -> None:
    deck = DeckSpec.model_validate(
        {
            "title": "Tiny Font Test",
            "slides": [
                {
                    "title": "Summary without numbers",
                    "bullets": ["Readable body text."],
                    "footnote": "Unreadable 8pt legal disclaimer.",
                    "footnote_size_pt": 8.0,
                }
            ],
        }
    )
    report = audit_deck(deck)
    assert report.shippable is False
    assert any(i.code == "min_font_size" and i.element == "footnote" for i in report.issues)


def test_contrast_rule_distinguishes_normal_and_large_text() -> None:
    # #94A3B8 on #FFFFFF has contrast ~2.56:1 -> fails both normal (4.5) and large (3.0)
    deck = DeckSpec.model_validate(
        {
            "title": "Low Contrast Test",
            "slides": [
                {
                    "title": "Contrast check",
                    "callouts": [
                        {
                            "label": "Muted Metric",
                            "value": "42",
                            "background_color": "#FFFFFF",
                            "text_color": "#94A3B8",
                        }
                    ],
                }
            ],
        }
    )
    report = audit_deck(deck)
    assert report.shippable is False
    assert any(i.code == "contrast" for i in report.issues)


def test_title_number_grounding_checks_visible_elements_not_speaker_notes() -> None:
    ungrounded = DeckSpec.model_validate(
        {
            "title": "Ungrounded Title Number",
            "slides": [
                {
                    "title": "Net retention climbed to 128% in Q4",
                    "bullets": ["Net retention finished at 114% across cohorts."],
                    "speaker_notes": "128% was an old stretch goal in speaker notes only.",
                }
            ],
        }
    )
    bad_report = audit_deck(ungrounded)
    assert bad_report.shippable is False
    assert any(
        i.code == "title_number_grounding" and "128%" in i.element for i in bad_report.issues
    )

    grounded_by_chart = DeckSpec.model_validate(
        {
            "title": "Chart Grounded Number",
            "slides": [
                {
                    "title": "Quarterly bookings reached $19.4M in Q3 FY26",
                    "chart": {
                        "type": "line",
                        "categories": ["Q2 FY26", "Q3 FY26"],
                        "unit": "$M",
                        "series": [{"name": "Bookings", "values": [16.1, 19.4]}],
                    },
                }
            ],
        }
    )
    good_report = audit_deck(grounded_by_chart)
    assert good_report.shippable is True
    assert good_report.issues == []


def test_calendar_period_identifiers_do_not_false_positive() -> None:
    deck = DeckSpec.model_validate(
        {
            "title": "Calendar Tags",
            "slides": [
                {
                    "title": "Q1 and H2 FY26 product milestones",
                    "bullets": ["Completed self-hosted control plane GA."],
                }
            ],
        }
    )
    report = audit_deck(deck)
    assert report.shippable is True


def test_strict_vs_advisory_mode_shippable_flag() -> None:
    deck = DeckSpec.model_validate(
        {
            "title": "Mode Behavior",
            "slides": [
                {
                    "title": "Pipeline grew 45%",
                    "bullets": ["Pipeline grew 30% in synthetic demo."],
                }
            ],
        }
    )
    strict_report = audit_deck(deck, strict=True)
    assert strict_report.passed is False
    assert strict_report.shippable is False
    assert all(i.severity == "error" for i in strict_report.issues)

    advisory_report = audit_deck(deck, strict=False)
    assert advisory_report.passed is False
    assert advisory_report.shippable is True
    assert all(i.severity == "warning" for i in advisory_report.issues)

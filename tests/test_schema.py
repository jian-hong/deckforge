"""Unit tests for Pydantic DeckSpec schema validation and color utilities."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from deckforge.colors import contrast_ratio, hex_to_rgb, normalize_hex
from deckforge.schema import ChartSpec, DeckSpec, TableSpec


def test_valid_minimal_and_rich_deck_spec() -> None:
    payload = {
        "title": "Fictional Metrics Deck",
        "slides": [
            {
                "title": "ARR reached $14.2M with 112% retention",
                "callouts": [{"label": "ARR", "value": "$14.2M", "delta": "112% NDR"}],
                "bullets": ["Fictional expansion across 2 cohorts."],
                "table": {
                    "headers": ["Segment", "ARR"],
                    "rows": [["Enterprise", "$10.0M"], ["Mid-Market", "$4.2M"]],
                },
                "chart": {
                    "type": "column",
                    "categories": ["Q1", "Q2"],
                    "series": [{"name": "ARR", "values": [12.1, 14.2]}],
                },
            }
        ],
    }
    deck = DeckSpec.model_validate(payload)
    assert deck.title == "Fictional Metrics Deck"
    assert len(deck.slides) == 1
    assert deck.slides[0].table is not None
    assert deck.slides[0].chart is not None


def test_rejects_empty_slides_or_blank_title() -> None:
    with pytest.raises(ValidationError):
        DeckSpec.model_validate({"title": "   ", "slides": [{"title": "Valid"}]})

    with pytest.raises(ValidationError):
        DeckSpec.model_validate({"title": "Valid Title", "slides": []})


def test_rejects_unknown_extra_fields() -> None:
    with pytest.raises(ValidationError):
        DeckSpec.model_validate(
            {
                "title": "Strict Schema",
                "unexpected_key": True,
                "slides": [{"title": "Slide 1"}],
            }
        )


def test_table_row_width_validation() -> None:
    with pytest.raises(ValidationError, match="expected 3"):
        TableSpec.model_validate(
            {
                "headers": ["Col A", "Col B", "Col C"],
                "rows": [["only", "two"]],
            }
        )


def test_chart_series_length_validation() -> None:
    with pytest.raises(ValidationError, match="expected 3"):
        ChartSpec.model_validate(
            {
                "type": "line",
                "categories": ["Jan", "Feb", "Mar"],
                "series": [{"name": "Bookings", "values": [10.0, 12.0]}],
            }
        )


def test_pie_chart_constraints() -> None:
    with pytest.raises(ValidationError, match="exactly 1 data series"):
        ChartSpec.model_validate(
            {
                "type": "pie",
                "categories": ["A", "B"],
                "series": [
                    {"name": "S1", "values": [60.0, 40.0]},
                    {"name": "S2", "values": [50.0, 50.0]},
                ],
            }
        )

    with pytest.raises(ValidationError, match="non-negative"):
        ChartSpec.model_validate(
            {
                "type": "pie",
                "categories": ["A", "B"],
                "series": [{"name": "S1", "values": [100.0, -10.0]}],
            }
        )


def test_color_normalization_and_contrast_math() -> None:
    assert normalize_hex("#1a2") == "#11AA22"
    assert normalize_hex("rgb(15, 23, 42)") == "#0F172A"
    assert hex_to_rgb("#FFFFFF") == (255, 255, 255)
    assert pytest.approx(contrast_ratio("#000000", "#FFFFFF"), rel=1e-3) == 21.0
    assert contrast_ratio("#CBD5E1", "#FFFFFF") < 2.0

    with pytest.raises(ValueError):
        normalize_hex("#ZZZZZZ")


def test_deck_json_schema_export() -> None:
    schema = DeckSpec.json_schema()
    assert schema["title"] == "DeckSpec"
    assert "slides" in schema["properties"]
    assert "$defs" in schema

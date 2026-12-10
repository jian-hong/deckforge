"""Pydantic v2 JSON schema models for deckforge."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from deckforge.colors import normalize_hex


def _non_empty_str(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("String value must not be empty")
    return stripped


HexColor = Annotated[str, AfterValidator(normalize_hex)]
NonEmptyStr = Annotated[str, AfterValidator(_non_empty_str)]
CellValue = str | int | float


class ThemeSpec(BaseModel):
    """Visual styling and typography tokens for a deck."""

    model_config = ConfigDict(extra="forbid")

    font_family: NonEmptyStr = "DejaVu Sans"
    background_color: HexColor = "#FFFFFF"
    surface_color: HexColor = "#F8FAFC"
    text_color: HexColor = "#0F172A"
    muted_text_color: HexColor = "#475569"
    primary_color: HexColor = "#1D4ED8"
    accent_color: HexColor = "#0F766E"
    border_color: HexColor = "#CBD5E1"
    palette: list[HexColor] = Field(
        default_factory=lambda: [
            "#1D4ED8",
            "#0F766E",
            "#B45309",
            "#7C3AED",
            "#BE123C",
        ],
        min_length=1,
    )

    title_size_pt: float = Field(default=24.0, gt=0)
    subtitle_size_pt: float = Field(default=13.5, gt=0)
    body_size_pt: float = Field(default=14.0, gt=0)
    table_size_pt: float = Field(default=12.0, gt=0)
    callout_value_size_pt: float = Field(default=24.0, gt=0)
    callout_label_size_pt: float = Field(default=12.0, gt=0)
    chart_label_size_pt: float = Field(default=12.0, gt=0)
    footnote_size_pt: float = Field(default=12.0, gt=0)


class GovernanceConfig(BaseModel):
    """Thresholds and toggles for layout governance checks."""

    model_config = ConfigDict(extra="forbid")

    strict: bool = True
    min_font_size_pt: float = Field(default=12.0, gt=0)
    min_contrast_normal: float = Field(default=4.5, ge=1.0, le=21.0)
    min_contrast_large: float = Field(default=3.0, ge=1.0, le=21.0)
    require_title_numbers_on_slide: bool = True
    check_overflow: bool = True


class CalloutSpec(BaseModel):
    """Executive KPI metric card displayed on a slide."""

    model_config = ConfigDict(extra="forbid")

    label: NonEmptyStr
    value: NonEmptyStr
    delta: str | None = None
    tone: Literal["neutral", "positive", "warning", "critical"] = "neutral"
    background_color: HexColor | None = None
    text_color: HexColor | None = None
    value_size_pt: float | None = Field(default=None, gt=0)
    label_size_pt: float | None = Field(default=None, gt=0)


class TableSpec(BaseModel):
    """Structured data table displayed on a slide."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    headers: list[NonEmptyStr] = Field(min_length=1)
    rows: list[list[CellValue]] = Field(min_length=1)
    font_size_pt: float | None = Field(default=None, gt=0)
    header_fill_color: HexColor | None = None
    header_text_color: HexColor | None = None

    @model_validator(mode="after")
    def _validate_row_widths(self) -> TableSpec:
        expected = len(self.headers)
        for idx, row in enumerate(self.rows):
            if len(row) != expected:
                raise ValueError(
                    f"Table row {idx} has {len(row)} cells, expected {expected} to match headers"
                )
        return self


class ChartSeriesSpec(BaseModel):
    """One numeric series in a slide chart."""

    model_config = ConfigDict(extra="forbid")

    name: NonEmptyStr
    values: list[float] = Field(min_length=1)
    color: HexColor | None = None


class ChartSpec(BaseModel):
    """Simple native chart specification (column, bar, line, or pie)."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["column", "bar", "line", "pie"] = "column"
    title: str | None = None
    categories: list[NonEmptyStr] = Field(min_length=1)
    series: list[ChartSeriesSpec] = Field(min_length=1)
    unit: str = ""
    show_data_labels: bool = True
    label_font_size_pt: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _validate_series_lengths(self) -> ChartSpec:
        expected = len(self.categories)
        for s in self.series:
            if len(s.values) != expected:
                raise ValueError(
                    f"Chart series '{s.name}' has {len(s.values)} values, "
                    f"expected {expected} to match categories"
                )
        if self.type == "pie":
            if len(self.series) != 1:
                raise ValueError("Pie charts must have exactly 1 data series")
            if any(v < 0 for v in self.series[0].values):
                raise ValueError("Pie chart values must be non-negative")
            if sum(self.series[0].values) <= 0:
                raise ValueError("Pie chart values must sum to a positive number")
        return self


class SlideSpec(BaseModel):
    """Single slide specification within a deck."""

    model_config = ConfigDict(extra="forbid")

    id: str | None = None
    layout: Literal["title", "executive", "two_column", "section"] = "executive"
    kicker: str | None = None
    title: NonEmptyStr
    subtitle: str | None = None
    bullets: list[NonEmptyStr] = Field(default_factory=list)
    callouts: list[CalloutSpec] = Field(default_factory=list)
    table: TableSpec | None = None
    chart: ChartSpec | None = None
    footnote: str | None = None
    speaker_notes: str | None = None

    background_color: HexColor | None = None
    title_color: HexColor | None = None
    body_color: HexColor | None = None
    title_size_pt: float | None = Field(default=None, gt=0)
    body_size_pt: float | None = Field(default=None, gt=0)
    footnote_size_pt: float | None = Field(default=None, gt=0)


class DeckSpec(BaseModel):
    """Root specification for a presentation deck."""

    model_config = ConfigDict(extra="forbid")

    title: NonEmptyStr
    subtitle: str | None = None
    author: str | None = None
    date: str | None = None
    theme: ThemeSpec = Field(default_factory=ThemeSpec)
    governance: GovernanceConfig = Field(default_factory=GovernanceConfig)
    slides: list[SlideSpec] = Field(min_length=1)

    @classmethod
    def from_file(cls, path: str | Path) -> DeckSpec:
        """Load and validate a DeckSpec from a JSON file on disk."""
        raw = Path(path).read_text(encoding="utf-8")
        return cls.model_validate_json(raw)

    @classmethod
    def json_schema(cls) -> dict[str, Any]:
        """Return the JSON Schema dictionary for DeckSpec."""
        return cls.model_json_schema()

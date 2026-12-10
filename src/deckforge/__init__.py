"""deckforge: Turn a JSON slide spec into PowerPoint, PDF, and PNG with layout governance checks."""

from deckforge.governance import (
    GovernanceIssue,
    GovernanceReport,
    audit_deck,
    audit_html,
    audit_pptx,
)
from deckforge.render_pdf_png import (
    build_deck_html,
    render_pdf,
    render_pngs,
    render_pngs_from_pdf,
)
from deckforge.render_pptx import render_pptx
from deckforge.schema import (
    CalloutSpec,
    ChartSeriesSpec,
    ChartSpec,
    DeckSpec,
    GovernanceConfig,
    SlideSpec,
    TableSpec,
    ThemeSpec,
)

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "CalloutSpec",
    "ChartSeriesSpec",
    "ChartSpec",
    "DeckSpec",
    "GovernanceConfig",
    "GovernanceIssue",
    "GovernanceReport",
    "SlideSpec",
    "TableSpec",
    "ThemeSpec",
    "audit_deck",
    "audit_html",
    "audit_pptx",
    "build_deck_html",
    "render_pdf",
    "render_pngs",
    "render_pngs_from_pdf",
    "render_pptx",
]

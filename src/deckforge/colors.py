"""Color parsing and WCAG 2.1 contrast utilities."""

from __future__ import annotations

import re

_HEX_SHORT_RE = re.compile(r"^#([0-9a-fA-F]{3})$")
_HEX_LONG_RE = re.compile(r"^#([0-9a-fA-F]{6})$")
_RGB_FUNC_RE = re.compile(
    r"^rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})(?:\s*,\s*[0-9.]+)?\s*\)$",
    re.IGNORECASE,
)

NAMED_COLORS: dict[str, str] = {
    "white": "#FFFFFF",
    "black": "#000000",
    "red": "#FF0000",
    "green": "#008000",
    "blue": "#0000FF",
    "gray": "#808080",
    "grey": "#808080",
    "navy": "#000080",
    "teal": "#008080",
    "yellow": "#FFFF00",
    "silver": "#C0C0C0",
}


def normalize_hex(value: str) -> str:
    """Normalize a hex or CSS color string to uppercase #RRGGBB."""
    raw = value.strip()
    lower = raw.lower()
    if lower in NAMED_COLORS:
        return NAMED_COLORS[lower]

    short_match = _HEX_SHORT_RE.match(raw)
    if short_match:
        chars = short_match.group(1).upper()
        return f"#{chars[0] * 2}{chars[1] * 2}{chars[2] * 2}"

    long_match = _HEX_LONG_RE.match(raw)
    if long_match:
        return f"#{long_match.group(1).upper()}"

    rgb_match = _RGB_FUNC_RE.match(raw)
    if rgb_match:
        r, g, b = (int(rgb_match.group(i)) for i in (1, 2, 3))
        if not (0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255):
            raise ValueError(f"RGB channel out of range in color '{value}'")
        return rgb_to_hex((r, g, b))

    raise ValueError(f"Invalid color '{value}'; expected #RGB, #RRGGBB, or rgb(r, g, b)")


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    """Convert a color string to an (R, G, B) tuple of ints in 0..255."""
    normalized = normalize_hex(value)
    return (
        int(normalized[1:3], 16),
        int(normalized[3:5], 16),
        int(normalized[5:7], 16),
    )


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    """Convert an (R, G, B) tuple in 0..255 to uppercase #RRGGBB."""
    r, g, b = rgb
    return f"#{r:02X}{g:02X}{b:02X}"


def _linearize_channel(channel_8bit: int) -> float:
    srgb = channel_8bit / 255.0
    if srgb <= 0.04045:
        return srgb / 12.92
    return ((srgb + 0.055) / 1.055) ** 2.4


def relative_luminance(color: str | tuple[int, int, int]) -> float:
    """Compute WCAG 2.1 relative luminance in [0.0, 1.0]."""
    rgb = hex_to_rgb(color) if isinstance(color, str) else color
    r_lin = _linearize_channel(rgb[0])
    g_lin = _linearize_channel(rgb[1])
    b_lin = _linearize_channel(rgb[2])
    return 0.2126 * r_lin + 0.7152 * g_lin + 0.0722 * b_lin


def contrast_ratio(
    foreground: str | tuple[int, int, int],
    background: str | tuple[int, int, int],
) -> float:
    """Compute WCAG 2.1 contrast ratio between two colors (1.0 to 21.0)."""
    lum_fg = relative_luminance(foreground)
    lum_bg = relative_luminance(background)
    lighter = max(lum_fg, lum_bg)
    darker = min(lum_fg, lum_bg)
    return (lighter + 0.05) / (darker + 0.05)

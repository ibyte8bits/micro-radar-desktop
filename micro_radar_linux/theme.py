"""Dark radar colour palette inspired by micro-radar-CYD."""

from __future__ import annotations

import sys


def fonts_for_platform(platform: str) -> tuple[str, str]:
    """Return (UI, monospace) font family names for a sys.platform value."""
    if platform == "win32":
        return "Segoe UI", "Consolas"
    if platform == "darwin":
        return "Helvetica Neue", "Menlo"
    return "DejaVu Sans", "DejaVu Sans Mono"


FONT_UI, FONT_MONO = fonts_for_platform(sys.platform)

BG = "#020805"
PANEL = "#07140c"
PANEL_ALT = "#0b1c12"
RADAR_BG = "#031208"
RING_OUTER = "#00c800"
RING_MID = "#007000"
RING_INNER = "#004000"
CROSSHAIR = "#0a3a18"
SWEEP = "#1cff4a"
SWEEP_TRAIL = "#0a5a22"
HOME = "#7CFF7C"
TEXT = "#b6f5c0"
TEXT_DIM = "#5f9a6c"
TEXT_BRIGHT = "#e8ffe9"
ACCENT = "#39ff6a"
SELECT = "#ffe066"
WARN = "#ffb347"
ERROR = "#ff6b6b"
BUTTON = "#12351c"
BUTTON_ACTIVE = "#1d5a2e"
ENTRY_BG = "#041008"
GRID = "#143d22"
TABLE_BG = "#06140b"
TABLE_SEL = "#1b4d28"
STATUS_BG = "#041008"

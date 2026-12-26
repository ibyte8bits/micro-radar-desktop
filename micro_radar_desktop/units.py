"""Unit conversion helpers for aviation and metric displays."""

from __future__ import annotations

from typing import Optional

AVIATION = "aviation"
METRIC = "metric"

M_TO_FT = 3.280839895
MPS_TO_KT = 1.943844492
MPS_TO_KMH = 3.6
KT_TO_KMH = 1.852
FPM_TO_MPS = 0.00508
NM_TO_KM = 1.852

RANGE_PRESETS_NM = (10.0, 25.0, 50.0, 100.0, 150.0)
RANGE_PRESETS_KM = (20.0, 50.0, 90.0, 185.0, 280.0)


def normalize_units(value: str) -> str:
    text = (value or AVIATION).strip().lower()
    if text in {"metric", "si", "km", "m"}:
        return METRIC
    return AVIATION


def m_to_ft(metres: float) -> float:
    return metres * M_TO_FT


def ft_to_m(feet: float) -> float:
    return feet / M_TO_FT


def mps_to_kt(mps: float) -> float:
    return mps * MPS_TO_KT


def kt_to_mps(knots: float) -> float:
    return knots / MPS_TO_KT


def mps_to_fpm(mps: float) -> float:
    return mps / FPM_TO_MPS


def fpm_to_mps(fpm: float) -> float:
    return fpm * FPM_TO_MPS


def nm_to_km(nm: float) -> float:
    return nm * NM_TO_KM


def km_to_nm(km: float) -> float:
    return km / NM_TO_KM


def format_altitude(metres: Optional[float], units: str, on_ground: bool = False) -> str:
    if on_ground:
        return "GND"
    if metres is None:
        return "—"
    if normalize_units(units) == METRIC:
        return f"{metres:.0f} m"
    return f"{m_to_ft(metres):.0f} ft"


def format_speed(mps: Optional[float], units: str) -> str:
    if mps is None:
        return "—"
    if normalize_units(units) == METRIC:
        return f"{mps * MPS_TO_KMH:.0f} km/h"
    return f"{mps_to_kt(mps):.0f} kt"


def format_distance(nm: Optional[float], units: str) -> str:
    if nm is None:
        return "—"
    if normalize_units(units) == METRIC:
        return f"{nm_to_km(nm):.1f} km"
    return f"{nm:.1f} NM"


def format_vertical_rate(mps: Optional[float], units: str) -> str:
    if mps is None:
        return "—"
    if normalize_units(units) == METRIC:
        return f"{mps:+.1f} m/s"
    return f"{mps_to_fpm(mps):+.0f} fpm"


def format_range(radius_nm: float, units: str) -> str:
    if normalize_units(units) == METRIC:
        return f"{nm_to_km(radius_nm):.0f} km"
    return f"{radius_nm:.0f} NM"


def range_presets(units: str) -> tuple:
    if normalize_units(units) == METRIC:
        return RANGE_PRESETS_KM
    return RANGE_PRESETS_NM


def display_range_to_nm(value: float, units: str) -> float:
    if normalize_units(units) == METRIC:
        return km_to_nm(value)
    return value


def nm_to_display_range(radius_nm: float, units: str) -> float:
    if normalize_units(units) == METRIC:
        return nm_to_km(radius_nm)
    return radius_nm


def altitude_band(metres: Optional[float], on_ground: bool = False) -> str:
    if on_ground:
        return "ground"
    if metres is None:
        return "unknown"
    feet = m_to_ft(metres)
    if feet < 2000:
        return "low"
    if feet < 10000:
        return "midlow"
    if feet < 20000:
        return "mid"
    if feet < 30000:
        return "high"
    return "veryhigh"


ALTITUDE_COLORS = {
    "ground": "#9aa0a6",
    "low": "#ff7a45",
    "midlow": "#ffd24a",
    "mid": "#7dff6b",
    "high": "#4ad2ff",
    "veryhigh": "#d28cff",
    "unknown": "#00e676",
}


def altitude_color(metres: Optional[float], on_ground: bool = False) -> str:
    return ALTITUDE_COLORS[altitude_band(metres, on_ground)]


def vertical_trend(mps: Optional[float]) -> str:
    if mps is None:
        return "·"
    if mps > 1.0:
        return "↑"
    if mps < -1.0:
        return "↓"
    return "→"

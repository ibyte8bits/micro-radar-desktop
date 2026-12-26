"""Parsers for OpenSky state vectors and ADS-B Exchange v2 aircraft objects."""

from __future__ import annotations

from typing import Any, Iterable, List, Optional

from .models import ADSB_CATEGORY_MAP, Aircraft
from .units import ft_to_m, fpm_to_mps, kt_to_mps


def _as_optional_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_optional_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def parse_opensky_state(state: Any) -> Optional[Aircraft]:
    """Parse one OpenSky /states/all row. Returns None if unusable."""
    if not isinstance(state, (list, tuple)) or len(state) < 11:
        return None
    icao24 = _as_str(state[0]).lower()
    if not icao24:
        return None
    lat = _as_optional_float(state[6] if len(state) > 6 else None)
    lon = _as_optional_float(state[5] if len(state) > 5 else None)
    aircraft = Aircraft(
        icao24=icao24,
        callsign=_as_str(state[1] if len(state) > 1 else None),
        origin_country=_as_str(state[2] if len(state) > 2 else None),
        time_position=_as_optional_int(state[3] if len(state) > 3 else None),
        last_contact=_as_optional_int(state[4] if len(state) > 4 else None),
        longitude=lon,
        latitude=lat,
        baro_altitude=_as_optional_float(state[7] if len(state) > 7 else None),
        on_ground=bool(state[8]) if len(state) > 8 and state[8] is not None else False,
        velocity=_as_optional_float(state[9] if len(state) > 9 else None),
        true_track=_as_optional_float(state[10] if len(state) > 10 else None),
        vertical_rate=_as_optional_float(state[11] if len(state) > 11 else None),
        geo_altitude=_as_optional_float(state[13] if len(state) > 13 else None),
        squawk=_as_str(state[14] if len(state) > 14 else None),
        spi=bool(state[15]) if len(state) > 15 and state[15] is not None else False,
        position_source=_as_optional_int(state[16] if len(state) > 16 else None),
        category=_as_optional_int(state[17] if len(state) > 17 else None),
    )
    return aircraft


def parse_opensky_payload(payload: Any) -> List[Aircraft]:
    if not isinstance(payload, dict):
        return []
    states = payload.get("states") or []
    aircraft: List[Aircraft] = []
    if not isinstance(states, Iterable):
        return []
    for row in states:
        parsed = parse_opensky_state(row)
        if parsed is not None:
            aircraft.append(parsed)
    return aircraft


def _adsb_altitude_m(value: Any) -> tuple:
    if value is None or value == "":
        return None, False
    if isinstance(value, str) and value.strip().lower() == "ground":
        return 0.0, True
    feet = _as_optional_float(value)
    if feet is None:
        return None, False
    return ft_to_m(feet), False


def parse_adsb_aircraft(item: Any) -> Optional[Aircraft]:
    """Parse one ADS-B Exchange v2 aircraft object."""
    if not isinstance(item, dict):
        return None
    icao24 = _as_str(item.get("hex")).lower().lstrip("~")
    if not icao24:
        return None
    alt_m, ground_from_alt = _adsb_altitude_m(item.get("alt_baro"))
    geo_ft = _as_optional_float(item.get("alt_geom"))
    gs = _as_optional_float(item.get("gs"))
    baro_rate = item.get("baro_rate")
    if baro_rate is None:
        baro_rate = item.get("geom_rate")
    rate_fpm = _as_optional_float(baro_rate)
    category_raw = _as_str(item.get("category")).upper()
    category = ADSB_CATEGORY_MAP.get(category_raw)
    on_ground = ground_from_alt or bool(item.get("ground"))
    aircraft = Aircraft(
        icao24=icao24,
        callsign=_as_str(item.get("flight")),
        origin_country="",
        longitude=_as_optional_float(item.get("lon")),
        latitude=_as_optional_float(item.get("lat")),
        baro_altitude=alt_m,
        on_ground=on_ground,
        velocity=None if gs is None else kt_to_mps(gs),
        true_track=_as_optional_float(item.get("track") if item.get("track") is not None else item.get("true_heading")),
        vertical_rate=None if rate_fpm is None else fpm_to_mps(rate_fpm),
        geo_altitude=None if geo_ft is None else ft_to_m(geo_ft),
        squawk=_as_str(item.get("squawk")),
        spi=bool(item.get("spi")),
        category=category,
        registration=_as_str(item.get("r")),
        aircraft_type=_as_str(item.get("t")),
        origin=_as_str(item.get("orig") or item.get("from")),
        destination=_as_str(item.get("dest") or item.get("to")),
    )
    return aircraft


def parse_adsb_payload(payload: Any) -> List[Aircraft]:
    if not isinstance(payload, dict):
        return []
    rows = payload.get("ac")
    if rows is None:
        rows = payload.get("aircraft") or []
    aircraft: List[Aircraft] = []
    if not isinstance(rows, Iterable):
        return []
    for item in rows:
        parsed = parse_adsb_aircraft(item)
        if parsed is not None:
            aircraft.append(parsed)
    return aircraft

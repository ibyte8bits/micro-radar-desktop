"""Geographic helpers: distance, bearing, projection, and bounding boxes."""

from __future__ import annotations

import math
from typing import Tuple

# Mean Earth radius.
EARTH_RADIUS_KM = 6371.0088
EARTH_RADIUS_NM = EARTH_RADIUS_KM / 1.852
NM_PER_DEG_LAT = 60.0


def _to_rad(degrees: float) -> float:
    return math.radians(degrees)


def normalize_heading(degrees: float) -> float:
    """Wrap a heading into [0, 360)."""
    wrapped = math.fmod(degrees, 360.0)
    if wrapped < 0:
        wrapped += 360.0
    return wrapped


def haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in nautical miles."""
    phi1 = _to_rad(lat1)
    phi2 = _to_rad(lat2)
    d_phi = _to_rad(lat2 - lat1)
    d_lambda = _to_rad(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_NM * c


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    return haversine_nm(lat1, lon1, lat2, lon2) * 1.852


def route_corridor_limit_nm(origin_dest_nm: float) -> float:
    """Maximum allowed origin→aircraft→destination distance for a plausible route."""
    return max(origin_dest_nm * 1.35 + 150.0, 300.0)


def route_is_plausible(
    aircraft_lat: float,
    aircraft_lon: float,
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
) -> bool:
    """Return True when the aircraft sits near the origin-destination corridor."""
    origin_dest = haversine_nm(origin_lat, origin_lon, dest_lat, dest_lon)
    via_aircraft = haversine_nm(origin_lat, origin_lon, aircraft_lat, aircraft_lon) + haversine_nm(
        aircraft_lat, aircraft_lon, dest_lat, dest_lon
    )
    return via_aircraft <= route_corridor_limit_nm(origin_dest)


def initial_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Initial true bearing from point 1 to point 2, degrees clockwise from north."""
    phi1 = _to_rad(lat1)
    phi2 = _to_rad(lat2)
    d_lambda = _to_rad(lon2 - lon1)
    y = math.sin(d_lambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(
        d_lambda
    )
    return normalize_heading(math.degrees(math.atan2(y, x)))


def destination_point(
    lat: float, lon: float, bearing_deg: float, distance_nm: float
) -> Tuple[float, float]:
    """Point reached by travelling distance_nm along bearing_deg from (lat, lon)."""
    if distance_nm == 0:
        return lat, lon
    delta = distance_nm / EARTH_RADIUS_NM
    theta = _to_rad(bearing_deg)
    phi1 = _to_rad(lat)
    lambda1 = _to_rad(lon)
    sin_phi1 = math.sin(phi1)
    cos_phi1 = math.cos(phi1)
    sin_delta = math.sin(delta)
    cos_delta = math.cos(delta)
    phi2 = math.asin(sin_phi1 * cos_delta + cos_phi1 * sin_delta * math.cos(theta))
    lambda2 = lambda1 + math.atan2(
        math.sin(theta) * sin_delta * cos_phi1,
        cos_delta - sin_phi1 * math.sin(phi2),
    )
    lon2 = (math.degrees(lambda2) + 540.0) % 360.0 - 180.0
    return math.degrees(phi2), lon2


def bbox_for_radius(
    lat: float, lon: float, radius_nm: float, pad_nm: float = 1.0
) -> Tuple[float, float, float, float]:
    """Return (lamin, lomin, lamax, lomax) covering a circle of radius_nm."""
    radius = max(0.1, radius_nm + pad_nm)
    d_lat = radius / NM_PER_DEG_LAT
    cos_lat = math.cos(_to_rad(lat))
    # Avoid exploding longitude span near the poles.
    d_lon = radius / (NM_PER_DEG_LAT * max(0.01, abs(cos_lat)))
    lamin = max(-90.0, lat - d_lat)
    lamax = min(90.0, lat + d_lat)
    lomin = lon - d_lon
    lomax = lon + d_lon
    if lomin < -180.0:
        lomin += 360.0
    if lomax > 180.0:
        lomax -= 360.0
    return lamin, lomin, lamax, lomax


def project_to_radar(
    home_lat: float,
    home_lon: float,
    lat: float,
    lon: float,
    radius_nm: float,
    center_x: float,
    center_y: float,
    pixel_radius: float,
) -> Tuple[float, float, float, float]:
    """Project a lat/lon onto a north-up radar.

    Returns (x, y, distance_nm, bearing_deg).
    """
    distance_nm = haversine_nm(home_lat, home_lon, lat, lon)
    bearing = initial_bearing_deg(home_lat, home_lon, lat, lon)
    scale = 0.0 if radius_nm <= 0 else (distance_nm / radius_nm) * pixel_radius
    theta = _to_rad(bearing)
    x = center_x + scale * math.sin(theta)
    y = center_y - scale * math.cos(theta)
    return x, y, distance_nm, bearing


def predict_position(
    lat: float,
    lon: float,
    track_deg: float,
    speed_kt: float,
    elapsed_s: float,
) -> Tuple[float, float]:
    """Dead-reckon a position from track and ground speed."""
    if elapsed_s <= 0 or speed_kt <= 0:
        return lat, lon
    distance_nm = speed_kt * (elapsed_s / 3600.0)
    return destination_point(lat, lon, track_deg, distance_nm)


def compass_label(bearing_deg: float) -> str:
    labels = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
    idx = int((normalize_heading(bearing_deg) + 22.5) // 45.0) % 8
    return labels[idx]

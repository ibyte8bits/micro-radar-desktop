"""Shared aircraft and snapshot models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


CATEGORY_LABELS = {
    0: "Unknown",
    1: "No category",
    2: "Light",
    3: "Small",
    4: "Large",
    5: "High vortex large",
    6: "Heavy",
    7: "High performance",
    8: "Rotorcraft",
    9: "Glider",
    10: "Lighter-than-air",
    11: "Parachutist",
    12: "Ultralight",
    13: "Reserved",
    14: "UAV",
    15: "Space vehicle",
    16: "Emergency vehicle",
    17: "Service vehicle",
    18: "Point obstacle",
    19: "Cluster obstacle",
    20: "Line obstacle",
}

ADSB_CATEGORY_MAP = {
    "A0": 1,
    "A1": 2,
    "A2": 3,
    "A3": 4,
    "A4": 5,
    "A5": 6,
    "A6": 7,
    "A7": 8,
    "B0": 1,
    "B1": 9,
    "B2": 10,
    "B3": 11,
    "B4": 12,
    "B6": 14,
    "B7": 15,
    "C0": 1,
    "C1": 16,
    "C2": 17,
    "C3": 18,
}


@dataclass
class Aircraft:
    """Normalized aircraft state used by every data source.

    Internal units match OpenSky: altitude in metres, speed in m/s,
    vertical rate in m/s, heading in degrees.
    """

    icao24: str
    callsign: str = ""
    origin_country: str = ""
    time_position: Optional[int] = None
    last_contact: Optional[int] = None
    longitude: Optional[float] = None
    latitude: Optional[float] = None
    baro_altitude: Optional[float] = None
    on_ground: bool = False
    velocity: Optional[float] = None
    true_track: Optional[float] = None
    vertical_rate: Optional[float] = None
    geo_altitude: Optional[float] = None
    squawk: str = ""
    spi: bool = False
    position_source: Optional[int] = None
    category: Optional[int] = None
    registration: str = ""
    aircraft_type: str = ""
    origin: str = ""
    destination: str = ""
    origin_name: str = ""
    destination_name: str = ""

    @property
    def display_callsign(self) -> str:
        text = (self.callsign or "").strip()
        if text:
            return text
        if self.registration:
            return self.registration
        return (self.icao24 or "??????").upper()

    @property
    def altitude_m(self) -> Optional[float]:
        if self.baro_altitude is not None:
            return self.baro_altitude
        return self.geo_altitude

    @property
    def has_position(self) -> bool:
        return self.latitude is not None and self.longitude is not None

    def category_label(self) -> str:
        if self.category is None:
            return ""
        return CATEGORY_LABELS.get(self.category, str(self.category))


@dataclass
class TrackedAircraft:
    """Aircraft plus local tracking state used by the radar UI."""

    state: Aircraft
    last_seen: float
    trail: List[tuple] = field(default_factory=list)
    distance_nm: Optional[float] = None
    bearing_deg: Optional[float] = None

    def update(self, aircraft: Aircraft, now: float) -> None:
        if aircraft.has_position:
            point = (aircraft.latitude, aircraft.longitude, now)
            if not self.trail or self.trail[-1][:2] != point[:2]:
                self.trail.append(point)
            if len(self.trail) > 24:
                self.trail = self.trail[-24:]
        # Keep previously resolved route data when a fresh position report
        # does not include origin/destination.
        if not aircraft.origin and self.state.origin:
            aircraft.origin = self.state.origin
            aircraft.origin_name = self.state.origin_name
        if not aircraft.destination and self.state.destination:
            aircraft.destination = self.state.destination
            aircraft.destination_name = self.state.destination_name
        self.state = aircraft
        self.last_seen = now


@dataclass
class FetchResult:
    aircraft: List[Aircraft]
    source: str
    fetched_at: float
    error: str = ""
    notice: str = ""
    rate_limited: bool = False
    retry_after_s: Optional[float] = None
    authenticated: bool = False

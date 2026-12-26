"""Offline simulated traffic around Portland, OR."""

from __future__ import annotations

import math
import time
from typing import List

from .config import DEFAULT_HOME_LAT, DEFAULT_HOME_LON
from .geo import destination_point, haversine_nm, initial_bearing_deg, normalize_heading
from .models import Aircraft
from .units import ft_to_m, kt_to_mps

# Nearby airports used as route anchors. Default home is PDX.
PDX = (45.5898, -122.5951)
HIO = (45.5404, -122.9498)
TTD = (45.5494, -122.4013)
HOME = (DEFAULT_HOME_LAT, DEFAULT_HOME_LON)

_AIRPORT_NAMES = {
    "PDX": "Portland International Airport",
    "HIO": "Hillsboro Airport",
    "TTD": "Portland Troutdale Airport",
    "SEA": "Seattle-Tacoma International Airport",
    "SFO": "San Francisco International Airport",
    "LAX": "Los Angeles International Airport",
    "YVR": "Vancouver International Airport",
    "MEM": "Memphis International Airport",
    "BOI": "Boise Airport",
    "LAS": "Harry Reid International Airport",
    "SLC": "Salt Lake City International Airport",
    "YEG": "Edmonton International Airport",
    "DEN": "Denver International Airport",
}


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _route_position(start, end, progress: float):
    t = max(0.0, min(1.0, progress))
    lat = _lerp(start[0], end[0], t)
    lon = _lerp(start[1], end[1], t)
    track = initial_bearing_deg(start[0], start[1], end[0], end[1])
    return lat, lon, track


class DemoFeed:
    """Deterministic moving traffic so the UI can be exercised offline."""

    def __init__(self, home_lat: float = HOME[0], home_lon: float = HOME[1]) -> None:
        self.home_lat = home_lat
        self.home_lon = home_lon
        self._t0 = time.time()

    def snapshot(self, now: float | None = None) -> List[Aircraft]:
        t = (now if now is not None else time.time()) - self._t0
        aircraft: List[Aircraft] = []
        aircraft.extend(self._arrivals_departures(t))
        aircraft.extend(self._overflights(t))
        aircraft.extend(self._local(t))
        return aircraft

    def _arrivals_departures(self, t: float) -> List[Aircraft]:
        flights = []

        # ASA214 arriving PDX from the south-west, descending.
        cycle = 420.0
        p = (t % cycle) / cycle
        lat, lon, track = _route_position((45.22, -123.05), PDX, p)
        alt_ft = _lerp(12000, 1800, p)
        flights.append(
            self._ac(
                "a1b214",
                "ASA214",
                lat,
                lon,
                alt_ft,
                240,
                track,
                -900 if p < 0.92 else -200,
                "3341",
                "United States",
                "B738",
                "N214AK",
                "SFO",
                "PDX",
                4,
            )
        )

        # UAL552 departing PDX westbound, climbing.
        p = ((t + 80.0) % 480.0) / 480.0
        lat, lon, track = _route_position(PDX, (45.62, -123.25), p)
        alt_ft = _lerp(400, 18000, min(1.0, p * 1.4))
        flights.append(
            self._ac(
                "a2c552",
                "UAL552",
                lat,
                lon,
                alt_ft,
                280,
                track,
                1800 if p < 0.55 else 400,
                "1200",
                "United States",
                "A320",
                "N552UA",
                "PDX",
                "SFO",
                4,
            )
        )

        # QXE2408 into PDX from the east.
        p = ((t + 140.0) % 390.0) / 390.0
        lat, lon, track = _route_position((45.50, -122.05), PDX, p)
        alt_ft = _lerp(9000, 2200, p)
        flights.append(
            self._ac(
                "a3d408",
                "QXE2408",
                lat,
                lon,
                alt_ft,
                230,
                track,
                -700,
                "4512",
                "United States",
                "E75L",
                "N408QX",
                "BOI",
                "PDX",
                3,
            )
        )

        # NKS331 climbing out of PDX southbound.
        p = ((t + 30.0) % 510.0) / 510.0
        lat, lon, track = _route_position(PDX, (45.18, -122.62), p)
        alt_ft = _lerp(600, 16000, min(1.0, p * 1.3))
        flights.append(
            self._ac(
                "a4e331",
                "NKS331",
                lat,
                lon,
                alt_ft,
                270,
                track,
                1600 if p < 0.5 else 300,
                "2234",
                "United States",
                "A20N",
                "N331NK",
                "PDX",
                "LAS",
                4,
            )
        )
        return flights

    def _overflights(self, t: float) -> List[Aircraft]:
        flights = []

        # DAL889 high east-west overflight.
        p = ((t + 10.0) % 600.0) / 600.0
        lat, lon, track = _route_position((45.72, -123.35), (45.70, -122.10), p)
        flights.append(
            self._ac(
                "a5f889",
                "DAL889",
                lat,
                lon,
                36000,
                460,
                track,
                0,
                "6612",
                "United States",
                "B739",
                "N889DN",
                "SEA",
                "SLC",
                4,
            )
        )

        # ACA118 north-south at cruise.
        p = ((t + 200.0) % 640.0) / 640.0
        lat, lon, track = _route_position((45.15, -122.80), (45.85, -122.78), p)
        flights.append(
            self._ac(
                "c0a118",
                "ACA118",
                lat,
                lon,
                34000,
                445,
                track,
                50,
                "7043",
                "Canada",
                "B38M",
                "C-FSEQ",
                "LAX",
                "YVR",
                4,
            )
        )

        # FDX1204 cargo, mid altitude.
        p = ((t + 90.0) % 560.0) / 560.0
        lat, lon, track = _route_position((45.30, -122.20), (45.58, -123.20), p)
        flights.append(
            self._ac(
                "a6b204",
                "FDX1204",
                lat,
                lon,
                22000,
                390,
                track,
                -100,
                "3456",
                "United States",
                "B763",
                "N120FE",
                "MEM",
                "PDX",
                6,
            )
        )
        return flights

    def _local(self, t: float) -> List[Aircraft]:
        flights = []

        # Training aircraft orbiting Hillsboro.
        angle = normalize_heading(t * 8.0)
        lat, lon = destination_point(HIO[0], HIO[1], angle, 4.2)
        track = normalize_heading(angle + 90.0)
        flights.append(
            self._ac(
                "a7c901",
                "N7391P",
                lat,
                lon,
                2500,
                105,
                track,
                0,
                "1200",
                "United States",
                "P28A",
                "N7391P",
                "HIO",
                "HIO",
                2,
            )
        )

        # Helicopter near downtown Portland, slow.
        angle = normalize_heading(40.0 + t * 3.5)
        lat, lon = destination_point(45.5152, -122.6784, angle, 2.4)
        track = normalize_heading(angle + 90.0)
        flights.append(
            self._ac(
                "a8dheli",
                "LIFEFLIGHT",
                lat,
                lon,
                1200,
                95,
                track,
                math.sin(t / 18.0) * 200,
                "5100",
                "United States",
                "EC35",
                "N911LF",
                "",
                "",
                8,
            )
        )

        # Pattern work at Troutdale.
        angle = normalize_heading(200.0 - t * 6.0)
        lat, lon = destination_point(TTD[0], TTD[1], angle, 2.8)
        track = normalize_heading(angle - 90.0)
        alt = 1400 + 200 * math.sin(t / 25.0)
        flights.append(
            self._ac(
                "a9e172",
                "N172TT",
                lat,
                lon,
                alt,
                90,
                track,
                150 * math.cos(t / 25.0),
                "1200",
                "United States",
                "C172",
                "N172TT",
                "TTD",
                "TTD",
                2,
            )
        )

        # Ground traffic at PDX so the optional ground filter has something to hide.
        flights.append(
            self._ac(
                "aadgnd",
                "PDXOPS1",
                PDX[0] + 0.002,
                PDX[1] - 0.003,
                0,
                12,
                280,
                0,
                "",
                "United States",
                "GRND",
                "PDX1",
                "",
                "",
                17,
                on_ground=True,
            )
        )

        # Distant high flyer near the default 25 NM edge.
        dist = haversine_nm(self.home_lat, self.home_lon, 45.20, -122.30)
        _ = dist
        p = ((t + 50.0) % 700.0) / 700.0
        lat, lon, track = _route_position((45.18, -122.25), (45.28, -122.40), p)
        flights.append(
            self._ac(
                "abejza",
                "JZA401",
                lat,
                lon,
                28000,
                410,
                track,
                -200,
                "2671",
                "Canada",
                "CRJ9",
                "C-GJZA",
                "YEG",
                "PDX",
                4,
            )
        )
        return flights

    def _ac(
        self,
        icao24: str,
        callsign: str,
        lat: float,
        lon: float,
        alt_ft: float,
        speed_kt: float,
        track: float,
        vs_fpm: float,
        squawk: str,
        country: str,
        ac_type: str,
        registration: str,
        origin: str,
        destination: str,
        category: int,
        on_ground: bool = False,
    ) -> Aircraft:
        now = int(time.time())
        return Aircraft(
            icao24=icao24,
            callsign=callsign,
            origin_country=country,
            time_position=now,
            last_contact=now,
            longitude=lon,
            latitude=lat,
            baro_altitude=ft_to_m(alt_ft),
            on_ground=on_ground,
            velocity=kt_to_mps(speed_kt),
            true_track=normalize_heading(track),
            vertical_rate=vs_fpm * 0.00508,
            geo_altitude=ft_to_m(alt_ft + 50),
            squawk=squawk,
            category=category,
            registration=registration,
            aircraft_type=ac_type,
            origin=origin,
            destination=destination,
            origin_name=_AIRPORT_NAMES.get(origin, ""),
            destination_name=_AIRPORT_NAMES.get(destination, ""),
        )

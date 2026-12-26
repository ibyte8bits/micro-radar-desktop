"""Callsign route lookup: FlightAware AeroAPI, adsb.lol, adsbdb, cache, plausibility."""

from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence
from urllib.parse import quote

import requests

from .geo import route_is_plausible
from .usage import UsageCounter

UNKNOWN_AIRPORT = "---"
ADSBLOL_ROUTESET_URL = "https://api.adsb.lol/api/0/routeset"
ADSBDB_CALLSIGN_URL = "https://api.adsbdb.com/v0/callsign/{callsign}"
FLIGHTAWARE_FLIGHTS_URL = "https://aeroapi.flightaware.com/aeroapi/flights/{callsign}"
DEFAULT_TTL_S = 30 * 60
DEFAULT_MISS_TTL_S = 5 * 60
USER_AGENT = "micro-radar-desktop/1.0 (desktop flight tracker)"
AUTO_LOOKUP_ON_POLL = False


@dataclass
class RouteInfo:
    callsign: str
    origin: str = UNKNOWN_AIRPORT
    destination: str = UNKNOWN_AIRPORT
    origin_name: str = ""
    destination_name: str = ""
    source: str = ""
    origin_lat: Optional[float] = None
    origin_lon: Optional[float] = None
    dest_lat: Optional[float] = None
    dest_lon: Optional[float] = None

    @property
    def resolved(self) -> bool:
        return self.origin != UNKNOWN_AIRPORT or self.destination != UNKNOWN_AIRPORT

    @property
    def has_coords(self) -> bool:
        return None not in (self.origin_lat, self.origin_lon, self.dest_lat, self.dest_lon)


def normalize_callsign(callsign: str) -> str:
    return (callsign or "").strip().upper()


def normalize_airport_code(code: Any, iata: Any = None) -> str:
    """Return a 3-letter IATA code, or --- when unknown.

    Prefer an explicit IATA value. A 4-letter US ICAO code starting with K
    (KPDX) is shortened to PDX. Other unknown or non-IATA values become ---.
    """
    preferred = _clean_code(iata) or _clean_code(code)
    if not preferred:
        return UNKNOWN_AIRPORT
    if preferred in {"UNKNOWN", "NONE", "NULL", "---", "???", "N/A"}:
        return UNKNOWN_AIRPORT
    if len(preferred) == 3 and preferred.isalnum():
        return preferred
    if len(preferred) == 4 and preferred.startswith("K") and preferred.isalpha():
        return preferred[1:]
    return UNKNOWN_AIRPORT


def _clean_code(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().upper()


def _airport_name(item: Any) -> str:
    if not isinstance(item, dict):
        return ""
    for key in ("name", "location", "municipality", "city"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _as_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _airport_coords(item: Any) -> tuple:
    if not isinstance(item, dict):
        return None, None
    lat = _as_float(item.get("lat") if item.get("lat") is not None else item.get("latitude"))
    lon = _as_float(
        item.get("lon")
        if item.get("lon") is not None
        else item.get("lng")
        if item.get("lng") is not None
        else item.get("longitude")
    )
    return lat, lon


def parse_adsblol_route_item(item: Any) -> Optional[RouteInfo]:
    if not isinstance(item, dict):
        return None
    callsign = normalize_callsign(str(item.get("callsign") or ""))
    if not callsign:
        return None
    airports = item.get("_airports") if isinstance(item.get("_airports"), list) else []
    origin = destination = UNKNOWN_AIRPORT
    origin_name = destination_name = ""
    origin_lat = origin_lon = dest_lat = dest_lon = None
    if airports:
        first = airports[0] if isinstance(airports[0], dict) else {}
        origin = normalize_airport_code(first.get("icao"), first.get("iata"))
        origin_name = _airport_name(first)
        origin_lat, origin_lon = _airport_coords(first)
        if len(airports) >= 2:
            last = airports[-1] if isinstance(airports[-1], dict) else {}
            destination = normalize_airport_code(last.get("icao"), last.get("iata"))
            destination_name = _airport_name(last)
            dest_lat, dest_lon = _airport_coords(last)
    iata_pair = str(item.get("_airport_codes_iata") or "").strip().upper()
    if iata_pair and iata_pair != "UNKNOWN" and "-" in iata_pair:
        parts = [part.strip() for part in iata_pair.split("-") if part.strip()]
        if parts and origin == UNKNOWN_AIRPORT:
            origin = normalize_airport_code(parts[0])
        if len(parts) >= 2 and destination == UNKNOWN_AIRPORT:
            destination = normalize_airport_code(parts[-1])
    if origin == UNKNOWN_AIRPORT and destination == UNKNOWN_AIRPORT:
        icao_pair = str(item.get("airport_codes") or "").strip().upper()
        if icao_pair and "-" in icao_pair:
            parts = [part.strip() for part in icao_pair.split("-") if part.strip()]
            if parts:
                origin = normalize_airport_code(parts[0])
            if len(parts) >= 2:
                destination = normalize_airport_code(parts[-1])
    return RouteInfo(
        callsign=callsign,
        origin=origin,
        destination=destination,
        origin_name=origin_name,
        destination_name=destination_name,
        source="adsb.lol",
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        dest_lat=dest_lat,
        dest_lon=dest_lon,
    )


def parse_adsblol_routeset(payload: Any) -> Dict[str, RouteInfo]:
    rows: Iterable[Any]
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = payload.get("routes") or payload.get("planes") or payload.get("data") or []
        if isinstance(rows, dict):
            rows = list(rows.values())
    else:
        return {}
    parsed: Dict[str, RouteInfo] = {}
    if not isinstance(rows, Iterable):
        return {}
    for item in rows:
        route = parse_adsblol_route_item(item)
        if route is not None:
            parsed[route.callsign] = route
    return parsed


def parse_adsbdb_payload(payload: Any, callsign: str = "") -> Optional[RouteInfo]:
    if not isinstance(payload, dict):
        return None
    response = payload.get("response")
    if not isinstance(response, dict):
        return None
    route = response.get("flightroute")
    if not isinstance(route, dict):
        return None
    resolved_callsign = normalize_callsign(
        str(route.get("callsign") or route.get("callsign_icao") or callsign)
    )
    if not resolved_callsign:
        return None
    origin_obj = route.get("origin") if isinstance(route.get("origin"), dict) else {}
    dest_obj = route.get("destination") if isinstance(route.get("destination"), dict) else {}
    origin_lat, origin_lon = _airport_coords(origin_obj)
    dest_lat, dest_lon = _airport_coords(dest_obj)
    return RouteInfo(
        callsign=resolved_callsign,
        origin=normalize_airport_code(origin_obj.get("icao_code"), origin_obj.get("iata_code")),
        destination=normalize_airport_code(dest_obj.get("icao_code"), dest_obj.get("iata_code")),
        origin_name=_airport_name(origin_obj),
        destination_name=_airport_name(dest_obj),
        source="adsbdb",
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        dest_lat=dest_lat,
        dest_lon=dest_lon,
    )


def parse_iso_utc(value: Any) -> Optional[datetime]:
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _leg_time(flight: Dict[str, Any]) -> Optional[datetime]:
    for key in (
        "actual_off",
        "estimated_off",
        "scheduled_off",
        "actual_out",
        "estimated_out",
        "scheduled_out",
        "actual_on",
        "scheduled_on",
    ):
        parsed = parse_iso_utc(flight.get(key))
        if parsed is not None:
            return parsed
    return None


def _is_active_leg(flight: Dict[str, Any]) -> bool:
    return bool(flight.get("actual_off")) and not flight.get("actual_on")


def choose_flightaware_leg(
    flights: Sequence[Any],
    now: Optional[datetime] = None,
) -> Optional[Dict[str, Any]]:
    """Pick the active en-route leg, otherwise the leg closest to current UTC."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    candidates = [item for item in flights if isinstance(item, dict) and not item.get("cancelled")]
    if not candidates:
        candidates = [item for item in flights if isinstance(item, dict)]
    if not candidates:
        return None
    active = [item for item in candidates if _is_active_leg(item)]
    pool = active or candidates

    def sort_key(item: Dict[str, Any]) -> float:
        stamp = _leg_time(item)
        if stamp is None:
            return float("inf")
        return abs((stamp - current).total_seconds())

    return min(pool, key=sort_key)


def parse_flightaware_airport(item: Any) -> tuple:
    if not isinstance(item, dict):
        return UNKNOWN_AIRPORT, "", None, None
    code = normalize_airport_code(
        item.get("code_icao") or item.get("code"),
        item.get("code_iata"),
    )
    lat, lon = _airport_coords(item)
    return code, _airport_name(item), lat, lon


def parse_flightaware_payload(
    payload: Any,
    callsign: str = "",
    now: Optional[datetime] = None,
) -> Optional[RouteInfo]:
    if not isinstance(payload, dict):
        return None
    flights = payload.get("flights")
    if not isinstance(flights, list) or not flights:
        return None
    leg = choose_flightaware_leg(flights, now=now)
    if leg is None:
        return None
    origin, origin_name, origin_lat, origin_lon = parse_flightaware_airport(leg.get("origin"))
    destination, dest_name, dest_lat, dest_lon = parse_flightaware_airport(leg.get("destination"))
    resolved = normalize_callsign(
        str(leg.get("ident") or leg.get("ident_icao") or callsign)
    ) or normalize_callsign(callsign)
    if not resolved:
        return None
    return RouteInfo(
        callsign=resolved,
        origin=origin,
        destination=destination,
        origin_name=origin_name,
        destination_name=dest_name,
        source="flightaware",
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        dest_lat=dest_lat,
        dest_lon=dest_lon,
    )


def miss_route(callsign: str, source: str = "none") -> RouteInfo:
    return RouteInfo(callsign=normalize_callsign(callsign), source=source)


def route_matches_aircraft(route: RouteInfo, lat: Any, lon: Any) -> bool:
    """Free-source routes must sit on a geographically plausible corridor."""
    if not route.resolved:
        return False
    ac_lat = _as_float(lat)
    ac_lon = _as_float(lon)
    if ac_lat is None or ac_lon is None or not route.has_coords:
        return False
    return route_is_plausible(
        ac_lat,
        ac_lon,
        float(route.origin_lat),  # type: ignore[arg-type]
        float(route.origin_lon),  # type: ignore[arg-type]
        float(route.dest_lat),  # type: ignore[arg-type]
        float(route.dest_lon),  # type: ignore[arg-type]
    )


def apply_geographic_filter(route: Optional[RouteInfo], lat: Any, lon: Any) -> Optional[RouteInfo]:
    if route is None or not route.resolved:
        return route
    if route_matches_aircraft(route, lat, lon):
        return route
    return miss_route(route.callsign, source=route.source or "filter")


def planes_for_background_route_lookup(planes: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Background polling never triggers route lookups."""
    if AUTO_LOOKUP_ON_POLL:
        return list(planes)
    return []


def plane_for_selection_lookup(plane: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not plane:
        return None
    callsign = normalize_callsign(str(plane.get("callsign") or ""))
    if not callsign:
        return None
    return {
        "callsign": callsign,
        "lat": plane.get("lat"),
        "lng": plane.get("lng") if plane.get("lng") is not None else plane.get("lon"),
    }


class RouteCache:
    """In-memory callsign cache with separate TTLs for hits and misses."""

    def __init__(
        self,
        ttl_s: float = DEFAULT_TTL_S,
        miss_ttl_s: float = DEFAULT_MISS_TTL_S,
        clock: Optional[Callable[[], float]] = None,
    ) -> None:
        self.ttl_s = ttl_s
        self.miss_ttl_s = miss_ttl_s
        self._clock = clock or time.time
        self._items: Dict[str, tuple] = {}

    def get(self, callsign: str) -> Optional[RouteInfo]:
        key = normalize_callsign(callsign)
        item = self._items.get(key)
        if item is None:
            return None
        route, expires_at = item
        if self._clock() >= expires_at:
            self._items.pop(key, None)
            return None
        return route

    def put(self, route: RouteInfo) -> None:
        key = normalize_callsign(route.callsign)
        ttl = self.ttl_s if route.resolved else self.miss_ttl_s
        self._items[key] = (route, self._clock() + ttl)

    def needs_lookup(self, callsign: str) -> bool:
        key = normalize_callsign(callsign)
        return bool(key) and self.get(key) is None

    def __len__(self) -> int:
        return len(self._items)


class RouteLookupClient:
    def __init__(
        self,
        session: Optional[requests.Session] = None,
        timeout: float = 12.0,
        cache: Optional[RouteCache] = None,
        adsbdb_pause_s: float = 0.12,
        flightaware_api_key: str = "",
        usage: Optional[UsageCounter] = None,
        clock: Optional[Callable[[], datetime]] = None,
    ) -> None:
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", USER_AGENT)
        self.timeout = timeout
        self.cache = cache or RouteCache()
        self.adsbdb_pause_s = adsbdb_pause_s
        self.flightaware_api_key = (flightaware_api_key or "").strip()
        self.usage = usage
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def __repr__(self) -> str:
        state = "set" if self.flightaware_api_key else "unset"
        return f"RouteLookupClient(flightaware={state})"

    def lookup_many(self, planes: Sequence[Dict[str, Any]]) -> Dict[str, RouteInfo]:
        pending: List[Dict[str, Any]] = []
        results: Dict[str, RouteInfo] = {}
        seen = set()
        for plane in planes:
            callsign = normalize_callsign(str(plane.get("callsign") or ""))
            if not callsign or callsign in seen:
                continue
            seen.add(callsign)
            cached = self.cache.get(callsign)
            if cached is not None:
                results[callsign] = cached
                continue
            pending.append(
                {
                    "callsign": callsign,
                    "lat": plane.get("lat"),
                    "lng": plane.get("lng") if plane.get("lng") is not None else plane.get("lon"),
                }
            )
        still_pending: List[Dict[str, Any]] = []
        if self.flightaware_api_key:
            for plane in pending:
                route = self._lookup_flightaware(plane["callsign"])
                if route is not None and route.resolved:
                    self.cache.put(route)
                    results[plane["callsign"]] = route
                else:
                    still_pending.append(plane)
        else:
            still_pending = pending
        if still_pending:
            resolved = self._lookup_adsblol(still_pending)
            unresolved = []
            for plane in still_pending:
                callsign = plane["callsign"]
                route = apply_geographic_filter(resolved.get(callsign), plane.get("lat"), plane.get("lng"))
                if route is not None and route.resolved:
                    self.cache.put(route)
                    results[callsign] = route
                else:
                    unresolved.append(plane)
            for plane in unresolved:
                route = apply_geographic_filter(
                    self._lookup_adsbdb(plane["callsign"]),
                    plane.get("lat"),
                    plane.get("lng"),
                )
                if route is None or not route.resolved:
                    route = miss_route(plane["callsign"], source="none")
                self.cache.put(route)
                results[plane["callsign"]] = route
                if self.adsbdb_pause_s:
                    time.sleep(self.adsbdb_pause_s)
        return results

    def lookup_one(self, plane: Dict[str, Any]) -> Optional[RouteInfo]:
        found = self.lookup_many([plane])
        callsign = normalize_callsign(str(plane.get("callsign") or ""))
        return found.get(callsign)

    def _lookup_flightaware(self, callsign: str) -> Optional[RouteInfo]:
        key = self.flightaware_api_key
        if not key:
            return None
        url = FLIGHTAWARE_FLIGHTS_URL.format(callsign=quote(callsign, safe=""))
        if self.usage is not None:
            self.usage.increment()
        try:
            response = self.session.get(
                url,
                params={"max_pages": 1},
                timeout=self.timeout,
                headers={"Accept": "application/json", "x-apikey": key},
            )
        except requests.RequestException:
            return None
        if response.status_code >= 400:
            return None
        try:
            payload = response.json()
        except ValueError:
            return None
        return parse_flightaware_payload(payload, callsign, now=self._clock())

    def _lookup_adsblol(self, planes: Sequence[Dict[str, Any]]) -> Dict[str, RouteInfo]:
        payload = {
            "planes": [
                {
                    "callsign": plane["callsign"],
                    "lat": plane.get("lat") if plane.get("lat") is not None else 0.0,
                    "lng": plane.get("lng") if plane.get("lng") is not None else 0.0,
                }
                for plane in planes
            ]
        }
        try:
            response = self.session.post(
                ADSBLOL_ROUTESET_URL,
                json=payload,
                timeout=self.timeout,
                headers={"Accept": "application/json", "Content-Type": "application/json"},
            )
        except requests.RequestException:
            return {}
        if response.status_code >= 400 or not (response.content or b"").strip():
            return {}
        try:
            data = response.json()
        except ValueError:
            return {}
        return parse_adsblol_routeset(data)

    def _lookup_adsbdb(self, callsign: str) -> Optional[RouteInfo]:
        url = ADSBDB_CALLSIGN_URL.format(callsign=callsign)
        try:
            response = self.session.get(url, timeout=self.timeout)
        except requests.RequestException:
            return None
        if response.status_code == 404:
            return miss_route(callsign, source="adsbdb")
        if response.status_code >= 400:
            return None
        try:
            payload = response.json()
        except ValueError:
            return None
        return parse_adsbdb_payload(payload, callsign)


class RouteLookupWorker:
    """Background route lookups that never block the Tkinter UI thread."""

    def __init__(self, client: Optional[RouteLookupClient] = None) -> None:
        self.client = client or RouteLookupClient()
        self.results: "queue.Queue[Dict[str, RouteInfo]]" = queue.Queue()
        self._requests: "queue.Queue[Optional[List[Dict[str, Any]]]]" = queue.Queue()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._pending_keys = set()
        self._lock = threading.Lock()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="route-lookup", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._requests.put(None)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def request(self, planes: Sequence[Dict[str, Any]]) -> None:
        todo: List[Dict[str, Any]] = []
        with self._lock:
            for plane in planes:
                callsign = normalize_callsign(str(plane.get("callsign") or ""))
                if not callsign or callsign in self._pending_keys:
                    continue
                if not self.client.cache.needs_lookup(callsign):
                    continue
                self._pending_keys.add(callsign)
                todo.append(
                    {
                        "callsign": callsign,
                        "lat": plane.get("lat"),
                        "lng": plane.get("lng") if plane.get("lng") is not None else plane.get("lon"),
                    }
                )
        if todo:
            self._requests.put(todo)

    def poll_result(self) -> Optional[Dict[str, RouteInfo]]:
        try:
            return self.results.get_nowait()
        except queue.Empty:
            return None

    def cached(self, callsign: str) -> Optional[RouteInfo]:
        return self.client.cache.get(callsign)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                batch = self._requests.get(timeout=0.25)
            except queue.Empty:
                continue
            if batch is None:
                break
            try:
                found = self.client.lookup_many(batch)
                self.results.put(found)
            finally:
                with self._lock:
                    for plane in batch:
                        self._pending_keys.discard(plane["callsign"])

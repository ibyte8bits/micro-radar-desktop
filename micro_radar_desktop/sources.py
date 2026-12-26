"""Flight data sources: OpenSky, adsb.lol, airplanes.live, demo, and fallback."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import requests

from .auth import TokenManager, load_credentials_file
from .demo import DemoFeed
from .geo import bbox_for_radius, haversine_nm
from .models import Aircraft, FetchResult
from .parse import parse_adsb_payload, parse_opensky_payload

USER_AGENT = "micro-radar-desktop/1.0 (desktop flight tracker)"
OPENSKY_STATES_URL = "https://opensky-network.org/api/states/all"
ADSB_LOL_URL = "https://api.adsb.lol/v2/lat/{lat:.4f}/lon/{lon:.4f}/dist/{radius:.0f}"
AIRPLANES_LIVE_URL = "https://api.airplanes.live/v2/point/{lat:.4f}/{lon:.4f}/{radius:.0f}"


class FlightDataClient:
    """Fetches nearby aircraft from the configured source with fallbacks."""

    def __init__(
        self,
        session: Optional[requests.Session] = None,
        timeout: float = 15.0,
    ) -> None:
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", USER_AGENT)
        self.timeout = timeout
        self.token_manager = TokenManager(session=self.session)
        self.demo = DemoFeed()
        self._credentials_path = ""
        self._opensky_backoff_until = 0.0

    def configure_home(self, lat: float, lon: float) -> None:
        self.demo = DemoFeed(lat, lon)

    def configure_credentials(self, path: str) -> str:
        """Load credentials if a path is given. Returns a status notice."""
        self._credentials_path = path or ""
        self.token_manager = TokenManager(session=self.session)
        if not path:
            return ""
        try:
            creds = load_credentials_file(path)
        except Exception as exc:
            return str(exc)
        self.token_manager = TokenManager(
            creds["client_id"], creds["client_secret"], session=self.session
        )
        return "OpenSky credentials loaded"

    def fetch(
        self,
        lat: float,
        lon: float,
        radius_nm: float,
        source: str,
        demo: bool = False,
    ) -> FetchResult:
        source = (source or "auto").strip().lower()
        if demo or source == "demo":
            now = time.time()
            aircraft = self._filter_radius(self.demo.snapshot(now), lat, lon, radius_nm)
            return FetchResult(aircraft, "demo", now, notice="Demo traffic around home")

        if source == "opensky":
            result = self._fetch_opensky(lat, lon, radius_nm)
            if result.error and not result.aircraft:
                fallback = self._fetch_adsb_chain(lat, lon, radius_nm)
                if fallback.aircraft or not fallback.error:
                    fallback.notice = (
                        (result.notice or result.error)
                        + " · fell back to "
                        + fallback.source
                    )
                    fallback.rate_limited = result.rate_limited
                    return fallback
            return result

        if source == "adsb.lol":
            return self._fetch_adsb_lol(lat, lon, radius_nm)
        if source == "airplanes.live":
            return self._fetch_airplanes_live(lat, lon, radius_nm)

        # auto
        if self.token_manager.configured and time.time() >= self._opensky_backoff_until:
            result = self._fetch_opensky(lat, lon, radius_nm)
            if result.aircraft or (not result.error and not result.rate_limited):
                return result
            fallback = self._fetch_adsb_chain(lat, lon, radius_nm)
            fallback.notice = (
                (result.notice or result.error or "OpenSky unavailable")
                + " · using "
                + fallback.source
            )
            fallback.rate_limited = result.rate_limited
            return fallback

        if time.time() < self._opensky_backoff_until:
            fallback = self._fetch_adsb_chain(lat, lon, radius_nm)
            fallback.notice = "OpenSky cooling down · using " + fallback.source
            fallback.rate_limited = True
            return fallback

        # No credentials: try anonymous OpenSky once, then ADS-B.
        result = self._fetch_opensky(lat, lon, radius_nm)
        if result.aircraft and not result.rate_limited:
            return result
        fallback = self._fetch_adsb_chain(lat, lon, radius_nm)
        if result.rate_limited:
            fallback.notice = "OpenSky anonymous rate limit · using " + fallback.source
            fallback.rate_limited = True
        elif result.error:
            fallback.notice = "OpenSky unavailable · using " + fallback.source
        else:
            fallback.notice = fallback.notice or "Using free ADS-B feed"
        return fallback

    def _filter_radius(
        self, aircraft: List[Aircraft], lat: float, lon: float, radius_nm: float
    ) -> List[Aircraft]:
        kept: List[Aircraft] = []
        limit = radius_nm * 1.02
        for item in aircraft:
            if not item.has_position:
                continue
            dist = haversine_nm(lat, lon, item.latitude, item.longitude)  # type: ignore[arg-type]
            if dist <= limit:
                kept.append(item)
        return kept

    def _request_json(
        self, url: str, params: Optional[Dict[str, Any]] = None, headers: Optional[Dict[str, str]] = None
    ) -> tuple:
        response = self.session.get(
            url, params=params, headers=headers, timeout=self.timeout
        )
        retry_after = None
        raw_retry = response.headers.get("X-Rate-Limit-Retry-After-Seconds") or response.headers.get(
            "Retry-After"
        )
        if raw_retry:
            try:
                retry_after = float(raw_retry)
            except ValueError:
                retry_after = None
        remaining = response.headers.get("X-Rate-Limit-Remaining")
        return response, retry_after, remaining

    def _fetch_opensky(self, lat: float, lon: float, radius_nm: float) -> FetchResult:
        now = time.time()
        lamin, lomin, lamax, lomax = bbox_for_radius(lat, lon, radius_nm)
        params = {
            "lamin": f"{lamin:.4f}",
            "lomin": f"{lomin:.4f}",
            "lamax": f"{lamax:.4f}",
            "lomax": f"{lomax:.4f}",
            "extended": 1,
        }
        headers: Dict[str, str] = {}
        authenticated = False
        try:
            if self.token_manager.configured:
                headers = self.token_manager.headers()
                authenticated = bool(headers)
            response, retry_after, remaining = self._request_json(
                OPENSKY_STATES_URL, params=params, headers=headers
            )
        except requests.RequestException as exc:
            return FetchResult(
                [],
                "opensky",
                now,
                error=f"OpenSky request failed: {exc.__class__.__name__}",
                authenticated=authenticated,
            )
        except RuntimeError as exc:
            return FetchResult(
                [],
                "opensky",
                now,
                error=str(exc),
                authenticated=False,
            )

        if response.status_code == 401 and self.token_manager.configured:
            self.token_manager.clear()
            try:
                headers = self.token_manager.headers()
                response, retry_after, remaining = self._request_json(
                    OPENSKY_STATES_URL, params=params, headers=headers
                )
                authenticated = bool(headers)
            except Exception:
                return FetchResult(
                    [],
                    "opensky",
                    now,
                    error="OpenSky authentication failed",
                    authenticated=False,
                )

        if response.status_code == 429:
            wait = retry_after or 60.0
            self._opensky_backoff_until = time.time() + wait
            return FetchResult(
                [],
                "opensky",
                now,
                error="OpenSky rate limited",
                notice=f"OpenSky rate limited, retry in {int(wait)}s",
                rate_limited=True,
                retry_after_s=wait,
                authenticated=authenticated,
            )

        if response.status_code >= 400:
            return FetchResult(
                [],
                "opensky",
                now,
                error=f"OpenSky HTTP {response.status_code}",
                authenticated=authenticated,
            )

        try:
            payload = response.json()
        except ValueError:
            return FetchResult(
                [],
                "opensky",
                now,
                error="OpenSky returned invalid JSON",
                authenticated=authenticated,
            )

        aircraft = self._filter_radius(parse_opensky_payload(payload), lat, lon, radius_nm)
        notice = ""
        if remaining is not None:
            notice = f"OpenSky credits left: {remaining}"
        return FetchResult(
            aircraft,
            "opensky",
            time.time(),
            notice=notice,
            authenticated=authenticated,
        )

    def _fetch_adsb_chain(self, lat: float, lon: float, radius_nm: float) -> FetchResult:
        primary = self._fetch_adsb_lol(lat, lon, radius_nm)
        if primary.aircraft or not primary.error:
            return primary
        secondary = self._fetch_airplanes_live(lat, lon, radius_nm)
        if secondary.aircraft or not secondary.error:
            secondary.notice = (primary.error + " · using airplanes.live").strip(" ·")
            return secondary
        primary.error = f"{primary.error}; {secondary.error}"
        return primary

    def _fetch_adsb_lol(self, lat: float, lon: float, radius_nm: float) -> FetchResult:
        radius = max(1.0, min(250.0, radius_nm))
        url = ADSB_LOL_URL.format(lat=lat, lon=lon, radius=radius)
        return self._fetch_adsb(url, "adsb.lol", lat, lon, radius_nm)

    def _fetch_airplanes_live(self, lat: float, lon: float, radius_nm: float) -> FetchResult:
        radius = max(1.0, min(250.0, radius_nm))
        url = AIRPLANES_LIVE_URL.format(lat=lat, lon=lon, radius=radius)
        return self._fetch_adsb(url, "airplanes.live", lat, lon, radius_nm)

    def _fetch_adsb(
        self, url: str, source: str, lat: float, lon: float, radius_nm: float
    ) -> FetchResult:
        now = time.time()
        try:
            response, retry_after, _remaining = self._request_json(url)
        except requests.RequestException as exc:
            return FetchResult(
                [],
                source,
                now,
                error=f"{source} request failed: {exc.__class__.__name__}",
            )
        if response.status_code == 429:
            wait = retry_after or 15.0
            return FetchResult(
                [],
                source,
                now,
                error=f"{source} rate limited",
                notice=f"{source} rate limited, retry in {int(wait)}s",
                rate_limited=True,
                retry_after_s=wait,
            )
        if response.status_code >= 400:
            detail = ""
            try:
                payload = response.json()
                if isinstance(payload, dict) and payload.get("message"):
                    detail = f": {payload['message']}"
            except ValueError:
                detail = ""
            return FetchResult(
                [],
                source,
                now,
                error=f"{source} HTTP {response.status_code}{detail}",
            )
        try:
            payload = response.json()
        except ValueError:
            return FetchResult([], source, now, error=f"{source} returned invalid JSON")
        aircraft = self._filter_radius(parse_adsb_payload(payload), lat, lon, radius_nm)
        return FetchResult(aircraft, source, time.time())

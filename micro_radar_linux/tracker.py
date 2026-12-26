"""Background polling loop that never blocks the Tkinter UI thread."""

from __future__ import annotations

import queue
import threading
import time
from typing import Any, Dict, Optional

from .config import DEFAULT_HOME_LAT, DEFAULT_HOME_LON
from .models import FetchResult
from .sources import FlightDataClient


class FlightTracker:
    def __init__(self, client: Optional[FlightDataClient] = None) -> None:
        self.client = client or FlightDataClient()
        self.results: "queue.Queue[FetchResult]" = queue.Queue()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._pause = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._settings: Dict[str, Any] = {}
        self._force = False

    def start(self, settings: Dict[str, Any]) -> None:
        self.update_settings(settings)
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="flight-poller", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def pause(self) -> None:
        self._pause.set()

    def resume(self) -> None:
        self._pause.clear()
        self._wake.set()

    @property
    def paused(self) -> bool:
        return self._pause.is_set()

    def update_settings(self, settings: Dict[str, Any]) -> None:
        with self._lock:
            self._settings = dict(settings)
        creds = str(settings.get("credentials") or "")
        self.client.configure_credentials(creds)
        self.client.configure_home(float(settings["lat"]), float(settings["lon"]))
        self._wake.set()

    def request_refresh(self) -> None:
        with self._lock:
            self._force = True
        self._wake.set()

    def poll_result(self) -> Optional[FetchResult]:
        try:
            return self.results.get_nowait()
        except queue.Empty:
            return None

    def _snapshot_settings(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._settings)

    def _run(self) -> None:
        next_due = 0.0
        while not self._stop.is_set():
            settings = self._snapshot_settings()
            interval = float(settings.get("interval") or 10.0)
            now = time.time()
            with self._lock:
                force = self._force
                self._force = False
            if self._pause.is_set() and not force:
                self._wake.wait(timeout=0.25)
                self._wake.clear()
                continue
            if force or now >= next_due:
                result = self.client.fetch(
                    lat=float(settings.get("lat", DEFAULT_HOME_LAT)),
                    lon=float(settings.get("lon", DEFAULT_HOME_LON)),
                    radius_nm=float(settings.get("radius_nm", 25.0)),
                    source=str(settings.get("source", "auto")),
                    demo=bool(settings.get("demo")),
                )
                self.results.put(result)
                delay = interval
                if result.retry_after_s:
                    delay = max(interval, float(result.retry_after_s))
                next_due = time.time() + delay
            wait_for = max(0.1, min(0.5, next_due - time.time()))
            self._wake.wait(timeout=wait_for)
            self._wake.clear()

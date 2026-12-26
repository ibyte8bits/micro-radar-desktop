"""Monthly FlightAware lookup counter persisted in the user config directory."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Optional

from .config import config_dir

FLIGHTAWARE_MONTHLY_LIMIT = 1000


def usage_path() -> Path:
    return config_dir() / "usage.json"


class UsageCounter:
    def __init__(
        self,
        path: Optional[Path] = None,
        clock: Optional[Callable[[], datetime]] = None,
    ) -> None:
        self.path = Path(path) if path is not None else usage_path()
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def month_key(self) -> str:
        return self._clock().strftime("%Y-%m")

    def _read(self) -> Dict[str, int]:
        if not self.path.is_file():
            return {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(raw, dict):
            return {}
        counts: Dict[str, int] = {}
        for key, value in raw.items():
            try:
                counts[str(key)] = int(value)
            except (TypeError, ValueError):
                continue
        return counts

    def _write(self, counts: Dict[str, int]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(counts, indent=2) + "\n", encoding="utf-8")
        tmp_path.replace(self.path)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def current(self) -> int:
        return int(self._read().get(self.month_key(), 0))

    def increment(self) -> int:
        counts = self._read()
        key = self.month_key()
        counts[key] = int(counts.get(key, 0)) + 1
        self._write(counts)
        return counts[key]

    def summary(self) -> str:
        return f"FlightAware lookups this month: {self.current()} / {FLIGHTAWARE_MONTHLY_LIMIT}"

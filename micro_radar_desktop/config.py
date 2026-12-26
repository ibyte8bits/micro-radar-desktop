"""Configuration defaults, persistence, and CLI merging."""

from __future__ import annotations

import argparse
import json
import os
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, Optional

from .units import AVIATION, METRIC, display_range_to_nm, normalize_units

APP_DIR_NAME = "micro-radar-desktop"
LEGACY_APP_DIR_NAME = "micro-radar-linux"
# Public default: Portland International Airport (PDX / KPDX).
DEFAULT_HOME_LAT = 45.5898
DEFAULT_HOME_LON = -122.5951
DEFAULT_HOME_ALT_M = 9.0
DEFAULT_RADIUS_NM = 25.0
DEFAULT_INTERVAL_S = 10.0
DEFAULT_SOURCE = "auto"

VALID_SOURCES = (
    "auto",
    "opensky",
    "adsb.lol",
    "airplanes.live",
    "demo",
)

DEFAULTS: Dict[str, Any] = {
    "lat": DEFAULT_HOME_LAT,
    "lon": DEFAULT_HOME_LON,
    "alt_m": DEFAULT_HOME_ALT_M,
    "radius_nm": DEFAULT_RADIUS_NM,
    "source": DEFAULT_SOURCE,
    "credentials": "",
    "units": AVIATION,
    "interval": DEFAULT_INTERVAL_S,
    "fullscreen": False,
    "demo": False,
    "sweep": True,
    "labels": True,
    "trails": True,
    "show_ground": False,
    "flightaware_api_key": "",
}


def _is_windows() -> bool:
    return os.name == "nt" or sys.platform == "win32"


def _platform_config_root() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg).expanduser()
    if _is_windows():
        appdata = str(os.environ.get("APPDATA") or "").strip()
        if appdata:
            return Path(appdata)
        return Path.home() / "AppData" / "Roaming"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    return Path.home() / ".config"


def config_dir() -> Path:
    root = _platform_config_root()
    preferred = root / APP_DIR_NAME
    if not preferred.exists():
        legacy = root / LEGACY_APP_DIR_NAME
        if legacy.exists():
            return legacy
    return preferred


def restrict_owner_permissions(path: Path) -> None:
    """Apply owner-only mode on POSIX. Windows keeps user-profile ACLs."""
    if os.name != "posix":
        return
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def config_path() -> Path:
    return config_dir() / "config.json"


def default_credentials_path() -> Path:
    return config_dir() / "credentials.json"


def _coerce_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return default


def _coerce_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def sanitize_config(raw: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    data = deepcopy(DEFAULTS)
    if raw:
        for key in DEFAULTS:
            if key in raw and raw[key] is not None:
                data[key] = raw[key]
    data["lat"] = min(90.0, max(-90.0, _coerce_float(data["lat"], DEFAULT_HOME_LAT)))
    data["lon"] = (( _coerce_float(data["lon"], DEFAULT_HOME_LON) + 180.0) % 360.0) - 180.0
    data["alt_m"] = _coerce_float(data["alt_m"], DEFAULT_HOME_ALT_M)
    data["radius_nm"] = min(250.0, max(1.0, _coerce_float(data["radius_nm"], DEFAULT_RADIUS_NM)))
    source = str(data.get("source") or DEFAULT_SOURCE).strip().lower()
    data["source"] = source if source in VALID_SOURCES else DEFAULT_SOURCE
    data["credentials"] = str(data.get("credentials") or "").strip()
    data["units"] = normalize_units(str(data.get("units") or AVIATION))
    data["interval"] = min(300.0, max(2.0, _coerce_float(data["interval"], DEFAULT_INTERVAL_S)))
    data["fullscreen"] = _coerce_bool(data.get("fullscreen"), False)
    data["demo"] = _coerce_bool(data.get("demo"), False)
    data["sweep"] = _coerce_bool(data.get("sweep"), True)
    data["labels"] = _coerce_bool(data.get("labels"), True)
    data["trails"] = _coerce_bool(data.get("trails"), True)
    data["show_ground"] = _coerce_bool(data.get("show_ground"), False)
    data["flightaware_api_key"] = str(data.get("flightaware_api_key") or "").strip()
    if data["demo"]:
        data["source"] = "demo"
    return data


def load_config_file(path: Optional[Path] = None) -> Dict[str, Any]:
    file_path = Path(path) if path is not None else config_path()
    if not file_path.is_file():
        return sanitize_config()
    try:
        raw = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return sanitize_config()
    if not isinstance(raw, dict):
        return sanitize_config()
    return sanitize_config(raw)


def save_config(config: Dict[str, Any], path: Optional[Path] = None) -> Path:
    file_path = Path(path) if path is not None else config_path()
    file_path.parent.mkdir(parents=True, exist_ok=True)
    clean = sanitize_config(config)
    # OpenSky secrets stay in credentials.json. The optional FlightAware key is
    # stored here with mode 0600 and is never logged.
    payload = {
        "lat": clean["lat"],
        "lon": clean["lon"],
        "alt_m": clean["alt_m"],
        "radius_nm": clean["radius_nm"],
        "source": "demo" if clean["demo"] else clean["source"],
        "credentials": clean["credentials"],
        "units": clean["units"],
        "interval": clean["interval"],
        "fullscreen": clean["fullscreen"],
        "sweep": clean["sweep"],
        "labels": clean["labels"],
        "trails": clean["trails"],
        "show_ground": clean["show_ground"],
        "flightaware_api_key": clean["flightaware_api_key"],
    }
    tmp_path = file_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(file_path)
    restrict_owner_permissions(file_path)
    return file_path


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="micro-radar",
        description=(
            "Desktop flight tracker inspired by the HackerBox 131 "
            "micro-radar-CYD project."
        ),
    )
    parser.add_argument("--lat", type=float, help="Home latitude in decimal degrees")
    parser.add_argument("--lon", type=float, help="Home longitude in decimal degrees")
    parser.add_argument(
        "--radius",
        type=float,
        help="Radar range in NM (aviation units) or km (metric units)",
    )
    parser.add_argument(
        "--source",
        choices=VALID_SOURCES,
        help="Data source: auto, opensky, adsb.lol, airplanes.live, demo",
    )
    parser.add_argument(
        "--credentials",
        help="Path to OpenSky credentials.json (clientId / clientSecret)",
    )
    parser.add_argument(
        "--units",
        choices=(AVIATION, METRIC, "imperial"),
        help="aviation (ft/kt/NM) or metric (m/km/h/km)",
    )
    parser.add_argument("--interval", type=float, help="Poll interval in seconds")
    parser.add_argument("--fullscreen", action="store_true", help="Start fullscreen")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Simulate flights around Portland, OR (offline)",
    )
    parser.add_argument(
        "--config",
        help=(
            "Alternate config file path (default: ~/.config/micro-radar-desktop/config.json "
            "on Linux, %%APPDATA%%\\micro-radar-desktop\\config.json on Windows, "
            "~/Library/Application Support/micro-radar-desktop/config.json on macOS)"
        ),
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Do not write CLI overrides back to the config file",
    )
    parser.add_argument(
        "--flightaware-key",
        help="Optional FlightAware AeroAPI key (never logged)",
    )
    return parser


def resolve_credentials_path(config: Dict[str, Any]) -> str:
    explicit = str(config.get("credentials") or "").strip()
    if explicit:
        return str(Path(explicit).expanduser())
    default = default_credentials_path()
    if default.is_file():
        return str(default)
    cwd = Path.cwd() / "credentials.json"
    if cwd.is_file():
        return str(cwd)
    return ""


def merge_cli(config: Dict[str, Any], args: argparse.Namespace) -> Dict[str, Any]:
    merged = dict(config)
    if args.lat is not None:
        merged["lat"] = args.lat
    if args.lon is not None:
        merged["lon"] = args.lon
    if args.units is not None:
        merged["units"] = METRIC if args.units == METRIC else AVIATION
    if args.radius is not None:
        merged["radius_nm"] = display_range_to_nm(args.radius, merged.get("units", AVIATION))
    if args.source is not None:
        merged["source"] = args.source
        merged["demo"] = args.source == "demo"
    if args.credentials is not None:
        merged["credentials"] = args.credentials
    if args.interval is not None:
        merged["interval"] = args.interval
    if args.fullscreen:
        merged["fullscreen"] = True
    if args.demo:
        merged["demo"] = True
        merged["source"] = "demo"
    if getattr(args, "flightaware_key", None) is not None:
        merged["flightaware_api_key"] = args.flightaware_key
    return sanitize_config(merged)


def load_runtime_config(argv: Optional[list] = None) -> Dict[str, Any]:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    path = Path(args.config).expanduser() if args.config else config_path()
    config = load_config_file(path)
    config = merge_cli(config, args)
    if args.flightaware_key is None:
        env_key = str(os.environ.get("FLIGHTAWARE_API_KEY") or "").strip()
        if env_key:
            config["flightaware_api_key"] = env_key
    config = sanitize_config(config)
    config["_config_path"] = str(path)
    config["_save"] = not args.no_save
    config["credentials"] = resolve_credentials_path(config) or config.get("credentials", "")
    return config

# Micro Radar Desktop

Micro Radar Desktop is a lightweight native desktop ADS-B flight radar
scope for Linux, Windows, and macOS, written in Python and Tkinter. It
draws a classic radar display on a normal monitor or a Raspberry Pi
screen, with altitude color-coded aircraft, a rotating sweep, and a
nearby-traffic table. No SDR dongle is required: live positions come
from public ADS-B network APIs.

The GitHub repository is
[`ibyte8bits/micro-radar-desktop`](https://github.com/ibyte8bits/micro-radar-desktop).
The Python package is `micro_radar_desktop`. Launch commands stay
`micro_radar.py` and `micro-radar`. An existing `micro-radar-linux`
config folder is still picked up automatically.

Select a flight on the scope or in the table to look up origin and
destination airports. Lookups use free route sources by default. An optional
FlightAware AeroAPI key can be added for live route data.

Copyright (C) 2026 Ken Stephens

## Features

- Native Tkinter radar scope with range rings, sweep, trails, and labels
- Altitude color-coded aircraft icons
- Nearby-aircraft table: Callsign, Orig, Dest, Alt, Speed, and Hdg
- Origin/destination lookup when you select a flight
- Live ADS-B from `adsb.lol`, with OpenSky and `airplanes.live` as other sources
- Offline demo mode with simulated Portland-area traffic
- Aviation or metric units, fullscreen, and saved user settings

## Requirements

- Python 3.10–3.14
- No SDR hardware

### Linux

- `tkinter` and `requests` (install distro packages such as `python3-tk` and
  `python3-requests` if they are missing)
- No extra pip packages

### Windows

- Python 3.10+ from [python.org](https://www.python.org/downloads/) includes
  Tkinter
- Install `requests` with `pip install requests`

### macOS

- Python 3.10+ from [python.org](https://www.python.org/downloads/) (includes
  Tkinter) or Homebrew (`brew install python-tk`)
- Install `requests` with `pip3 install requests`

## Install

### Linux

```bash
./install.sh            # installs ~/.local/bin/micro-radar
./install.sh --desktop  # also adds a desktop launcher
micro-radar --demo
```

### Windows

No installer is required. From the repository folder:

```bat
pip install requests
```

### macOS

No installer is required. From the repository folder:

```bash
pip3 install requests
chmod +x micro-radar.command
```

## Run

### Linux

```bash
python3 micro_radar.py --demo
python3 micro_radar.py                  # live traffic around the configured home
python3 micro_radar.py --lat 47.4502 --lon -122.3088
python3 micro_radar.py --credentials ~/.config/micro-radar-desktop/credentials.json
```

### Windows

```bat
python micro_radar.py --demo
pythonw micro_radar.py
```

You can also double-click `micro-radar.bat`. The launcher prefers `pyw` /
`pythonw` so the console window stays hidden, falls back to `py` / `python`,
and passes through extra arguments such as `micro-radar.bat --demo`.

### macOS

```bash
python3 micro_radar.py --demo
python3 micro_radar.py
```

You can also double-click `micro-radar.command` in Finder, or run
`./micro-radar.command --demo` from Terminal.

The default home is Portland International Airport (PDX: `45.5898, -122.5951`,
9 m). Settings persist in:

- Linux: `~/.config/micro-radar-desktop/config.json`
- Windows: `%APPDATA%\micro-radar-desktop\config.json`
- macOS: `~/Library/Application Support/micro-radar-desktop/config.json`

If the new folder does not exist yet, an existing `micro-radar-linux`
config folder is still picked up automatically so saved home coordinates,
API keys, and the usage counter stay in place.

Override the home point with `--lat` / `--lon`, or edit the coordinates in
Settings.

### CLI

| Flag | Meaning |
| --- | --- |
| `--lat` / `--lon` | Home coordinates |
| `--radius` | Range in NM, or km when `--units metric` |
| `--source` | `auto`, `opensky`, `adsb.lol`, `airplanes.live`, `demo` |
| `--credentials` | OpenSky `credentials.json` (`clientId` / `clientSecret`) |
| `--units` | `aviation` (default: ft/kt/NM) or `metric` (m/km/h/km) |
| `--interval` | Poll seconds |
| `--fullscreen` | Start fullscreen (`F11` toggles) |
| `--demo` | Simulated Portland traffic, works offline |
| `--flightaware-key` | Optional FlightAware AeroAPI key (or `FLIGHTAWARE_API_KEY`) |

`Space` pauses polling. Click a plane on the radar or in the table to inspect
callsign, ICAO24, altitude, speed, heading, squawk, and 3-letter origin /
destination airports.

## Configure your location and API keys

On first launch the scope is centered on PDX. Set your own home coordinates
in either of these ways:

1. Pass `--lat` and `--lon` on the command line.
2. Open Settings in the app and save latitude, longitude, and altitude.
3. Edit the platform config file:
   - Linux: `~/.config/micro-radar-desktop/config.json`
   - Windows: `%APPDATA%\micro-radar-desktop\config.json`
   - macOS: `~/Library/Application Support/micro-radar-desktop/config.json`

Optional credentials:

- **OpenSky Network** — download `credentials.json` from your OpenSky account
  and pass `--credentials`, or place the file in the platform config directory
  (`~/.config/micro-radar-desktop/` on Linux,
  `%APPDATA%\micro-radar-desktop\` on Windows,
  `~/Library/Application Support/micro-radar-desktop/` on macOS). A template is
  in `credentials.json.example`. Secrets are read from that file and never
  logged.
- **FlightAware AeroAPI** — save a key in Settings, pass `--flightaware-key`,
  or set `FLIGHTAWARE_API_KEY`. On Linux and macOS the key is stored with
  mode `0600`. On Windows the file uses standard user-profile permissions.
  The key is never logged. Monthly AeroAPI lookups are counted in
  `usage.json` in the same config directory.

## Data sources

1. **adsb.lol** — free point-radius ADS-B feed, used automatically when no
   OpenSky credentials are configured or OpenSky rate-limits the request.
2. **OpenSky Network** — optional OAuth2 client-credentials flow. Download
   `credentials.json` from your OpenSky account page.
3. **airplanes.live** — same ADS-B v2 point-radius format, selectable as a
   source or used as a second fallback. Some deployments now require an API key.
4. **Demo** — realistic simulated arrivals, departures, overflights, and local
   traffic around Portland, with 3-letter airport routes such as PDX, SEA, and SFO.

Live origin and destination airports are looked up only when you select a
flight in the table or on the radar. Results are cached for 30 minutes (5
minutes for misses) so re-selecting the same callsign does not re-query.

If a FlightAware AeroAPI key is configured, the tracker queries
`GET https://aeroapi.flightaware.com/aeroapi/flights/{callsign}?max_pages=1`.

Without a key, or if FlightAware fails, routes come from `api.adsb.lol`
routeset with `api.adsbdb.com` as a fallback. Free-source routes are kept only
when the aircraft is geographically plausible for that origin-destination
corridor; otherwise Orig/Dest stay `---`.

Select a flight and use **Open in FlightAware** to open the live FlightAware
page for that callsign.

## Tests

```bash
python3 -m unittest discover -s tests -v
pytest tests -v
```

## Android

Micro Radar Android is a native Kotlin app in [`android/`](android/). Tkinter
does not run on Android, so this is a separate Jetpack Compose client that
reuses the same radar behaviour, ADS-B parsers, unit conversions, demo
traffic, OpenSky OAuth2 flow, and route-lookup plausibility rules as the
desktop app.

Jetpack Compose was chosen so the radar scope, nearby-aircraft list, and
settings can share one dark UI toolkit, draw the sweep and aircraft icons on
a Compose `Canvas`, and adapt cleanly to portrait phones and landscape
tablets.

The Android app defaults to a 20 NM range, aviation units, a 10 s poll
interval, and PDX (`45.5898, -122.5951`, 9 m) when GPS is unavailable or
denied. Ground traffic is hidden until you enable it in Settings.

### Requirements

- Android Studio Ladybug or newer, or a command-line Android SDK
- JDK 17 or 21
- A phone or tablet running Android 8.0 (API 26) or newer

### Build the debug APK

```bash
cd android
./gradlew assembleDebug
./gradlew test
```

The debug APK is written to
`android/app/build/outputs/apk/debug/app-debug.apk`.

### Install by sideloading

1. Copy `app-debug.apk` to the device.
2. On the phone, allow installs from the file manager or browser you use
   (Settings → Apps → Special access → Install unknown apps).
3. Open the APK and confirm the install.
4. From a computer with USB debugging enabled:

```bash
adb install -r android/app/build/outputs/apk/debug/app-debug.apk
```

To start in offline demo mode:

```bash
adb shell am start -n org.ibyte8bits.microradar/.MainActivity --ez demo true
```

### Permissions

- **Internet** — live ADS-B and route lookups
- **Location** (fine and coarse) — optional phone GPS for the radar home
  point. If you deny location, the scope stays on the public PDX default
  until you enter manual coordinates in Settings.

Location is used only on the device to centre the radar. It is not uploaded
except as the latitude/longitude of the ADS-B query you already requested.

### OpenSky credentials

OpenSky OAuth2 client credentials can be entered in Settings (client ID and
secret) or imported from the official `credentials.json` download
(`clientId` / `clientSecret`). Secrets are stored with Android
EncryptedSharedPreferences and are never written to logs.

Without credentials, auto mode tries anonymous OpenSky and then falls back
to `adsb.lol` and `airplanes.live`, matching the desktop client. Rate-limit
responses honour `Retry-After` and the OpenSky backoff window. The bottom
banner shows the active source, last update, aircraft count, home point,
and any fallback notice.

Origin and destination airports are looked up only when you tap a flight.
Free-source routes are kept only when the aircraft is geographically
plausible for that corridor.

### Android tests

```bash
cd android
./gradlew test
```

Unit tests cover OpenSky/ADS-B parsing, unit formatting, radar geometry,
route plausibility, credential parsing, token caching, and demo traffic.

## Attribution

- Inspired by the HackerBox 131 Micro Radar project from
  [HackerBoxes](https://hackerboxes.com). See the
  [HackerBox 0131: Amberjack Instructable](https://www.instructables.com/HackerBox-0131-Amberjack/).
  This repository is a clean-room rewrite: a Python/Tkinter desktop app for
  Linux, Windows, and macOS, plus a native Android client in `android/`.
  Credit for the original micro-radar firmware: Anthony Sturdy.
- Live ADS-B aircraft data from [adsb.lol](https://adsb.lol), licensed under
  the Open Database License (ODbL).
- Free fallback route data from [adsbdb.com](https://www.adsbdb.com), and
  optional live route lookups via FlightAware AeroAPI.

## License

Micro Radar Desktop is free software: you can redistribute it and/or modify it
under the terms of the **GNU General Public License v3.0** as published by
the Free Software Foundation. See [`LICENSE`](LICENSE).

```
Micro Radar Desktop
Copyright (C) 2026 Ken Stephens

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, version 3 of the License.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <https://www.gnu.org/licenses/>.
```

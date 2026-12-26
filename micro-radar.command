#!/usr/bin/env bash
# Double-click in Finder or run from Terminal to launch Micro Radar on macOS.
set -euo pipefail
cd "$(dirname "$0")"
exec python3 micro_radar.py "$@"

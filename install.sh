#!/usr/bin/env bash
# Install micro-radar for the current user.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${HOME}/.local"
BIN_DIR="${PREFIX}/bin"
SHARE_DIR="${PREFIX}/share/micro-radar-desktop"
APP_DIR="${PREFIX}/share/applications"
DESKTOP=0

usage() {
  cat <<'EOF'
Usage: ./install.sh [--desktop]

Installs the flight tracker to ~/.local/bin/micro-radar.
Pass --desktop to also add a desktop launcher.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --desktop) DESKTOP=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required" >&2
  exit 1
fi

python3 - <<'PY'
import sys
missing = []
try:
    import tkinter  # noqa: F401
except Exception:
    missing.append("tkinter")
try:
    import requests  # noqa: F401
except Exception:
    missing.append("requests")
if missing:
    print("Missing Python modules: " + ", ".join(missing), file=sys.stderr)
    print("Install distro packages such as python3-tk and python3-requests.", file=sys.stderr)
    sys.exit(1)
print("Python", sys.version.split()[0], "with tkinter and requests")
PY

mkdir -p "${BIN_DIR}" "${SHARE_DIR}"
rm -rf "${SHARE_DIR}/micro_radar_desktop"
cp -a "${ROOT}/micro_radar_desktop" "${SHARE_DIR}/"
cp -a "${ROOT}/micro_radar.py" "${SHARE_DIR}/micro_radar.py"
chmod 755 "${SHARE_DIR}/micro_radar.py"
cp -a "${ROOT}/share/micro-radar.svg" "${SHARE_DIR}/micro-radar.svg"
chmod 644 "${SHARE_DIR}/micro-radar.svg"

cat > "${BIN_DIR}/micro-radar" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="${SHARE_DIR}\${PYTHONPATH:+:\${PYTHONPATH}}"
exec python3 "${SHARE_DIR}/micro_radar.py" "\$@"
EOF
chmod 755 "${BIN_DIR}/micro-radar"

if [[ "${DESKTOP}" -eq 1 ]]; then
  ICON_DIR="${PREFIX}/share/icons/hicolor/scalable/apps"
  mkdir -p "${APP_DIR}" "${ICON_DIR}"
  cp -a "${ROOT}/share/micro-radar.svg" "${ICON_DIR}/micro-radar.svg"
  chmod 644 "${ICON_DIR}/micro-radar.svg"
  sed -e "s|^Exec=micro-radar|Exec=${BIN_DIR}/micro-radar|" \
      -e "s|^Icon=micro-radar|Icon=${SHARE_DIR}/micro-radar.svg|" \
    "${ROOT}/share/micro-radar.desktop" > "${APP_DIR}/micro-radar.desktop"
  chmod 644 "${APP_DIR}/micro-radar.desktop"
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${APP_DIR}" >/dev/null 2>&1 || true
  fi
  echo "Installed desktop entry to ${APP_DIR}/micro-radar.desktop"
fi

echo "Installed ${BIN_DIR}/micro-radar"
if [[ ":${PATH}:" != *":${BIN_DIR}:"* ]]; then
  echo "Note: ${BIN_DIR} is not on PATH. Add it or run ${BIN_DIR}/micro-radar"
fi
echo "Try: micro-radar --demo"

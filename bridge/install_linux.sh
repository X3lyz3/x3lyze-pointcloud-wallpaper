#!/usr/bin/env bash
# X3LYZE 4K Point-Cloud Console — One-Click Linux Telemetry & Wallpaper Setup
# Works on Arch, Ubuntu, Debian, Fedora, SteamOS, KDE Plasma Wallpaper Engine Plugin & linux-wallpaperengine
# Zero pip dependencies — uses pure Python 3 stdlib + /proc + /sys + NVML/AMDGPU/Intel DRM.

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
INSTALL_DIR="$HOME/.local/share/x3lyze-telemetry"
SERVICE_DIR="$HOME/.config/systemd/user"
SERVICE_FILE="$SERVICE_DIR/x3lyze-telemetry.service"
CUSTOM_OUT="${1:-}"

echo "============================================================"
echo "  X3LYZE 4K Point-Cloud Console — Linux Setup"
echo "  Auto-detects CPU, GPU (NVIDIA/AMD/Intel), RAM, Net, Drives"
echo "============================================================"
echo

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 is required. Install it via your package manager (e.g. sudo pacman -S python / sudo apt install python3)."
  exit 1
fi

SRC_BRIDGE="$SCRIPT_DIR/telemetry_bridge.py"
if [ ! -f "$SRC_BRIDGE" ] && [ -f "$SCRIPT_DIR/telemetry_bridge.pyw" ]; then
  SRC_BRIDGE="$SCRIPT_DIR/telemetry_bridge.pyw"
fi
if [ ! -f "$SRC_BRIDGE" ]; then
  echo "[ERROR] telemetry_bridge.py not found in $SCRIPT_DIR"
  exit 1
fi

mkdir -p "$INSTALL_DIR"
cp -f "$SRC_BRIDGE" "$INSTALL_DIR/telemetry_bridge.py"
chmod +x "$INSTALL_DIR/telemetry_bridge.py"

# If launched directly inside a wallpaper folder (e.g. Steam Workshop folder), target it directly
if [ -f "$SCRIPT_DIR/index.html" ] && [ -z "$CUSTOM_OUT" ]; then
  CUSTOM_OUT="$SCRIPT_DIR"
fi

# Optionally copy local wallpaper files if user cloned from GitHub
LOCAL_WP="$HOME/.local/share/wallpapers/x3lyze_crimson_ascii"
if [ -f "$REPO_ROOT/wallpaper/index.html" ] && [ -z "$CUSTOM_OUT" ]; then
  mkdir -p "$LOCAL_WP"
  cp -f "$REPO_ROOT/wallpaper/index.html" "$LOCAL_WP/index.html"
  cp -f "$REPO_ROOT/wallpaper/project.json" "$LOCAL_WP/project.json"
  [ -f "$REPO_ROOT/wallpaper/preview.jpg" ] && cp -f "$REPO_ROOT/wallpaper/preview.jpg" "$LOCAL_WP/preview.jpg"
  echo "[OK] Installed local wallpaper copy to: $LOCAL_WP"
fi

echo
echo "[1/2] Detecting your Linux hardware..."
if [ -n "$CUSTOM_OUT" ]; then
  python3 "$INSTALL_DIR/telemetry_bridge.py" --once --out "$CUSTOM_OUT"
  EXEC_LINE="/usr/bin/env python3 \"$INSTALL_DIR/telemetry_bridge.py\" --out \"$CUSTOM_OUT\""
else
  python3 "$INSTALL_DIR/telemetry_bridge.py" --once
  EXEC_LINE="/usr/bin/env python3 \"$INSTALL_DIR/telemetry_bridge.py\""
fi

echo
echo "[2/2] Setting up background autostart service..."
if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  mkdir -p "$SERVICE_DIR"
  cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=X3LYZE 4K Point-Cloud Live Telemetry Bridge
After=graphical-session.target

[Service]
Type=simple
ExecStart=$EXEC_LINE
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload
  systemctl --user enable --now x3lyze-telemetry.service
  echo "[OK] systemd user service 'x3lyze-telemetry.service' enabled & running!"
  echo "     Check status: systemctl --user status x3lyze-telemetry.service"
  echo "     Stop/disable: systemctl --user disable --now x3lyze-telemetry.service"
else
  nohup python3 "$INSTALL_DIR/telemetry_bridge.py" ${CUSTOM_OUT:+--out "$CUSTOM_OUT"} >/dev/null 2>&1 &
  echo "[OK] Telemetry bridge started in background (PID $!)."
fi

TARGET_HINT="${CUSTOM_OUT:-$LOCAL_WP}"
echo
echo "============================================================"
echo "  Done! Open the wallpaper in:"
echo "   • KDE Plasma (wallpaper-engine-kde-plugin)"
echo "   • linux-wallpaperengine / Hidamari / WebView"
echo "   • Or directly in browser: file://$TARGET_HINT/index.html"
echo "============================================================"

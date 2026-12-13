#!/usr/bin/env bash
set -euo pipefail

# NaathFarm — 1-Command Ubuntu/Debian VPS Worker Installer
# Usage:
#   PANEL_URL="https://panel.domainmu.com" NODE_TOKEN="nf_..." NODE_NAME="VPS-1" bash deploy/install_linux_worker.sh

PANEL_URL="${PANEL_URL:-}"
NODE_TOKEN="${NODE_TOKEN:-}"
NODE_NAME="${NODE_NAME:-$(hostname)}"
INSTALL_DIR="${INSTALL_DIR:-/opt/naathfarm}"

if [[ -z "$PANEL_URL" || -z "$NODE_TOKEN" ]]; then
  echo "Usage: PANEL_URL=https://... NODE_TOKEN=nf_... NODE_NAME=VPS-1 bash deploy/install_linux_worker.sh"
  exit 1
fi

echo "[1/4] Preparing Python venv in $INSTALL_DIR..."
mkdir -p "$INSTALL_DIR"
cp -r . "$INSTALL_DIR/"
cd "$INSTALL_DIR"
python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip psutil

echo "[2/4] Writing private .worker.env (chmod 600)..."
cat > "$INSTALL_DIR/.worker.env" <<EOF
PANEL_URL=$PANEL_URL
NODE_TOKEN=$NODE_TOKEN
NODE_NAME=$NODE_NAME
EOF
chmod 600 "$INSTALL_DIR/.worker.env"

echo "[3/4] Checking ultra-low-RAM worker binary..."
if [[ ! -f "$INSTALL_DIR/data/bin/rove" ]]; then
  echo "  -> Building patched ultra-low-RAM Linux binary via rove-slim/build_linux.sh ..."
  bash "$INSTALL_DIR/rove-slim/build_linux.sh" || true
fi

echo "[4/4] Installing & starting systemd service (24/7 auto-restart)..."
sudo cp "$INSTALL_DIR/deploy/naathfarm-worker.service" /etc/systemd/system/naathfarm-worker.service
sudo systemctl daemon-reload
sudo systemctl enable --now naathfarm-worker
sudo systemctl status naathfarm-worker --no-pager -l | head -n 20
echo "Done! Node '$NODE_NAME' is now connected to $PANEL_URL."

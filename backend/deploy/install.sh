#!/usr/bin/env bash
set -euo pipefail

# Ubuntu/Debian VPS installer for LBank Trading Bot
# Usage: sudo bash deploy/install.sh /opt/lbank-bot

APP_DIR="${1:-/opt/lbank-bot}"
SERVICE_USER="${SERVICE_USER:-lbank}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run as root: sudo bash deploy/install.sh"
  exit 1
fi

apt-get update
apt-get install -y "$PYTHON_BIN" "${PYTHON_BIN}-venv" nginx certbot python3-certbot-nginx

id -u "$SERVICE_USER" >/dev/null 2>&1 || useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin "$SERVICE_USER"

mkdir -p "$APP_DIR"
# Expect repo already copied to APP_DIR/backend or sync here
if [[ ! -d "$APP_DIR/backend" ]]; then
  echo "Copy the backend folder to $APP_DIR/backend first, then re-run."
  exit 1
fi

cd "$APP_DIR/backend"
"$PYTHON_BIN" -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Created .env — edit secrets before going live."
fi

chown -R "$SERVICE_USER:$SERVICE_USER" "$APP_DIR"

UNIT_SRC="$(cd "$(dirname "$0")" && pwd)/lbank-bot.service"
sed "s|/opt/lbank-bot|${APP_DIR}|g" "$UNIT_SRC" >/etc/systemd/system/lbank-bot.service

systemctl daemon-reload
systemctl enable lbank-bot
systemctl restart lbank-bot
systemctl --no-pager status lbank-bot || true

echo
echo "Next:"
echo "  1) Edit $APP_DIR/backend/.env"
echo "  2) Install nginx site from deploy/nginx-webhook.conf"
echo "  3) certbot --nginx -d your.domain"
echo "  4) Open firewall for 80/443"

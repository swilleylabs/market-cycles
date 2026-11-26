#!/usr/bin/env bash
# One-time VPS setup (Debian/Ubuntu). Run ON THE VPS from the project folder:
#   sudo ./deploy/vps-setup.sh cycles.example.com            # public
#   sudo ./deploy/vps-setup.sh cycles.example.com robert     # password-protected (prompts for password)
# Installs Caddy (automatic HTTPS), a Python venv, and a systemd timer that rebuilds
# the report every weekday after the US market close.
set -euo pipefail
DOMAIN="${1:?usage: sudo ./deploy/vps-setup.sh your.domain.com [basic-auth-user]}"
AUTH_USER="${2:-}"
APP=/opt/market-cycles
WEB=/var/www/market-cycles
SRC="$(cd "$(dirname "$0")/.." && pwd)"

[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }

apt-get update -q
apt-get install -y -q python3 python3-venv rsync curl gnupg debian-keyring debian-archive-keyring apt-transport-https

if ! command -v caddy >/dev/null; then
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -q && apt-get install -y -q caddy
fi

id cycles >/dev/null 2>&1 || useradd --system --home "$APP" --shell /usr/sbin/nologin cycles
mkdir -p "$APP" "$WEB"
if [ "$SRC" != "$APP" ]; then
  rsync -a --delete --exclude .venv --exclude .git --exclude site "$SRC"/ "$APP"/
fi
chown -R cycles:cycles "$APP" "$WEB"
sudo -u cycles python3 -m venv "$APP/.venv"
sudo -u cycles "$APP/.venv/bin/pip" install -q --upgrade pip
sudo -u cycles "$APP/.venv/bin/pip" install -q -r "$APP/requirements.txt"

cat > /etc/systemd/system/market-cycles.service <<UNIT
[Unit]
Description=Build cycle scanner report
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
User=cycles
WorkingDirectory=$APP
Environment=CYCLE_SCANNER_CACHE=$APP/.cache
ExecStart=$APP/.venv/bin/python -m cycle_scanner --quiet --out $WEB/index.new.html --csv $WEB/screen.csv
ExecStartPost=/bin/mv $WEB/index.new.html $WEB/index.html
TimeoutStartSec=45min
UNIT

cat > /etc/systemd/system/market-cycles.timer <<UNIT
[Unit]
Description=Rebuild cycle report on weekdays after the close

[Timer]
OnCalendar=Mon..Fri 16:37 America/Chicago
Persistent=true

[Install]
WantedBy=timers.target
UNIT

AUTH_BLOCK=""
if [ -n "$AUTH_USER" ]; then
  read -rsp "Password for $AUTH_USER: " PW; echo
  HASH="$(caddy hash-password --plaintext "$PW")"
  AUTH_BLOCK="	basic_auth {
		$AUTH_USER $HASH
	}"
fi

cat > /etc/caddy/Caddyfile <<CADDY
$DOMAIN {
	root * $WEB
	encode gzip
	header Cache-Control "no-cache"
$AUTH_BLOCK
	file_server
}
CADDY

[ -f "$WEB/index.html" ] || echo '<!doctype html><meta charset=utf-8><title>Building…</title><p style="font:16px system-ui;margin:3em">First report is building (about 5 minutes). Refresh soon.</p>' > "$WEB/index.html"
chown cycles:cycles "$WEB/index.html"

systemctl daemon-reload
systemctl enable --now market-cycles.timer
systemctl reload caddy || systemctl restart caddy
systemctl start --no-block market-cycles.service

echo
echo "Done. https://$DOMAIN will serve the report (first build running now)."
echo "  progress:   journalctl -u market-cycles -f"
echo "  next runs:  systemctl list-timers market-cycles.timer"

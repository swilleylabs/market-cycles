#!/usr/bin/env bash
# One-time setup on the Debian mini PC. Run as your normal user from a clone of the repo:
#   git clone https://github.com/<you>/market-cycles.git && cd market-cycles
#   bash deploy/homebox-setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
ME="$(whoami)"
KEY="$HOME/.ssh/market_cycles_deploy"

sudo apt-get update -q
sudo apt-get install -y -q python3 python3-venv git openssh-client

python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

# Deploy key: lets this box push to THIS repo only.
if [ ! -f "$KEY" ]; then
  mkdir -p ~/.ssh && chmod 700 ~/.ssh
  ssh-keygen -q -t ed25519 -N "" -C "market-cycles mini pc" -f "$KEY"
fi
git config core.sshCommand "ssh -i $KEY -o IdentitiesOnly=yes"
URL="$(git remote get-url origin)"
case "$URL" in
  https://github.com/*) git remote set-url origin "git@github.com:${URL#https://github.com/}" ;;
esac

sudo tee /etc/systemd/system/market-cycles.service >/dev/null <<UNIT
[Unit]
Description=Build cycle report and publish to GitHub Pages
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
User=$ME
WorkingDirectory=$ROOT
Environment=CYCLE_SCANNER_CACHE=$ROOT/.cache
ExecStart=/bin/bash $ROOT/deploy/publish-pages.sh
TimeoutStartSec=45min
UNIT

sudo tee /etc/systemd/system/market-cycles.timer >/dev/null <<UNIT
[Unit]
Description=Rebuild cycle report on weekdays after the close

[Timer]
OnCalendar=Mon..Fri 16:37 America/Chicago
Persistent=true

[Install]
WantedBy=timers.target
UNIT

sudo systemctl daemon-reload
sudo systemctl enable --now market-cycles.timer

echo
echo "Add this deploy key on GitHub: repo > Settings > Deploy keys > Add deploy key, tick 'Allow write access':"
echo
cat "$KEY.pub"
echo
echo "Then test:     ssh -i $KEY -T git@github.com   (expect 'successfully authenticated')"
echo "First publish: sudo systemctl start market-cycles.service && journalctl -u market-cycles -f"

#!/usr/bin/env bash
# Run on your Mac to ship code changes to the VPS and rebuild:
#   ./deploy/push.sh user@your-vps
set -euo pipefail
HOST="${1:?usage: ./deploy/push.sh user@your-vps}"
cd "$(dirname "$0")/.."
rsync -az --delete --exclude .venv --exclude .git --exclude site --exclude .cache \
  --exclude cycle_report.html --exclude screen.csv --exclude run.log ./ "$HOST":/tmp/market-cycles-src/
ssh -t "$HOST" 'sudo rsync -a --exclude .venv --exclude .cache /tmp/market-cycles-src/ /opt/market-cycles/ \
  && sudo chown -R cycles:cycles /opt/market-cycles \
  && sudo -u cycles /opt/market-cycles/.venv/bin/pip install -q -r /opt/market-cycles/requirements.txt \
  && sudo systemctl start --no-block market-cycles.service && echo "rebuilding…"'

#!/bin/bash
# Double-click in Finder (or run ./run.command). Sets up a venv, runs the scanner, logs to run.log.
cd "$(dirname "$0")"
exec > >(tee run.log) 2>&1
echo "== $(date)"
if [ ! -d .venv ]; then python3 -m venv .venv || exit 1; fi
source .venv/bin/activate
python -m pip install -q --upgrade pip
pip install -q -r requirements.txt || exit 1
python -c "import yfinance, pandas; print('yfinance', yfinance.__version__, 'pandas', pandas.__version__)"
echo "== phase only"
python -m cycle_scanner --phase-only --out cycle_report.html || exit 1
echo "== full screen"
python -m cycle_scanner --csv screen.csv --out cycle_report.html && open cycle_report.html
echo "== finished $(date)"

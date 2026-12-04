#!/usr/bin/env bash
# One-time setup: virtual environment, packages, database and your portfolio.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || { echo "Python 3.9 or newer is required"; exit 1; }
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt
[ -f .env ] || cp .env.example .env
chmod 600 .env
.venv/bin/python -m research_desk seed
echo
echo "Setup done. Next:  ./run.sh sync   (first download, roughly half an hour)"
echo "Then:              ./run.sh        (opens the dashboard)"

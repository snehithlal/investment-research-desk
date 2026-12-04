#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Run ./setup.sh first"; exit 1; }
if [ $# -eq 0 ]; then set -- serve; fi
exec .venv/bin/python -m research_desk "$@"

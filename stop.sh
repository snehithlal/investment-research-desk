#!/usr/bin/env bash
# Stop the dashboard and the update job. Your data is kept.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
SESSION="research-desk"
AGENTS="$HOME/Library/LaunchAgents"

if [ -f "$AGENTS/local.research-desk.app.plist" ] || [ -f "$AGENTS/local.research-desk.sync.plist" ]; then
  bash "$ROOT/auto.sh" off
fi
if command -v tmux >/dev/null && tmux has-session -t "=$SESSION" 2>/dev/null; then
  tmux kill-session -t "=$SESSION"
  echo "Stopped the dashboard and the update job."
else
  echo "No tmux session is running."
fi

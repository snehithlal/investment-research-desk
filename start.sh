#!/usr/bin/env bash
# Start the dashboard and the update job in a tmux session called research-desk.
#   bash start.sh    start (or reopen) the session
#   bash stop.sh     stop both
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
SESSION="research-desk"
AGENTS="$HOME/Library/LaunchAgents"
cd "$ROOT"

command -v tmux >/dev/null || { echo "tmux is not installed. Run:  brew install tmux"; exit 1; }
[ -x .venv/bin/python ] || bash setup.sh
PORT="$(.venv/bin/python -c 'from research_desk import config; config.load_env(); print(config.port())')"
URL="http://127.0.0.1:$PORT"
up() { curl -fs --noproxy '*' -m 3 "$URL/" 2>/dev/null | grep "Investment Research Desk" >/dev/null; }

# Keys for this session: ` instead of Ctrl+b, and the mouse switched on (click a window name to open it).
keys() {
  tmux set-option -q -t "$SESSION" prefix '`'
  tmux set-option -q -t "$SESSION" mouse on
  tmux bind-key '`' send-prefix        # press ` twice to type one
  tmux set-option -q -t "$SESSION" status-right-length 70
  tmux set-option -q -t "$SESSION" status-right ' click a window name | ` d: leave running '
}

show() {
  if [ "$(uname)" = "Darwin" ]; then open "$URL"; fi
  echo "Dashboard: $URL"
  echo "Inside tmux:  click a window name at the bottom, or press \` then 0 = dashboard,  1 = update job,  d = leave it running"
  echo "Stop both:    bash stop.sh"
  if [ -t 0 ] && [ -t 1 ]; then
    sleep 2
    if [ -n "${TMUX:-}" ]; then tmux switch-client -t "$SESSION"; else exec tmux attach -t "$SESSION"; fi
  fi
}

if tmux has-session -t "=$SESSION" 2>/dev/null; then
  echo "Already running."
  keys
  show
  exit 0
fi

# The login item from auto.sh would restart the app after you stop it, so it is switched off.
if [ -f "$AGENTS/local.research-desk.app.plist" ] || [ -f "$AGENTS/local.research-desk.sync.plist" ]; then
  bash auto.sh off
  for _ in 1 2 3 4 5 6 7 8 9 10; do up || break; sleep 1; done
fi
if up; then
  echo "The app is already running in another Terminal window."
  echo "Press Ctrl+C in that window, then run:  bash start.sh"
  exit 1
fi

.venv/bin/python -c 'from research_desk import config, db; config.load_env(); db.migrate()'
tmux new-session -d -s "$SESSION" -n dashboard -c "$ROOT" "bash scripts/window.sh serve --no-browser --no-sync"
tmux new-window -d -t "$SESSION:" -n updates -c "$ROOT" "bash scripts/window.sh worker"
keys

for _ in $(seq 1 30); do up && break; sleep 1; done
if ! up; then
  echo "The dashboard did not start. Its window says:"
  tmux capture-pane -p -t "$SESSION:dashboard" | tail -n 20
  exit 1
fi
echo "Started."
show

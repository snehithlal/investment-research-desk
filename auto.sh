#!/usr/bin/env bash
# macOS: keep the dashboard running and its data updating, with no further commands.
#   ./auto.sh       turn on (also restarts the app after the code changes)
#   ./auto.sh off   turn off
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
LABEL="local.research-desk.app"
AGENTS="$HOME/Library/LaunchAgents"
PLIST="$AGENTS/$LABEL.plist"
OLD="$AGENTS/local.research-desk.sync.plist"
LOG="$HOME/.research-desk/app.log"
[ "$(uname)" = "Darwin" ] || { echo "This script is for macOS"; exit 1; }

remove() { if [ -f "$1" ]; then launchctl unload "$1" 2>/dev/null || true; rm -f "$1"; fi; }

case "${1:-on}" in
  off) remove "$PLIST"; remove "$OLD"; echo "Automatic mode is off. Your data is untouched."; exit 0 ;;
  on) ;;
  *) echo "Usage: ./auto.sh        or        ./auto.sh off"; exit 1 ;;
esac

[ -x "$ROOT/.venv/bin/python" ] || "$ROOT/setup.sh"
PORT="$(cd "$ROOT" && .venv/bin/python -c 'from research_desk import config; config.load_env(); print(config.port())')"
URL="http://127.0.0.1:$PORT"
up() { curl -fs --noproxy '*' -m 3 "$URL/" 2>/dev/null | grep "Investment Research Desk" >/dev/null; }

remove "$OLD"      # the earlier 18:00 job; the app now updates data itself
remove "$PLIST"
for _ in 1 2 3 4 5 6 7 8 9 10; do up || break; sleep 1; done
if up; then
  echo "The app is still running in another Terminal window."
  echo "Press Ctrl+C in that window (or run bash stop.sh), then run ./auto.sh again."
  exit 1
fi

mkdir -p "$AGENTS" "$HOME/.research-desk"
cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>$ROOT/.venv/bin/python</string><string>-m</string><string>research_desk</string><string>serve</string><string>--no-browser</string></array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict></plist>
PLIST
launchctl load "$PLIST"

for _ in $(seq 1 30); do up && break; sleep 1; done
if ! up; then
  echo "The app did not start. Last lines of $LOG:"
  tail -n 20 "$LOG" 2>/dev/null || true
  exit 1
fi
open "$URL"
echo
echo "Done. Bookmark $URL"
echo "The app starts when you log in and updates its data by itself."
echo "You can close this window."

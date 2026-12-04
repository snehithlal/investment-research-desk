#!/usr/bin/env bash
# macOS: sync at 18:00 on weekdays using launchd. Remove with uninstall_schedule.sh.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="local.research-desk.sync"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
[ "$(uname)" = "Darwin" ] || { echo "This script is for macOS"; exit 1; }
[ -x "$ROOT/.venv/bin/python" ] || { echo "Run ./setup.sh first"; exit 1; }
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/.research-desk"
DAYS=""
for d in 1 2 3 4 5; do
  DAYS="$DAYS<dict><key>Weekday</key><integer>$d</integer><key>Hour</key><integer>18</integer><key>Minute</key><integer>0</integer></dict>"
done
cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>$ROOT/.venv/bin/python</string><string>-m</string><string>research_desk</string><string>sync</string></array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>StartCalendarInterval</key><array>$DAYS</array>
  <key>StandardOutPath</key><string>$HOME/.research-desk/sync.log</string>
  <key>StandardErrorPath</key><string>$HOME/.research-desk/sync.log</string>
</dict></plist>
PLIST
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"
echo "Scheduled weekdays at 18:00 (Mac's local time). Log: ~/.research-desk/sync.log"

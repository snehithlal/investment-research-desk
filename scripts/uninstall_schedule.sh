#!/usr/bin/env bash
set -euo pipefail
PLIST="$HOME/Library/LaunchAgents/local.research-desk.sync.plist"
launchctl unload "$PLIST" 2>/dev/null || true
rm -f "$PLIST"
echo "Schedule removed"

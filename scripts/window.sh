#!/usr/bin/env bash
# Used by start.sh: run one app command in a tmux window and keep the window open if it ends.
cd "$(dirname "$0")/.."
bash run.sh "$@" || true
echo
echo "Stopped. Press Enter to close this window."
read -r answer

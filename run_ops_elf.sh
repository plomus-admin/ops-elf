#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Ugly Sweater Ops Elf — one morning run
#   collect (github connector) -> 3-line summary (openrouter connector)
#   -> save state/snapshot.json -> the web dashboard shows it
#
# Wired to 07:00 KST every day by the Sprites automation in cron.example
# (or by a classic crontab line — see cron.example for both).
#
# Usage:
#   ./run_ops_elf.sh                 # live run on a Sprite
#   ./run_ops_elf.sh --demo          # demo run (mock data, no connectors)
#   ./run_ops_elf.sh --demo --scenario green
# ---------------------------------------------------------------------------
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"
mkdir -p "$DIR/state"

LOG="$DIR/state/cron.log"
STAMP="$(date '+%Y-%m-%d %H:%M:%S %Z')"

run_one() {
  echo "[$STAMP] ops-elf morning run starting ($*)"
  if python3 "$DIR/server.py" --once --quiet "$@"; then
    echo "[$STAMP] ok"
  else
    echo "[$STAMP] FAILED (exit $?)"
  fi
}

run_one "$@" >> "$LOG" 2>&1

# Echo the last two log lines so the output is visible in `fly sprites automations get` / logs
tail -n 2 "$LOG"

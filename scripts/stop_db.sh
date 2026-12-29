#!/bin/bash
set -u
cd "$(dirname "$0")/.."
ROOT="$PWD/.local-db"
pg_ctl -D "$ROOT/pg" stop -m fast 2>/dev/null || true
if [[ -f "$ROOT/mongo.pid" ]]; then
  PID=$(cat "$ROOT/mongo.pid")
  # Only process owning the dedicated project directory.
  if ps -p "$PID" -o command= | grep -Fq "$ROOT/mongo"; then kill -TERM "$PID"; fi
fi

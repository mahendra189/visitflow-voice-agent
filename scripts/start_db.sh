#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD/.local-db"
PGPORT=55432
MONGOPORT=57017
mkdir -p "$ROOT/pg" "$ROOT/mongo" "$ROOT/sockets"
if [[ ! -f "$ROOT/pg/PG_VERSION" ]]; then
  initdb -D "$ROOT/pg" -A trust --no-locale --encoding=UTF8 >/dev/null
fi
if ! pg_ctl -D "$ROOT/pg" status >/dev/null 2>&1; then
  pg_ctl -D "$ROOT/pg" -l "$ROOT/postgres.log" -o "-h 127.0.0.1 -p $PGPORT -k $ROOT/sockets" start
fi
psql -h 127.0.0.1 -p "$PGPORT" -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='shramii_demo'" | grep -q 1 || createdb -h 127.0.0.1 -p "$PGPORT" shramii_demo
if [[ ! -f "$ROOT/mongo.pid" ]] || ! kill -0 "$(cat "$ROOT/mongo.pid")" 2>/dev/null; then
  nohup mongod --dbpath "$ROOT/mongo" --bind_ip 127.0.0.1 --port "$MONGOPORT" --logpath "$ROOT/mongo.log" --pidfilepath "$ROOT/mongo.pid" >"$ROOT/mongo-launch.log" 2>&1 &
  for i in {1..30}; do
    if nc -z 127.0.0.1 "$MONGOPORT"; then break; fi
    sleep 1
  done
  nc -z 127.0.0.1 "$MONGOPORT" || { tail -20 "$ROOT/mongo.log"; exit 1; }
fi

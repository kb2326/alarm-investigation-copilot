#!/usr/bin/env bash
# Run the three supplied Postman collections against the simulator with newman.
set -uo pipefail

PORT="${SIM_PORT:-8000}"
BASE="http://localhost:${PORT}"
mkdir -p var/newman
rm -f var/newman/*.json

uv run python -m alarm_api_simulator > var/sim.log 2>&1 &
SIM_PID=$!
trap 'kill "$SIM_PID" 2>/dev/null; wait "$SIM_PID" 2>/dev/null' EXIT

for _ in $(seq 1 30); do
  curl -sf "${BASE}/health" > /dev/null && break
  sleep 1
done
if ! curl -sf "${BASE}/health" > /dev/null; then
  echo "simulator did not become healthy in 30 s; see var/sim.log" >&2
  exit 1
fi

status=0
for file in tests/contract/postman/*.postman_collection.json; do
  stem="$(basename "$file" .postman_collection.json)"
  npx --yes newman@6.2.3 run "$file" --reporters cli,json \
    --reporter-json-export "var/newman/${stem}.json" || status=1
done

uv run python scripts/check_newman_report.py var/newman/*.json || status=1
exit $status

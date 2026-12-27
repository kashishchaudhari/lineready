#!/usr/bin/env bash
# Run the web app and a one-minute light pipeline for local work. Needs scripts/dev_clickhouse.sh running.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../backend"
export PACE_HEAVY="${PACE_HEAVY:-1000}" PACE_ASK="${PACE_ASK:-1000}" LIGHT_PIPELINE_SECONDS="${LIGHT_PIPELINE_SECONDS:-60}" CLICKHOUSE_DB="${CLICKHOUSE_DB:-lineready}"
exec "$HOME/.lineready/app/bin/python" -m uvicorn lineready.api:app --host "${HOST:-127.0.0.1}" --port "${PORT:-8000}" --log-level warning

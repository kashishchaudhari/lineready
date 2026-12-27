#!/usr/bin/env bash
# Run the whole DAG once with real Airflow against the dev ClickHouse, in its own database.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; V="$HOME/.lineready/airflow-venv"
export AIRFLOW_HOME="$HOME/.lineready/airflow-home" AIRFLOW__CORE__DAGS_FOLDER="$ROOT/dags" AIRFLOW__CORE__LOAD_EXAMPLES=False
export LINEREADY_BACKEND="$ROOT/backend" CLICKHOUSE_DB="${CLICKHOUSE_DB:-lr_airflow}" AIRFLOW__LOGGING__LOGGING_LEVEL=WARNING PYTHONDONTWRITEBYTECODE=1
"$V/bin/python" -c 'import numpy, simpy, clickhouse_connect' 2>/dev/null || "$HOME/.lineready/bin/uv" pip install -q --python "$V" numpy
"$V/bin/airflow" db migrate >/dev/null 2>&1
"$V/bin/airflow" dags reserialize >/dev/null 2>&1 || true
"$V/bin/airflow" dags list-import-errors
"$V/bin/airflow" dags test lineready 2>&1 | grep -vi "warn" | tail -"${LINES_OUT:-25}"

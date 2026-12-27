#!/usr/bin/env bash
# Start the same three Airflow processes the server uses, wait for one scheduled run, then stop them.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; V="$HOME/.lineready/airflow-venv/bin"
export PATH="$V:$PATH" AIRFLOW_HOME="$HOME/.lineready/airflow-home" AIRFLOW__CORE__DAGS_FOLDER="$ROOT/dags" AIRFLOW__CORE__LOAD_EXAMPLES=False
export AIRFLOW__CORE__EXECUTOR=LocalExecutor AIRFLOW__CORE__PARALLELISM=2 AIRFLOW__API__PORT=8089 AIRFLOW__API__HOST=127.0.0.1 AIRFLOW__API__WORKERS=1
export AIRFLOW__CORE__EXECUTION_API_SERVER_URL=http://127.0.0.1:8089/execution/ AIRFLOW__API_AUTH__JWT_SECRET=dev-only-secret-dev-only-secret-dev-only-secret-dev-only-secret
export AIRFLOW__DAG_PROCESSOR__MIN_FILE_PROCESS_INTERVAL=60 AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION=False
export LINEREADY_BACKEND="$ROOT/backend" CLICKHOUSE_DB=lr_airflow PYTHONDONTWRITEBYTECODE=1
L="$HOME/.lineready/airflow-logs"; mkdir -p "$L"
pids=(); for p in api-server scheduler dag-processor; do airflow $p >"$L/$p.log" 2>&1 & pids+=($!); done
trap 'kill "${pids[@]}" 2>/dev/null; wait "${pids[@]}" 2>/dev/null' EXIT
airflow dags unpause lineready >/dev/null 2>&1
q() { curl -s "localhost:8123/?database=lr_airflow" --data "$1"; }
n0=$(q "SELECT count() FROM runs WHERE message=''"); t0=$(date +%s)
for _ in $(seq "${WAIT:-330}"); do sleep 1; n=$(q "SELECT count() FROM runs WHERE message=''"); [ "$n" -gt "$((n0 + 1))" ] && break; done
echo "scheduled loads before=$n0 after=$n waited=$(( $(date +%s) - t0 ))s"
sleep 12
airflow dags list-runs lineready -o plain 2>/dev/null | head -4 | cut -c1-150
ps -o rss=,args= -u "$USER" | grep -i "[a]irflow" | awk '{s+=$1} END {printf "airflow memory: %.0f MB\n", s/1024}'
grep -iE "error|traceback" "$L"/*.log | grep -viE "import_error|errors=0|parse_import" | head -5

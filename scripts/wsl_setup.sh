#!/usr/bin/env bash
# Dev-only setup for Windows + WSL. Everything goes in ~/.lineready (delete that folder to undo).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
D="$HOME/.lineready"; mkdir -p "$D/bin" "$D/dl"; cd "$D/dl"
CH=26.8.77.10; AF=3.4.1
export UV_CACHE_DIR="$D/uv-cache" UV_PYTHON_INSTALL_DIR="$D/python"
get_uv() {
  [ -x "$D/bin/uv" ] && return
  local u=https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-unknown-linux-gnu.tar.gz
  curl -fsSL "$u" -o uv.tgz; curl -fsSL "$u.sha256" | awk '{print $1"  uv.tgz"}' | sha256sum -c -
  tar xzf uv.tgz --strip-components=1 -C "$D/bin"
}
case "${1:?part}" in
  uv) get_uv; "$D/bin/uv" --version ;;
  clickhouse)
    f=clickhouse-common-static-$CH-amd64.tgz; b=https://github.com/ClickHouse/ClickHouse/releases/download/v$CH-lts
    [ -x "$D/bin/clickhouse" ] || { curl -fsSL "$b/$f" -o $f; curl -fsSL "$b/$f.sha512" | awk -v f=$f '{print $1"  "f}' | sha512sum -c -
      tar xzf $f; cp clickhouse-common-static-$CH/usr/bin/clickhouse "$D/bin/"; rm -rf $f clickhouse-common-static-$CH; }
    "$D/bin/clickhouse" --version ;;
  app) "$D/bin/uv" venv -q --python 3.12 --allow-existing "$D/app"; "$D/bin/uv" pip install -q --python "$D/app" -r "$ROOT/backend/requirements-dev.txt"; "$D/app/bin/python" -c 'import simpy,fastapi,anthropic,clickhouse_connect;print("app ok")' ;;
  airflow) "$D/bin/uv" venv -q --python 3.12 --allow-existing "$D/airflow-venv"
    "$D/bin/uv" pip install -q --python "$D/airflow-venv" "apache-airflow==$AF" -c "https://raw.githubusercontent.com/apache/airflow/constraints-$AF/constraints-3.12.txt"
    "$D/bin/uv" pip install -q --python "$D/airflow-venv" simpy==4.1.2 clickhouse-connect==1.14.0
    "$D/airflow-venv/bin/airflow" version ;;
esac

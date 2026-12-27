#!/usr/bin/env bash
# Dress rehearsal without Docker: clean install in the container's folder layout, the server's ClickHouse settings, load, and a database outage.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; D="$HOME/.lineready"; A="$D/rehearse"; mkdir -p "$A/app" "$A/ch/conf/config.d"
cleanup() { kill ${web:-} ${ch:-} 2>/dev/null; wait 2>/dev/null; }; trap cleanup EXIT
"$D/bin/uv" venv -q --python 3.12 --allow-existing "$A/venv"; UV_CACHE_DIR="$D/uv-cache" "$D/bin/uv" pip install -q --python "$A/venv" -r "$ROOT/backend/requirements.txt"
rm -rf "$A/app"; mkdir -p "$A/app/frontend"; cp -r "$ROOT/backend" "$ROOT/sites" "$ROOT/docs_kb" "$A/app/"; cp -r "$ROOT/frontend/dist" "$A/app/frontend/"; rm -rf "$A/app/backend/tests"
sed "s#$D/ch/#$A/ch/#g; s#8123#8124#" "$D/ch/conf/config.xml" > "$A/ch/conf/config.xml"
sed 's#<default><password></password>#<lineready><password>secret</password>#; s#</default></users>#</lineready></users>#' "$D/ch/conf/users.xml" > "$A/ch/conf/users.xml"
sed '/max_server_memory_usage/d; /mark_cache_size/d; /uncompressed_cache_size/d' -i "$A/ch/conf/config.xml"
cp "$ROOT/deploy/clickhouse-small.xml" "$A/ch/conf/config.d/small.xml"
start_ch() { "$D/bin/clickhouse" server --config-file="$A/ch/conf/config.xml" >"$A/ch.log" 2>&1 & ch=$!; for _ in $(seq 60); do curl -sf localhost:8124/ping >/dev/null && return; sleep .25; done; echo "clickhouse did not start"; tail -5 "$A/ch.log"; exit 1; }
start_ch
export CLICKHOUSE_PORT=8124 CLICKHOUSE_USER=lineready CLICKHOUSE_PASSWORD=secret CLICKHOUSE_DB=lineready LIGHT_PIPELINE_SECONDS=5 PYTHONDONTWRITEBYTECODE=1
cd "$A/app/backend"
"$A/venv/bin/python" -m uvicorn lineready.api:app --host 127.0.0.1 --port 8010 --proxy-headers --forwarded-allow-ips '*' >"$A/web.log" 2>&1 & web=$!
t0=$(date +%s.%N); for _ in $(seq 160); do curl -sf "localhost:8010/api/floor?site=river" >/dev/null && break; sleep .25; done
echo "empty database -> first page ready in $(echo "$(date +%s.%N) - $t0" | bc | cut -c1-5)s"
curl -s localhost:8124 --user lineready:secret --data "SELECT name, value FROM system.server_settings WHERE name IN ('max_server_memory_usage','mark_cache_size','background_pool_size')"
"$A/venv/bin/python" - <<'P'
import json, time, urllib.request as u, urllib.error, concurrent.futures as c, statistics as s
B = "http://127.0.0.1:8010"
def get(path, body=None, ip="1.1.1.1"):
    t = time.time(); r = u.Request(B + path, json.dumps(body).encode() if body else None, {"Content-Type": "application/json", "X-Forwarded-For": ip})
    try:
        with u.urlopen(r, timeout=30) as x: x.read(); code = x.status
    except urllib.error.HTTPError as e: code = e.code
    return code, time.time() - t
def load(name, jobs, workers):
    t = time.time()
    with c.ThreadPoolExecutor(workers) as ex: rows = list(ex.map(lambda j: get(*j), jobs))
    ms = sorted(x[1] * 1000 for x in rows); codes = {k: sum(x[0] == k for x in rows) for k in {x[0] for x in rows}}
    print(f"{name}: {len(rows)} requests, codes {codes}, middle {s.median(ms):.0f} ms, slowest 5% {ms[int(len(ms)*.95)]:.0f} ms, {len(rows)/(time.time()-t):.0f}/s")
load("floor, 25 people at once", [(f"/api/floor?site={'oak' if i%2 else 'river'}", None, f"9.9.{i%25}.1") for i in range(400)], 25)
load("page files", [("/", None, "3.3.3.3")] * 300, 25)
load("try it, 8 people, all different", [("/api/whatif", {"site": "oak", "carts": 1 + i % 6, "boxes": i % 4, "store": i % 9}, f"8.8.{i%8}.1") for i in range(36)], 8)
one = [get("/api/whatif", {"site": "river", "carts": 2}, "5.5.5.5")[0] for _ in range(95)]
print("one person hammering:", {k: one.count(k) for k in set(one)}, "| someone else still gets", get("/api/whatif", {"site": "river", "carts": 2}, "6.6.6.6")[0])
P
echo "web memory: $(( $(ps -o rss= -p $web) / 1024 )) MB, clickhouse memory: $(( $(ps -o rss= -p $ch) / 1024 )) MB"
kill $ch; wait $ch 2>/dev/null
echo "database off: floor says $(curl -s -m 20 -o /dev/null -w '%{http_code}' 'localhost:8010/api/floor?site=oak'), page still opens $(curl -s -o /dev/null -w '%{http_code}' localhost:8010/), health $(curl -s -m 20 -o /dev/null -w '%{http_code}' localhost:8010/healthz)"
start_ch; sleep 7
echo "database back: floor $(curl -s -m 20 -w ' %{http_code}' 'localhost:8010/api/floor?site=oak' | grep -oE '"age_min":[0-9.]+|[0-9]{3}$' | tr '\n' ' ')"
grep -c "will try again" "$A/web.log" | sed 's/^/pipeline retries logged: /'

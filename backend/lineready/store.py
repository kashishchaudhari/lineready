"""ClickHouse storage. Loading the same rows twice is harmless: newer copies replace older ones."""

from __future__ import annotations

import os
import threading
from datetime import datetime, timezone

import clickhouse_connect

from .config import sites

DB = os.environ.get("CLICKHOUSE_DB", "lineready")
TABLES = {
    "events": """(site LowCardinality(String), shift LowCardinality(String), id String, minute Float64, ts DateTime('UTC'),
        kind LowCardinality(String), part LowCardinality(String), station LowCardinality(String), cart UInt8, qty Float64,
        loaded_at DateTime('UTC') DEFAULT now()) ENGINE = ReplacingMergeTree(loaded_at) ORDER BY (site, shift, id) TTL ts + INTERVAL 90 DAY""",
    "bad_rows": """(site LowCardinality(String), shift LowCardinality(String), id String, reason LowCardinality(String), row String,
        ts DateTime('UTC')) ENGINE = ReplacingMergeTree ORDER BY (site, shift, id, reason) TTL ts + INTERVAL 30 DAY""",
    "risks": """(site LowCardinality(String), shift LowCardinality(String), minute Float64, ts DateTime('UTC'), part LowCardinality(String),
        station LowCardinality(String), risk Float32, minutes_left Float32, boxes Float32, fill Float32, level LowCardinality(String),
        cause LowCardinality(String), action LowCardinality(String), cart UInt8)
        ENGINE = ReplacingMergeTree ORDER BY (site, shift, minute, part) TTL ts + INTERVAL 90 DAY""",
    "runs": """(site LowCardinality(String), ts DateTime('UTC'), shift LowCardinality(String), minute Float64, loaded UInt32, rejected UInt32,
        seconds Float32, ok UInt8, message String) ENGINE = MergeTree ORDER BY (site, ts) TTL ts + INTERVAL 90 DAY""",
    "shift_scores": """(site LowCardinality(String), shift LowCardinality(String), ts DateTime('UTC'), stops UInt16, caught UInt16, false_alarms UInt16,
        notice Float32, stop_minutes Float32, units UInt16) ENGINE = ReplacingMergeTree ORDER BY (site, shift)""",
    "plants": """(site LowCardinality(String), name String, product String, takt Float64, stop_cost_per_min Float64, updated DateTime('UTC') DEFAULT now())
        ENGINE = ReplacingMergeTree(updated) ORDER BY site""",
    "stop_log": """(site LowCardinality(String), shift LowCardinality(String), minute Float64, ts DateTime('UTC'), part LowCardinality(String),
        station LowCardinality(String), minutes Float32, cause LowCardinality(String)) ENGINE = ReplacingMergeTree ORDER BY (site, shift, minute)
        TTL ts + INTERVAL 90 DAY""",
}
# Every KPI is defined once, here, in SQL. The web page, the CSV export and any BI tool read this view, so they always agree.
# The meaning of each column is written down in docs/METRICS.md.
VIEWS = {
    "kpi_shift": """
        WITH done AS (SELECT site, shift FROM runs WHERE ok = 1 GROUP BY site, shift HAVING max(minute) >= 480),
        raw AS (
            SELECT site, shift, countIf(kind = 'build') AS started, countIf(kind = 'stop') AS stops, sumIf(qty, kind = 'start') AS closed_stops,
                   maxIf(minute, kind = 'stop') AS last_stop, maxIf(minute, kind = 'start') AS last_start, maxIf(minute, kind = 'build') AS last_build
            FROM events FINAL WHERE (site, shift) IN (SELECT site, shift FROM done) GROUP BY site, shift),
        sums AS (
            SELECT raw.*, p.name AS plant, p.product AS product, p.takt AS takt, p.stop_cost_per_min AS cost,
                   if(last_stop > last_start, 480 - last_stop, 0) AS open_stop,
                   started - if(last_stop <= last_start AND last_build + p.takt > 480, 1, 0) AS units
            FROM raw INNER JOIN (SELECT * FROM plants FINAL) AS p ON p.site = raw.site)
        SELECT site, plant, product, shift, toDate(substring(CAST(shift AS String), 1, 10)) AS day,
               transform(substring(CAST(shift AS String), 11, 1), ['A', 'B', 'C'], ['Night', 'Day', 'Evening'], 'Day') AS shift_name,
               units, toUInt32(round(480 / takt)) AS goal, round(100 * units / (480 / takt), 1) AS goal_pct, stops,
               round(closed_stops + open_stop, 1) AS stop_minutes, round(100 * (1 - (closed_stops + open_stop) / 480), 1) AS running_pct,
               round((closed_stops + open_stop) * cost) AS money_lost
        FROM sums""",
}


class Store:
    def __init__(self, db: str = DB):
        self.db = db
        self._local = threading.local()

    def _client(self, db: str):
        return clickhouse_connect.get_client(
            host=os.environ.get("CLICKHOUSE_HOST", "localhost"), port=int(os.environ.get("CLICKHOUSE_PORT", "8123")),
            username=os.environ.get("CLICKHOUSE_USER", "default"), password=os.environ.get("CLICKHOUSE_PASSWORD", ""),
            database=db, connect_timeout=5, send_receive_timeout=30, autogenerate_session_id=False)

    @property
    def ch(self):
        if not hasattr(self._local, "client"):
            self._local.client = self._client(self.db)
        return self._local.client

    def setup(self) -> None:
        admin = self._client("default")
        admin.command(f"CREATE DATABASE IF NOT EXISTS `{self.db}`")
        admin.close()
        for name, body in TABLES.items():
            self.ch.command(f"CREATE TABLE IF NOT EXISTS {name} {body}")
        for name, body in VIEWS.items():
            self.ch.command(f"CREATE OR REPLACE VIEW {name} AS {body}")
        self.insert("plants", [{"site": s.id, "name": s.name, "product": s.product, "takt": s.takt,
                                "stop_cost_per_min": s.costs.line_stop_per_min} for s in sites().values()])

    def insert(self, table: str, rows: list[dict]) -> int:
        if rows:
            cols = list(rows[0])
            self.ch.insert(table, [[r[c] for c in cols] for r in rows], column_names=cols)
        return len(rows)

    def rows(self, sql: str, **params) -> list[dict]:
        return list(self.ch.query(sql, parameters=params).named_results())

    # -- reads -----------------------------------------------------------------
    def events(self, site: str, shift: str, until: float) -> list[dict]:
        return self.rows("""SELECT id, minute, kind, part, station, cart, qty FROM events FINAL
            WHERE site={site:String} AND shift={shift:String} AND minute<={until:Float64} ORDER BY id""", site=site, shift=shift, until=until)

    def last_minute(self, site: str, shift: str) -> float:
        r = self.rows("SELECT max(minute) AS m, count() AS n FROM runs WHERE site={site:String} AND shift={shift:String} AND ok=1", site=site, shift=shift)[0]
        return float(r["m"]) if r["n"] else -1.0

    def latest_risks(self, site: str, shift: str) -> list[dict]:
        return self.rows("""SELECT minute, part, station, risk, minutes_left, boxes, fill, level, cause, action, cart FROM risks FINAL
            WHERE site={site:String} AND shift={shift:String} AND minute=(SELECT max(minute) FROM risks WHERE site={site:String} AND shift={shift:String})
            ORDER BY risk DESC, minutes_left""", site=site, shift=shift)

    def past_shifts(self, site: str, limit: int = 12) -> list[str]:
        return [r["shift"] for r in self.rows("SELECT DISTINCT shift FROM events WHERE site={site:String} ORDER BY shift DESC LIMIT {n:UInt32}", site=site, n=limit)]

    def kpis(self, limit: int = 270) -> list[dict]:
        return self.rows("SELECT * FROM kpi_shift ORDER BY shift DESC, site LIMIT {n:UInt32}", n=limit)

    def stop_totals(self, site: str, by: str, shifts: list[str]) -> list[dict]:
        assert by in ("station", "cause", "part")  # noqa: S101 (a fixed list, never user text)
        return self.rows(f"""SELECT {by} AS name, round(sum(minutes), 1) AS minutes, count() AS stops FROM stop_log FINAL
            WHERE site={{site:String}} AND shift IN {{shifts:Array(String)}} AND part != '' GROUP BY name ORDER BY minutes DESC""", site=site, shifts=shifts)

    def health(self) -> dict:
        per = self.rows("""SELECT site, max(ts) AS last, count() AS runs, countIf(ok=0) AS failed, sum(loaded) AS loaded, sum(rejected) AS rejected
            FROM runs WHERE ts > now() - INTERVAL 1 DAY GROUP BY site ORDER BY site""")
        now = datetime.now(timezone.utc)
        for r in per:
            last = r["last"] if r["last"].tzinfo else r["last"].replace(tzinfo=timezone.utc)
            r["age_min"], r["last"] = round((now - last).total_seconds() / 60, 1), last.isoformat()
        return {"sites": per}

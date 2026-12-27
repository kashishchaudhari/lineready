"""The data pipeline: load -> clean -> save -> forecast -> score. Airflow runs these steps every 5 minutes.

Each step can be repeated safely, and catches up by itself if runs were missed.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta, timezone

from . import feed
from .backtest import judge
from .config import SHIFT_MIN, Site, sites
from .forecast import RED, forecast
from .state import Habits, learn_habits, rebuild
from .store import Store

log = logging.getLogger("lineready")
KINDS = {"build", "stop", "start", "call", "load", "deliver", "truck", "cart_down", "cart_up", "count"}
NEEDS_PART = {"stop", "start", "call", "load", "deliver", "truck", "count"}
HISTORY = 12  # past shifts used to learn habits
MAX_REJECT_SHARE = 0.10


class DataProblem(RuntimeError):
    """Too much of the incoming data is broken to trust it."""


def clean(site: Site, rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split raw rows into good ones and rejected ones (with the reason)."""
    parts, stations = {p.id for p in site.parts}, {s.id for s in site.stations}
    good, bad, seen = [], [], set()
    for r in rows:
        why = ""
        if r.get("kind") not in KINDS:
            why = "unknown_kind"
        elif r["kind"] in NEEDS_PART and r.get("part") not in parts:
            why = "unknown_part"
        elif r.get("part") and r["part"] not in parts:
            why = "unknown_part"
        elif r.get("station") and r["station"] not in stations:
            why = "unknown_station"
        elif not isinstance(r.get("qty"), (int, float)) or r["qty"] < 0:
            why = "bad_quantity"
        elif not isinstance(r.get("minute"), (int, float)) or not 0 <= r["minute"] <= SHIFT_MIN:
            why = "bad_time"
        elif r["id"] in seen:
            why = "sent_twice"
        if why:
            bad.append({"id": str(r.get("id", "")), "reason": why, "row": json.dumps(r)})
        else:
            seen.add(r["id"])
            good.append(r)
    return good, bad


def _load_part(db: Store, site: Site, shift: str, since: float, until: float) -> tuple[int, int]:
    good, bad = clean(site, feed.read_feed(site, shift, since, until))
    start = feed.shift_start(shift)
    broken = [b for b in bad if b["reason"] != "sent_twice"]
    if len(good) + len(bad) >= 30 and len(broken) > MAX_REJECT_SHARE * (len(good) + len(bad)):
        raise DataProblem(f"{len(broken)} of {len(good) + len(bad)} rows are broken")
    db.insert("bad_rows", [{"site": site.id, "shift": shift, "ts": start, **b} for b in bad])
    db.insert("events", [{"site": site.id, "shift": shift, "ts": start + timedelta(minutes=r["minute"]), **r} for r in good])
    return len(good), len(bad)


def load(db: Store, site: Site, now: datetime) -> dict:
    """Bring in everything new. Also fills gaps: missed runs, or a brand-new database."""
    t0 = time.time()
    shift, minute = feed.shift_at(now)
    minute, loaded, rejected = round(minute, 2), 0, 0
    try:
        for back in range(HISTORY, 0, -1):
            old = feed.earlier(shift, back)
            done = db.last_minute(site.id, old)
            if done < SHIFT_MIN:
                a, b = _load_part(db, site, old, done, SHIFT_MIN)
                loaded, rejected = loaded + a, rejected + b
                _note(db, site, now, old, SHIFT_MIN, a, b, 0, True, "caught up")
        a, b = _load_part(db, site, shift, db.last_minute(site.id, shift), minute)
        loaded, rejected = loaded + a, rejected + b
    except Exception as err:
        _note(db, site, now, shift, 0, loaded, rejected, time.time() - t0, False, str(err)[:200])
        raise
    _note(db, site, now, shift, minute, a, b, time.time() - t0, True, "")
    return {"site": site.id, "shift": shift, "minute": minute, "loaded": loaded, "rejected": rejected}


def _note(db, site, now, shift, minute, loaded, rejected, seconds, ok, message):
    db.insert("runs", [{"site": site.id, "ts": now, "shift": shift, "minute": float(minute), "loaded": loaded, "rejected": rejected,
                        "seconds": round(seconds, 2), "ok": int(ok), "message": message}])


def habits(db: Store, site: Site, before: str) -> Habits:
    names = [feed.earlier(before, k) for k in range(HISTORY, 0, -1)]
    rows = db.rows("""SELECT shift, id, minute, kind, part, station, cart, qty FROM events FINAL
        WHERE site={site:String} AND shift IN {names:Array(String)} ORDER BY shift, id""", site=site.id, names=names)
    by: dict[str, list] = {}
    for r in rows:
        by.setdefault(r["shift"], []).append(feed.to_event(r))
    return learn_habits(site, list(by.values()))


def predict(db: Store, site: Site, shift: str, minute: float, h: Habits | None = None) -> list[dict]:
    events = [feed.to_event(r) for r in db.events(site.id, shift, minute)]
    risks = [r.dict() for r in forecast(site, rebuild(site, events, minute), h or habits(db, site, shift))]
    ts = feed.shift_start(shift) + timedelta(minutes=minute)
    db.insert("risks", [{"site": site.id, "shift": shift, "minute": minute, "ts": ts, **r} for r in risks])
    return risks


def score(db: Store, site: Site, now: datetime) -> list[str]:
    """After a shift ends, compare our warnings with what really happened."""
    shift, _ = feed.shift_at(now)
    done = {r["shift"] for r in db.rows("SELECT DISTINCT shift FROM shift_scores WHERE site={s:String}", s=site.id)}
    new = []
    for back in range(6, 0, -1):
        old = feed.earlier(shift, back)
        if old in done or db.last_minute(site.id, old) < SHIFT_MIN:
            continue
        events = [feed.to_event(r) for r in db.events(site.id, old, SHIFT_MIN)]
        h = habits(db, site, old)
        ticks = list(range(15, SHIFT_MIN, 5))
        series: dict[str, list[float]] = {p.id: [] for p in site.parts}
        for t in ticks:
            for r in forecast(site, rebuild(site, events, t), h):
                series[r.part].append(r.risk)
        real = feed.truth(site, old)
        stops = [s for s in real.stops if s["minutes"] >= 1 and s["start"] >= 20]
        j = judge([{"ticks": ticks, "ours": series, "stops": stops}], "ours", RED)
        db.insert("shift_scores", [{"site": site.id, "shift": old, "ts": feed.shift_start(old), "stops": j["stops"], "caught": j["caught"],
                                    "false_alarms": round(j["false_per_shift"]), "notice": j["notice_min"],
                                    "stop_minutes": round(real.stop_minutes, 1), "units": real.units}])
        new.append(old)
    return new


def explain_stops(db: Store, site: Site, now: datetime) -> list[str]:
    """For each finished shift, write down every stop and the reason our data gave just before it."""
    shift, _ = feed.shift_at(now)
    done = {r["shift"] for r in db.rows("SELECT DISTINCT shift FROM stop_log WHERE site={s:String}", s=site.id)}
    new = []
    for back in range(HISTORY, 0, -1):
        old = feed.earlier(shift, back)
        if old in done or db.last_minute(site.id, old) < SHIFT_MIN:
            continue
        events = [feed.to_event(r) for r in db.events(site.id, old, SHIFT_MIN)]
        start, h, rows = feed.shift_start(old), habits(db, site, old), []
        ends = [e for e in events if e.kind == "start"]
        for e in (e for e in events if e.kind == "stop"):
            end = next((x for x in ends if x.minute > e.minute), None)
            before = max(0.0, e.minute - 0.01)
            risk = next(r for r in forecast(site, rebuild(site, events, before), h) if r.part == e.part)
            rows.append({"site": site.id, "shift": old, "minute": e.minute, "ts": start + timedelta(minutes=e.minute), "part": e.part, "station": e.station,
                         "minutes": end.qty if end else round(SHIFT_MIN - e.minute, 2), "cause": "surprise" if risk.cause == "ok" else risk.cause})
        # one empty row marks the shift as looked at, even when nothing stopped
        rows.append({"site": site.id, "shift": old, "minute": -1.0, "ts": start, "part": "", "station": "", "minutes": 0.0, "cause": ""})
        db.insert("stop_log", rows)
        new.append(old)
    return new


def run_once(db: Store, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    out = []
    for site in sites().values():
        info = load(db, site, now)
        predict(db, site, info["shift"], info["minute"])
        info["scored"] = score(db, site, now)
        info["explained"] = explain_stops(db, site, now)
        out.append(info)
    return out


def main(every: float = 300) -> None:
    """Light mode: the same pipeline without Airflow, for very small servers and local work."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    db = Store()
    db.setup()
    while True:
        try:
            log.info("run %s", run_once(db))
        except Exception:
            log.exception("run failed, will try again")
        time.sleep(every)


if __name__ == "__main__":
    main()

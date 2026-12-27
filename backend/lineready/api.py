"""Web API, and the web page itself."""

from __future__ import annotations

import csv
import io
import json
import logging
import os
import threading
import time
from collections import OrderedDict, defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from clickhouse_connect.driver.exceptions import ClickHouseError
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import assistant, checker, feed
from .config import ROOT, SHIFT_MIN, Site, sites
from .forecast import forecast
from .pipeline import habits, run_once
from .state import FloorState, rebuild
from .store import Store
from .whatif import LIMITS, Change, cached_change, cached_fixes

log = logging.getLogger("lineready")
DIST = Path(os.environ.get("LINEREADY_WEB", ROOT / "frontend" / "dist"))
RUNS = int(os.environ.get("WHATIF_RUNS", "40"))
db = Store()
busy = threading.BoundedSemaphore(2)  # heavy sums at the same time
warm: dict[str, list] = {}


first_run = threading.Event()


def _warm_up() -> None:
    first_run.wait(60)  # let the floor load first
    for s in sites().values():
        try:
            warm[s.id] = cached_fixes(s.model_dump_json(), RUNS)
        except Exception:
            log.exception("could not prepare fixes for %s", s.id)


def _light_pipeline(every: float) -> None:
    while True:
        try:
            run_once(db)
        except Exception:
            log.exception("pipeline run failed, will try again")
        first_run.set()
        time.sleep(every)


@asynccontextmanager
async def lifespan(_: FastAPI):
    for _i in range(30):
        try:
            db.setup()
            break
        except Exception:
            log.warning("waiting for the database")
            time.sleep(2)
    threading.Thread(target=_warm_up, daemon=True).start()
    if every := float(os.environ.get("LIGHT_PIPELINE_SECONDS", "0")):
        threading.Thread(target=_light_pipeline, args=(every,), daemon=True).start()
    else:
        first_run.set()
    yield


app = FastAPI(title="LineReady", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)


# -- safety ----------------------------------------------------------------------
class Pace:
    """At most `n` requests per minute from one address."""

    def __init__(self, n: int):
        self.n, self.seen, self.lock = n, defaultdict(deque), threading.Lock()

    def check(self, request: Request) -> None:
        who, now = request.client.host if request.client else "?", time.time()
        with self.lock:
            q = self.seen[who]
            while q and q[0] < now - 60:
                q.popleft()
            if len(q) >= self.n:
                raise HTTPException(429, "Slow down a little and try again in a minute.")
            q.append(now)
            if len(self.seen) > 5000:
                for k in [k for k, v in self.seen.items() if not v or v[-1] < now - 60]:
                    del self.seen[k]


slow_pace, ask_pace = Pace(int(os.environ.get("PACE_HEAVY", "90"))), Pace(int(os.environ.get("PACE_ASK", "15")))


@app.middleware("http")
async def guard(request: Request, call_next):
    size = request.headers.get("content-length", "0")
    if request.method == "POST" and (not size.isdigit() or int(size) > 200_000 or "content-length" not in request.headers):
        return JSONResponse({"detail": "That is too big."}, 413)
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "no-referrer"
    if not request.url.path.startswith("/api/docs"):
        r.headers["Content-Security-Policy"] = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                                                "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    return r


@app.exception_handler(ClickHouseError)
async def no_database(_: Request, err: Exception):
    log.warning("database problem: %s", err.__class__.__name__)
    return JSONResponse({"detail": "The factory is asleep. Try again in a moment."}, 503)


@app.exception_handler(Exception)
async def oops(_: Request, err: Exception):
    log.exception("unexpected error", exc_info=err)
    return JSONResponse({"detail": "Something broke. Please try again."}, 500)


def site_or_404(site: str) -> Site:
    if site not in sites():
        raise HTTPException(404, "No such factory.")
    return sites()[site]


# -- floor -----------------------------------------------------------------------
def cart_spots(site: Site, s: FloorState) -> list[dict]:
    going: dict[int, list[str]] = {}
    for pid, ps in s.parts.items():
        if ps.loaded_at is not None:
            going.setdefault(ps.cart, []).append(pid)
    order = site.station_index()
    out = []
    for n in range(1, site.carts + 1):
        load = sorted(going.get(n, []), key=lambda pid: order[site.part(pid).station])
        out.append({"id": n, "down": n in s.carts_down, "parts": load, "station": site.part(load[0]).station if load else ""})
    return out


def frame(site: Site, s: FloorState, h) -> dict:
    risks = [r.dict() for r in forecast(site, s, h)]
    return {"minute": round(s.minute, 1), "units": s.finished(site.takt), "stop_minutes": round(s.stop_minutes, 1), "stopped_by": s.stopped_by,
            "carts": cart_spots(site, s), "risks": risks, "store": {pid: ps.store_boxes for pid, ps in s.parts.items()}}


_habit_cache: OrderedDict = OrderedDict()
_replay_cache: OrderedDict = OrderedDict()
_cache_lock = threading.Lock()
_replay_lock = threading.Lock()


def _remember(cache: OrderedDict, key, make, keep: int):
    with _cache_lock:
        if key in cache:
            cache.move_to_end(key)
            return cache[key]
    value = make()
    with _cache_lock:
        cache[key] = value
        while len(cache) > keep:
            cache.popitem(last=False)
    return value


def shift_habits(site: Site, shift: str):
    return _remember(_habit_cache, (site.id, shift), lambda: habits(db, site, shift), 30)


def now_floor(site: Site) -> dict:
    shift, clock = feed.shift_at(datetime.now(timezone.utc))
    minute = db.last_minute(site.id, shift)
    if minute < 0:  # the new shift has started but the first load has not run yet
        old = feed.earlier(shift)
        if db.last_minute(site.id, old) < 0:
            raise HTTPException(503, "Waking up the factory. Try again in a moment.")
        shift, minute = old, float(SHIFT_MIN)
        clock = SHIFT_MIN + clock
    events = [feed.to_event(r) for r in db.events(site.id, shift, minute)]
    f = frame(site, rebuild(site, events, minute), shift_habits(site, shift))
    return {"site": site.id, "shift": shift, "age_min": round(max(0.0, clock - minute), 1), **f}


def named(site: Site, floor: dict) -> dict:
    """The same floor with names filled in, for the assistant."""
    st = {s.id: s.name for s in site.stations}
    return {"name": site.name, "product": site.product, "minute": floor["minute"], "units": floor["units"], "stop_minutes": floor["stop_minutes"],
            "stopped_by": floor["stopped_by"], "stopped_by_name": site.part(floor["stopped_by"]).name if floor["stopped_by"] else "",
            "carts_total": site.carts, "carts_down": [c["id"] for c in floor["carts"] if c["down"]],
            "parts": [{**r, "id": r["part"], "name": site.part(r["part"]).name, "station_name": st[r["station"]]} for r in floor["risks"]]}


@app.get("/healthz")
def healthz():
    db.rows("SELECT 1 AS ok")
    return {"ok": True}


@app.get("/api/sites")
def get_sites():
    return [s.model_dump(exclude={"costs"}) for s in sites().values()]


_fresh: dict[str, tuple[float, dict]] = {}
_fresh_lock = {s: threading.Lock() for s in sites()}


@app.get("/api/floor")
def get_floor(site: str):
    s = site_or_404(site)
    with _fresh_lock[s.id]:  # many people looking at once share one answer for 3 seconds
        if s.id not in _fresh or _fresh[s.id][0] < time.monotonic() - 3:
            _fresh[s.id] = (time.monotonic(), now_floor(s))
        return _fresh[s.id][1]


@app.get("/api/shifts")
def get_shifts(site: str):
    s = site_or_404(site)
    return {"now": feed.shift_at(datetime.now(timezone.utc))[0], "past": db.past_shifts(s.id)}


@app.get("/api/replay")
def get_replay(site: str, shift: str, request: Request):
    slow_pace.check(request)
    s = site_or_404(site)
    current, _ = feed.shift_at(datetime.now(timezone.utc))
    if shift != current and shift not in db.past_shifts(s.id, 30):
        raise HTTPException(404, "No such shift.")
    end = db.last_minute(s.id, shift)

    frames = _remember(_replay_cache, (s.id, shift), list, 16)
    with busy, _replay_lock:  # the past never changes, so only add the new frames
        todo = range(len(frames) * 5, int(end) + 1, 5)
        if todo:
            events = [feed.to_event(r) for r in db.events(s.id, shift, end)]
            h = shift_habits(s, shift)
            for t in todo:
                frames.append(frame(s, rebuild(s, events, float(t)), h))
        return {"shift": shift, "frames": list(frames)}


# -- numbers ---------------------------------------------------------------------
@app.get("/api/numbers")
def get_numbers(site: str):
    """KPIs for the last 12 finished shifts: how much, how steady, where it stops and why."""
    s = site_or_404(site)

    def make():
        rows = db.kpis()
        mine = [r for r in rows if r["site"] == s.id][:12]
        names = [r["shift"] for r in mine]
        both = []
        for other in sites().values():
            k = [r for r in rows if r["site"] == other.id][:12]
            if k:
                both.append({"site": other.id, "name": other.name, "icon": other.icon, "running_pct": round(sum(r["running_pct"] for r in k) / len(k), 1),
                             "goal_pct": round(sum(r["goal_pct"] for r in k) / len(k), 1), "money_lost": round(sum(r["money_lost"] for r in k) / len(k))})
        keep = ("shift", "units", "goal", "stops", "stop_minutes", "running_pct", "money_lost")
        return {"shifts": [{k: r[k] for k in keep} for r in reversed(mine)], "stations": db.stop_totals(s.id, "station", names),
                "causes": db.stop_totals(s.id, "cause", names), "plants": both}

    minute = int(time.time() // 60)
    return _remember(_replay_cache, ("numbers", s.id, minute), make, 20)


@app.get("/api/numbers.csv", response_class=PlainTextResponse)
def get_numbers_csv():
    """Every KPI for every plant, for Excel, Power BI, Tableau or pandas."""
    rows = _remember(_replay_cache, ("csv", int(time.time() // 60)), db.kpis, 20)
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return PlainTextResponse(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="lineready-numbers.csv"'})


# -- try it ----------------------------------------------------------------------
class Idea(BaseModel):
    model_config = ConfigDict(extra="forbid")
    site: str
    carts: int = Field(ge=LIMITS["carts"][0], le=LIMITS["carts"][1])
    boxes: int = Field(0, ge=LIMITS["boxes"][0], le=LIMITS["boxes"][1])
    store: int = Field(0, ge=LIMITS["store"][0], le=LIMITS["store"][1])
    speed: int = Field(100, ge=LIMITS["speed"][0], le=LIMITS["speed"][1])
    part: str = ""


@app.post("/api/whatif")
def post_whatif(idea: Idea, request: Request):
    slow_pace.check(request)
    s = site_or_404(idea.site)
    if idea.part and idea.part not in {p.id for p in s.parts}:
        raise HTTPException(404, "No such part.")
    with busy:
        return cached_change(s.model_dump_json(), Change(idea.carts, idea.boxes, idea.store, idea.speed, idea.part), RUNS)


@app.get("/api/bestfix")
def get_bestfix(site: str):
    s = site_or_404(site)
    if s.id not in warm:
        raise HTTPException(503, "Still thinking. Try again in a moment.")
    return warm[s.id][:3]


# -- check -----------------------------------------------------------------------
class Sheet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    csv: str = Field(max_length=100_000)
    takt: float = Field(4, ge=1, le=60)
    carts: int = Field(2, ge=1, le=12)


@app.get("/api/template.csv", response_class=PlainTextResponse)
def get_template(site: str = "oak", broken: bool = False):
    rows = checker.site_to_rows(site_or_404(site))
    if broken:  # a practice file with mistakes to find
        rows[0]["refill_at"], rows[2]["station"], rows[6]["pieces_per_box"] = 0.4, "", "lots"
        rows[10]["truck_boxes"] = 1
        rows.append(dict(rows[4]))
    return PlainTextResponse(checker.to_csv(rows), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="parts-{site}.csv"'})


@app.post("/api/check")
def post_check(sheet: Sheet, request: Request):
    slow_pace.check(request)
    base = sites()["oak"] if "oak" in sites() else next(iter(sites().values()))
    try:
        result = checker.check_rows(checker.read_csv(sheet.csv.encode()), sheet.takt, sheet.carts, base)
        fixed_site = checker.rows_to_site(result["fixed"], sheet.takt, result["carts"], base)
        out = {**result, "fixed_csv": checker.to_csv(result["fixed"]), "before": None, "after": None}
        with busy:
            if result["can_run"]:
                raw = checker.clean_types(checker.read_csv(sheet.csv.encode()))
                out["before"] = cached_change(checker.rows_to_site(raw, sheet.takt, sheet.carts, base).model_dump_json(), Change(), 20)["now"]
            out["after"] = cached_change(fixed_site.model_dump_json(), Change(), 20)["now"]
    except checker.BadFile as err:
        raise HTTPException(422, str(err)) from None
    return out


# -- score and ask ------------------------------------------------------------------
@app.get("/api/score")
def get_score():
    bt = json.loads(Path(__file__).with_name("backtest.json").read_text())
    shifts = db.rows("SELECT site, shift, stops, caught, false_alarms, notice, stop_minutes, units FROM shift_scores FINAL ORDER BY shift DESC, site LIMIT 24")
    return {"test": {k: bt[k] for k in ("ours", "old_way", "by_site", "by_notice", "note")}, "shifts": shifts, "health": db.health(),
            "ai": assistant.ai_ready()}


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    site: str
    text: str = Field(min_length=1, max_length=200)
    about: str = Field("", max_length=40)
    earlier: list[Annotated[str, Field(max_length=200)]] = Field([], max_length=3)


@app.post("/api/ask")
def post_ask(q: Question, request: Request):
    ask_pace.check(request)
    s = site_or_404(q.site)
    return assistant.ask(q.text, named(s, now_floor(s)), about_part=q.about, earlier=q.earlier)


@app.get("/api/howto/{doc_id}")
def get_howto(doc_id: str):
    d = next((d for d in assistant.docs() if d.id == doc_id), None)
    if not d:
        raise HTTPException(404, "No such page.")
    return {"id": d.id, "title": d.title, "text": d.text}


if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not here.")
        f = (DIST / path).resolve()
        return FileResponse(f if path and f.is_file() and DIST.resolve() in f.parents else DIST / "index.html")

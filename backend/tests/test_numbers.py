import csv
import io
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from lineready import api, feed, pipeline
from lineready.config import sites

NOW = datetime(2026, 12, 22, 9, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def full(db):
    for s in sites().values():
        pipeline.load(db, s, NOW)
        pipeline.explain_stops(db, s, NOW)
    return db


def test_sql_numbers_match_what_really_happened(full):
    rows = full.kpis()
    assert len(rows) == 24  # 12 finished shifts at each of 2 plants
    for r in rows:
        site = sites()[r["site"]]
        real = feed.truth(site, r["shift"])
        # the log shows when a unit starts, not when it ends, so the one on the line at the bell can land in either shift
        assert abs(r["units"] - real.units) <= 1 and r["stops"] == len(real.stops)
        assert r["stop_minutes"] == pytest.approx(real.stop_minutes, abs=0.2)
        assert r["running_pct"] == pytest.approx(100 * (1 - real.stop_minutes / 480), abs=0.1)
        assert r["money_lost"] == pytest.approx(real.stop_minutes * site.costs.line_stop_per_min, abs=site.costs.line_stop_per_min * 0.02 + 1)
        assert r["goal"] == round(480 / site.takt)


def test_unfinished_shift_is_left_out(full):
    assert feed.shift_at(NOW)[0] not in {r["shift"] for r in full.kpis()}


def test_every_stop_is_explained_once(full, site):
    shifts = [r["shift"] for r in full.kpis() if r["site"] == site.id]
    real = [s for n in shifts for s in feed.truth(site, n).stops]
    for by in ("station", "cause", "part"):
        t = full.stop_totals(site.id, by, shifts)
        assert sum(x["stops"] for x in t) == len(real)
        assert sum(x["minutes"] for x in t) == pytest.approx(sum(s["minutes"] for s in real), abs=0.5)
        assert t == sorted(t, key=lambda x: -x["minutes"])
    assert pipeline.explain_stops(full, site, NOW) == []


def test_causes_are_usually_right(full):
    """Compare the reason we wrote down with the hidden trouble that was really going on."""
    fits = {"late_truck": {"late_truck"}, "empty_store": {"late_truck", "waste"}, "missed_call": {"missed_call"}, "cart_down": {"cart_down"},
            "waste": {"waste"}, "waiting": {"cart_down", "waste"}, "on_the_way": {"cart_down", "waste", "missed_call"}}
    good = n = 0
    for r in full.rows("SELECT * FROM stop_log FINAL WHERE part != ''"):
        troubles = {t.kind for t in feed.truth(sites()[r["site"]], r["shift"]).troubles
                    if t.start - 5 <= r["minute"] <= t.start + t.length + 90 and (t.kind == "cart_down" or t.part == r["part"])}
        n += 1
        good += bool(troubles & fits.get(r["cause"], set()))
    assert n >= 10 and good / n >= 0.7, (good, n)


def test_numbers_api_and_export_agree(full, monkeypatch):
    monkeypatch.setattr(api, "db", full)
    api._replay_cache.clear()
    web = TestClient(api.app)
    j = web.get("/api/numbers?site=oak").json()
    table = list(csv.DictReader(io.StringIO(web.get("/api/numbers.csv").text)))
    assert len(j["shifts"]) == 12 and [s["shift"] for s in j["shifts"]] == sorted(s["shift"] for s in j["shifts"])
    assert {p["site"] for p in j["plants"]} == {"oak", "river"} and len(table) == 24
    for s in j["shifts"]:
        row = next(r for r in table if r["site"] == "oak" and r["shift"] == s["shift"])
        assert float(row["units"]) == s["units"] and float(row["money_lost"]) == s["money_lost"]
    assert {"plant", "day", "shift_name", "goal_pct", "running_pct"} <= set(table[0])
    assert web.get("/api/numbers?site=nope").status_code == 404

import pytest
from pydantic import ValidationError

from lineready.config import SHIFT_MIN, Site
from lineready.sim import Trouble, run_shift


def test_same_seed_same_shift(site):
    a, b = run_shift(site, "x"), run_shift(site, "x")
    assert a.events == b.events and a.stops == b.stops
    assert run_shift(site, "y").events != a.events


def test_calm_shift_never_stops(site):
    for i in range(10):
        r = run_shift(site, f"calm{i}", troubles=[])
        assert r.stops == []
        assert r.units == pytest.approx(SHIFT_MIN / site.takt, rel=0.03)


def test_logging_does_not_change_what_happens(site):
    for i in range(5):
        a, b = run_shift(site, f"s{i}"), run_shift(site, f"s{i}", log=False)
        assert (a.units, a.stops, a.trips) == (b.units, b.stops, b.trips) and b.events == []


def test_parts_are_never_created_or_lost(site):
    """Boxes out of the storeroom = boxes delivered + boxes still riding on a cart."""
    for i in range(10):
        r = run_shift(site, f"mass{i}")
        store = {p.id: p.store_boxes for p in site.parts}
        riding = dict.fromkeys(store, 0)
        for e in r.events:
            if e.kind == "truck":
                store[e.part] += e.qty
            elif e.kind == "load":
                store[e.part] -= e.qty
                riding[e.part] += e.qty
            elif e.kind == "deliver":
                riding[e.part] -= e.qty
            assert all(v >= 0 for v in store.values()) and all(v >= 0 for v in riding.values())


def test_line_pile_matches_the_books_when_nothing_is_wasted(site):
    r = run_shift(site, "books", troubles=[])
    pile = {p.id: p.max_boxes * p.box for p in site.parts}
    for e in r.events:
        if e.kind == "build":
            for p in site.parts:
                pile[p.id] -= p.per_unit
        elif e.kind == "deliver":
            pile[e.part] += e.qty * site.part(e.part).box
        elif e.kind == "count":
            assert e.qty == pile[e.part]


def test_events_are_in_time_order_and_inside_the_shift(site):
    m = [e.minute for e in run_shift(site, "order").events]
    assert m == sorted(m) and m[0] >= 0 and m[-1] <= SHIFT_MIN


def test_hidden_trouble_is_not_in_the_log(site):
    t = [Trouble("waste", 60, 200, part=site.parts[0].id, factor=2.0), Trouble("missed_call", 60, 60, part=site.parts[1].id)]
    kinds = {e.kind for e in run_shift(site, "hide", troubles=t).events}
    assert kinds <= {"build", "stop", "start", "call", "load", "deliver", "truck", "cart_down", "cart_up", "count"}


def test_a_very_late_truck_stops_the_line(oak):
    empty = oak.model_copy(update={"parts": [p.model_copy(update={"store_boxes": 0}) if p.id == "frames" else p for p in oak.parts]})
    r = run_shift(empty, "late", troubles=[Trouble("late_truck", 0, 200, part="frames")])
    assert r.stop_minutes > 60 and r.stops[0]["part"] == "frames"


def test_a_stop_at_the_end_of_the_shift_counts_to_the_last_minute(oak):
    found = 0
    for i in range(150):
        r = run_shift(oak, f"end{i}")
        last = [e for e in r.events if e.kind in ("stop", "start")][-1:]
        if last and last[0].kind == "stop":
            found += 1
            assert r.stops[-1]["start"] + r.stops[-1]["minutes"] == pytest.approx(SHIFT_MIN, abs=0.02)
    assert found


def test_bad_setup_is_refused(oak):
    d = oak.model_dump()
    d["parts"][0]["station"] = "nowhere"
    with pytest.raises(ValidationError):
        Site.model_validate(d)
    d = oak.model_dump()
    d["parts"][1]["id"] = d["parts"][0]["id"]
    with pytest.raises(ValidationError):
        Site.model_validate(d)

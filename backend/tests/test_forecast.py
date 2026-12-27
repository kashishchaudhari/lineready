import json
from pathlib import Path

import pytest

from lineready import backtest
from lineready.forecast import ACTIONS, RED, YELLOW, forecast
from lineready.sim import Event, Trouble, run_shift
from lineready.state import learn_habits, rebuild


@pytest.fixture(scope="module")
def habits(oak):
    return learn_habits(oak, [run_shift(oak, f"h{i}").events for i in range(12)])


def look(site, events, t, h, part):
    return next(r for r in forecast(site, rebuild(site, events, t), h) if r.part == part)


def test_rebuild_matches_the_real_pile_when_nothing_is_wasted(site):
    r = run_shift(site, "calm", troubles=[])
    for t in (50, 200, 400):
        s = rebuild(site, r.events, t)
        counted = {e.part: e.qty for e in r.events if e.kind == "count" and e.minute <= t}
        assert s.units == sum(e.kind == "build" and e.minute <= t for e in r.events)
        assert all(ps.use_factor == 1.0 for ps in s.parts.values()) and set(counted) <= set(s.parts)


def test_forecast_never_uses_the_future(site):
    r = run_shift(site, "peek")
    h = learn_habits(site, [])
    for t in (60, 180, 333):
        past = [e for e in r.events if e.minute <= t]
        assert forecast(site, rebuild(site, r.events, t), h) == forecast(site, rebuild(site, past, t), h)


def test_calm_floor_is_all_green(oak, habits):
    r = run_shift(oak, "calm", troubles=[])
    for t in range(20, 480, 40):
        reds = [x.part for x in forecast(oak, rebuild(oak, r.events, t), habits) if x.level in ("red", "out")]
        assert reds == [], (t, reds)


def test_missed_call_is_spotted_with_the_right_advice(oak, habits):
    r = run_shift(oak, "mc", troubles=[Trouble("missed_call", 0, 300, part="fans")])
    stop = next(s for s in r.stops if "fans" in s["parts"])["start"]
    x = look(oak, r.events, stop - 12, habits, "fans")
    assert x.level == "red" and x.cause == "missed_call" and x.action == "ask_refill"
    assert x.minutes_left == pytest.approx(12, abs=5)


def test_empty_storeroom_says_call_the_truck(oak, habits):
    site = oak.model_copy(update={"parts": [p.model_copy(update={"store_boxes": 0}) if p.id == "doors" else p for p in oak.parts]})
    r = run_shift(site, "lt", troubles=[Trouble("late_truck", 0, 250, part="doors")])
    stop = next(s for s in r.stops if "doors" in s["parts"])["start"]
    x = look(site, r.events, stop - 10, habits, "doors")
    assert x.level == "red" and x.action == "call_truck"


def test_stopped_part_is_shown_as_out(oak, habits):
    r = run_shift(oak, "mc", troubles=[Trouble("missed_call", 0, 300, part="fans")])
    s = next(s for s in r.stops if "fans" in s["parts"])
    x = look(oak, r.events, s["start"] + 2, habits, s["part"])
    assert (x.level, x.risk, x.minutes_left) == ("out", 1.0, 0.0)


def test_counts_reveal_waste(oak):
    r = run_shift(oak, "w", troubles=[Trouble("waste", 0, 480, part="cells", factor=2.0)])
    assert rebuild(oak, r.events, 250).parts["cells"].use_factor == pytest.approx(2.0, abs=0.25)
    assert rebuild(oak, r.events, 250).parts["fans"].use_factor == 1.0


def test_works_on_the_very_first_minute_with_no_history(site):
    out = forecast(site, rebuild(site, [], 0), learn_habits(site, []))
    assert len(out) == len(site.parts) and all(r.level == "green" for r in out)


def test_everything_shown_makes_sense(site):
    h = learn_habits(site, [])
    for i in range(6):
        r = run_shift(site, f"sane{i}")
        for t in range(0, 481, 60):
            for x in forecast(site, rebuild(site, r.events, t), h):
                assert 0 <= x.risk <= 1 and 0 <= x.fill <= 1 and x.minutes_left >= 0 and x.boxes >= 0
                assert x.action == ACTIONS[x.cause] and x.level in ("green", "yellow", "red", "out")
                assert x.level == "out" or (x.level == "red") == (x.risk >= RED - 0.0006) and (x.level == "green") == (x.risk < YELLOW + 0.0006 and x.risk < YELLOW)


def test_unknown_parts_in_events_do_not_crash(oak):
    rebuild(oak, [Event(1, "deliver", part="ghost", qty=2), Event(2, "stop", part="ghost"), Event(3, "count", part="ghost", qty=1)], 10)


def test_judge_counts_hits_and_false_alarms():
    row = {"ticks": [15, 20, 25, 30, 35, 40, 200, 205], "ours": {"a": [0, .9, .9, .9, .9, 0, 0, 0], "b": [0, 0, 0, 0, 0, 0, .9, 0]},
           "stops": [{"part": "a", "parts": ["a"], "start": 37, "minutes": 5}, {"part": "b", "parts": ["b"], "start": 100, "minutes": 5}]}
    j = backtest.judge([row], "ours", 0.5, need=10)
    assert (j["caught"], j["stops"], j["alarms"], j["false_per_shift"], j["notice_min"]) == (1, 2, 2, 1.0, 17)


def test_saved_scores_match_the_limit_in_use():
    saved = json.loads(Path(backtest.__file__).with_name("backtest.json").read_text())
    assert saved["red"] == RED and saved["ours"]["shifts"] >= 200
    assert {r["need"] for r in saved["by_notice"]} == set(backtest.NOTICES)

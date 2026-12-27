import json
from datetime import datetime, timedelta, timezone

import pytest

from lineready import feed, pipeline

NOW = datetime(2026, 12, 20, 11, 7, tzinfo=timezone.utc)


def test_shift_clock():
    assert feed.shift_at(datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc)) == ("2026-01-02A", 0)
    assert feed.shift_at(datetime(2026, 1, 2, 23, 59, tzinfo=timezone.utc)) == ("2026-01-02C", 479)
    assert feed.earlier("2026-01-01A") == "2025-12-31C" and feed.earlier("2026-01-01C", 2) == "2026-01-01A"
    assert feed.shift_at(feed.shift_start("2026-03-01B")) == ("2026-03-01B", 0)


def test_feed_pieces_add_up_to_the_whole(site):
    whole = feed.read_feed(site, "2026-12-20A", -1, 480)
    parts = [r for a in range(-1, 480, 13) for r in feed.read_feed(site, "2026-12-20A", a, a + 13)]
    assert sorted(map(json.dumps, whole)) == sorted(map(json.dumps, parts))


def test_clean_keeps_good_rows_and_explains_bad_ones(oak):
    ok = {"id": "1", "minute": 5.0, "kind": "deliver", "part": "fans", "station": "s4", "cart": 1, "qty": 1}
    bad = {"unknown_kind": {"kind": "??"}, "unknown_part": {"part": "???"}, "unknown_station": {"station": "s99"}, "bad_quantity": {"qty": -1}, "bad_time": {"minute": 999}}
    rows = [ok, dict(ok)] + [{**ok, "id": k, **v} for k, v in bad.items()] + [{**ok, "id": "t", "qty": "many"}, {**ok, "id": "e", "part": ""}]
    good, rejected = pipeline.clean(oak, rows)
    assert good == [ok]
    assert sorted(r["reason"] for r in rejected) == sorted([*bad, "sent_twice", "bad_quantity", "unknown_part"])


def test_full_run_then_repeat_changes_nothing(db, site):
    a = pipeline.load(db, site, NOW)
    n = db.rows("SELECT count() AS n FROM events FINAL WHERE site={s:String}", s=site.id)[0]["n"]
    b = pipeline.load(db, site, NOW)
    assert a["shift"] == "2026-12-20B" and a["loaded"] > 1000 and b["loaded"] == 0
    assert db.rows("SELECT count() AS n FROM events FINAL WHERE site={s:String}", s=site.id)[0]["n"] == n
    truth = {feed.to_event(r).minute for r in db.events(site.id, "2026-12-19A", 480)}
    assert truth == {e.minute for e in feed.truth(site, "2026-12-19A").events}


def test_crash_after_saving_does_not_double_rows(db, site, monkeypatch):
    later = NOW + timedelta(minutes=30)
    note = pipeline._note

    def crash(*a, **k):
        raise ConnectionError("power cut")

    monkeypatch.setattr(pipeline, "_note", crash)
    with pytest.raises(ConnectionError):
        pipeline.load(db, site, later)
    monkeypatch.setattr(pipeline, "_note", note)
    info = pipeline.load(db, site, later)
    rows = db.events(site.id, info["shift"], info["minute"])
    assert len(rows) == len({r["id"] for r in rows}) == len([e for e in feed.truth(site, info["shift"]).events if e.minute <= info["minute"]])


def test_missed_runs_are_caught_up(db, oak):
    info = pipeline.load(db, oak, NOW + timedelta(hours=20))
    assert db.last_minute("oak", feed.earlier(info["shift"], 1)) == 480 and db.last_minute("oak", feed.earlier(info["shift"], 2)) == 480


def test_too_much_broken_data_stops_the_load_and_is_noted(db, oak, monkeypatch):
    real = feed.read_feed
    monkeypatch.setattr(feed, "read_feed", lambda *a: [{**r, "part": "???", "id": r["id"] + str(i)} if i % 3 == 0 else r for i, r in enumerate(real(*a))])
    before = db.rows("SELECT count() AS n FROM runs WHERE ok=0")[0]["n"]
    with pytest.raises(pipeline.DataProblem):
        pipeline.load(db, oak, NOW + timedelta(days=3))
    assert db.rows("SELECT count() AS n FROM runs WHERE ok=0")[0]["n"] == before + 1


def test_predict_saves_one_row_per_part_and_score_runs_once(db, oak):
    pipeline.load(db, oak, NOW)
    risks = pipeline.predict(db, oak, "2026-12-20B", 187.0)
    pipeline.predict(db, oak, "2026-12-20B", 187.0)
    assert len(db.latest_risks("oak", "2026-12-20B")) == len(oak.parts) == len(risks)
    assert len(pipeline.score(db, oak, NOW)) == 6 and pipeline.score(db, oak, NOW) == []
    assert all(r["caught"] <= r["stops"] for r in db.rows("SELECT * FROM shift_scores FINAL"))

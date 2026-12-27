import sys
from pathlib import Path

import pytest

pytest.importorskip("statsmodels")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "analysis"))

import ask_the_data  # noqa: E402
import levers  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from lineready import pipeline  # noqa: E402
from lineready.config import sites  # noqa: E402


def test_analysis_finds_effects_that_we_planted():
    rng = np.random.default_rng(1)
    df = pd.DataFrame([{"shift": s, "cart": c, "box": b, "stock": k, "speed": v, "stop_min": 30 + s % 7 - 8 * c - 5 * b + 3 * v + 4 * c * b + rng.normal(0, 1)}
                       for s in range(40) for c in (0, 1) for b in (0, 1) for k in (0, 1) for v in (0, 1)])
    e, _ = levers.analyse(df)
    assert e.effect["cart"] == pytest.approx(-6, abs=.4) and e.effect["box"] == pytest.approx(-3, abs=.4) and e.effect["speed"] == pytest.approx(3, abs=.4)
    assert e.effect["cart:box"] == pytest.approx(4, abs=.6) and e.low["stock"] < 0 < e.high["stock"]


def test_experiment_is_complete_and_repeatable():
    a, b = levers.run(3, 2), levers.run(3, 2)
    assert len(a) == 3 * 16 * len(sites()) and a.equals(b) and not a.duplicated(["site", "shift", "cart", "box", "stock", "speed"]).any()
    assert "Which change matters most?" in levers.report(levers.run(8, 2))


def test_quick_questions_match_the_store(db):
    pipeline.run_once(db)
    df = ask_the_data.load(ask_the_data.engine())
    assert len(df) == len(db.kpis()) == 24 and df["money_lost"].sum() == pytest.approx(sum(r["money_lost"] for r in db.kpis()))
    assert set(ask_the_data.by_shift_type(df).columns) == {"Night", "Day", "Evening"} and len(ask_the_data.worst(df)) == 5

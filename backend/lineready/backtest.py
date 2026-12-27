"""Do the warnings work? Replay hundreds of shifts, warn using only the past, then check the future.

Limits are picked on training shifts and scored on different shifts. The old way ("warn when the
box pile is low") gets the same treatment, so the comparison is fair.
"""

from __future__ import annotations

import json
import os
import statistics as st
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .config import SHIFT_MIN, sites
from .forecast import HORIZON, forecast
from .sim import run_shift
from .state import learn_habits, rebuild

OUT = Path(__file__).with_name("backtest.json")
STEP = 5
STAY_ON = 0.6
NOTICES = (5, 10, 15, 20)  # minutes a person has to act
_habits: dict = {}


def habits_for(site_id: str):
    if site_id not in _habits:
        s = sites()[site_id]
        _habits[site_id] = learn_habits(s, [run_shift(s, f"{site_id}|past{i}").events for i in range(20)])
    return _habits[site_id]


def score_table(args) -> dict:
    """One shift -> for each tick and part: our risk and the simple pile height."""
    site_id, seed = args
    site, h = sites()[site_id], habits_for(site_id)
    res = run_shift(site, f"{site_id}|{seed}")
    ours, pile = {p.id: [] for p in site.parts}, {p.id: [] for p in site.parts}
    ticks = list(range(15, SHIFT_MIN, STEP))
    for t in ticks:
        for r in forecast(site, rebuild(site, res.events, t), h):
            ours[r.part].append(r.risk)
            pile[r.part].append(1 - min(1.0, r.boxes / site.part(r.part).max_boxes))
    stops = [s for s in res.stops if s["minutes"] >= 1 and s["start"] >= 20]
    return {"site": site_id, "ticks": ticks, "ours": ours, "pile": pile, "stops": stops}


def judge(rows: list[dict], key: str, limit: float, need: int = 10) -> dict:
    caught, total, notice, false, alarms = 0, 0, [], 0, 0
    for row in rows:
        ticks = row["ticks"]
        for part, series in row[key].items():
            starts = [s["start"] for s in row["stops"] if part in s["parts"]]
            runs, cur = [], None
            for t, v in zip(ticks, series, strict=True):
                if v >= limit or (cur and v >= limit * STAY_ON):  # no flicker: stay on until clearly better
                    cur = [cur[0], t] if cur else [t, t]
                elif cur:
                    runs.append(cur)
                    cur = None
            if cur:
                runs.append(cur)
            for s0 in starts:
                total += 1
                before = [a for a, b in runs if a <= s0 - need and b >= s0 - STEP - need]
                if before:
                    caught += 1
                    notice.append(s0 - before[-1])
            alarms += len(runs)
            false += sum(1 for a, b in runs if not any(a <= s0 <= b + HORIZON for s0 in starts))
    n = max(1, len(rows))
    return {"limit": round(limit, 3), "caught": caught, "stops": total, "caught_share": round(caught / max(1, total), 3),
            "notice_min": round(st.median(notice), 1) if notice else 0, "false_per_shift": round(false / n, 2),
            "alarms": alarms, "right_share": round(1 - false / max(1, alarms), 3), "shifts": len(rows)}


def run(train: int = 80, test: int = 150, workers: int | None = None, fresh: str = "test") -> dict:
    ids = list(sites())
    jobs = [(s, f"train{i}") for s in ids for i in range(train)] + [(s, f"{fresh}{i}") for s in ids for i in range(test)]
    with ProcessPoolExecutor(workers or min(6, os.cpu_count() or 2)) as ex:
        rows = list(ex.map(score_table, jobs, chunksize=4))
    tr, te = rows[: train * len(ids)], rows[train * len(ids):]
    grid = [i / 20 for i in range(1, 20)]
    curve = {k: [judge(tr, k, g) for g in grid] for k in ("ours", "pile")}

    def value(j):  # judgement call: one missed stop is as bad as five false alarms
        return j["caught"] - (j["false_per_shift"] * j["shifts"]) / 5

    pick = max(curve["ours"], key=value)
    notice = []
    for need in NOTICES:  # each way gets its own best limit for each amount of notice
        row = {"need": need}
        for k, name in (("ours", "ours"), ("pile", "old_way")):
            best = max((judge(tr, k, g, need) for g in grid), key=value)
            row[name] = judge(te, k, best["limit"], need)
        notice.append(row)
    old = max(curve["pile"], key=value)
    return {"horizon_min": HORIZON, "red": pick["limit"], "by_notice": notice,
            "ours": judge(te, "ours", pick["limit"]), "old_way": judge(te, "pile", old["limit"]),
            "by_site": {s: judge([r for r in te if r["site"] == s], "ours", pick["limit"]) for s in ids},
            "train_curve": curve, "note": "Simulated shifts. Limits chosen on training shifts, scored on held-out shifts."}


if __name__ == "__main__":
    import sys
    result = run(fresh=sys.argv[1] if len(sys.argv) > 1 else "test")
    OUT.write_text(json.dumps(result, indent=1))
    for k in ("ours", "old_way"):
        print(k, json.dumps(result[k]))
    print("by_site", json.dumps(result["by_site"]))
    for k in ("ours", "pile"):
        print("train", k, [(c["limit"], c["caught_share"], c["false_per_shift"]) for c in result["train_curve"][k] if c["limit"] >= 0.3])
    for row in result["by_notice"]:
        print("notice", row["need"], {k: (row[k]["limit"], row[k]["caught_share"], row[k]["false_per_shift"]) for k in ("ours", "old_way")})

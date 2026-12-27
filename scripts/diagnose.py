"""Where do wrong warnings come from? Compares predicted risk with what really happened, by cause."""
import sys, collections
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from lineready.backtest import habits_for
from lineready.config import sites, SHIFT_MIN
from lineready.forecast import forecast, HORIZON
from lineready.sim import run_shift
from lineready.state import rebuild

def one(a):
    sid, i = a; site, h = sites()[sid], habits_for(sid); r = run_shift(site, f"{sid}|diag{i}"); out = []
    for t in range(15, SHIFT_MIN - HORIZON, 5):
        for x in forecast(site, rebuild(site, r.events, t), h):
            hit = any(x.part in s["parts"] and t <= s["start"] <= t + HORIZON for s in r.stops)
            if x.level != "out": out.append((x.cause if x.risk >= .2 else "ok", x.risk, hit))
    return out
if __name__ == "__main__":
    with ProcessPoolExecutor(6) as ex: rows = [y for o in ex.map(one, [(s, i) for s in sites() for i in range(40)], chunksize=4) for y in o]
    print("calibration  risk band -> really ran out")
    for lo in (0, .05, .2, .4, .6, .8, .95):
        hi = {0: .05, .05: .2, .2: .4, .4: .6, .6: .8, .8: .95, .95: 1.01}[lo]; b = [z for z in rows if lo <= z[1] < hi]
        print(f"  {lo:.2f}-{hi:.2f} n={len(b):6} actual={sum(z[2] for z in b)/max(1,len(b)):.2f}")
    c = collections.defaultdict(list)
    for cause, risk, hit in rows: c[cause].append((risk, hit))
    for k, v in sorted(c.items(), key=lambda kv: -len(kv[1])): print(f"  {k:12} n={len(v):6} predicted={sum(a for a,_ in v)/len(v):.2f} actual={sum(b for _,b in v)/len(v):.2f}")

"""List stoppages we failed to warn about 10 minutes ahead, and what trouble caused them."""
import sys, collections
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from lineready.backtest import habits_for
from lineready.config import sites
from lineready.forecast import forecast
from lineready.sim import run_shift
from lineready.state import rebuild
def one(a):
    sid, i = a; site, h = sites()[sid], habits_for(sid); r = run_shift(site, f"{sid}|diag{i}"); out = []
    for s in r.stops:
        if s["minutes"] < 1 or s["start"] < 30: continue
        for part in s["parts"]:
            t = s["start"] - 10; st = rebuild(site, r.events, t); x = next(z for z in forecast(site, st, h) if z.part == part); ps = st.parts[part]
            tr = sorted({q.kind for q in r.troubles if q.start - 5 <= s["start"] <= q.start + q.length + 60 and (q.kind == "cart_down" or q.part == part)})
            out.append((sid, x.risk, x.cause, tuple(tr), round(ps.pieces / site.part(part).per_unit, 1), ps.call_at and round(t - ps.call_at), ps.loaded_at and round(t - ps.loaded_at), ps.store_boxes, len(st.carts_down)))
    return out
if __name__ == "__main__":
    with ProcessPoolExecutor(6) as ex: rows = [y for o in ex.map(one, [(s, i) for s in sites() for i in range(80)], chunksize=4) for y in o]
    for sid in sites():
        r = [x for x in rows if x[0] == sid]; m = [x for x in r if x[1] < .65]; print(sid, "stops", len(r), "risk<.65:", len(m))
        for k, n in collections.Counter((x[2], x[3]) for x in m).most_common(7): print("  ", n, k)
        for x in m[:9]: print("     risk %.2f cause=%s trouble=%s units_left=%s call_age=%s load_age=%s store=%s down=%s" % x[1:])

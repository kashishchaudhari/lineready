"""Is the pretend factory believable? Calm shifts should barely stop; troubled ones should stop a little."""
import sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from lineready.config import sites
from lineready.sim import run_shift

def one(a):
    sid, seed, calm = a
    r = run_shift(sites()[sid], f"cal{seed}", troubles=[] if calm else None)
    return sid, calm, len([s for s in r.stops if s["minutes"] >= 1]), r.stop_minutes, r.units, r.trips, len(r.events)

if __name__ == "__main__":
    t = time.time(); N = 80
    jobs = [(s, i, c) for s in sites() for c in (True, False) for i in range(N)]
    with ProcessPoolExecutor(6) as ex: rows = list(ex.map(one, jobs, chunksize=8))
    for s in sites():
        for c in (True, False):
            r = [x for x in rows if x[0] == s and x[1] == c]; m = lambda i: sum(x[i] for x in r) / len(r)
            print(f"{s:6} {'calm   ' if c else 'trouble'} stops/shift={m(2):.2f} stop_min={m(3):.1f} units={m(4):.0f} trips={m(5):.0f} events={m(6):.0f} shifts_with_stop={sum(x[2]>0 for x in r)/len(r):.0%}")
    print(f"{len(jobs)} shifts in {time.time()-t:.1f}s")

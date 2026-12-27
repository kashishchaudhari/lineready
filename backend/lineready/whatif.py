"""Try a change on a pretend factory before trying it on the real one.

"Now" and "your idea" face exactly the same luck (same late trucks, same broken carts), so the
difference between them comes from the change. If the difference could just be luck, we say so.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

from .config import Site
from .sim import run_shift

LIMITS = {"carts": (1, 6), "boxes": (0, 3), "store": (0, 8), "speed": (80, 130)}


@dataclass(frozen=True)
class Change:
    carts: int | None = None
    boxes: int = 0  # extra boxes beside the line
    store: int = 0  # extra boxes in the storeroom
    speed: int = 100  # percent of today's line speed
    part: str = ""  # only change this part ("" = every part)


def apply(site: Site, c: Change) -> Site:
    parts = [
        p if c.part and p.id != c.part else p.model_copy(update={
            "max_boxes": p.max_boxes + c.boxes, "call_boxes": p.call_boxes + c.boxes,
            "store_boxes": p.store_boxes + c.store})
        for p in site.parts
    ]
    return site.model_copy(update={"parts": parts, "carts": c.carts or site.carts, "takt": site.takt * 100 / c.speed})


def shift_cost(site: Site, base: Site, stop_min: float, trips: float) -> float:
    was = {p.id: p.max_boxes + p.store_boxes for p in base.parts}
    extra = sum(p.max_boxes + p.store_boxes - was[p.id] for p in site.parts)
    k = base.costs
    return stop_min * k.line_stop_per_min + site.carts * k.cart_per_shift + extra * k.box_space_per_shift + trips * k.trip


def simulate(site: Site, base: Site, runs: int, tag: str) -> list[tuple[float, float, int]]:
    rows = []
    for i in range(runs):
        r = run_shift(site, f"{tag}|{i}", log=False)
        rows.append((r.stop_minutes, shift_cost(site, base, r.stop_minutes, r.trips), r.units))
    return rows


def _mean(xs) -> float:
    return sum(xs) / len(xs)


def summary(rows) -> dict:
    return {"stop_min": round(_mean([r[0] for r in rows]), 1), "cost": round(_mean([r[1] for r in rows])),
            "units": round(_mean([r[2] for r in rows]), 1)}


def compare(now: list, idea: list) -> dict:
    """Paired difference with a 95% range. Positive saving = the idea is better."""
    d = [a[1] - b[1] for a, b in zip(now, idea, strict=True)]
    m = _mean(d)
    se = math.sqrt(sum((x - m) ** 2 for x in d) / max(1, len(d) - 1) / len(d))
    low, high = m - 1.96 * se, m + 1.96 * se
    verdict = "better" if low > 0 else "worse" if high < 0 else "same"
    return {"saves": round(m), "low": round(low), "high": round(high), "verdict": verdict}


@lru_cache(maxsize=32)
def _today(site_json: str, runs: int) -> tuple:
    site = Site.model_validate_json(site_json)
    return tuple(simulate(site, site, runs, site.id))


def try_change(site: Site, c: Change, runs: int = 60) -> dict:
    now = list(_today(site.model_dump_json(), runs))
    idea = simulate(apply(site, c), site, runs, site.id)
    return {"now": summary(now), "idea": summary(idea), **compare(now, idea), "runs": runs}


def best_fixes(site: Site, runs: int = 60) -> list[dict]:
    """Try many small changes and rank them by money saved per shift."""
    now = simulate(site, site, runs, site.id)
    blame: dict[str, float] = {}
    for i in range(runs):
        for s in run_shift(site, f"{site.id}|{i}", log=False).stops:
            for p in s["parts"]:
                blame[p] = blame.get(p, 0) + s["minutes"]
    worst = sorted(blame, key=blame.get, reverse=True)[:3]
    ideas = [Change(carts=site.carts + 1), Change(boxes=1), Change(boxes=2), Change(store=3), Change(store=6),
             Change(carts=site.carts + 1, boxes=1), Change(boxes=1, store=3)]
    if site.carts > 1:
        ideas.append(Change(carts=site.carts - 1))
    ideas += [Change(boxes=1, part=p) for p in worst] + [Change(boxes=2, part=p) for p in worst]
    out = []
    for c in ideas:
        rows = simulate(apply(site, c), site, runs, site.id)
        out.append({"carts": c.carts or site.carts, "boxes": c.boxes, "store": c.store, "speed": c.speed,
                    "part": c.part, **summary(rows), **compare(now, rows)})
    good = [o for o in out if o["verdict"] == "better"]
    return sorted(good, key=lambda o: -o["saves"])


@lru_cache(maxsize=256)
def cached_change(site_json: str, c: Change, runs: int) -> dict:
    return try_change(Site.model_validate_json(site_json), c, runs)


@lru_cache(maxsize=16)
def cached_fixes(site_json: str, runs: int) -> list[dict]:
    return best_fixes(Site.model_validate_json(site_json), runs)

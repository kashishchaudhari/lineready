"""Which parts will run out, how soon, how sure are we, and what should a person do?

For each part we play out many possible next hours: how fast it is used, and when the next box
could arrive given what usually happens in this factory. The risk is the share of those futures
in which the part runs out first.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from .config import Part, Site
from .state import FloorState, Habits, PartState

HORIZON = 45  # minutes we look ahead
DRAWS = 400
WASTE_LASTS = 0.5  # chance that waste seen at the last count is still going on
RED, YELLOW = 0.65, 0.25  # red is chosen on training shifts by backtest.py, see backtest.json
FOREVER = 999.0


@dataclass
class Risk:
    part: str
    station: str
    risk: float
    minutes_left: float
    boxes: float
    fill: float
    level: str  # green | yellow | red | out
    cause: str
    action: str
    cart: int = 0

    def dict(self) -> dict:
        return asdict(self)


# cause -> what a person should do. The UI has a picture for each one.
ACTIONS = {
    "ok": "none",
    "late_truck": "call_truck",
    "empty_store": "call_truck",
    "cart_down": "send_helper",
    "missed_call": "ask_refill",
    "waste": "check_waste",
    "on_the_way": "wait",
    "waiting": "hurry_cart",
}


def _arrival(rng, site: Site, h: Habits, s: FloorState, p: Part, ps: PartState, use_per_min: float):
    """Minutes from now until the next box reaches the station, and the reason it is slow."""
    now, n = s.minute, DRAWS
    ride = rng.choice(np.asarray(h.ride[p.station]), n)
    if ps.loaded_at is not None:
        t = np.maximum(0.5, ride - (now - ps.loaded_at))
        if ps.cart in s.carts_down:
            # the cart stops where it is, so the driving is done and only the fix is left
            return _rest(rng, h.repair, now - s.carts_down[ps.cart], (2, 25)) + 1, "cart_down"
        return t, "on_the_way"

    why = "waiting"
    if ps.call_at is None:
        level = p.call_boxes * p.box
        if ps.pieces <= level * 0.92:
            # it is low, and nobody has asked for more: the refill card was probably missed
            low_for = (level - ps.pieces) / use_per_min
            start, why = _rest(rng, h.ask_late, low_for, (3, 40)), "missed_call"
        else:
            start = (ps.pieces - level) / use_per_min * rng.uniform(0.95, 1.05, n)
        age = 0.0
    else:
        start, age = np.zeros(n), now - ps.call_at

    wait = _rest(rng, h.wait_down if s.carts_down else h.wait, age, (1, 30))
    if s.carts_down:
        if len(s.carts_down) >= site.carts:
            fixed = _rest(rng, h.repair, now - max(s.carts_down.values()), (2, 25))
            wait = np.minimum(wait, fixed + rng.uniform(0, 6, n))
        why = "cart_down" if why == "waiting" else why
    if ps.store_boxes < 1:
        plan = p.truck_first + ps.trucks_seen * p.truck_every
        overdue = now - plan
        usual = np.asarray(h.truck_late)
        later = usual[usual > overdue]
        eta = rng.choice(later, n) - overdue if len(later) >= 3 else rng.uniform(5, 90, n)
        start = np.maximum(start, eta)
        why = "late_truck" if overdue > 10 else "empty_store"
    return start + wait + ride, why


def _rest(rng, usual: list[float], age: float, unsure: tuple[float, float]):
    """It has taken `age` minutes so far. How much longer, going by the times that took at least this long?"""
    left = np.asarray([u for u in usual if u > age])
    return rng.choice(left, DRAWS) - age if len(left) >= 3 else rng.uniform(*unsure, DRAWS)


def forecast(site: Site, s: FloorState, h: Habits, red: float = RED, yellow: float = YELLOW,
             seed: int = 7) -> list[Risk]:
    out = []
    for i, p in enumerate(site.parts):
        rng = np.random.default_rng([seed, i, int(s.minute * 10)])
        ps = s.parts[p.id]
        per_unit = p.per_unit * ps.use_factor
        # waste spotted at the last count may have stopped since, so play out both stories
        if ps.use_factor > 1:
            use = np.where(rng.random(DRAWS) < WASTE_LASTS, per_unit, p.per_unit)
        else:  # nothing spotted yet, but some waste always hides between counts
            use = p.per_unit * rng.choice(np.asarray(h.use_seen), DRAWS)
        # counts go stale, so be less sure about how much is left as time passes
        doubt = 0.02 + 0.0012 * (s.minute - ps.counted_at)
        left_now = ps.last_count + ps.in_since_count - (s.units - ps.built_at_count) * use
        pieces = np.maximum(0, left_now * rng.normal(1, min(0.1, doubt), DRAWS))
        next_unit = max(0.0, s.last_build + site.takt - s.minute)
        empty = next_unit + np.floor(pieces / use) * site.takt * rng.uniform(0.97, 1.03, DRAWS)
        if s.stopped_by and s.stopped_by != p.id:
            empty = empty + rng.uniform(1, 12, DRAWS)  # a stopped line uses nothing
        arrive, why = _arrival(rng, site, h, s, p, ps, per_unit / site.takt)
        risk = float(np.mean((empty < arrive) & (empty < HORIZON)))
        left = float(ps.pieces / per_unit * site.takt)
        out_now = s.stopped_by == p.id
        level = "out" if out_now else "red" if risk >= red else "yellow" if risk >= yellow else "green"
        cause = why
        if level == "green":
            cause = "ok"
        elif ps.use_factor > 1.25 and why in ("waiting", "on_the_way"):
            cause = "waste"
        out.append(Risk(
            part=p.id, station=p.station, risk=round(1.0 if out_now else risk, 3),
            minutes_left=round(0.0 if out_now else min(FOREVER, left), 1), boxes=round(ps.pieces / p.box, 2),
            fill=round(min(1.0, ps.pieces / (p.max_boxes * p.box)), 3), level=level, cause=cause,
            action=ACTIONS[cause], cart=ps.cart if ps.loaded_at is not None else 0))
    return sorted(out, key=lambda r: (-r.risk, r.minutes_left))

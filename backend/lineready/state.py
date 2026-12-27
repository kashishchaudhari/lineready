"""Rebuild the floor from the event log. Uses only events a real plant system would have."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from .config import Site
from .sim import Event


@dataclass
class PartState:
    pieces: float
    counted_at: float = 0.0
    use_factor: float = 1.0  # real use / planned use, learned from counts
    call_at: float | None = None  # a refill was asked for and has not been loaded
    loaded_at: float | None = None  # a cart is bringing it
    cart: int = 0
    store_boxes: float = 0
    trucks_seen: int = 0
    built_at_count: int = 0
    in_since_count: float = 0.0
    last_count: float = 0.0


@dataclass
class FloorState:
    minute: float
    units: int = 0  # started, including the one on the line now
    last_build: float = 0.0
    stopped_by: str = ""
    stopped_since: float | None = None
    stop_minutes: float = 0.0
    carts_down: dict[int, float] = field(default_factory=dict)
    parts: dict[str, PartState] = field(default_factory=dict)

    def finished(self, takt: float) -> int:
        working = self.units > 0 and self.stopped_since is None and self.minute < self.last_build + takt
        return self.units - int(working)


def rebuild(site: Site, events: Iterable[Event], minute: float) -> FloorState:
    s = FloorState(minute=minute)
    for p in site.parts:
        full = float(p.max_boxes * p.box)
        s.parts[p.id] = PartState(pieces=full, store_boxes=p.store_boxes, last_count=full)
    size = {p.id: p.box for p in site.parts}
    for e in events:
        if e.minute > minute:
            break
        ps = s.parts.get(e.part)
        if e.kind == "build":
            s.units += 1
            s.last_build = e.minute
            for p in site.parts:
                q = s.parts[p.id]
                q.pieces = max(0.0, q.pieces - p.per_unit * q.use_factor)
        elif e.kind == "stop":
            s.stopped_by, s.stopped_since = e.part, e.minute
            if ps:
                ps.pieces = 0.0
        elif e.kind == "start":
            s.stop_minutes += e.qty
            s.stopped_by, s.stopped_since = "", None
        elif e.kind == "cart_down":
            s.carts_down[e.cart] = e.minute
        elif e.kind == "cart_up":
            s.carts_down.pop(e.cart, None)
        elif ps is None:
            continue
        elif e.kind == "call":
            ps.call_at = e.minute
        elif e.kind == "load":
            ps.loaded_at, ps.call_at, ps.cart = e.minute, None, e.cart
            ps.store_boxes = max(0, ps.store_boxes - e.qty)
        elif e.kind == "deliver":
            ps.pieces += e.qty * size[e.part]
            ps.in_since_count += e.qty * size[e.part]
            ps.loaded_at = None
        elif e.kind == "truck":
            ps.store_boxes += e.qty
            ps.trucks_seen += 1
        elif e.kind == "count":
            _learn_from_count(site, e, s, ps)
    if s.stopped_since is not None:
        s.stop_minutes += minute - s.stopped_since
    return s


def _learn_from_count(site: Site, e: Event, s: FloorState, ps: PartState) -> None:
    """Compare what a count shows with what should have been used, to spot waste."""
    built = s.units - ps.built_at_count
    planned = built * site.part(e.part).per_unit
    if built >= 5:
        seen = (ps.last_count + ps.in_since_count - e.qty) / planned
        ps.use_factor = 1.0 if abs(seen - 1) < 0.08 else round(max(0.8, min(3.0, seen)), 3)
    ps.pieces, ps.counted_at = float(e.qty), e.minute
    ps.last_count, ps.built_at_count, ps.in_since_count = float(e.qty), s.units, 0.0


@dataclass
class Habits:
    """How long things usually take here, learned from past shifts."""

    wait: list[float]  # refill asked -> on a cart, all carts working
    wait_down: list[float]  # the same, while a cart was broken
    ask_late: list[float]  # pile got low -> somebody asked, when they were late
    ride: dict[str, list[float]]  # on a cart -> at the station
    truck_late: list[float]  # truck arrival minus plan
    repair: list[float]  # cart broken -> fixed
    use_seen: list[float]  # real use / planned use at each count (1 = nothing wasted)
    shifts: int = 0


def learn_habits(site: Site, shifts: list[list[Event]]) -> Habits:
    wait, wait_down, late, repair, ask_late = [], [], [], [], []
    ride: dict[str, list[float]] = {st.id: [] for st in site.stations}
    use_seen: list[float] = []
    for events in shifts:
        asked, loaded, down = {}, {}, {}
        seen = {p.id: 0 for p in site.parts}
        low_since, pile = {}, {p.id: float(p.max_boxes * p.box) for p in site.parts}
        bumped: set[str] = set()  # refills that waited while a cart was broken
        checked = {p.id: 0 for p in site.parts}
        built = 0
        for e in events:
            if e.kind == "build":
                built += 1
                for p in site.parts:
                    pile[p.id] -= p.per_unit
                    if pile[p.id] <= p.call_boxes * p.box and p.id not in low_since:
                        low_since[p.id] = e.minute
            elif e.kind == "count":
                n, checked[e.part] = built - checked[e.part], built
                if n >= 5:
                    use_seen.append(max(1.0, 1 + (pile[e.part] - e.qty) / (n * site.part(e.part).per_unit)))
                pile[e.part] = e.qty
            elif e.kind == "call":
                late_by = e.minute - low_since.get(e.part, e.minute)
                if late_by > 8:
                    ask_late.append(late_by)
                asked[e.part] = e.minute
                if down:
                    bumped.add(e.part)
            elif e.kind == "load" and e.part in asked:
                (wait_down if e.part in bumped else wait).append(e.minute - asked.pop(e.part))
                bumped.discard(e.part)
                loaded[e.part] = e.minute
            elif e.kind == "deliver" and e.part in loaded:
                ride[e.station].append(e.minute - loaded.pop(e.part))
                pile[e.part] += e.qty * site.part(e.part).box
                low_since.pop(e.part, None)
            elif e.kind == "truck":
                p = site.part(e.part)
                late.append(e.minute - (p.truck_first + seen[p.id] * p.truck_every))
                seen[p.id] += 1
            elif e.kind == "cart_down":
                down[e.cart] = e.minute
                bumped.update(asked)
            elif e.kind == "cart_up" and e.cart in down:
                repair.append(e.minute - down.pop(e.cart))
    # sensible starting guesses for a brand-new factory with no history
    loop = (len(site.stations) + 1) * site.leg_min + site.cart_boxes * site.drop_min + site.cart_every
    for i, st in enumerate(site.stations):
        if len(ride[st.id]) < 5:
            base = (i + 1) * site.leg_min + 2 * site.drop_min
            ride[st.id] = [base * f for f in (0.9, 1.0, 1.1, 1.3)]
    if len(wait) < 10:
        wait = [loop * f / site.carts for f in (0.05, 0.2, 0.4, 0.6, 0.8, 1.0)]
    if len(wait_down) < 10:
        up = max(1, site.carts - 1)
        wait_down = [w * site.carts / up + (30 if site.carts == 1 else 0) for w in wait]
    if len(ask_late) < 5:
        ask_late = [15, 25, 35, 50, 65]
    return Habits(wait, wait_down, ask_late, ride, late if len(late) >= 10 else [-3, 0, 2, 5, 9, 60], repair if len(repair) >= 5 else [25, 45, 70],
                  use_seen if len(use_seen) >= 50 else [1.0] * 19 + [1.6], len(shifts))

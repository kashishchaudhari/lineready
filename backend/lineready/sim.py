"""A small simulated factory (SimPy).

A paced line builds one unit per takt. Every station eats parts. When a part gets low the
station asks for a refill, a cart brings boxes from the storeroom, and supplier trucks refill
the storeroom. If any part runs out, the whole line stops until it arrives.

Hidden trouble is mixed in: late trucks, broken carts, forgotten refill calls, wasted parts.
The event log only holds what a real plant system would record, so waste and forgotten calls
are never logged. The forecast has to work that out from the clues.
"""

from __future__ import annotations

import math
import random
from dataclasses import asdict, dataclass, field

import simpy

from .config import SHIFT_MIN, Site

TROUBLE_PER_SHIFT = {"late_truck": 1.8, "cart_down": 1.2, "missed_call": 2.2, "waste": 1.6}


@dataclass(frozen=True)
class Trouble:
    kind: str
    start: float
    length: float
    part: str = ""
    cart: int = 0
    factor: float = 1.0


@dataclass
class Event:
    minute: float
    kind: str
    part: str = ""
    station: str = ""
    cart: int = 0
    qty: float = 0.0


@dataclass
class ShiftResult:
    events: list[Event] = field(default_factory=list)
    troubles: list[Trouble] = field(default_factory=list)
    stops: list[dict] = field(default_factory=list)  # {part, parts, start, minutes}
    units: int = 0
    trips: int = 0

    @property
    def stop_minutes(self) -> float:
        return sum(s["minutes"] for s in self.stops)

    def truth(self) -> dict:
        return {"stops": self.stops, "troubles": [asdict(t) for t in self.troubles], "units": self.units}


def _poisson(rng: random.Random, mean: float) -> int:
    limit, k, p = math.exp(-mean), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def draw_troubles(site: Site, seed: str, scale: float = 1.0) -> list[Trouble]:
    rng = random.Random(f"{seed}|trouble")
    out: list[Trouble] = []
    parts = [p.id for p in site.parts]
    for kind, mean in TROUBLE_PER_SHIFT.items():
        for _ in range(_poisson(rng, mean * scale)):
            start, part = rng.uniform(20, SHIFT_MIN - 60), rng.choice(parts)
            if kind == "late_truck":
                out.append(Trouble(kind, start, rng.uniform(50, 150), part=part))
            elif kind == "cart_down":
                out.append(Trouble(kind, start, rng.uniform(25, 80), cart=rng.randrange(12)))
            elif kind == "missed_call":
                out.append(Trouble(kind, start, rng.uniform(25, 70), part=part))
            else:
                out.append(Trouble(kind, start, rng.uniform(60, 160), part=part, factor=rng.uniform(1.5, 2.4)))
    return sorted(out, key=lambda t: t.start)


class Factory:
    def __init__(self, site: Site, seed: str, troubles: list[Trouble] | None = None,
                 minutes: float = SHIFT_MIN, log: bool = True):
        self.site, self.seed, self.minutes, self.log = site, seed, minutes, log
        self.env = simpy.Environment()
        self.result = ShiftResult(troubles=draw_troubles(site, seed) if troubles is None else troubles)
        self.at_line = {p.id: p.max_boxes * p.box for p in site.parts}  # pieces
        self.store = {p.id: p.store_boxes for p in site.parts}  # boxes
        self.calls: list[dict] = []  # waiting refills, oldest first
        self.asked: dict[str, bool] = {p.id: False for p in site.parts}
        self.arrived = self.env.event()
        self.work = self.env.event()  # wakes idle carts
        self.stop_index = site.station_index()
        self.open_stop: dict | None = None
        self.skips = [t for t in self.result.troubles if t.kind == "missed_call"]

    # -- helpers ---------------------------------------------------------------
    def _rng(self, name: str) -> random.Random:
        # one stream per source, so changing carts does not change the luck of the trucks
        return random.Random(f"{self.seed}|{name}")

    def _emit(self, kind: str, **kw) -> None:
        if self.log:
            self.result.events.append(Event(round(self.env.now, 3), kind, **kw))

    def _signal(self, name: str) -> None:
        old = getattr(self, name)
        setattr(self, name, self.env.event())
        old.succeed()

    def _waste(self, part: str) -> float:
        now = self.env.now
        return max([t.factor for t in self.result.troubles
                    if t.kind == "waste" and t.part == part and t.start <= now < t.start + t.length] or [1.0])

    def _down_until(self, cart: int) -> float:
        now = self.env.now
        return max([t.start + t.length for t in self.result.troubles if t.kind == "cart_down"
                    and t.cart % self.site.carts == cart and t.start <= now < t.start + t.length] or [0.0])

    # -- processes -------------------------------------------------------------
    def line(self):
        pace, extra = self._rng("pace"), self._rng("extra")
        while True:
            need = {}
            for p in self.site.parts:
                f = self._waste(p.id)
                n = p.per_unit * f
                need[p.id] = int(n) + (1 if extra.random() < n - int(n) else 0)
            short = [p for p in self.site.parts if self.at_line[p.id] < need[p.id]]
            if short:
                began, blame = self.env.now, short[0]
                self._emit("stop", part=blame.id, station=blame.station)
                record = {"part": blame.id, "parts": [p.id for p in short], "start": round(began, 2), "minutes": 0.0}
                self.result.stops.append(record)
                self.open_stop = record
                while any(self.at_line[p.id] < need[p.id] for p in self.site.parts):
                    yield self.arrived | self.env.timeout(1)
                    record["minutes"] = round(self.env.now - began, 2)
                self._emit("start", part=blame.id, station=blame.station, qty=record["minutes"])
                self.open_stop = None
            for p in self.site.parts:
                self.at_line[p.id] -= need[p.id]
                self._maybe_call(p)
            self._emit("build", qty=1)  # the plant system books the parts when a unit starts
            yield self.env.timeout(self.site.takt * pace.uniform(0.94, 1.06))
            self.result.units += 1

    def _maybe_call(self, p) -> None:
        if self.asked[p.id] or self.at_line[p.id] > p.call_boxes * p.box:
            return
        self.asked[p.id] = True
        skip = next((t for t in self.skips if t.part == p.id and t.start <= self.env.now), None)
        if skip:
            self.skips.remove(skip)
            self.env.process(self._late_call(p, skip.length))
        else:
            self._open_call(p)

    def _late_call(self, p, delay: float):
        yield self.env.timeout(delay)
        self._open_call(p)

    def _open_call(self, p) -> None:
        room = p.max_boxes - math.ceil(self.at_line[p.id] / p.box - 1e-9)
        self.calls.append({"part": p, "boxes": max(1, min(p.refill_boxes, room))})
        self._emit("call", part=p.id, station=p.station, qty=self.calls[-1]["boxes"])
        self._signal("work")

    def cart(self, n: int):
        site, env = self.site, self.env
        speed = self._rng(f"cart{n}")
        yield env.timeout(n * site.cart_every / max(1, site.carts))
        while True:
            yield from self._if_down(n)
            load, room = [], site.cart_boxes
            for call in list(self.calls):
                take = min(call["boxes"], room, self.store[call["part"].id])
                if take > 0:
                    self.store[call["part"].id] -= take
                    room -= take
                    self.calls.remove(call)
                    load.append((call["part"], take))
                if room == 0:
                    break
            if not load:
                yield self.work | env.timeout(5)
                continue
            self.result.trips += 1
            for p, boxes in load:
                self._emit("load", part=p.id, station=p.station, cart=n + 1, qty=boxes)
            load.sort(key=lambda x: self.stop_index[x[0].station])
            here = -1
            for p, boxes in load:
                there = self.stop_index[p.station]
                yield env.timeout((there - here) * site.leg_min * speed.uniform(0.9, 1.25))
                yield from self._if_down(n)
                yield env.timeout(boxes * site.drop_min)
                here = there
                self.at_line[p.id] += boxes * p.box
                self.asked[p.id] = False
                self._emit("deliver", part=p.id, station=p.station, cart=n + 1, qty=boxes)
                self._maybe_call(p)
                self._signal("arrived")
            yield env.timeout((len(site.stations) - here) * site.leg_min)
            yield env.timeout(site.cart_every)

    def _if_down(self, n: int):
        until = self._down_until(n)
        if until > self.env.now:
            self._emit("cart_down", cart=n + 1)
            yield self.env.timeout(until - self.env.now)
            self._emit("cart_up", cart=n + 1)

    def trucks(self, p):
        rng = self._rng(f"truck{p.id}")
        due, late = float(p.truck_first), [t for t in self.result.troubles if t.kind == "late_truck" and t.part == p.id]
        while due < self.minutes + 200:
            delay = max(-5.0, rng.gauss(2, 5))
            hit = next((t for t in late if t.start <= due), None)
            if hit:
                late.remove(hit)
                delay += hit.length
            yield self.env.timeout(max(0.0, due + delay - self.env.now))
            self.store[p.id] += p.truck_boxes
            self._emit("truck", part=p.id, qty=p.truck_boxes)
            self._signal("work")
            due += p.truck_every

    def counter(self):
        """A person walks the line and counts the boxes, one part at a time."""
        rng = self._rng("count")
        order = [p for p in self.site.parts]
        rng.shuffle(order)
        gap = 75 / len(order)
        while True:
            for p in order:
                yield self.env.timeout(gap * rng.uniform(0.8, 1.2))
                self._emit("count", part=p.id, station=p.station, qty=self.at_line[p.id])

    def run(self) -> ShiftResult:
        self.env.process(self.line())
        for n in range(self.site.carts):
            self.env.process(self.cart(n))
        for p in self.site.parts:
            self.env.process(self.trucks(p))
        if self.log:
            self.env.process(self.counter())
        self.env.run(until=self.minutes)
        if self.open_stop:  # the shift ended while the line stood still: count it right up to the end
            self.open_stop["minutes"] = round(self.minutes - self.open_stop["start"], 2)
        return self.result


def run_shift(site: Site, seed: str, **kw) -> ShiftResult:
    return Factory(site, seed, **kw).run()

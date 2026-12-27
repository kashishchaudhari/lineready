"""Stand-in for the plant's own system. In a real factory, replace read_feed() with a database query or API call.

Factories run three 8-hour shifts a day (UTC). Every shift is worked out from its name, so the same
shift always gives the same events. A few junk rows are mixed in, like in real life.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from .config import SHIFT_MIN, Site, sites
from .sim import Event, ShiftResult, run_shift

LETTERS = "ABC"


def shift_at(now: datetime) -> tuple[str, float]:
    now = now.astimezone(timezone.utc)
    minute = now.hour * 60 + now.minute + now.second / 60
    n = int(minute // SHIFT_MIN)
    return f"{now:%Y-%m-%d}{LETTERS[n]}", minute - n * SHIFT_MIN


def shift_start(shift: str) -> datetime:
    day = datetime.strptime(shift[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return day + timedelta(minutes=SHIFT_MIN * LETTERS.index(shift[10]))


def earlier(shift: str, steps: int = 1) -> str:
    return shift_at(shift_start(shift) - timedelta(minutes=SHIFT_MIN * steps - 1))[0]


@lru_cache(maxsize=64)
def _shift(site_id: str, shift: str) -> ShiftResult:
    return run_shift(sites()[site_id], f"{site_id}|{shift}")


def truth(site: Site, shift: str) -> ShiftResult:
    """What really happened. Only the scoreboard may use this, and only after a shift has ended."""
    return _shift(site.id, shift)


def read_feed(site: Site, shift: str, since: float, until: float) -> list[dict]:
    """Raw rows recorded after `since` and up to `until` (minutes into the shift)."""
    rng = random.Random(f"{site.id}|{shift}|junk")
    rows = []
    for n, e in enumerate(_shift(site.id, shift).events):
        row = {"id": f"{shift}-{n:05d}", "minute": e.minute, "kind": e.kind, "part": e.part,
               "station": e.station, "cart": e.cart, "qty": e.qty}
        luck = rng.random()
        if since < e.minute <= until:
            rows.append(row)
            if luck < 0.010:
                rows.append(dict(row))  # sent twice
            elif luck < 0.015:
                rows.append({**row, "id": row["id"] + "x", "part": "???"})
            elif luck < 0.020:
                rows.append({**row, "id": row["id"] + "y", "qty": -5})
    return rows


def to_event(r: dict) -> Event:
    return Event(float(r["minute"]), r["kind"], r["part"], r["station"], int(r["cart"]), float(r["qty"]))

"""Check a parts list before it goes live, and offer a fix for each problem.

Works on a simple spreadsheet (CSV), so any small factory can check its own list.
"""

from __future__ import annotations

import csv
import io
import math
import re

from .config import Costs, Part, Site, Station

COLUMNS = ["part", "station", "per_unit", "pieces_per_box", "boxes_at_line", "refill_at",
           "boxes_in_store", "truck_boxes", "truck_every_min"]
NUMBERS = COLUMNS[2:]
CAN_BE_ZERO = {"boxes_in_store", "truck_boxes"}
WHOLE = set(NUMBERS) - {"refill_at"}
MAX_ROWS, MAX_BYTES, MAX_STATIONS = 80, 100_000, 20
BIG = 1_000_000


class BadFile(ValueError):
    """The file cannot be read as a parts list. The message is shown to the person."""


def site_to_rows(site: Site) -> list[dict]:
    names = {s.id: s.name for s in site.stations}
    return [{"part": p.name, "station": names[p.station], "per_unit": p.per_unit, "pieces_per_box": p.box,
             "boxes_at_line": p.max_boxes, "refill_at": p.call_boxes, "boxes_in_store": p.store_boxes,
             "truck_boxes": p.truck_boxes, "truck_every_min": p.truck_every} for p in site.parts]


def to_csv(rows: list[dict]) -> str:
    def safe(v):  # stop spreadsheets from running text as a formula
        return "'" + v if isinstance(v, str) and v and v[0] in "=+-@\t\r" else v

    buf = io.StringIO()
    w = csv.DictWriter(buf, COLUMNS, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    w.writerows({k: safe(r.get(k, "")) for k in COLUMNS} for r in rows)
    return buf.getvalue()


def read_csv(raw: bytes) -> list[dict]:
    if len(raw) > MAX_BYTES:
        raise BadFile("That file is too big.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise BadFile("That is not a CSV file.") from None
    if "\x00" in text:
        raise BadFile("That is not a CSV file.")
    try:
        reader = csv.DictReader(io.StringIO(text))
        head = [re.sub(r"[^a-z0-9]+", "_", (h or "").strip().lower()).strip("_") for h in reader.fieldnames or []]
        missing = [c for c in COLUMNS if c not in head]
        if missing:
            raise BadFile("Missing columns: " + ", ".join(missing))
        reader.fieldnames = head
        rows = [{c: (r.get(c) or "").strip()[:40] for c in COLUMNS} for r in reader]
    except csv.Error:
        raise BadFile("That is not a CSV file.") from None
    rows = [r for r in rows if any(r.values())]
    if not rows:
        raise BadFile("The list is empty.")
    if len(rows) > MAX_ROWS:
        raise BadFile(f"Please use {MAX_ROWS} parts or fewer.")
    return rows


def _number(v) -> float | None:
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) and abs(n) < BIG else None


def refill_minutes(site_legs: int, leg: float, drop: float, cart_boxes: int, cart_every: float, carts: int, stop: int) -> float:
    """A cautious guess at how long one refill takes: most of a cart loop, then the ride."""
    loop = (site_legs + 1) * leg + cart_boxes * drop + cart_every
    return loop * (1.0 if carts == 1 else 0.8) + (stop + 1) * leg + 2 * drop


def check_rows(rows: list[dict], takt: float, carts: int, base: Site) -> dict:
    """Returns problems, a fixed copy of the list, and whether the original can run at all."""
    fixed = [dict(r) for r in rows]
    problems: list[dict] = []

    def add(i, kind, field, was, now, stops_line=True):
        problems.append({"row": i, "part": fixed[i]["part"] if i >= 0 else "", "kind": kind, "field": field,
                         "was": was, "now": now, "serious": stops_line})
        if i >= 0 and field:
            fixed[i][field] = now

    seen: dict[str, int] = {}
    typical = {"per_unit": 1, "pieces_per_box": 20, "boxes_at_line": 3, "refill_at": 1.5, "boxes_in_store": 5,
               "truck_boxes": 5, "truck_every_min": 240}
    for i, r in enumerate(fixed):
        if not r["part"]:
            add(i, "no_name", "part", "", f"Part {i + 1}")
        key = str(r["part"]).lower()
        if key in seen:
            add(i, "twice", "part", r["part"], f"{r['part'][:36]} {i + 1}")
        seen[str(r["part"]).lower()] = i
        if not r["station"]:
            near = next((x["station"] for x in reversed(fixed[:i]) if x["station"]), "Station 1")
            add(i, "no_station", "station", "", near)
        for c in NUMBERS:
            n = _number(r[c])
            if n is None or n < 0 or (n == 0 and c not in CAN_BE_ZERO):
                n = typical[c] * (r["per_unit"] if c == "pieces_per_box" else 1)
                add(i, "bad_number", c, r[c], n)
            r[c] = max(1 if c not in CAN_BE_ZERO else 0, round(n)) if c in WHOLE else round(n, 2)
        r["truck_every_min"] = max(30, r["truck_every_min"])

    stations = list(dict.fromkeys(r["station"] for r in fixed))
    if len(stations) > MAX_STATIONS:
        raise BadFile(f"Please use {MAX_STATIONS} stations or fewer.")
    can_run = not any(p["serious"] for p in problems)

    loads = 0.0
    for i, r in enumerate(fixed):
        units_per_box = r["pieces_per_box"] / r["per_unit"]
        if units_per_box < 1:
            add(i, "tiny_box", "pieces_per_box", r["pieces_per_box"], r["per_unit"] * 4)
            units_per_box = 4
        if r["refill_at"] >= r["boxes_at_line"]:
            add(i, "asks_too_soon", "boxes_at_line", r["boxes_at_line"], math.ceil(r["refill_at"]) + 1, False)
        need = refill_minutes(len(stations), base.leg_min, base.drop_min, base.cart_boxes, base.cart_every,
                              carts, stations.index(r["station"]))
        lasts = r["refill_at"] * units_per_box * takt
        if lasts < need:
            better = math.ceil(10 * need * 1.3 / (units_per_box * takt)) / 10
            add(i, "asks_too_late", "refill_at", r["refill_at"], better, False)
            if better >= r["boxes_at_line"]:
                r["boxes_at_line"] = math.ceil(better) + 1
        per_truck = r["truck_every_min"] / takt / units_per_box
        if r["truck_boxes"] < per_truck * 0.98 and 480 / takt / units_per_box > r["boxes_in_store"] + r["boxes_at_line"]:
            add(i, "store_runs_dry", "truck_boxes", r["truck_boxes"], math.ceil(per_truck * 1.1), False)
        # the storeroom must last until the first truck, even if that truck is an hour late
        until = r["truck_every_min"] / 2 + 60
        if (r["boxes_in_store"] + r["boxes_at_line"]) * units_per_box * takt < until:
            add(i, "store_too_small", "boxes_in_store", r["boxes_in_store"], max(1, math.ceil(until * 1.1 / (units_per_box * takt)) - r["boxes_at_line"]), False)
        loads += 60 / takt / units_per_box
    loop = (len(stations) + 1) * base.leg_min + base.cart_boxes * base.drop_min + base.cart_every
    can_carry = carts * base.cart_boxes * 60 / loop
    need_carts = min(12, max(1, math.ceil(loads / 0.8 / (base.cart_boxes * 60 / loop))))
    if loads > can_carry * 0.85 and need_carts > carts:
        add(-1, "too_few_carts", "", carts, need_carts, False)
    return {"problems": problems, "fixed": fixed, "can_run": can_run, "carts": max(carts, need_carts if any(
        p["kind"] == "too_few_carts" for p in problems) else carts), "stations": len(stations), "parts": len(fixed)}


def rows_to_site(rows: list[dict], takt: float, carts: int, base: Site) -> Site:
    names = list(dict.fromkeys(r["station"] for r in rows))
    ids = {n: f"s{i + 1}" for i, n in enumerate(names)}
    parts = [Part(id=f"p{i + 1}", name=str(r["part"]), icon="package", station=ids[r["station"]],
                  per_unit=int(r["per_unit"]), box=int(r["pieces_per_box"]), max_boxes=int(r["boxes_at_line"]),
                  call_boxes=float(r["refill_at"]), refill_boxes=max(1, int(r["boxes_at_line"] - float(r["refill_at"]))),
                  store_boxes=int(r["boxes_in_store"]), truck_boxes=int(r["truck_boxes"]),
                  truck_every=int(r["truck_every_min"]), truck_first=int(r["truck_every_min"]) // 2)
             for i, r in enumerate(rows)]
    return Site(id="mine", name="My factory", icon="factory", product="Units", product_icon="box", takt=takt,
                carts=carts, cart_boxes=base.cart_boxes, cart_every=base.cart_every, leg_min=base.leg_min,
                drop_min=base.drop_min, costs=Costs(**base.costs.model_dump()),
                stations=[Station(id=ids[n], name=n, icon="box") for n in names], parts=parts)


def clean_types(rows: list[dict]) -> list[dict]:
    return [{**r, **{c: (round(float(r[c]), 2) if c == "refill_at" else int(float(r[c]))) for c in NUMBERS}} for r in rows]

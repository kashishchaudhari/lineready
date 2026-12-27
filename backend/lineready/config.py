"""Site setup: one YAML file per factory. Adding a factory means adding a file, not code."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[2]
SITES_DIR = Path(os.environ.get("LINEREADY_SITES", ROOT / "sites"))
SHIFT_MIN = 480


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Station(Strict):
    id: str
    name: str
    icon: str


class Part(Strict):
    id: str
    name: str
    icon: str
    station: str
    per_unit: int = Field(ge=1, description="pieces used for each unit built")
    box: int = Field(ge=1, description="pieces in one box")
    max_boxes: int = Field(ge=1, description="boxes that fit beside the line")
    call_boxes: float = Field(gt=0, description="ask for a refill at or below this many boxes")
    refill_boxes: int = Field(default=1, ge=1, description="boxes brought on each refill")
    store_boxes: int = Field(ge=0, description="boxes in the storeroom when the shift starts")
    truck_boxes: int = Field(ge=0, description="boxes on each supplier truck")
    truck_every: int = Field(ge=30, description="planned minutes between supplier trucks")
    truck_first: int = Field(default=60, ge=0, description="planned minute of the first truck")


class Costs(Strict):
    line_stop_per_min: float = Field(gt=0)
    cart_per_shift: float = Field(ge=0)
    box_space_per_shift: float = Field(ge=0)
    trip: float = Field(ge=0)


class Site(Strict):
    id: str
    name: str
    icon: str
    product: str
    product_icon: str
    takt: float = Field(gt=0, description="minutes between finished units")
    carts: int = Field(ge=1, le=12)
    cart_boxes: int = Field(ge=1, description="boxes one cart carries per trip")
    cart_every: float = Field(gt=0, description="minutes a cart waits between trips")
    leg_min: float = Field(gt=0, description="minutes to drive from one stop to the next")
    drop_min: float = Field(gt=0, description="minutes to unload one box")
    costs: Costs
    stations: list[Station]
    parts: list[Part]

    @model_validator(mode="after")
    def _references(self) -> Site:
        ids = [s.id for s in self.stations]
        if len(set(ids)) != len(ids):
            raise ValueError("station ids must be unique")
        if len({p.id for p in self.parts}) != len(self.parts):
            raise ValueError("part ids must be unique")
        for p in self.parts:
            if p.station not in ids:
                raise ValueError(f"part {p.id} points at unknown station {p.station}")
        return self

    def part(self, part_id: str) -> Part:
        return next(p for p in self.parts if p.id == part_id)

    def station_index(self) -> dict[str, int]:
        return {s.id: i for i, s in enumerate(self.stations)}


def load_site(path: Path) -> Site:
    return Site.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def sites() -> dict[str, Site]:
    found = [load_site(p) for p in sorted(SITES_DIR.glob("*.yaml"))]
    return {s.id: s for s in found}

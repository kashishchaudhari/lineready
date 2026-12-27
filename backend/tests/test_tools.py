import csv
import io

import pytest

from lineready import checker as c
from lineready.whatif import Change, apply, best_fixes, compare, try_change


def test_no_change_means_no_difference(site):
    r = try_change(site, Change(), runs=8)
    assert r["now"] == r["idea"] and r["saves"] == 0 and r["verdict"] == "same"


def test_more_carts_and_boxes_help(oak):
    r = try_change(oak, Change(carts=4, boxes=2), runs=25)
    assert r["idea"]["stop_min"] < r["now"]["stop_min"] and r["idea"]["units"] >= r["now"]["units"]


def test_a_change_to_one_part_leaves_the_others_alone(oak):
    new = apply(oak, Change(boxes=2, part="fans"))
    assert new.part("fans").max_boxes == oak.part("fans").max_boxes + 2
    assert new.part("doors") == oak.part("doors") and new.carts == oak.carts


def test_too_fast_line_with_one_cart_is_worse(oak):
    r = try_change(oak, Change(carts=1, speed=130), runs=12)
    assert r["verdict"] == "worse" and r["idea"]["stop_min"] > r["now"]["stop_min"]


def test_luck_is_not_called_a_win():
    now = [(0, 100, 0), (0, 200, 0), (0, 150, 0), (0, 120, 0)]
    idea = [(0, 200, 0), (0, 100, 0), (0, 145, 0), (0, 120, 0)]
    assert compare(now, idea)["verdict"] == "same"


def test_best_fixes_are_real_and_sorted(site):
    fixes = best_fixes(site, runs=20)
    assert fixes and all(f["low"] > 0 for f in fixes)
    assert [f["saves"] for f in fixes] == sorted((f["saves"] for f in fixes), reverse=True)


# -- setup checker -----------------------------------------------------------------
def check(rows, oak, takt=4, carts=2):
    return c.check_rows(c.read_csv(c.to_csv(rows).encode()), takt, carts, oak)


def kinds(result):
    return {(p["part"], p["kind"]) for p in result["problems"]}


def test_a_good_list_has_no_problems(site):
    r = c.check_rows(c.read_csv(c.to_csv(c.site_to_rows(site)).encode()), site.takt, site.carts, site)
    assert r["problems"] == [] and r["can_run"]


@pytest.mark.parametrize("field,value,kind", [
    ("station", "", "no_station"), ("per_unit", "lots", "bad_number"), ("per_unit", "0", "bad_number"), ("pieces_per_box", "-4", "bad_number"),
    ("truck_every_min", "nan", "bad_number"), ("boxes_at_line", "1e99", "bad_number"), ("refill_at", "0.1", "asks_too_late"),
    ("refill_at", "9", "asks_too_soon"), ("truck_boxes", "1", "store_runs_dry"), ("pieces_per_box", "0.4", "tiny_box")])
def test_each_mistake_is_found_and_fixed(oak, field, value, kind):
    rows = c.site_to_rows(oak)
    if kind == "tiny_box":
        rows[0]["per_unit"] = 3
    rows[0][field] = value
    r = check(rows, oak)
    assert ("Frames", kind) in kinds(r)
    again = check(r["fixed"], oak, carts=r["carts"])
    assert again["problems"] == [], again["problems"]


def test_twins_and_missing_names_are_found(oak):
    rows = c.site_to_rows(oak)
    rows.append(dict(rows[0]))
    rows.append({**rows[1], "part": ""})
    r = check(rows, oak)
    assert {k for _, k in kinds(r)} >= {"twice", "no_name"} and not r["can_run"]
    assert len({x["part"].lower() for x in r["fixed"]}) == len(r["fixed"])


def test_too_few_carts(oak):
    r = check(c.site_to_rows(oak), oak, carts=1)
    assert "too_few_carts" in {k for _, k in kinds(r)} and r["carts"] > 1


@pytest.mark.parametrize("raw", [b"", b"hello", b"\x00\x01\x02", b"\xff\xfe\x00", b"a,b\n1,2", ",".join(c.COLUMNS).encode(), b"x" * 100_001,
                                 (",".join(c.COLUMNS) + "\n" + "\n".join(f"p{i},s,1,1,1,1,1,1,60" for i in range(90))).encode()])
def test_bad_files_get_a_friendly_no(raw):
    with pytest.raises(c.BadFile):
        c.read_csv(raw)


def test_friendly_headers_and_blank_lines_are_ok(oak):
    text = c.to_csv(c.site_to_rows(oak)).replace("pieces_per_box", " Pieces per Box ").replace("\n", "\r\n") + "\r\n,,,,,,,,\r\n"
    assert len(c.read_csv(b"\xef\xbb\xbf" + text.encode())) == len(oak.parts)


def test_exported_text_cannot_become_a_formula():
    row = dict.fromkeys(c.COLUMNS, 1) | {"part": "=HYPERLINK(1)", "station": "@x"}
    out = next(csv.DictReader(io.StringIO(c.to_csv([row]))))
    assert out["part"].startswith("'") and out["station"].startswith("'")


def test_fixed_list_can_run(oak):
    rows = c.site_to_rows(oak)
    rows[3]["station"], rows[5]["pieces_per_box"] = "", "??"
    r = check(rows, oak)
    fixed = c.rows_to_site(r["fixed"], 4, r["carts"], oak)
    assert try_change(fixed, Change(), runs=5)["now"]["units"] > 100

"""Competing explanations found while reviewing the park comparisons."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from loxodrome.rules.difference import compare
from loxodrome.rules.difference.align import _pair
from loxodrome.rules.difference.record import capture, compile_rule
from loxodrome.rules.difference.sites import declaration

PARK = Path("tests/park")
Record = dict[str, Any]


def _pair_of_maps(tmp: Path, key: str, left: Record, right: Record, profile: str = "") -> Record:
    rule = key.split("/")[0].replace(".", "_")
    build = compile_rule(PARK / f"rules/{rule}.py", make=False)
    rows, settings = tmp / "rows.json", tmp / "set.toml"
    rows.write_text(json.dumps({"crs": "OGC:CRS84", **left}))
    first = capture(build, key, rows)
    rows.write_text(json.dumps({"crs": "OGC:CRS84", **right}))
    settings.write_text(profile)
    last = capture(build, key, rows, settings if profile else None)
    diff = compare(first, last)
    assert diff["status"] == "different", diff["reason"]
    return diff


def test_change_only_one_of_two_limits(tmp_path: Path) -> None:
    def chute(start: int, end: int) -> Record:
        return {
            "chute": [{"id": "C", "geometry": [[0, 0, start], [18000, 0, end]], "staffed": False, "has_rail": False}]
        }

    # The end changes first and still passes. The platform is one mm too high.
    d = _pair_of_maps(tmp_path, "chute.run/C", chute(2000, 100), chute(2001, 200))
    assert d["steps"][d["first"]]["after"]["code"]["line"] == 31
    assert "2001 mm" in d["after"]["summary"]
    same = chute(1750, 300)
    d = _pair_of_maps(tmp_path, "chute.run/C", same, same, '["chute.run"]\nversion=1\nmax_end_mm=299\nwhy="short"\n')
    assert "300 mm" in d["before"]["summary"]
    assert d["steps"][d["first"]]["after"]["code"]["line"] == 3


def test_upper_edge_uses_its_own_setting(tmp_path: Path) -> None:
    rows = {
        "chute": [
            {"id": "A", "geometry": [[-9000, 0, 2900], [9000, 0, 2900]], "staffed": False},
            {"id": "B", "geometry": [[0, -9000, 0], [0, 9000, 0]]},
        ]
    }
    d = _pair_of_maps(tmp_path, "chute.band/A@B", rows, rows, '[shared]\nversion=2\nwhy="crowded"\nheadroom_mm=2800\n')
    for event, value in [("before", 3000), ("after", 2800)]:
        e = d["steps"][d["first"]][event]
        assert e["code"] == e["upper_setting"] and e["upper"] == value
    assert "3000 mm to 2800 mm" in d["reason"]


def test_reduction_keeps_the_same_neighbour_in_a_tie(tmp_path: Path) -> None:
    def park(x: int) -> Record:
        return {
            "corner": [{"id": "K", "part_of": None}],
            "slide": [{"id": "S", "geometry": [[0, 0], [x, 0]], "posts": ["P"]}],
            "post": [{"id": "P", "geometry": [0, 0]}],
            "net": [
                {"id": n, "corner": "K" if n == "A" else None, "geometry": [[0, y], [9000, y]], "posts": ["P"]}
                for n, y in [("Z", 8000), ("A", -8000)]
            ],
        }

    d = _pair_of_maps(tmp_path, "slide.gap/S", park(9000), park(18000))
    assert d["steps"][d["first"]]["after"]["other"] == "A"
    assert d["reduction"]["remaining"] == 4


def test_exchange_the_input_in_both_directions(tmp_path: Path) -> None:
    def park(y: int, posts: list[str]) -> Record:
        return {
            "slide": [{"id": "S", "geometry": [[-9000, y], [9000, y]], "posts": posts}],
            "post": [{"id": n, "geometry": [i * 90000, 0]} for i, n in enumerate("PQR")],
            "net": [],
        }

    d = _pair_of_maps(tmp_path, "post.room/P@S", park(15000, ["Q"]), park(9000, ["Q", "R"]))
    assert d["field"] == {"id": "S", "property": "geometry"}
    assert d["steps"][d["first"]]["after"]["op"] == "thing_distance"


def test_reordered_endpoints_are_not_changed_height_reads() -> None:
    def height(x: int, h: int) -> Record:
        return {"kind": "read", "op": "geometry_height", "id": "C", "at": {"lon_ndeg": x}, "value": h}

    steps = _pair([height(0, 2000), height(18000, 200)], [height(18000, 200), height(0, 2000)])
    assert all(s["before"] == s["after"] for s in steps)


def test_precision_can_come_from_a_constant_or_toml() -> None:
    py = 'EXACT = True\n@rule("post.tether", limit=AtMost("max_tether_mm", Length, exact=EXACT))\ndef judge(): pass'
    side: Record = {"main": "rule.py", "sources": {"rule.py": py}}
    assert declaration(side, "max_tether_mm", exact=True) == {"file": "rule.py", "line": 1}
    side["sources"]["rule.py"] = py.replace("True", "choose()")
    assert declaration(side, "max_tether_mm", exact=True) is None
    side.update(rule_file="rule.toml", comparison={"max_tether_mm": "exact"})
    side["sources"]["rule.toml"] = 'max_tether_mm=1234\n[comparison]\nmax_tether_mm="exact"'
    assert declaration(side, "max_tether_mm", exact=True) == {"file": "rule.toml", "line": 3}


def test_shorter_line_with_both_ends_raised(tmp_path: Path) -> None:
    def chute(height: int, length: int) -> Record:
        return {"chute": [{"id": "C", "geometry": [[0, 0, height + 1000], [length, 0, height]], "is_wet": False}]}

    d = _pair_of_maps(tmp_path, "chute.grade/C", chute(0, 18000), chute(500, 16000))
    step = d["steps"][d["first"]]
    assert step["before"]["op"] == "line_length" and step["after"]["code"]["line"] == 12


def test_moved_arithmetic_keeps_its_operands() -> None:
    def multiply(line: int, factor: float, result: int) -> Record:
        return {
            "kind": "arithmetic",
            "op": "f64.mul",
            "left": 200000,
            "right": factor,
            "result": result,
            "code": {"line": line},
        }

    steps = _pair(
        [multiply(28, 2, 400000), multiply(29, 0.9, 180000)], [multiply(28, 0.9, 180000), multiply(29, 3, 600000)]
    )
    assert steps[0]["before"]["right"] == 2 and steps[0]["after"]["right"] == 3
    assert steps[0]["after"]["code"]["line"] == 29


def test_inserted_wet_guard_does_not_replace_the_depth_guard() -> None:
    def guard(field: str, taken: bool) -> Record:
        return {"kind": "branch", "op": "if", "preceding_read": ("read", "number_of", field), "taken": taken}

    steps = _pair([guard("depth", True)], [guard("is_wet", False)])
    assert steps[0]["after"] is None and steps[1]["before"] is None

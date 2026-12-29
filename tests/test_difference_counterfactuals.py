"""An earlier difference in the trace need not have changed the verdict."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules.difference import compare
from loxodrome.rules.difference.record import capture, compile_rule

PARK = Path("tests/park")
Record = dict[str, Any]


def _compare(tmp: Path, key: str, left: Record, right: Record, sources: tuple[str, str] | None = None) -> Record:
    rule = key.split("/")[0].replace(".", "_")
    path = PARK / f"rules/{rule}.py"
    if sources:
        path = tmp / path
        path.write_text(sources[0])
    build = compile_rule(path, make=False)
    rows = tmp / "rows.json"

    def run(data: Record) -> Record:
        rows.write_text(json.dumps({"crs": "OGC:CRS84", **data}))
        return capture(build, key, rows)

    before = run(left)
    if sources and sources[0] != sources[1]:
        path.write_text(sources[1])
        build = compile_rule(path, make=False)
    after = run(right)
    assert before["evidence"]["status"] != after["evidence"]["status"]
    return compare(before, after)


def _decision(tmp: Path, key: str, left: Record, right: Record, sources: tuple[str, str] | None = None) -> Record:
    diff = _compare(tmp, key, left, right, sources)
    assert diff["status"] == "different", diff["reason"]
    assert diff["before"]["status"] == "pass" and diff["after"]["status"] == "finding"
    step: Record = diff["steps"][diff["first"]]
    return step


def test_farther_net_changes_the_maximum(tmp_path: Path) -> None:
    def park(a: int, z: int) -> Record:
        return {
            "post": [{"id": "P", "geometry": [0, 0]}],
            "slide": [{"id": "S", "geometry": [[0, 0], [9000, 0]], "posts": ["P"]}],
            "net": [{"id": name, "geometry": [[0, y], [9000, y]], "posts": ["P"]} for name, y in [("A", a), ("Z", z)]],
        }

    step = _decision(tmp_path, "slide.gap/S", park(8000, -8000), park(7000, -10000))
    assert len(step["together"]) == 2
    for side in ("before", "after"):
        assert step[side]["other"] == "Z" and step[side]["code"]["line"] == 17


def test_last_vertex_changes_the_steepest_segment(tmp_path: Path) -> None:
    def chute(first: int, last: int) -> Record:
        return {"chute": [{"id": "C", "geometry": [[0, 0, first], [18000, 0, 0], [36000, 0, last]]}]}

    step = _decision(tmp_path, "chute.steep/C", chute(1000, 1000), chute(999, 1500))
    assert step["after"]["value"] == 1500
    for side in ("before", "after"):
        assert step[side]["at"]["lon_ndeg"] == 36000 and step[side]["code"]["line"] == 21


def test_search_loses_the_post_despite_length_roundoff(tmp_path: Path) -> None:
    def chute(north: int) -> Record:
        return {
            "chute": [{"id": "C", "geometry": [[0, north], [46000, north]]}],
            "post": [{"id": "P", "geometry": [4500, 0]}],
        }

    step = _decision(tmp_path, "chute.bare/C", chute(0), chute(12000))
    assert step["before"]["value"] == ["P"] and step["after"]["value"] == []
    assert len(step["together"]) == 2
    for side in ("before", "after"):
        assert step[side]["op"] == "near_place_if_covered" and step[side]["code"]["line"] == 17


def _scratch(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp / PARK / "rules").mkdir(parents=True, exist_ok=True)
    for path in (PARK / "schema.toml", PARK / "rules/chute_ends.toml", PARK / "rules/post_room.toml"):
        (tmp / path).write_bytes(path.read_bytes())
    monkeypatch.chdir(tmp)


_WET = """from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, mm, rule
from tests.park.kinds import Chute, Pit

@rule("chute.ends", version=1, limit=AtMost("max_fall_mm", Length))
def chute_ends(chute: Chute) -> Measured:
    'Count extra height above the sand on a wet chute.'
    depth = chute.into.depth
    if depth is None:
        return Measured.nothing()
    height = chute.geometry.height_at(chute.end())
    if height * 4 < mm(0):
        return Measured.nothing()
    if chute.is_wet:
        height = _wet(height)
    return Measured(height - depth).at(chute.end())


def _wet(height: Length) -> Length:
    return height * 2


PIT = draw(Pit, "P", [(0, -1), (2, -1), (2, 1), (0, 1)], depth=mm(200))
DRY = draw(Chute, "C", geometry=[(0, 0, mm(600)), (1, 0, mm(600))], into="P", is_wet=False)
LOW = draw(Chute, "C", geometry=[(0, 0, mm(200)), (1, 0, mm(200))], into="P", is_wet=False)
EXAMPLES = [
    Example("Above the sand", [DRY, PIT], fails("C", mm(400), at=(1, 0))),
    Example("At the sand", [LOW, PIT]),
]
"""


def _wet_park() -> Record:
    return {
        "chute": [{"id": "C", "geometry": [[0, 0, 2000], [18000, 0, 200]], "is_wet": True, "into": "P"}],
        "units": {"pit": {"depth": "mm"}},
        "pit": [
            {
                "id": "P",
                "geometry": {"shell": [[9000, -9000], [27000, -9000], [27000, 9000], [9000, 9000]]},
                "depth": 200,
            }
        ],
    }


def test_moved_helper_changes_the_result_after_a_false_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _scratch(tmp_path, monkeypatch)
    rows = _wet_park()
    changed = _WET.replace("* 4", "* 5").replace("    return height * 2", "\n    return height * 3")
    step = _decision(tmp_path, "chute.ends/C", rows, rows, (_WET, changed))
    assert step["before"]["code"]["line"] == 19 and step["after"]["code"]["line"] == 20
    assert step["before"]["right"] == 2 and step["after"]["right"] == 3


_ROOM = """from loxodrome.rules import AtLeast, Example, Length, Measured, draw, emit, fails, meters, mm, near, rule

from tests.park.kinds import Frame, Post, Slide

@rule("post.room", version=4, limit=AtLeast("min_room_mm", Length), reach=meters(2.1), horizon=meters(2.1))
def post_room(post: Post) -> Measured:
    'Leave clearance between a post and nearby frames.'
    for frame in near(Frame, post, meters(2.1)):
        if not frame.links_to(Frame.posts, post):
            emit(frame, lambda: _clearance(frame, post))
    return Measured.nothing()


def _clearance(frame: Frame, post: Post) -> Measured:
    \"\"\"Measure clearance from a post.

    The first distance is only a guard.
    The returned distance sets the reading.
    \"\"\"
    if post.place().distance_to(frame.start()) < mm(0):
        return Measured.nothing()

    return Measured(post.distance_to(frame)).at(post.place())


POST = draw(Post, "P", [(0, 0)])
OTHER = draw(Post, "Q", [(9, 0)])
CLOSE = draw(Slide, "S", [(-1, 0), (1, 0)], posts=["Q"])
FAR = draw(Slide, "S", [(-1, 2), (1, 2)], posts=["Q"])
EXAMPLES = [
    Example("Crosses the post", [POST, OTHER, CLOSE], fails("P@S", mm(0), at=(0, 0))),
    Example("Enough room", [POST, OTHER, FAR]),
]
"""


def _park(y: int) -> Record:
    return {
        "post": [{"id": "P", "geometry": [0, 0]}, {"id": "Q", "geometry": [90000, 0]}],
        "slide": [{"id": "C", "geometry": [[-9000, y], [12000, y]], "posts": ["Q"]}],
        "net": [],
    }


def test_clearance_multiplier_outweighs_endpoint_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _scratch(tmp_path, monkeypatch)
    rows = _park(15000)
    changed = _ROOM.replace("frame.start()", "frame.end()").replace(
        "post.distance_to(frame)", "post.distance_to(frame) * 0.8"
    )
    step = _decision(tmp_path, "post.room/P@C", rows, rows, (_ROOM, changed))
    assert step["after"]["op"] == "f64.mul"
    for side in ("before", "after"):
        assert step[side]["code"]["line"] == 23


def test_the_second_distance_supplies_clearance(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _scratch(tmp_path, monkeypatch)
    source = _ROOM.replace("post.place().distance_to(frame.start())", "post.distance_to(frame)")
    step = _decision(tmp_path, "post.room/P@C", _park(15000), _park(12000), (source, source))
    for side in ("before", "after"):
        assert step[side]["op"] == "thing_distance" and step[side]["code"]["line"] == 23


def test_changing_a_helper_changes_both_visits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _scratch(tmp_path, monkeypatch)
    before = _WET.replace(
        "        height = _wet(height)",
        """        a = _wet(height)
        b = _wet(height)
        return Measured(a - b + mm(250)).at(chute.end())""",
    )
    after = before.replace("mm(250)", "mm(350)").replace("* 2", "* 3")
    rows = _wet_park()
    step = _decision(tmp_path, "chute.ends/C", rows, rows, (before, after))
    for side in ("before", "after"):
        assert step[side]["code"]["line"] == 16 and step[side]["op"] == "f64.add"


def test_same_input_used_twice_can_cancel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _scratch(tmp_path, monkeypatch)
    source = _WET.replace(
        "        height = _wet(height)",
        """        base = chute.geometry.height_at(chute.start())
        drop = chute.geometry.height_at(chute.start()) - chute.geometry.height_at(chute.end())
        height = ((base - drop) + height) * 0.5""",
    )
    path = PARK / "rules/chute_ends.py"
    path.write_text(source)
    built = compile_rule(path, make=False)
    park = _wet_park()
    rows = tmp_path / "park.json"

    def run(start: int, end: int) -> Record:
        park["chute"][0]["geometry"] = [[0, 0, start], [18000, 0, end]]
        rows.write_text(json.dumps({"crs": "OGC:CRS84", **park}))
        return capture(built, "chute.ends/C", rows)

    before, after = run(1800, 400), run(2200, 600)
    assert run(2200, 400)["evidence"]["status"] == "pass"
    assert run(1800, 600)["evidence"]["status"] == "finding"
    for a, b in ((before, after), (after, before)):
        diff = compare(a, b)
        assert diff["status"] == "cannot tell" and "together" in diff["reason"] and "first" not in diff


def test_a_changed_unit_is_not_a_changed_link(tmp_path: Path) -> None:
    def park(unit: str, target: str) -> Record:
        rows = _wet_park()
        rows["chute"][0].update(geometry=[[0, 0, 2000], [18000, 0, 600]], into=target, is_wet=False)
        rows["units"]["pit"]["depth"] = unit
        rows["pit"][0]["depth"] = 1
        rows["pit"].append(dict(rows["pit"][0], id="Q"))
        return rows

    d = _compare(tmp_path, "chute.ends/C", park("m", "P"), park("mm", "Q"))
    assert d["status"] == "cannot tell" and "first" not in d


def test_reversing_a_line_does_not_exchange_limits(tmp_path: Path) -> None:
    def park(line: list[list[int]]) -> Record:
        return {"chute": [{"id": "C", "geometry": line, "staffed": False, "has_rail": False}]}

    step = _decision(
        tmp_path, "chute.run/C", park([[0, 0, 200], [18000, 0, 100]]), park([[18000, 0, 100], [0, 0, 2100]])
    )
    for side, h in (("before", 100), ("after", 2100)):
        assert step[side]["value"] == h and step[side]["code"]["line"] == 30


def test_cannot_restore_only_the_convenient_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _scratch(tmp_path, monkeypatch)
    rows = _wet_park()
    before = _WET.replace(
        "        height = _wet(height)",
        """        benchmark = mm(250)
        a = _wet(height)
        b = _wet(benchmark)
        return Measured(a - b + mm(300)).at(chute.end())""",
    )
    after = before.replace("mm(250)", "mm(150)").replace("* 2", "* 3")
    diff = _compare(tmp_path, "chute.ends/C", rows, rows, (before, after))
    assert diff["status"] == "cannot tell" and "first" not in diff


def test_comment_cannot_establish_a_literal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _scratch(tmp_path, monkeypatch)
    rows = _wet_park()
    before = _WET.replace("    return height * 2", "    factor = 2\n    return height * factor  # height * 2")
    after = before.replace("factor = 2", "factor = 3").replace("height * 2", "height * 3")
    diff = _compare(tmp_path, "chute.ends/C", rows, rows, (before, after))
    assert diff["status"] == "cannot tell" and "first" not in diff


def test_removed_guard_is_not_the_guard_that_stopped_the_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _scratch(tmp_path, monkeypatch)
    rows = _wet_park()
    del rows["chute"][0]["is_wet"]
    rows["pit"][0]["depth"] = None
    decoy = "    if height * 4 < mm(0):\n        return Measured.nothing()\n"
    height = "    height = chute.geometry.height_at(chute.end())\n"
    before = _WET.replace(height + decoy, "").replace("    depth =", height + decoy + "    depth =")
    after = before.replace(decoy, "").replace(
        "    if depth is None:",
        """    if depth is None:
        if chute.is_wet:
            return Measured(height).at(chute.end())""",
    )
    diff = _compare(tmp_path, "chute.ends/C", rows, rows, (before, after))
    assert diff["status"] == "cannot tell" and "first" not in diff


def test_length_changes_under_both_edits(tmp_path: Path) -> None:
    # Extending the chute adds a covered mark. Moving its start loses
    # coverage without adding a mark. The full length combines both edits.
    def park(y: int, x: int) -> Record:
        return {
            "chute": [{"id": "C", "geometry": [[0, y], [x, 0]]}],
            "post": [
                {"id": name, "geometry": [lon, lat]}
                for name, lon, lat in [("Q", 36831, 7235), ("P", 35035, -16278), ("R", 54797, 8501)]
            ],
        }

    result = _compare(tmp_path, "chute.bare/C", park(0, 46000), park(-18087, 59738))
    assert result["status"] == "cannot tell" and "first" not in result


@pytest.mark.parametrize("change", [60, 110])
def test_no_single_decisive_map_edit(tmp_path: Path, change: int) -> None:
    # The starting clearance is 200 mm against 300 mm. With 60 mm per
    # edit both are necessary. With 110 mm either suffices on its own.
    def park(delta: int) -> Record:
        data = _wet_park()
        data["chute"][0].update(is_wet=False, geometry=[[0, 0, 2000], [18000, 0, 400 + delta]])
        data["pit"][0]["depth"] = 200 - delta
        return data

    result = _compare(tmp_path, "chute.ends/C", park(0), park(change))
    assert result["status"] == "cannot tell" and "first" not in result

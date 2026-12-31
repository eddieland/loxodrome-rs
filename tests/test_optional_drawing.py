"""An optional plan is independent of the survey and the other row fields."""

import subprocess
from collections.abc import Callable, Sequence
from contextlib import closing
from copy import copy
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import (
    Area,
    Length,
    Line,
    Measured,
    Point,
    Thing,
    core,
    is_drawn,
    meters,
    near,
    near_drawn,
    near_if_covered,
    paired_gap,
)
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Live, Map

park = Use(Path("tests/survey"))
crs = "OGC:CRS84"


def test_reading_an_unknown_drawing_ends_the_rule(tmp_path: Path) -> None:
    # lox try removes a field from a failing example. Only an explicit null
    # should reach the empty return.
    rules = tmp_path / "rules"
    rules.mkdir()
    (tmp_path / "schema.toml").write_bytes((park.schema.folder / "schema.toml").read_bytes())
    source = rules / "bench_lawn.py"
    source.write_text('''from kinds import Bench, Lawn
from loxodrome.rules import AtMost, Example, Measured, draw, fails, meters, near, rule


@rule("bench.lawn", version=1, limit=AtMost("max_lawns"), reach=meters(1))
def bench_lawn(bench: Bench) -> Measured:
    """Keep benches a metre from lawns."""
    if bench.geometry is None:
        return Measured.nothing()
    return Measured(len(near(Lawn, bench, meters(1))))


L = draw(Lawn, "L", [(-1, -1), (1, -1), (0, 1)])
EXAMPLES = [
    Example("Outside", [draw(Bench, "B", [(3, 0)]), L]),
    Example("Inside", [draw(Bench, "B", [(0, 0)]), L], fails("B", 1, at=(0, 0))),
]
''')
    settings = source.with_suffix(".toml")
    settings.write_bytes((park.schema.folder / "rules" / settings.name).read_bytes())
    result = subprocess.run(
        [Path(".venv/bin/lox").resolve(), "try", "rules/bench_lawn.py"], cwd=tmp_path, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_shapes_and_survey_are_independent() -> None:
    kinds = park.schema.module
    rows = {
        "crs": crs,
        "edging": [{"id": "A", "geometry": [[0, 0], [90000, 0]]}, {"id": "B", "geometry": [[0, 9000], [90000, 9000]]}],
        "walk": [{"id": "W", "path": [[0, 0, None], [90000, 0, 0]]}],
    }
    assert issubclass(kinds.Bench, Point) and issubclass(kinds.Lawn, Area)
    assert all(issubclass(line, Line) for line in (kinds.Edging, kinds.Walk))
    with closing(Map.of_rows(park.schema, rows)):
        a, b = (kinds.Edging(i) for i in core.things(park.schema.kinds.index(kinds.Edging)))
        core.begin(a._n, -1)
        assert kinds.place_along(a, meters(5)) is not None
        assert paired_gap(a, b).min().value.count("m") == pytest.approx(0.995, abs=0.001)
        [w] = core.things(park.schema.kinds.index(kinds.Walk))
        walk = kinds.Walk(w)
        assert is_drawn(walk) and walk.knows(kinds.Walk.path)
        assert walk.path.start().height_um() is None and walk.path.end().height_um() == 0


@pytest.mark.parametrize("op", ["place", "length", "places", "square_meters", "geometry"])
@pytest.mark.parametrize("null", [True, False])
def test_demanding_a_plan_never_proves_a_pass(op: str, null: bool) -> None:
    kind = {"place": "bench", "geometry": "bench", "square_meters": "lawn"}.get(op, "edging")
    name = "outline" if kind == "lawn" else "geometry"
    row = {"id": "A", **({name: None} if null else {})}
    rule = copy(park.rule("bench.lawn"))
    rule.rule = copy(rule.rule)
    rule.rule.kind = getattr(park.schema.module, kind.capitalize())

    def read(thing: Any) -> Measured:
        assert thing.knows(getattr(type(thing), name)) is null
        assert not is_drawn(thing)
        if op == "geometry":
            if thing.geometry is None:
                return Measured.nothing()
        else:
            getattr(thing, op)()
        return Measured(0)

    rule.judge = read
    with closing(Map.of_rows(park.schema, {"crs": crs, kind: [row]})) as on, closing(Judge(park.schema, rule)) as judge:
        assert not on.findings
        result = judge.all(record_passes=True)
        assert result.passed == [] and not result.findings
        if op == "geometry" and null:
            assert not result.gaps
        else:
            assert [(g["reason"], g["about"]) for g in result.gaps] == [("missing_value", name)]


def test_new_unknown_neighbour_invalidates_an_empty_search() -> None:
    rows = {"crs": crs, "bench": [{"id": "B", "geometry": [0, 0]}], "lawn": []}
    with closing(Map.of_rows(park.schema, rows)) as on:
        live = Live(on, [park.rule("bench.lawn")], record_passes=True)
        with closing(live.judges[0]):
            assert live.outcome().passed == ["bench.lawn/B"]
            live.change({"crs": crs, "lawn": [{"id": "L"}]})
            [gap] = live.outcome().gaps
            assert (gap["reason"], gap["about"]) == ("missing_value", "L")
            assert live.outcome().passed == []
            live.change({"crs": crs, "lawn": [{"id": "L", "outline": None}]})
            assert live.outcome().gaps == [gap] and live.outcome().passed == []
            live.change({"crs": crs, "removed": ["L"]})
            assert live.outcome().passed == ["bench.lawn/B"]


@pytest.mark.parametrize("covered", [True, False])
@pytest.mark.parametrize("distance", [1000, 20000])
def test_a_missing_point_can_be_closer_than_a_known_one(covered: bool, distance: int) -> None:
    bench = park.schema.module.Bench
    rows = {
        "crs": crs,
        "bench": [{"id": "A", "geometry": [0, 0]}, {"id": "B", "geometry": [distance, 0]}, {"id": "Z"}, {"id": "X"}],
    }
    rule = copy(park.rule("bench.lawn"))

    def count(one: Any) -> Measured:
        if not is_drawn(one):
            return Measured.nothing()
        found = near_if_covered(bench, one, meters(1)) if covered else near(bench, one, meters(1))
        return Measured(len(found) if found is not None else 0)

    rule.judge = count
    with closing(Map.of_rows(park.schema, rows)), closing(Judge(park.schema, rule)) as judge:
        result = judge.all(record_passes=True)
        assert result.passed == []
        if distance == 1000:
            assert [(f["key"], f["measured"]) for f in result.findings] == [("bench.lawn/A", 1), ("bench.lawn/B", 1)]
            assert not result.gaps
            return
        assert not result.findings
        assert [(g["key"], g["reason"], g["about"]) for g in result.gaps] == [
            ("bench.lawn/A", "missing_value", "X"),
            ("bench.lawn/B", "missing_value", "X"),
        ]


@pytest.mark.parametrize("mode", ["ordinary", "covered", "drawn"])
@pytest.mark.parametrize("extent", [1000, 100000])
def test_window_and_unlocated_neighbour_are_independent(mode: str, extent: int) -> None:
    lawn = park.schema.module.Lawn
    rule = copy(park.rule("bench.lawn"))

    def count(one: Any) -> Measured:
        if mode == "covered":
            found = near_if_covered(lawn, one, meters(1))
            if found is None:
                return Measured(0).so_far()
        elif mode == "drawn":
            found = near_drawn(lawn, one.place(), meters(1))
        else:
            found = near(lawn, one, meters(1))
        return Measured(len(found))

    rule.judge = count
    rows = {
        "crs": crs,
        "bench": [{"id": "P", "geometry": [0, 0]}],
        "lawn": [{"id": "Z", "outline": None}],
        "covers": {"shell": [(-extent, -extent), (extent, -extent), (extent, extent), (-extent, extent)]},
    }
    with closing(Map.of_rows(park.schema, rows)), closing(Judge(park.schema, rule)) as judge:
        judge.remember()
        for _ in range(2):
            result = judge.all(record_passes=True)
            assert not result.findings
            if mode == "drawn" and extent == 100000:
                assert result.passed == ["bench.lawn/P"] and not result.gaps
            else:
                assert result.passed == []
                [gap] = result.gaps
                expected = ("outside_coverage", "lawn") if extent == 1000 else ("missing_value", "Z")
                assert (gap["reason"], gap["about"]) == expected


@pytest.mark.parametrize("mode", ["ordinary", "covered", "drawn"])
def test_all_searches_need_the_centre(mode: str) -> None:
    lawn = park.schema.module.Lawn
    rule = copy(park.rule("bench.lawn"))

    def count(one: Any) -> Measured:
        searches: dict[str, Callable[[type[Thing], Thing, Length], Sequence[Thing] | None]] = {
            "ordinary": near,
            "covered": near_if_covered,
            "drawn": near_drawn,
        }
        found = searches[mode](lawn, one, meters(1))
        return Measured(len(found) if found is not None else 0)

    rule.judge = count
    rows = {"crs": crs, "bench": [{"id": "B", "geometry": None}], "lawn": []}
    with closing(Map.of_rows(park.schema, rows)), closing(Judge(park.schema, rule)) as judge:
        result = judge.all(record_passes=True)
        assert result.passed == [] and not result.findings
        [gap] = result.gaps
        assert (gap["reason"], gap["about"]) == ("missing_value", "geometry")


@pytest.mark.parametrize("rule", ["bench_drawn", "edging_close"])
def test_omission_checks_follow_the_search_scope(rule: str) -> None:
    source = Path("tests/survey/rules", rule + ".py")
    for args in (["try", str(source)], ["fuzz", str(source), "--seed", "17", "--cases", "12"]):
        result = subprocess.run([Path(".venv/bin/lox").resolve(), *args], capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr

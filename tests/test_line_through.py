"""A made line stays in one call. Its vertices can survive as evidence."""

import json
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import NoVerdict, core, heights, line_through, mm
from loxodrome.rules.explain import explain
from loxodrome.rules.explain.page import page
from loxodrome.rules.explain.text import lines
from loxodrome.rules.fuzz.builds import Builds, _module
from loxodrome.rules.keep import replay
from loxodrome.rules.load import Use
from loxodrome.rules.measurement import Asked
from loxodrome.rules.report import read_snapshot
from loxodrome.rules.run import Judge, Map

from tests.park.kinds import Kerb, crossings, own_crossings, place_along

PARK = Use(Path("tests/park"))
WALKS = Path("tests/park/walks.json")


def _kerbs() -> list[Kerb]:
    return [Kerb(i) for i in core.things(PARK.schema.kinds.index(Kerb))]


def test_repeat_close_cross_and_reuse_a_place() -> None:
    with closing(Map.of_rows(PARK.schema, json.loads(WALKS.read_text()))):
        a, b, c, d, far, _, _ = _kerbs()
        core.begin(far._n, -1)  # The judgement plane is half a world away.
        assert not crossings(a, b) and not own_crossings(a) and not own_crossings(b)
        retraced = line_through([a.start(), a.end(), a.start()])
        assert len(own_crossings(retraced)) == 2
        ring = line_through(a.places() + [a.end()] + b.places()[::-1] + [a.start()])
        assert len(ring.places()) == 6
        [hit] = own_crossings(ring)
        join = line_through((a.start(), b.start()))
        [cut] = crossings(join, line_through([a.end(), b.end()]))
        assert hit.distance_to(cut) == mm(0)
        assert line_through([hit, b.start()]).length().count("m") == pytest.approx((5**2 + 1.5**2) ** 0.5, abs=0.001)
        mid = place_along(c, c.length() * 0.5)
        assert mid is not None
        slope = line_through([c.start(), mid])
        assert heights(slope).mean().count("mm") == pytest.approx(1250)
        unknown = line_through([mid, d.start()])
        assert heights(unknown).at(mm(0)).value == mm(1500)
        with pytest.raises(NoVerdict):
            heights(unknown).mean()
        for places in [[mid, mid], [mid, c.end(), far.start()]]:
            with pytest.raises(NoVerdict):
                line_through(places)


def test_one_collapsed_kerb_can_leave_a_simple_triangle() -> None:
    with closing(Map.of_rows(PARK.schema, WALKS.read_text())):
        *_, right, left = _kerbs()
        core.begin(left._n, -1)
        with pytest.raises(NoVerdict) as gap:
            line_through(left.places())
        assert (gap.value.reason, gap.value.about) == ("too_short", "polar")
        ring = line_through(left.places() + right.places()[::-1] + [left.start()])
        assert not own_crossings(ring)


def test_short_inputs_and_expired_places_stop() -> None:
    with closing(Map.of_rows(PARK.schema, json.loads(WALKS.read_text()))):
        left = _kerbs()[0]
        core.begin(left._n, -1)
        first = left.start()
        for points in ([], [first]):
            with Asked(PARK.schema, [], "walk.outline", 1).here(), pytest.raises(ValueError, match="two places"):
                line_through(points)
        core.begin(left._n, -1)
        with Asked(PARK.schema, [], "walk.outline", 1).here(), pytest.raises(ValueError, match="this judgement"):
            line_through([left.start(), first])


@pytest.mark.parametrize(("name", "who", "other", "size"), [("middle", "S", "W", 2), ("outline", "W", "S", 5)])
def test_the_pin_and_the_line_in_every_answer(name: str, who: str, other: str, size: int) -> None:
    rows = json.loads(WALKS.read_text())
    # These are known drawings. No nearby search needs the surrounding map.
    rows["covers"] = {"shell": [[-100, -100], [100, -100], [100, 100], [-100, 100]]}
    rule = f"walk.{name}"
    with closing(Map.of_rows(PARK.schema, rows)), closing(Judge(PARK.schema, PARK.rule(rule))) as judge:
        result = judge.all(record_passes=True)
        assert result.passed == [f"{rule}/{other}"]
        [finding] = result.findings
        assert finding["subjects"] == [who] and len(finding["constructed"]) == size
        assert [(g["reason"], g["about"]) for g in result.gaps] == [("too_short", "far"), ("too_short", "polar")]
    module = _module(Path(f"tests/park/rules/walk_{name}.py"))
    engine = core.Fuzzer(PARK.schema.layout, [module], [], {})
    for mode in ("whole", "pieces"):
        report = json.loads(engine.run(json.dumps(rows), mode, "", [[5000], [5000]]))
        assert report["passed"] == result.passed
        assert report["findings"] == result.findings
        assert report["gaps"] == result.gaps
    trace = explain(finding["key"], Path("tests/park"), WALKS)
    [answer] = trace["occurrences"]
    for point, drawn in zip(
        [finding["at"], *finding["constructed"]], [answer["at"], *answer["constructed"]], strict=True
    ):
        assert point.items() <= drawn.items()
    text = "\n".join(lines(trace))
    assert "constructed line · vertex 1" in text and "route of a constructed line is unknown" not in text
    html = page(trace)
    assert 'class="route"' in html and 'class="pin"' in html


def test_explain_a_pin_shown_on_a_join(tmp_path: Path) -> None:
    builds = Builds(tmp_path)
    builds.stage(WALKS.parent)
    file = builds.root / WALKS.parent / "rules/walk_pin.py"
    file.with_suffix(".toml").write_text((WALKS.parent / "rules/walk_outline.toml").read_text())
    file.write_text('''from loxodrome.rules import AtMost, Example, Measured, draw, fails, line_through, rule
from tests.park.kinds import Kerb, Walk, nearest_pin

@rule("walk.pin", version=1, limit=AtMost("max_crossings"))
def walk_pin(walk: Walk) -> Measured:
    """Show a pin between kerbs."""
    join = line_through([walk.left.start(), walk.right.start()])
    place = walk.left.end()
    return Measured(1).at(place).show(near=nearest_pin(join, place))

EXAMPLES = [Example("Join", [draw(Walk, "W", left="L", right="R", kerb=["L", "R"]),
    draw(Kerb, "L", [(0, 2), (1, 1)]), draw(Kerb, "R", [(0, 0), (1, 0)])],
    fails("W", 1, at=(1, 1), near=(0, 1)))]
''')
    builds.module(file, use=WALKS.parent, explain=True)
    trace = explain("walk.pin/W", WALKS.parent, WALKS, rule=builds.out / "walk_pin.py.wasm")
    [answer] = trace["occurrences"]
    [pin] = [r for r in answer["reads"] if r["op"] == "nearest_pin"]
    assert [(p["lon_ndeg"], p["lat_ndeg"]) for p in pin["points"]] == [(89832, 27132), (0, 0)]
    assert "route of a constructed line is unknown" not in "\n".join(lines(trace))
    assert 'class="route"' in page(trace)


def test_explain_the_vertex_that_failed_inside_a_batch() -> None:
    [answer] = explain("walk.middle/F", Path("tests/park"), WALKS)["occurrences"]
    inputs = [r for r in answer["reads"] if r["op"] == "line_extend"]
    assert [(r["at"]["id"], r["known"]) for r in inputs] == [("WL", True), ("far", False)]


def test_keep_the_route_across_batches_and_reversed_places(tmp_path: Path) -> None:
    left = [[0, i * 1000, None] for i in range(513)]
    right = [[10000, y, None] for _, y, _ in left]
    right[-1][0] = -10000
    rows = {
        "crs": "OGC:CRS84",
        "walk": [{"id": "W", "left": "L", "right": "R", "kerb": ["L", "R"]}],
        "kerb": [{"id": "L", "geometry": left}, {"id": "R", "geometry": right}],
    }
    file = tmp_path / "outline.lox"
    with (
        closing(Map.of_rows(PARK.schema, rows)) as on,
        closing(Judge(PARK.schema, PARK.rule("walk.outline"))) as judge,
    ):
        saved = on.keep(file, [judge])
    [finding] = saved["findings"]
    assert finding["key"] == "walk.outline/W" and finding["measured"] == 1
    assert finding["at"] == {"lon_ndeg": 0, "lat_ndeg": 511500}
    assert [[p["lon_ndeg"], p["lat_ndeg"], None] for p in finding["constructed"]] == left + right[::-1] + left[:1]
    assert replay(file) == saved


def test_replay_a_passing_pin_after_the_line_expires() -> None:
    with (
        closing(Map.of_rows(PARK.schema, WALKS.read_text())),
        closing(Judge(PARK.schema, PARK.rule("walk.middle"))) as judge,
    ):
        judge.lay(file='severity = "warning"\nmin_length_mm = 1000\nwhy = "A shorter walk is enough."')
        judge.remember()
        assert "walk.middle/S" in (judge.all(record_passes=True).passed or [])
        judge.lay()
        [finding] = judge.all().findings
        assert finding["key"] == "walk.middle/S"
        assert finding["at"] == {"lon_ndeg": 8983, "lat_ndeg": 13566}
        assert [p["lat_ndeg"] for p in finding["constructed"]] == [27132, 0]


@pytest.mark.parametrize("optional", [True, False], ids=["missing-drawing", "no-geometry"])
@pytest.mark.parametrize("pinned", [True, False], ids=["at", "show"])
def test_a_join_on_a_walk_can_be_the_pin_or_a_witness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pinned: bool, optional: bool
) -> None:
    # Same rows and witness. Only the declaration of a drawing changes.
    rows = WALKS.resolve()
    use = Path(f"walk_{optional}_{pinned}")
    folder = tmp_path / use
    rules = folder / "rules"
    rules.mkdir(parents=True)
    schema = (rows.parent / "schema.toml").read_text().split("[measure.")[0]
    if optional:
        schema += '[kind.Walk.path]\nholds = "line"\nrequired = false\nabout = "The surveyed path."\n'
    (folder / "schema.toml").write_text(schema)
    source = rows.parent / "rules/walk_middle.py"
    code = source.read_text().replace("tests.park.kinds", f"{use}.kinds")
    if not pinned:
        code = code.replace(".at(_half(across))", ".show(middle=_half(across))").replace("at=(", "middle=(")
        if optional:
            # Give the examples a default pin. The real walks still lack one.
            code = code.replace('draw(Walk, "W",', 'draw(Walk, "W", [(0, 0), (1, 0)],')
            code = code.replace("middle=(", "at=(0, 0), middle=(")
    (rules / source.name).write_text(code)
    (rules / "walk_middle.toml").write_text(source.with_suffix(".toml").read_text())
    monkeypatch.chdir(tmp_path)
    park = Use(use)
    file = tmp_path / "join.lox"
    with (
        closing(Map.of_rows(park.schema, rows.read_text())) as on,
        closing(Judge(park.schema, park.rule("walk.middle"))) as judge,
    ):
        judge.lay(file='severity = "warning"\nmin_length_mm = 1000\nwhy = "Allow a short walk."')
        judge.remember()
        assert "walk.middle/S" in (judge.all(record_passes=True).passed or [])
        judge.lay()
        compared = judge.all()
        saved = on.keep(file, [judge])
    assert replay(file) == saved
    missing = optional and not pinned
    group = "gaps" if missing else "findings"
    [outcome] = [one for one in saved[group] if one["key"] == "walk.middle/S"]
    assert saved["findings"] == compared.findings and saved["gaps"] == compared.gaps
    if missing:
        assert not compared.findings and (outcome["reason"], outcome["about"]) == ("missing_value", "path")
        assert "at" not in outcome and "no_place" not in outcome
    else:
        # Keep the 0.1.0 field order in native reports, including an explicit pin.
        assert list(outcome)[3:6] == ["subjects", "at", "measured"]
    report = tmp_path / "report.html"
    result = subprocess.run(
        [Path(sys.executable).with_name("lox"), "report", file, "--out", report], capture_output=True, text=True
    )
    assert result.returncode == (0 if missing else 4), result.stdout + result.stderr
    assert read_snapshot(report)["run"][group] == saved[group]
    trace = explain("walk.middle/S", use, rows)
    [answer] = trace["occurrences"]
    assert answer["explicit"] is pinned
    for evidence in (outcome, answer):
        assert evidence["subjects"] == ["S"]
        assert [(p["lon_ndeg"], p["lat_ndeg"]) for p in evidence["constructed"]] == [(8983, 27132), (8983, 0)]
        if pinned:
            assert "no_place" not in evidence and not evidence["shown"]
            point = evidence["at"]
        else:
            if missing:
                assert not evidence.get("no_place")
            else:
                assert evidence["at"] is None and evidence["no_place"] is True
            point = evidence["shown"]["middle"]
        assert (point["lon_ndeg"], point["lat_ndeg"]) == (8983, 13566)
    text = "\n".join(lines(trace))
    assert "constructed line · vertex 1" in text
    assert ("No map pin" in text) == (not pinned and not optional)
    if not pinned:
        assert "middle " in text
    html = page(trace)
    assert 'class="route"' in html
    assert ('class="pin"' in html) is pinned
    assert ('class="witness"' in html) is not pinned


def _probe(tmp_path: Path, body: str, walk: str = "W") -> dict[str, Any]:
    builds = Builds(tmp_path)
    folder = Path("tests/park")
    builds.stage(folder)
    file = builds.root / folder / "rules/walk_probe.py"
    file.with_suffix(".toml").write_text((folder / "rules/walk_outline.toml").read_text())
    file.write_text(f'''from loxodrome.rules import AtMost, Measured, heights, line_through, mm, near, near_if_covered, rule
from tests.park.kinds import Kerb, Walk

@rule("walk.probe", version=1, limit=AtMost("max_crossings"), reach=mm(10))
def walk_probe(walk: Walk) -> Measured:
    """Exercise a construction in a compiled rule."""
    left = walk.left
    {body}
    return Measured(1).at(ring.start())

EXAMPLES = []
''')
    engine = core.Fuzzer(PARK.schema.layout, [builds.module(file, use=folder)], [], {})
    rows = json.loads(WALKS.read_text())
    rows["walk"] = [row for row in rows["walk"] if row["id"] == walk]
    return dict(json.loads(engine.run(json.dumps(rows), "whole", "", [[], []])))


@pytest.mark.parametrize("points", ["[]", "[left.start()]"])
def test_even_a_dynamic_short_list_stops(tmp_path: Path, points: str) -> None:
    result = _probe(tmp_path, f"ring = line_through({points})")
    assert "two places" in result["stopped"]


def test_repeats_alone_give_a_gap_in_a_compiled_rule(tmp_path: Path) -> None:
    result = _probe(tmp_path, "ring = line_through([left.start(), left.start()])")
    assert not result["passed"] and not result["findings"]
    [gap] = result["gaps"]
    assert (gap["reason"], gap["about"]) == ("too_short", "WL")


@pytest.mark.parametrize("points", ["[a, b, c]", "(p for p in [a, b, c])"])
def test_a_distant_middle_vertex_cannot_leave_a_prefix(tmp_path: Path, points: str) -> None:
    body = f"a, b, c = left.start(), walk.right.start(), left.end()\n    ring = line_through({points})"
    result = _probe(tmp_path, body, "F")
    assert not result["passed"] and not result["findings"] and "stopped" not in result
    [gap] = result["gaps"]
    assert (gap["reason"], gap["about"]) == ("too_short", "far")


def test_name_a_source_explicitly(tmp_path: Path) -> None:
    result = _probe(tmp_path, "ring = line_through(left.places())\n    left.name_in_finding()")
    [finding] = result["findings"]
    assert finding["key"] == "walk.probe/W"
    assert finding["subjects"] == ["W", "WL"]


@pytest.mark.parametrize("search", ["near", "near_if_covered"])
@pytest.mark.parametrize("origin", ["ring", "ring.start()"])
def test_a_search_needs_an_origin_on_the_map(tmp_path: Path, search: str, origin: str) -> None:
    result = _probe(tmp_path, f"ring = line_through(left.places())\n    found = {search}(Kerb, {origin}, mm(1))")
    assert "not on the map" in result["stopped"]


@pytest.mark.parametrize(
    ("walk", "read", "source"),
    [
        ("W", "at(mm(0)).value", "WL"),
        ("W", "at(ring.length()).value", "WR"),
        ("S", "at(ring.length() * 0.5).value", "SR"),
        ("S", "max().value", "SR"),
    ],
)
def test_missing_height_names_the_kerb(tmp_path: Path, walk: str, read: str, source: str) -> None:
    body = f"ring = line_through([left.start(), walk.right.start()])\n    high = heights(ring).{read}"
    result = _probe(tmp_path, body, walk)
    assert not result["passed"] and not result["findings"]
    [gap] = result["gaps"]
    assert (gap["reason"], gap["about"], gap["subjects"]) == ("missing_height", source, [walk])


def test_inspect_the_two_rules_with_only_the_installed_tools(tmp_path: Path) -> None:
    # No checkout, custom measurements, Node or Rust on this author's path.
    rules = tmp_path / "rules"
    rules.mkdir()
    (tmp_path / "schema.toml").write_text((WALKS.parent / "schema.toml").read_text().split("[measure.")[0])
    for name in ("walk_middle", "walk_outline"):
        for suffix in ("py", "toml"):
            source = WALKS.parent / "rules" / f"{name}.{suffix}"
            (rules / source.name).write_text(source.read_text().replace("tests.park.kinds", "kinds"))
    out = tmp_path / "report.html"
    tools = Path(sys.executable).parent
    result = subprocess.run(
        [tools / "lox", "report", ".", "--map", WALKS.resolve(), "--out", out],
        cwd=tmp_path,
        env={"PATH": str(tools)},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 4, result.stdout + result.stderr
    findings = read_snapshot(out)["run"]["findings"]
    assert [(f["key"], len(f["constructed"]), f["at"]["lon_ndeg"]) for f in findings] == [
        ("walk.middle/S", 2, 8983),
        ("walk.outline/W", 5, 44916),
    ]

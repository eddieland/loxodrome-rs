"""Compare pair rules with the explicit search, ownership test and emission."""

import json
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import SchemaError, core
from loxodrome.rules.check import check
from loxodrome.rules.fuzz import compare
from loxodrome.rules.fuzz.maps import Layout
from loxodrome.rules.run import Judge, Map

from tests.test_plain_build import SCHEMA, compile_rule

LOOP = '''from loxodrome.rules import (
    AtLeast, Done, Example, Length, Result, check, distance, draw, emit, fails, limit, meters, mm, near, rule,
)
from tests.park.kinds import Post

@rule("post.pair", version=1, reach=meters(2), horizon=meters(2), severity="error")
def post_pair(
    post: Post,
    min_apart_mm: AtLeast[Length] = limit(mm(1000), round_to=mm(1), why="Leave room"),
) -> Result:
    """Posts stand far enough apart."""
    for other in near(Post, post, meters(2)):
        if post.precedes(other):
            emit(other, check(distance(post, other) >= min_apart_mm, at=post, other=other))
    return Done()

EXAMPLES = [
    Example("Three pairs", [draw(Post, "C", [(1.5, 0)]), draw(Post, "B", [(0.5, 0)]), draw(Post, "A", [(0, 0)])],
            fails("A@B", mm(500), at=(0, 0), other=(0.5, 0))),
]
'''
ONCE = LOOP.replace("meters(2)):\n        if post.precedes(other):\n    ", "meters(2), once_per_pair=True):\n")
PAIR = '''from loxodrome.rules import (
    AtLeast, Example, Length, Result, check, distance, draw, fails, limit, m, mm, pairs, rule,
)
from tests.park.kinds import Post

@rule("post.pair", version=1, each=pairs(Post, within=m(2)), severity="error")
def post_pair(
    post: Post,
    other: Post,
    min_apart_mm: AtLeast[Length] = limit(mm(1000), round_to=mm(1), why="Leave room"),
) -> Result:
    """Posts stand far enough apart."""
    return check(distance(post, other) >= min_apart_mm, at=post, other=other)

''' + LOOP[LOOP.index("EXAMPLES =") :]
PROFILE = '["post.pair"]\nversion=1\nwhy="Leave room"\nmin_apart_mm='
ROWS: dict[str, Any] = {
    "crs": "OGC:CRS84",
    "post": [{"id": key, "geometry": [x, 0]} for key, x in [("C", 13500), ("B", 4500), ("A", 0)]],
}


@pytest.mark.parametrize("source", [LOOP, ONCE, PAIR], ids=["explicit", "once", "pairs"])
def test_once_per_pair(tmp_path: Path, source: str) -> None:
    rule, wasm = compile_rule(tmp_path, source)
    assert not check(SCHEMA, rule)
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    host.lay(SCHEMA.layout, "", "")
    assert host.check(SCHEMA.layout, core.rule_section(wasm)) == [("Three pairs", [])]
    with closing(Map.of_rows(SCHEMA, ROWS)), closing(Judge(SCHEMA, rule)) as judge:
        out = judge.all(record_passes=True)
        assert out.passed == ["post.pair/A@C", "post.pair/B@C"]
        assert [one["key"] for one in out.findings] == ["post.pair/A@B"]


def test_stop_after_first_partner(tmp_path: Path) -> None:
    source = ONCE.replace("    return Done()", "        break\n    return Done()")
    rule, wasm = compile_rule(tmp_path, source)
    with closing(Map.of_rows(SCHEMA, ROWS)), closing(Judge(SCHEMA, rule)) as judge:
        assert judge.all(record_passes=True).passed == ["post.pair/B@C"]
        host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
        host.lay(SCHEMA.layout, "", "")
        assert host.check(SCHEMA.layout, core.rule_section(wasm)) == [("Three pairs", [])]


def test_once_needs_same_kind(tmp_path: Path) -> None:
    with pytest.raises(SchemaError, match="once_per_pair needs a thing"):
        compile_rule(tmp_path, ONCE.replace("near(Post, post,", "near(Post, post.place(),"))


@pytest.mark.parametrize(
    ("first", "second", "why"),
    [
        ("Frame", "Slide", "overlap. Use pairs(Frame,"),
        ("Slide", "Frame", "overlap. Use pairs(Frame,"),
        ("Post", "Permit", "Permit has no drawing"),
        ("Permit", "Post", "Permit has no drawing"),
    ],
)
def test_ineligible_pair_kinds(tmp_path: Path, first: str, second: str, why: str) -> None:
    source = (
        PAIR.replace("import Post", f"import {first}, {second}")
        .replace("pairs(Post,", f"pairs({first}, {second},")
        .replace("post: Post", f"post: {first}")
        .replace("other: Post", f"other: {second}")
        .split("EXAMPLES =")[0]
    )
    file = tmp_path / "bad_pair.py"
    file.write_text(source)
    with pytest.raises(ValueError) as refused:
        core.check_plain(str(file), "tests.park.kinds")
    assert why in str(refused.value)
    with pytest.raises(SchemaError) as loaded:
        compile_rule(tmp_path, source)
    assert why in str(loaded.value)


def test_horizon(tmp_path: Path) -> None:
    one = PAIR.replace("within=m(2)", "within=m(1)")
    for reading in ("mm(1500)", "mm(1000), range=(mm(500), mm(1500))"):
        with pytest.raises(SchemaError, match="beyond the horizon"):
            compile_rule(tmp_path, one.replace("mm(1000)", reading))
    for option in ("reach", "horizon"):
        with pytest.raises(SchemaError, match="within sets the search bounds"):
            compile_rule(tmp_path, one.replace("each=pairs", f"{option}=m(1), each=pairs"))
    rule, wasm = compile_rule(tmp_path, one)
    section = json.loads(core.rule_section(wasm))
    assert section["format"] == 4 and section["rule"]["link"] is None
    assert section["rule"]["reach"] == {"count": 1000000, "unit": "um", "of": "Length"}
    assert "horizon" not in section["rule"]
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    with closing(Judge(SCHEMA, rule)) as judge:
        with pytest.raises(SchemaError, match="beyond the horizon"):
            judge.lay(profile=PROFILE + "1500")
        with pytest.raises(ValueError, match="beyond the horizon"):
            host.lay(SCHEMA.layout, "", PROFILE + "1500")


@pytest.mark.parametrize(
    ("kind", "comparison", "extra"),
    [
        ("Above", "distance(post, other) > min_apart_mm", True),
        ("AtMost", "min_apart_mm >= distance(other, post)", True),
        ("Below", "distance(other, post) < min_apart_mm", False),
        ("AtLeast", "min_apart_mm <= distance(post, other)", False),
    ],
)
def test_direct_comparison_boundary(tmp_path: Path, kind: str, comparison: str, extra: bool) -> None:
    source = (
        PAIR.split("EXAMPLES =")[0]
        .replace("AtLeast", kind)
        .replace("within=m(2)", "within=m(1)")
        .replace("distance(post, other) >= min_apart_mm", comparison)
    )
    with pytest.raises(SchemaError, match="min_apart_mm = 1001 mm .*within = 1000 mm"):
        compile_rule(tmp_path, source.replace("mm(1000)", "mm(1001)"))
    compile_rule(tmp_path, source.replace("round_to=mm(1)", "exact=True"))
    if extra:
        with pytest.raises(SchemaError, match="min_apart_mm = 1000 mm .*half.*within = 1000 mm"):
            compile_rule(tmp_path, source)
        source = source.replace("within=m(1)", "within=m(1.0005)")
    rule, wasm = compile_rule(tmp_path, source)
    # 1000.094 mm rounds down to 1000 mm but lies outside a one-metre search.
    rows = {"crs": "OGC:CRS84", "post": [{"id": "A", "geometry": [0, 0]}, {"id": "B", "geometry": [8984, 0]}]}
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule)) as judge:
        out = judge.all(record_passes=True)
    assert [f["key"] for f in out.findings] == (["post.pair/A@B"] if kind == "Above" else [])
    assert out.passed == (["post.pair/A@B"] if kind == "AtMost" else [])
    guest = json.loads(core.Fuzzer(SCHEMA.layout, [wasm], [], {}).run(json.dumps(rows), "whole", "", [[], []]))
    assert guest["findings"] == out.findings and guest["passed"] == out.passed


def test_other_lengths_are_independent_of_within(tmp_path: Path) -> None:
    rule, wasm = compile_rule(
        tmp_path,
        '''from loxodrome.rules import AtMost, Length, Result, check, distance, height_at, limit, m, mm, pairs, rule
from tests.park.kinds import Kerb

@rule("kerb.pair", version=1, each=pairs(Kerb, within=m(1)), severity="error")
def kerbs(
    a: Kerb, b: Kerb,
    rise_mm: AtMost[Length] = limit(mm(2000), round_to=mm(1), range=(mm(1500), mm(2500)), why="Heights"),
    run_mm: AtMost[Length] = limit(mm(2000), exact=True, why="Allowance"),
) -> Result:
    """Compare heights between kerbs."""
    rise = abs(height_at(a, a.start()) - height_at(b, b.start()))
    return check(rise <= rise_mm, distance(a, b) - mm(250) <= run_mm)
''',
    )
    rows = {
        "crs": "OGC:CRS84",
        "kerb": [{"id": key, "geometry": [[0, y, z], [1000, y, z]]} for key, y, z in [("A", 0, 0), ("B", 5000, 2100)]],
    }
    profile = '["kerb.pair"]\nversion=1\nwhy="Taller kerbs"\nrise_mm=2500'
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule)) as judge:
        [hit] = judge.all().findings
        assert hit["key"] == "kerb.pair/A@B" and hit["measured"] == 2100
        judge.lay(profile=profile)
        assert judge.all(record_passes=True).passed == ["kerb.pair/A@B"]
    core.WatchRule(SCHEMA.layout, wasm, [], 1).lay(SCHEMA.layout, "", profile)


def test_selections_and_repeats(tmp_path: Path) -> None:
    def selected(source: str) -> list[Any]:
        rule, _ = compile_rule(tmp_path, source)
        with closing(Map.of_rows(SCHEMA, ROWS)), closing(Judge(SCHEMA, rule)) as judge:
            ids = {core.id_of(n): n for n in core.subjects(judge.judges)}
            a, b, c = ids["A"], ids["B"], ids["C"]
            results = []
            for picks in ([b], [a, a, b, c], [c, b, a], []):
                judge.some(picks, record_passes=True)
                result, reads = judge.said()
                if picks == [b]:
                    assert [(g["key"], g["reason"]) for g in result.gaps] == [("post.pair/A@B", "owner_not_selected")]
                if picks.count(a) == 2:
                    assert len(result.findings) == 2 and (result.passed or []).count("post.pair/A@C") == 2
                results.append((vars(result), reads))
            for owner in (a, b, c):
                result, reads = judge.again(owner)
                results.append((vars(result), reads))
            return results

    assert selected(LOOP) == selected(ONCE) == selected(PAIR)


@pytest.mark.parametrize("trial", [False, True])
def test_reports_replay_and_profiles(tmp_path: Path, trial: bool) -> None:
    def reports(source: str) -> list[str]:
        source = source.replace('severity="error"', f'severity="error", trial={trial}')
        source = source.replace("round_to=mm(1)", "round_to=mm(1), range=(mm(500), mm(1500))")
        rule, wasm = compile_rule(tmp_path, source)
        modules = [("dual.py.wasm", wasm, rule.source, "")]
        records = []
        for profile in ("", PROFILE + "1200"):
            run = core.Kept.capture(SCHEMA.layout, profile, "", True, modules, json.dumps(ROWS))
            raw = run.output(False)[1]
            report = json.loads(raw)
            assert not report["stopped"] and not report["tried"]["stopped"]
            answers = report["tried"] if trial else report
            assert len(answers["findings"]) == (2 if profile else 1)
            assert run.replay()[0]
            assert rule.source
            records.append(raw.replace(core.digest(wasm), "module").replace(rule.source, "source"))
        return records

    assert reports(LOOP) == reports(ONCE) == reports(PAIR)


def test_fuzz_ids_selected_and_pieces(tmp_path: Path) -> None:
    engines = [core.Fuzzer(SCHEMA.layout, [compile_rule(tmp_path, source)[1]], [], {}) for source in (LOOP, ONCE, PAIR)]
    layout = Layout(json.loads(SCHEMA.layout), json.loads(engines[-1].sections()))
    assert layout.ownership
    for engine in engines:
        assert engine.examples_pass()

    def run(rows: str, mode: str, selection: str = "") -> dict[str, Any]:
        old, once, new = [e.run(rows, mode, selection, [[2500, 9000], []]) for e in engines]
        result: dict[str, Any] = json.loads(new)
        assert not result.get("stopped") and old == once == new
        return result

    rows = json.dumps({table: [] for table in layout.fields} | ROWS)
    whole = run(rows, "whole")
    assert not compare.change(whole, run(rows, "pieces"), None)
    wanted = compare.selections(whole, "post.pair")
    for end in ("A", "B", "C"):
        selected = run(rows, "selected", json.dumps(end))
        assert not compare.silent(wanted[end], selected)
    changed, undo = layout.rename(json.loads(rows))
    assert changed != json.loads(rows) and not compare.change(whole, run(json.dumps(changed), "whole"), undo)
    for i in range(16):
        run(engines[-1].map(1, i, False), "whole")


def test_two_kinds_and_skip(tmp_path: Path) -> None:
    source = '''from loxodrome.rules import (
    AtLeast, Example, Length, Result, Skip, check, distance, draw, fails, limit, m, mm, pairs, rule,
)
from tests.park.kinds import Post, Slide

@rule("post.slide", version=1, each=pairs(Post, Slide, within=m(2)), severity="error")
def spacing(
    post: Post,
    slide: Slide,
    min_mm: AtLeast[Length] = limit(mm(1000), round_to=mm(1), why="Leave room"),
) -> Result:
    """Stand clear of slides."""
    gap = distance(post, slide)
    if gap < mm(100):
        return Skip("touching")
    return check(gap >= min_mm, at=post, beside=slide.start())

EXAMPLES = [
    Example("Slides on both sides of the post id", [
        draw(Post, "P", [(0, 0)]),
        draw(Slide, "A", [(0, 0.5), (1, 0.5)], posts=["P"]),
        draw(Slide, "Z", [(0, -0.5), (1, -0.5)], posts=["P"]),
        draw(Slide, "B", [(0, 0), (1, 0)], posts=["P"]),
    ], fails("P@A", mm(500), at=(0, 0), beside=(0, 0.5)),
       fails("P@Z", mm(500), at=(0, 0), beside=(0, -0.5))),
]
'''
    rule, wasm = compile_rule(tmp_path, source)
    assert not check(SCHEMA, rule)
    engine = core.Fuzzer(SCHEMA.layout, [wasm], [], {})
    assert engine.examples_pass()
    rows = json.dumps(
        {
            "crs": "OGC:CRS84",
            "post": [{"id": "P", "geometry": [0, 0]}],
            "slide": [
                {"id": key, "geometry": [[0, y], [4000, y]], "posts": ["P"]} for key, y in [("A", 2000), ("B", 5000)]
            ],
        }
    )
    for owner, expected in [("A", []), ("P", ["post.slide/P@A", "post.slide/P@B"])]:
        answers = json.loads(engine.run(rows, "selected", json.dumps(owner), [[], []]))
        assert not answers.get("stopped") and not answers["gaps"] and not answers["passed"]
        assert [one["key"] for one in answers["findings"]] == expected


def test_undrawn_neighbours_and_survey_edge(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules.load import Use

    from tests.test_plain_park import build, compiled, interpreted

    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    folder = Path("pair_survey")
    (folder / "rules").mkdir(parents=True)
    (folder / "schema.toml").write_text("""
name = "pair_survey"
version = 1
crs = "OGC:CRS84"
[kind.Post]
about = "A post."
[kind.Post.geometry]
holds = "point"
required = false
about = "The surveyed location."
""")
    cases = [
        (dict(ROWS, post=[*ROWS["post"], {"id": "X"}]), "missing_value"),
        (
            dict(ROWS, covers={"shell": [[-25000, -25000], [25000, -25000], [25000, 25000], [-25000, 25000]]}),
            "outside_coverage",
        ),
    ]
    expected = []
    for name, source in [("explicit", LOOP), ("once", ONCE), ("pair", PAIR)]:
        file = folder / f"rules/{name}.py"
        file.write_text(source.replace("tests.park.kinds", "pair_survey.kinds"))
        use = Use(folder, only=file)
        modules = build(use, tmp_path)
        for index, (rows, reason) in enumerate(cases):
            data = json.dumps(rows)
            with closing(Map.of_rows(use.schema, data)) as on:
                python = interpreted(use, data, "")
                guest = compiled(on, "", modules)
            answers = json.loads(python)
            assert reason in {gap["reason"] for gap in answers["gaps"]}
            for field in ("passed", "findings", "gaps"):
                assert answers[field] == json.loads(guest)[field]
            if name == "explicit":
                expected.append((python, guest))
            else:
                assert (python, guest) == expected[index]


def test_explain(tmp_path: Path) -> None:
    def evidence(source: str) -> list[dict[str, Any]]:
        rule, wasm = compile_rule(tmp_path, source)
        modules = [("dual.py.wasm", wasm, rule.source, "")]
        run = core.Kept.capture(SCHEMA.layout, "", "", True, modules, json.dumps(ROWS))
        answers = []
        for pair, status in (("A@B", "finding"), ("A@C", "pass"), ("B@A", "no_comparison")):
            result = json.loads(run.explain("post.pair", "post.pair/" + pair, None))
            assert result["status"] == status
            answers.append(result)
        return answers

    assert evidence(LOOP) == evidence(PAIR)


@pytest.mark.parametrize("source", [LOOP, ONCE, PAIR], ids=["explicit", "once", "pairs"])
@pytest.mark.parametrize("exact", [True, False], ids=["search", "rounding"])
def test_renaming_a_boundary_pair(tmp_path: Path, source: str, exact: bool) -> None:
    code = source.replace("meters(2)", "meters(1)").replace("m(2)", "m(1)")
    rule, wasm = compile_rule(tmp_path, code.replace("round_to=mm(1)", "exact=True") if exact else code)
    engine = core.Fuzzer(SCHEMA.layout, [wasm], [], {})
    positions = [[0, 45000000000], [11547, 45000003722] if exact else [6355, 45000007782]]
    for reverse in (False, True):
        a, b = reversed(positions) if reverse else positions
        rows = {"crs": "OGC:CRS84", "post": [{"id": "A", "geometry": a}, {"id": "B", "geometry": b}]}
        with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule)) as judge:
            out = judge.all(record_passes=True)
        assert not out.gaps
        # Ordinary near still measures from the subject's local plane.
        if source == PAIR or reverse:
            [hit] = out.findings
            assert hit["key"] == "post.pair/A@B"
            assert hit["measured"] == pytest.approx(999.99985428 if exact else 999, abs=1e-8)
            assert not out.passed
        else:
            assert not out.findings
            assert out.passed == ([] if exact else ["post.pair/A@B"])
        for mode in ("whole", "pieces"):
            result = json.loads(engine.run(json.dumps(rows), mode, "", [[6000], []]))
            assert not result.get("stopped") and result["findings"] == out.findings and result["passed"] == out.passed


@pytest.mark.parametrize("direct", [True, False], ids=["settled", "unsettled"])
def test_within_supplies_the_horizon_for_a_lower_bound(tmp_path: Path, direct: bool) -> None:
    source = (
        PAIR.split("EXAMPLES =")[0]
        .replace("Result,", "Result, Gap,")
        .replace("within=m(2)", "within=mm(1009)")
        .replace("mm(1000)", "mm(1009)" if direct else "mm(2000)")
        .replace("at=post", 'could_grow=Gap("horizon", other), at=post')
    )
    if not direct:
        source = source.replace("distance(post, other)", "distance(post, other) - mm(250)")
    rule, wasm = compile_rule(tmp_path, source)
    rows = {"crs": "OGC:CRS84", "post": [{"id": "A", "geometry": [0, 0]}, {"id": "B", "geometry": [9064, 0]}]}
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule)) as judge:
        out = judge.all(record_passes=True)
    assert not out.findings
    assert out.passed == (["post.pair/A@B"] if direct else [])
    gaps = [(g["key"], g["reason"], g["about"]) for g in out.gaps]
    assert gaps == ([] if direct else [("post.pair/A@B", "horizon", "B")])
    engine = core.Fuzzer(SCHEMA.layout, [wasm], [], {})
    guest = json.loads(engine.run(json.dumps(rows), "whole", "", [[], []]))
    assert not guest.get("stopped") and not guest["findings"]
    assert guest["passed"] == out.passed and guest["gaps"] == out.gaps


def test_inclusive_search_before_rounding(tmp_path: Path) -> None:
    # 9064 nanodegrees east on the equator projects to 1,009,000 micrometres.
    # The next nanodegree is outside, though both readings round to 1009 mm.
    rows = {
        "crs": "OGC:CRS84",
        "post": [{"id": key, "geometry": [x, 0]} for key, x in [("D", 9065), ("B", 0), ("A", 0), ("C", 9064)]],
    }
    source = PAIR.replace("within=m(2)", "within=mm(1009)")
    rule, wasm = compile_rule(tmp_path, source)
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule)) as judge:
        out = judge.all(record_passes=True)
        assert out.passed == ["post.pair/A@C", "post.pair/B@C"]
        assert [f["key"] for f in out.findings] == ["post.pair/A@B", "post.pair/C@D"]
    engine = core.Fuzzer(SCHEMA.layout, [wasm], [], {})
    guest = json.loads(engine.run(json.dumps(rows), "whole", "", [[], []]))
    assert guest["passed"] == out.passed
    assert [f["key"] for f in guest["findings"]] == [f["key"] for f in out.findings]


def test_gap_after_a_reading_has_the_scope_of_an_unscoped_emit(tmp_path: Path) -> None:
    def with_gap(source: str, instruction: str, indent: int) -> str:
        pad = " " * indent
        return (
            source.split("EXAMPLES =")[0]
            .replace("Result,", "Result, Gap,")
            .replace(
                pad + instruction,
                f'{pad}if distance(post, other) > mm(1200):\n{pad}    return Gap("cannot_measure", other)\n{pad}{instruction}',
            )
        )

    def answers(source: str) -> tuple[dict[str, Any], str]:
        rule, wasm = compile_rule(tmp_path, source)
        with closing(Map.of_rows(SCHEMA, ROWS)), closing(Judge(SCHEMA, rule)) as judge:
            out = judge.all(record_passes=True)
            assert [(g["key"], g["reason"]) for g in out.gaps] == [("post.pair/A", "cannot_measure")]
        engine = core.Fuzzer(SCHEMA.layout, [wasm], [], {})
        guest = engine.run(json.dumps(ROWS), "whole", "", [[], []])
        assert json.loads(guest)["gaps"] == out.gaps
        return vars(out), guest

    assert answers(with_gap(LOOP, "emit(", 12)) == answers(with_gap(PAIR, "return check(", 4))


@pytest.mark.parametrize("count_first", [False, True])
def test_second_distance_limit_must_fit(tmp_path: Path, count_first: bool) -> None:
    source = (
        PAIR.split("EXAMPLES =")[0]
        .replace("within=m(2)", "within=m(1)")
        .replace("AtLeast, Example,", "AtLeast, When, setting, Skip, Example,")
        .replace(
            ") -> Result:",
            """    second_mm: AtLeast[Length] = limit(mm(800), exact=True, range=(mm(500), mm(1000)), why="Passage"),
    height_mm: Length = setting(mm(2000), why="Separate input"),
) -> Result:""",
        )
        .replace("    return check(", '    if height_mm < mm(100):\n        return Skip("low")\n    return check(')
        .replace(", at=post", ", distance(post, other) >= second_mm, at=post")
    )
    if count_first:
        source = source.replace(
            "min_apart_mm: AtLeast[Length] = limit(mm(1000), round_to=mm(1)", "minimum: AtLeast[int] = limit(1"
        )
        source = source.replace("distance(post, other) >= min_apart_mm", "1 >= minimum")
    message = "second_mm = 1500 mm .*within = 1000 mm"
    for too_far in (
        source.replace("mm(800), exact=True, range=(mm(500), mm(1000))", "mm(1500), exact=True"),
        source.replace("mm(500), mm(1000)", "mm(500), mm(1500)"),
        source.replace(", range=(mm(500), mm(1000))", "").replace(
            'severity="error"',
            'severity="error", exceptions=[When({"age_group": "all"}, limits={"second_mm": mm(1500)})]',
        ),
    ):
        with pytest.raises(SchemaError, match=message):
            compile_rule(tmp_path, too_far)
    rule, wasm = compile_rule(tmp_path, source)
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    profile = PROFILE.replace("min_apart_mm=", "second_mm=")
    with closing(Judge(SCHEMA, rule)) as judge:
        judge.lay(profile=profile + "1000")
        host.lay(SCHEMA.layout, "", profile + "1000")
        with pytest.raises(SchemaError, match=message):
            judge.lay(profile=profile + "1500")
        with pytest.raises(ValueError, match=message):
            host.lay(SCHEMA.layout, "", profile + "1500")

    # Once the search actually covers 1225 mm, raising the second limit
    # to 1500 mm finds the previously unseen pair.
    wider = source.replace("within=m(1)", "within=m(2)").replace("mm(500), mm(1000)", "mm(500), mm(1500)")
    rule, wasm = compile_rule(tmp_path, wider)
    rows = {"crs": "OGC:CRS84", "post": [{"id": "A", "geometry": [0, 0]}, {"id": "B", "geometry": [11004, 0]}]}
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule, profile + "1500")) as judge:
        [hit] = judge.all().findings
        assert hit["key"] == "post.pair/A@B" and hit["limit"]["name"] == "second_mm"


@pytest.mark.parametrize(("kind", "compare", "worst"), [("AtLeast", ">=", "A@B"), ("AtMost", "<=", "B@C")])
def test_try_reads_each_pair_on_a_map(tmp_path: Path, kind: str, compare: str, worst: str) -> None:
    """It forces a failure to read every distance, with a limit that lies outside of the search."""
    source = PAIR.replace("AtLeast", kind).replace(">=", compare)
    # The probe must find a name of its own beside this one.
    source = source.replace(
        'why="Leave room"),',
        'why="Leave room"),\n    limit_um: AtLeast[Length] = limit(um(0), round_to=um(1), why="So"),',
    )
    source = source.replace("min_apart_mm, at", "min_apart_mm, distance(post, other) >= limit_um, at")
    source = source.replace(" rule,\n", " rule, um,\n").replace("AtLeast, Ex", "AtLeast, AtMost, Ex")
    source = source.replace("    AtMost, Example", "    AtLeast, AtMost, Example")
    if kind == "AtMost":
        source = source[: source.index("EXAMPLES =")] + 'EXAMPLES = [Example("None", [])]\n'
    _, wasm = compile_rule(tmp_path, source)
    rows = [{"id": key, "geometry": [x, 0]} for key, x in zip("ABC", [0, 4500, 13500])]
    files = [tmp_path / name for name in ("schema.json", "map.json", "rule.wasm")]
    for file, given in zip(files, (SCHEMA.layout, json.dumps({"crs": "OGC:CRS84", "post": rows}), wasm)):
        file.write_bytes(given.encode() if isinstance(given, str) else given)
    said = json.loads(core.try_files([str(file) for file in files]))
    assert "distance_limits" not in str(said), said
    # The pairs over the limit and those just within it, with their real limit.
    over, within = said["map"]["fail"], said["map"]["nearly_fail"]
    assert len(over) + len(within) == 3 and over[-1][0] == worst
    assert {one[2] for one in over} == {"1000 mm (min_apart_mm)"} and {one[2] for one in within} == {"1000 mm"}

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
    with pytest.raises(SchemaError, match="whole number of mm"):
        compile_rule(tmp_path, one.replace("within=m(1)", "within=m(1.0002)"))
    rule, wasm = compile_rule(tmp_path, one)
    section = json.loads(core.rule_section(wasm))
    assert section["format"] == 3 and section["rule"]["link"] is None
    assert section["rule"]["reach"] == section["rule"]["horizon"] == {"count": 1000000, "unit": "um", "of": "Length"}
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    with closing(Judge(SCHEMA, rule)) as judge:
        with pytest.raises(SchemaError, match="beyond the horizon"):
            judge.lay(profile=PROFILE + "1500")
        with pytest.raises(ValueError, match="beyond the horizon"):
            host.lay(SCHEMA.layout, "", PROFILE + "1500")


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
def test_renaming_an_exact_boundary_pair(tmp_path: Path, source: str) -> None:
    rule, wasm = compile_rule(
        tmp_path,
        source.replace("meters(2)", "meters(1)").replace("m(2)", "m(1)").replace("round_to=mm(1)", "exact=True"),
    )
    engine = core.Fuzzer(SCHEMA.layout, [wasm], [], {})
    positions = [[0, 45000000000], [11547, 45000003722]]
    for reverse in (False, True):
        a, b = reversed(positions) if reverse else positions
        rows = {"crs": "OGC:CRS84", "post": [{"id": "A", "geometry": a}, {"id": "B", "geometry": b}]}
        with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule)) as judge:
            out = judge.all(record_passes=True)
        assert not out.gaps and not out.passed
        # Ordinary near still measures from the subject's local plane.
        if source == PAIR or reverse:
            [hit] = out.findings
            assert hit["key"] == "post.pair/A@B"
            assert hit["measured"] == pytest.approx(999.99985428, abs=1e-8)
        else:
            assert not out.findings
        for mode in ("whole", "pieces"):
            result = json.loads(engine.run(json.dumps(rows), mode, "", [[6000], []]))
            assert not result.get("stopped") and result["findings"] == out.findings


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


def test_readme_trial(tmp_path: Path) -> None:
    text = Path("README.md").read_text()
    rule_text = text.split("cat > rules/post_pair.py <<'EOF'\n")[1].split("\nEOF")[0]
    assert text.split("```python\n")[1].split("```")[0] in rule_text
    settings = text.split("cat > rules/post_pair.toml <<'EOF'\n")[1].split("\nEOF")[0]
    rows = text.split("cat > data/rows.json <<'EOF'\n")[1].split("\nEOF")[0]
    original = '''from loxodrome.rules import AtLeast, Example, Length, Measured, draw, emit, fails, meters, mm, near, rule
from kinds import Post

@rule("post.pair", version=1, limit=AtLeast("min_apart_mm", Length), reach=meters(1), horizon=meters(1))
def post_pair(post: Post) -> Measured:
    """Leave room between posts. Report a close pair once."""
    for other in near(Post, post, meters(1)):
        if post.precedes(other):
            distance = post.distance_to(other)
            emit(other, Measured(distance).show(other=other.place()))
    return Measured.nothing()

''' + rule_text[rule_text.index("A = draw(") :]

    def trial(source: str) -> tuple[str, str]:
        rule, wasm = compile_rule(tmp_path, source.replace("from kinds", "from tests.park.kinds"), settings)
        assert not check(SCHEMA, rule)
        run = core.Kept.capture(SCHEMA.layout, "", "", True, [("post_pair.py.wasm", wasm, rule.source, "")], rows)
        assert rule.source
        report = run.output(False)[1].replace(core.digest(wasm), "module").replace(rule.source, "source")
        return report, run.explain("post.pair", "post.pair/A@B", None)

    report, explanation = trial(rule_text)
    assert (report, explanation) == trial(original)
    tried = json.loads(report)["tried"]
    assert not tried["stopped"]
    assert [(f["key"], f["measured"]) for f in tried["findings"]] == [("post.pair/A@B", 800)]
    assert [(g["key"], g["reason"]) for g in tried["gaps"]] == [("post.pair/C", "outside_coverage")]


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
def test_every_length_limit_must_fit(tmp_path: Path, count_first: bool) -> None:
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

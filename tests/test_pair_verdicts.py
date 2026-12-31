"""A pair owns one decision, including when a helper or an emission supplies it."""

import json
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import SchemaError, core
from loxodrome.rules.check import check
from loxodrome.rules.fuzz import compare
from loxodrome.rules.run import Judge, Map

from tests.test_pairs import PAIR
from tests.test_plain_build import SCHEMA, compile_rule

POSTS = '''from loxodrome.rules import Example, Fail, Pass, Result, Skip, draw, fails, m, pairs, rule
from tests.park.kinds import Post

@rule("post.signs", version=1, each=pairs(Post, within=m(2)), severity="warning")
def signs(post: Post, other: Post) -> Result:
    """Check that nearby signs agree on who can play."""
    return decide(post, other)


def decide(post: Post, other: Post) -> Result:
    """Compare the signs when both are present."""
    if post.age_group is None or other.age_group is None:
        return Skip("no age sign")
    return Pass() if post.age_group == other.age_group else Fail("different age signs", at=post, beside=other)


EXAMPLES = [
    Example("Different", [
        draw(Post, "A", [(0, 0)], age_group="all"),
        draw(Post, "B", [(1, 0)], age_group="toddlers"),
    ], fails("A@B", "different age signs", at=(0, 0), beside=(1, 0))),
    Example("Same", [
        draw(Post, "A", [(0, 0)], age_group="all"),
        draw(Post, "B", [(1, 0)], age_group="all"),
    ]),
]
'''

SLIDES = (
    POSTS.replace("import Post", "import Post, Slide")
    .replace("pairs(Post,", "pairs(Post, Slide,")
    .replace("other: Post", "other: Slide")
    .replace("beside=other)", "beside=other.start())")
    .replace('draw(Post, "B", [(1, 0)],', 'draw(Slide, "B", [(1, 0), (2, 0)], posts=["A"],')
)


def rows(same: bool) -> dict[str, Any]:
    park: dict[str, Any] = {"crs": "OGC:CRS84", "post": [{"id": "P", "geometry": [0, 0], "age_group": "all"}]}
    for key, x, age in [("Z", 12000, "all"), ("X", 8000, None), ("Q", 4000, "toddlers")]:
        if same:
            park["post"].append(dict(id=key, geometry=[x, 0], age_group=age))
        else:
            park.setdefault("slide", []).append(dict(id=key, geometry=[[x, 0], [x, 5000]], age_group=age, posts=["P"]))
    return park


def emit_answer(source: str) -> str:
    return source.replace("import Example", "import Done, emit, Example").replace(
        "return decide(post, other)", "emit(other, lambda: decide(post, other))\n    return Done()"
    )


@pytest.mark.parametrize("same", [True, False])
@pytest.mark.parametrize("finish", ["return decide", "return Done()", "return"])
def test_decide_each_pair(tmp_path: Path, same: bool, finish: str) -> None:
    source = POSTS if same else SLIDES
    if finish != "return decide":
        source = emit_answer(source).replace("return Done()", finish)
    rule, wasm = compile_rule(tmp_path, source)
    assert not check(SCHEMA, rule)
    section = json.loads(core.rule_section(wasm))
    assert section["format"] == 4 and "limit" not in section["rule"]
    assert "near_pair" in section["reads"] and "emit_decided" in section["reads"]
    data = rows(same)
    with closing(Map.of_rows(SCHEMA, data)), closing(Judge(SCHEMA, rule)) as judge:
        assert judge.all().skipped is None
        python = judge.all(record_passes=True, record_skips=True)
    run = core.Kept.capture(SCHEMA.layout, "", "", True, [("signs", wasm, None, "")], json.dumps(data), skips=True)
    report = json.loads(run.output(False)[1])
    assert not report["stopped"] and not report["gaps"] and not python.gaps
    assert report["findings"] == python.findings
    assert report["skipped"] == python.skipped
    assert report["passed"] == python.passed == ["post.signs/P@Z"]
    keys = ["P@Q", "Q@Z"] if same else ["P@Q"]
    assert [f["key"] for f in report["findings"]] == ["post.signs/" + key for key in keys]
    for f in report["findings"]:
        assert f["reason"] == "different age signs" and "measured" not in f and "limit" not in f
        assert f["severity"] == "warning" and f["shown"]["beside"]
    assert [s["key"] for s in report["skipped"]] == (
        ["post.signs/P@X", "post.signs/Q@X", "post.signs/X@Z"] if same else ["post.signs/P@X"]
    )
    assert all(s["reason"] == "no age sign" for s in report["skipped"])
    assert core.Kept(*run.pack()).replay()[0]


def test_pair_formats_and_rounding_margin(tmp_path: Path) -> None:
    for step in ["round_to=mm(1)", "exact=True"]:
        rule, wasm = compile_rule(tmp_path, PAIR.replace("round_to=mm(1)", step))
        assert json.loads(rule.section(SCHEMA))["format"] == 4
        section = json.loads(core.rule_section(wasm))
        assert section["format"] == 4
        assert ("round_to" in section["rule"]["limit"]) == step.startswith("round_to")
        assert "near_pair" in section["reads"] and "emit_decided" not in section["reads"]

    # Readings just above an inclusive maximum can still round down to it.
    source = (
        PAIR.split("EXAMPLES =")[0]
        .replace("within=m(2)", "within=mm(1001)")
        .replace("AtLeast", "AtMost")
        .replace(" >= ", " <= ")
    )
    with pytest.raises(SchemaError, match="half a rounding step.*within"):
        compile_rule(tmp_path, source.replace("round_to=mm(1)", "round_to=mm(5)"))
    _, wasm = compile_rule(tmp_path, source.replace("round_to=mm(1)", "round_to=mm(0.5)"))
    section = json.loads(core.rule_section(wasm))
    assert section["format"] == 4 and section["rule"]["limit"]["round_to"]["denominator"] == 2


def test_pair_settings_follow_the_owner(tmp_path: Path) -> None:
    source = POSTS.replace("import Example", "import When, Example").replace(
        'severity="warning"',
        """severity="warning", exceptions=[
            When({"age_group": "all"}, severity="error"),
            When({"age_group": "toddlers"}, off=True),
        ]""",
    )
    rule, wasm = compile_rule(tmp_path, source)
    data = rows(True)
    with closing(Map.of_rows(SCHEMA, data)), closing(Judge(SCHEMA, rule)) as judge:
        answers = judge.all(record_skips=True)
    run = core.Kept.capture(SCHEMA.layout, "", "", False, [("signs", wasm, None, "")], json.dumps(data), skips=True)
    report = json.loads(run.output(False)[1])
    assert report["findings"] == answers.findings and report["skipped"] == answers.skipped
    [finding] = report["findings"]
    assert finding["key"] == "post.signs/P@Q" and finding["severity"] == "error"
    assert [s["key"] for s in report["skipped"]] == ["post.signs/P@X", "post.signs/X@Z"]


def test_pair_emission_requires_the_partner(tmp_path: Path) -> None:
    with pytest.raises(SchemaError, match="partner with emit"):
        compile_rule(tmp_path, emit_answer(POSTS).replace("emit(other,", "emit(post,"))


def test_pair_commands(tmp_path: Path) -> None:
    from tests.test_plain_review import project
    from tests.test_settings_decorator import PARK, command

    source = project(tmp_path) / "post_signs.py"
    source.write_text(POSTS)
    (tmp_path / "map.json").write_text(json.dumps(rows(True)))
    text = command(
        tmp_path,
        "--text",
        "judge",
        PARK,
        "--map",
        "map.json",
        "--record-skips",
        "--record-passes",
        "--keep",
        "signs.lox",
        status=4,
    )
    assert "different age signs" in text and "skipped: post.signs/P@X: no age sign" in text
    assert "Same answer" in command(tmp_path, "--text", "replay", "signs.lox")
    for pair, message in [("P@Q", "different age signs"), ("P@Z", "Pass"), ("P@X", "no age sign")]:
        text = command(tmp_path, "--text", "explain", "post.signs/" + pair, "signs.lox")
        assert message in text and "delta" not in text
    for words in ["different age signs", "no age sign"]:
        assert words in command(tmp_path, "--text", "find", PARK, "--words", words)
    [fuzzed] = json.loads(
        command(tmp_path, "fuzz", source.relative_to(tmp_path), "--seed", "17", "--cases", "8", "--json")
    )["rules"]
    assert fuzzed["cases"] == 8


def test_compare_needs_a_pass_for_the_same_pair(tmp_path: Path) -> None:
    from loxodrome.rules.load import Use

    from example.judge import judge
    from example.nightly.run import compare as changes
    from example.nightly.run import versions
    from tests.test_nightly import FIRST, NEXT
    from tests.test_settings_decorator import PARK

    rule, _ = compile_rule(tmp_path, POSTS)
    use = Use(PARK)
    use.rules = [rule]
    run = {"versions": versions(use), "rows": {"search": []}}
    data = rows(True)

    def survey(time: str) -> dict[str, Any]:
        return {**run, "data_utc": time, "report": judge(use, data, record_passes=True, record_skips=True)}

    before = survey(FIRST)
    other = next(post for post in data["post"] if post["id"] == "Q")
    other["age_group"] = None
    assert not changes(before, survey(NEXT))["fixed"]
    other["age_group"] = "all"
    assert changes(before, survey(NEXT))["fixed"] == ["post.signs/P@Q", "post.signs/Q@Z"]


def test_piece_comparison_keeps_pair_answers(tmp_path: Path) -> None:
    _, wasm = compile_rule(tmp_path, SLIDES)
    engine = core.Fuzzer(SCHEMA.layout, [wasm], [], {})
    data = json.dumps(rows(False))
    whole, pieces = [json.loads(engine.run(data, mode, "", [[2500, 9000], []])) for mode in ("whole", "pieces")]
    assert not whole.get("stopped") and whole["findings"][0]["reason"] == "different age signs"
    assert whole["skipped"][0]["reason"] == "no age sign"
    assert not compare.change(whole, pieces, None)


def test_undrawn_partner_cannot_leave_a_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules.load import Use

    from tests.test_plain_park import build, compiled, interpreted

    schema = Path("tests/park/schema.toml").read_text()
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    folder = Path("sign_survey")
    (folder / "rules").mkdir(parents=True)
    geometry = '[kind.Post.geometry]\nholds = "point"\nrequired = '
    (folder / "schema.toml").write_text(
        schema.replace('name = "park"', 'name = "sign_survey"').replace(geometry + "true", geometry + "false")
    )
    (folder / "rules/post_signs.py").write_text(POSTS.replace("tests.park.kinds", "sign_survey.kinds"))
    use = Use(folder)
    modules = build(use, tmp_path)
    data = rows(True)
    data["post"].append({"id": "U"})
    encoded = json.dumps(data)
    with closing(Map.of_rows(use.schema, encoded)) as on:
        python = json.loads(interpreted(use, encoded, ""))
        guest = json.loads(compiled(on, "", modules))
    for field in ("findings", "gaps", "passed"):
        assert guest[field] == python[field]
    assert not guest["passed"]
    assert {f["key"] for f in guest["findings"]} == {"post.signs/P@Q", "post.signs/Q@Z"}
    assert any(g["reason"] == "missing_value" and g["about"] == "U" for g in guest["gaps"])


def test_pair_cannot_decide_twice(tmp_path: Path) -> None:
    source = emit_answer(POSTS).replace(
        "return Done()", "if other.age_group is None:\n        emit(other, Pass())\n    return Done()"
    )
    rule, wasm = compile_rule(tmp_path, source)
    data = rows(True)
    with closing(Map.of_rows(SCHEMA, data)), closing(Judge(SCHEMA, rule)) as judge:
        with pytest.raises(SchemaError, match="repeated partner") as stop_in_python:
            judge.all(record_passes=True)
    run = core.Kept.capture(SCHEMA.layout, "", "", True, [("signs", wasm, None, "")], json.dumps(data))
    report = json.loads(run.output(False)[1])
    [stop] = report["stopped"]
    assert stop["code"] == stop_in_python.value.code == "S023"
    assert "repeated partner" in stop["why"] and not report["findings"] and not report["passed"]


@pytest.mark.parametrize("missing", ["column", "value"])
def test_missing_sign_and_explicit_gap_scope(tmp_path: Path, missing: str) -> None:
    # B and C are each near A but out of reach of one another.
    if missing == "value":
        posts = [
            dict(id="A", geometry=[0, 0], age_group="all"),
            dict(id="B", geometry=[-13000, 0], age_group="toddlers"),
            dict(id="C", geometry=[13000, 0]),
        ]
    else:
        posts = [dict(id=key, geometry=[0, 0]) for key in ("A", "C")]
    data = {"crs": "OGC:CRS84", "post": posts}
    for source, owner in [(POSTS, "A"), (emit_answer(POSTS), "A@C")]:
        rule, wasm = compile_rule(tmp_path, source)
        with closing(Map.of_rows(SCHEMA, data)), closing(Judge(SCHEMA, rule)) as judge:
            python = judge.all(record_skips=True, record_passes=True)
        run = core.Kept.capture(SCHEMA.layout, "", "", True, [("signs", wasm, None, "")], json.dumps(data), skips=True)
        report = json.loads(run.output(False)[1])
        assert report["skipped"] == python.skipped == [] and report["passed"] == python.passed == []
        assert report["gaps"] == python.gaps
        [gap] = python.gaps
        assert gap["key"] == "post.signs/" + owner and gap["reason"] == "missing_value"
        assert gap["about"] == ("C" if missing == "value" else "age_group")
        assert report["findings"] == python.findings
        expected = ["post.signs/A@B"] if owner == "A@C" and missing == "value" else []
        assert [f["key"] for f in python.findings] == expected

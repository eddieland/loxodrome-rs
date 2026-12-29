"""Check the same park readings when settings, exceptions and profiles change."""

import json
import subprocess
from contextlib import closing
from copy import copy
from pathlib import Path

import pytest
from loxodrome.rules import (
    Above,
    AtLeast,
    AtMost,
    Band,
    Drawn,
    Example,
    Length,
    Measured,
    SchemaError,
    also,
    core,
    draw,
    fails,
    mm,
)
from loxodrome.rules.check import check
from loxodrome.rules.keep import replay
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

from example.judge import judge
from tests.park.kinds import Chute, Post, Slide

PARK = Use(Path("tests/park"))
SCHEMA = PARK.schema
PROFILE = '["chute.run"]\nversion=1\nwhy="shorter step"\n'


def test_unmarked_limits_keep_the_old_section() -> None:
    for name in ("chute.run", "chute.band", "frame.posts"):
        section = json.loads(PARK.rule(name).said(SCHEMA))["rule"]
        assert "comparison" not in section
        assert "exact" not in section["limit"]
        assert all("exact" not in number for number in section["numbers"])


def test_exact_gap_requires_the_real_reading_in_every_drawing() -> None:
    passage = copy(PARK.rule("post.passage"))
    passage.rule = copy(passage.rule)
    passage.rule.limit = AtLeast("min_apart_mm", Length, exact=True)
    passage.settings = 'severity = "error"\nmin_apart_mm = 2000\nwhy = "Clearance"\n'
    post = draw(Post, "P", [(0, 0)])
    a = draw(Slide, "A", [(0, 0), (10, 0)], posts=["P"])

    def sides(y: float) -> list[Drawn]:
        return [post, a, draw(Slide, "B", [(0, y), (10, 5)], posts=["P"])]

    edge = Example("Exactly 2 m", sides(2))
    short = fails("P", mm(1999), at=(0, 0), beside=(0, 1.999)).within(mm(0.2))
    passage.examples = [edge, Example("1.999 m", sides(1.999), short), Example("2.001 m", sides(2.001))]
    assert "1999.957 mm" in check(SCHEMA, passage)[0]
    edge.at_limit = ("P", "min_apart_mm")
    assert not check(SCHEMA, passage)
    # The original equatorial drawing stays below the limit on a live map.
    rows = {
        "crs": "OGC:CRS84",
        "post": [dict(id="P", geometry=[0, 0])],
        "slide": [
            dict(id="A", geometry=[[0, 0], [89832, 0]], posts=["P"]),
            dict(id="B", geometry=[[0, 18087], [89832, 45218]], posts=["P"]),
        ],
        "net": [],
    }
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, passage)) as judge:
        [finding] = judge.all().findings
        assert finding["measured"] == 1999.957
    edge.at_limit = ("A", "min_apart_mm")
    assert "no comparison" in check(SCHEMA, passage)[0]
    edge.at_limit = ("P", "min_apart_mm")
    edge.things = sides(2.001)
    assert "2001 mm measured" in check(SCHEMA, passage)[0]
    edge.things = [post, a]
    assert "no comparison" in check(SCHEMA, passage)[0]
    edge.things = sides(2)
    measure = passage.judge

    def too_wide(post: Post) -> Measured:
        answer = measure(post)
        assert isinstance(answer.value, Length)
        answer.value += mm(1)
        return answer

    passage.judge = too_wide
    assert "2001 mm measured" in check(SCHEMA, passage)[0]
    passage.judge = measure
    passage.rule.limit = Above("min_apart_mm", Length, exact=True)
    assert "a finding that is not expected" in check(SCHEMA, passage)[0]
    edge.expect = (fails("P", mm(2000), at=(0, 0), beside=(0, 2)),)
    assert not check(SCHEMA, passage)
    edge.things = sides(1.999)
    edge.expect = (fails("P", mm(2000), at=(0, 0)).within(mm(2)),)
    assert "1999 mm measured" in check(SCHEMA, passage)[0]


def test_the_named_edge_can_be_an_additional_limit_or_either_end_of_a_band() -> None:
    ride = copy(PARK.rule("chute.run"))
    ride.settings += '\n[comparison]\nmax_end_mm="exact"\n'
    ride.examples = [copy(example) for example in ride.examples]
    ride.examples[0].at_limit = ("C", "max_end_mm")
    ride.examples[4].at_limit = ("C", "max_end_mm")  # 450 with staff
    assert not check(SCHEMA, ride)
    ride.examples[0].at_limit = ("C", "max_start_mm")
    assert "exact quantity" in check(SCHEMA, ride)[0]

    band = copy(PARK.rule("chute.band"))
    band.settings += '\n[comparison]\nlevel_mm="exact"\n'
    band.examples = [copy(example) for example in band.examples]
    band.examples[0].at_limit = ("A@B", "level_mm")
    band.examples[3].at_limit = ("A@B", "room_mm")
    assert not check(SCHEMA, band)
    band.examples[3].at_limit = ("A@B", "level_mm")
    assert "1000 expected" in check(SCHEMA, band)[0]


def test_mixed_readings_and_exceptions_follow_their_own_edges() -> None:
    ride = copy(PARK.rule("chute.run"))
    ride.rule = copy(ride.rule)
    ride.rule.limit = AtMost("max_start_mm", Length, exact=False)
    ride.settings = ride.settings.split("[comparison]")[0] + '\n[comparison]\nmax_end_mm="exact"\n'

    # Whole survey heights. The rule computes a fraction of a millimetre.
    def read(chute: Chute) -> Measured:
        also("max_end_mm", chute.geometry.height_at(chute.end()) * 0.1)
        return Measured(chute.geometry.height_at(chute.start()) * 0.1)

    ride.judge = read
    rows = {
        "crs": "OGC:CRS84",
        "chute": [
            dict(id=name, geometry=[[0, 0, 20003], [20000, 0, end]], **flags)
            for name, end, flags in [
                ("ordinary", 3003, dict(staffed=False, has_rail=False)),
                ("help", 4503, dict(staffed=True)),
                ("unknown", 3003, {}),
                ("level", 3000, dict(staffed=False, has_rail=False)),
            ]
        ],
    }
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, ride)) as judge:
        judge.remember()
        first = judge.all(record_passes=True).sorted()
        assert [(f["key"], f["measured"], f["limit"]["value"]) for f in first.findings] == [
            ("chute.run/help", 450.3, 450),
            ("chute.run/ordinary", 300.3, 300),
        ]
        assert all(f["limit"]["comparison"] == "exact" and f["limit"]["name"] == "max_end_mm" for f in first.findings)
        assert first.findings[0]["limit"]["where"] == {"staffed": "true"}
        assert [g["key"] for g in first.gaps] == ["chute.run/unknown"]
        assert first.passed == ["chute.run/level"]
        assert [(r["measured"], r["comparison"]) for r in first.pass_readings[0]["readings"]] == [
            (2000, "rounded"),
            (300, "exact"),
        ]
        level = next(n for n in core.subjects(judge.judges) if core.id_of(n) == "level")
        judge.some([level], record_passes=True)
        selected, _ = judge.said()
        assert selected.pass_readings == first.pass_readings
        assert selected.passed == first.passed and not selected.gaps and not selected.findings
        judge.lay(profile=PROFILE + "max_end_mm=301")
        changed = judge.all(record_passes=True).sorted()
        assert changed.passed == ["chute.run/level", "chute.run/ordinary", "chute.run/unknown"]
        assert changed.pass_readings[1]["readings"][1]["measured"] == 300.3
        assert changed.pass_readings[1]["readings"][1]["limits"] == [{"value": 301}]
        assert not judge.all().pass_readings
        with pytest.raises(SchemaError, match="comparison"):
            judge.lay(profile=PROFILE + 'comparison = {max_end_mm="rounded"}')
        assert judge.all().findings == changed.findings


def test_links_and_emissions_reuse_the_unrounded_reading() -> None:
    rows = {
        "crs": "OGC:CRS84",
        "slide": [
            dict(id=name, geometry=[[0, -1000], [0, 1000]], posts=posts, age_group="all")
            for name, posts in [("S", ["P", "Q", "P"]), ("T", ["R"])]
        ],
        "post": [
            dict(id=name, geometry=[x, 0], age_group="all") for name, x in [("P", 13472), ("Q", 13477), ("R", 50000)]
        ],
        "net": [],
    }
    with closing(Map.of_rows(SCHEMA, rows)):
        for id_, suffix, value in [("post.near", "S/Q", 1500.253), ("post.room", "P@T", 1499.696)]:
            rule = PARK.rule(id_)
            name = rule.rule.limit.name
            settings = rule.settings.split("[comparison]")[0].replace("= 500", "= 1500")
            with closing(Judge(SCHEMA, rule)) as judge:
                judge.remember()
                key = f"{id_}/{suffix}"
                for comparison in ["rounded", "exact", "rounded"]:
                    judge.lay(file=settings + f'\n[comparison]\n{name}="{comparison}"')
                    said = judge.all(record_passes=True)
                    if comparison == "rounded":
                        assert said.passed and key in said.passed and not said.pass_readings
                    else:
                        [fault] = [f for f in said.findings if f["key"] == key]
                        assert fault["measured"] == value and fault["unit"] == "mm"
                        assert fault["limit"]["comparison"] == "exact"
                        assert [r["key"] for r in said.pass_readings] == said.passed
                        if id_ == "post.near":
                            assert said.passed == ["post.near/S/P"] * 2


def test_both_band_edges_and_fractional_expectations() -> None:
    rule = copy(PARK.rule("chute.band"))
    rule.rule = copy(rule.rule)
    rule.rule.limit = Band("level_mm", "room_mm", Length, exact=True)
    rule.settings = rule.settings.split("[comparison]")[0]

    def clearance(chute: Chute) -> Measured:
        return Measured(chute.geometry.height_at(chute.start()) * 0.1)

    rule.judge = clearance
    rule.examples = []
    for h in (9997, 10000, 10003, 29997, 30000, 30003):
        chute = draw(Chute, "C", geometry=[(0, 0, mm(h)), (2, 0, mm(h))], staffed=False)
        expect = [fails("C", mm(h / 10), at=(0, 0))] if 10000 < h < 30000 else []
        rule.examples.append(Example(str(h), [chute], *expect))
    assert not check(SCHEMA, rule)
    rule.examples[2].expect[0].value = mm(1000)
    assert "1000.3 mm measured, 1000 expected" in check(SCHEMA, rule)[0]
    for name in ["level_mm", "room_mm", "typo"]:
        rule.settings = rule.settings.split("[comparison]")[0] + f'\n[comparison]\n{name}="rounded"'
        with pytest.raises(SchemaError, match=name):
            rule.said(SCHEMA)


def test_never_ignore_a_bad_choice() -> None:
    ride = copy(PARK.rule("chute.run"))
    base = ride.settings.split("[comparison]")[0]
    for setting in ['min_run_mm="exact"', 'max_end_mm="exactly"', "max_end_mm=true"]:
        ride.settings = base + "\n[comparison]\n" + setting
        with pytest.raises(SchemaError):
            ride.said(SCHEMA)
    ride.settings = base
    ride.rule = copy(ride.rule)
    ride.rule.limit = AtMost("max_start_mm", Length, exact=True)
    assert json.loads(ride.said(SCHEMA))["rule"]["limit"]["exact"]
    with closing(Judge(SCHEMA, ride)) as judge, pytest.raises(SchemaError, match="disagrees"):
        judge.lay(file=base + '\n[comparison]\nmax_start_mm="rounded"')


def test_a_fraction_can_fall_inside_a_single_millimetre() -> None:
    source = copy(PARK.rule("chute.band"))
    source.rule = copy(source.rule)
    source.rule.limit = Band("level_mm", "room_mm", Length, exact=True)
    source.settings = """severity = "error"
level_mm = 1500
why = "Clear at one level"
[numbers]
room_mm = {value = 1501, why = "Room above"}
"""

    def clearance(chute: Chute) -> Measured:
        return Measured(chute.geometry.height_at(chute.start()) * 0.1)

    source.judge = clearance
    source.examples = []
    for h in (15000, 15003, 15010):
        chute = draw(Chute, "C", geometry=[(0, 0, mm(h)), (2, 0, mm(h))])
        expect = [fails("C", mm(1500.3), at=(0, 0))] if h == 15003 else []
        source.examples.append(Example(str(h), [chute], *expect))
    assert not check(SCHEMA, source)
    source.examples.pop()
    assert "room_mm" in check(SCHEMA, source)[0]
    source.rule.limit = Band("level_mm", "room_mm", Length, exact=False)
    with pytest.raises(SchemaError, match="whole value"):
        source.said(SCHEMA)


def test_an_existing_count_can_still_be_called_comparison() -> None:
    rule = copy(PARK.rule("frame.posts"))
    rule.rule = copy(rule.rule)
    rule.rule.limit = AtMost("comparison")
    rule.settings = rule.settings.replace("max_posts", "comparison")
    assert not check(SCHEMA, rule)


def test_counts_are_unchanged() -> None:
    rule = PARK.rule("frame.posts")
    rows = json.loads(Path("tests/park/tethers.json").read_text())
    with closing(Map.of_rows(SCHEMA, rows)), closing(Judge(SCHEMA, rule)) as judge:
        ordinary = judge.all(record_passes=True)
        assert ordinary.findings[0]["measured"] == 3
        for mode in ("exact", "rounded"):
            judge.lay(file=rule.settings + f'\n[comparison]\n{rule.rule.limit.name} = "{mode}"')
            assert vars(ordinary) == vars(judge.all(record_passes=True))


TETHERS = Path("tests/park/tethers.json")
TETHER = Path("tests/park/rules/post_tether.py")


def test_unmarked_settings_keep_a_rounded_pass_on_replay(tmp_path: Path) -> None:
    # Build a section with no comparison field, like a module saved
    # before the option existed. The adjacent file only sets the limit.
    rule = copy(PARK.rule("post.near"))
    rule.settings += '\n[comparison]\nmax_gap_mm = "rounded"\n'
    assert "comparison" not in json.loads(rule.said(SCHEMA))["rule"]
    file = 'severity = "error"\nmax_gap_mm = 1500\nwhy = "Reach the frame"\n'
    keys = ["post.near/S/P", "post.near/S/P", "post.near/S/Q"]
    with closing(Map.of_rows(SCHEMA, json.loads(TETHERS.read_bytes()))) as on, closing(Judge(SCHEMA, rule)) as judge:
        judge.remember()
        for mode in ("unmarked", "exact", "unmarked"):
            judge.lay(file=file if mode == "unmarked" else file + '[comparison]\nmax_gap_mm = "exact"\n')
            said = judge.all(record_passes=True)
            kept = tmp_path / f"{mode}.lox"
            saved = on.keep(kept, [judge], record_passes=True)
            assert not saved["stopped"] and not saved["gaps"]
            assert saved["passed"] == said.passed
            assert saved["findings"] == said.findings
            if mode == "unmarked":
                assert saved["passed"] == keys and saved["findings"] == []
                assert "pass_readings" not in saved
            else:
                assert saved["passed"] == keys[:2]
                [fault] = saved["findings"]
                assert fault["measured"] == 1500.253 and fault["limit"]["comparison"] == "exact"
            assert replay(kept) == saved


def test_the_same_digits_in_try_and_explain(tmp_path: Path) -> None:
    tried = json.loads(subprocess.check_output([".venv/bin/lox", "try", TETHER, "--map", TETHERS, "--json"]))
    assert "wrong" not in tried
    [failure] = tried["map"]["fail"]
    assert failure[:2] == ["S/Q", "1500.253 mm"] and "exact" in failure[2]
    passes = tried["map"]["nearly_fail"]
    assert len(passes) == 2
    assert all(p[:2] == ["S/P", "1499.696 mm"] and "exact" in p[2] for p in passes)
    for post, value, verdict in [("Q", 1500.253, "fails"), ("P", 1499.696, "passes")]:
        page = tmp_path / f"{post}.html"
        command: list[str | Path] = [
            ".venv/bin/lox",
            "explain",
            f"post.tether/S/{post}",
            "tests/park",
            "--map",
            TETHERS,
        ]
        lines = subprocess.check_output([*command, "--html", page], text=True)
        for text in lines, page.read_text():
            assert f"{value} mm" in text and "(exact)" in text and verdict in text
        answer = json.loads(subprocess.check_output([*command, "--json"]))
        for occurrence in answer["occurrences"]:
            [reading] = occurrence["readings"]
            assert reading["measured"] == value and reading["comparison"] == "exact"


if __name__ == "__main__":
    use = Use(Path("tests/park"), only=TETHER)
    print(json.dumps(judge(use, json.loads(TETHERS.read_text()), record_passes=True)))

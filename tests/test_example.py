"""The rule holds on its examples, also elsewhere on Earth, and judges the small map as worked out by hand."""

import importlib
import json
import random
import re
import types
from collections.abc import Callable
from contextlib import suppress
from copy import copy
from pathlib import Path
from typing import Any, NoReturn

import pytest
from loxodrome.rules import core
from loxodrome.rules.check import check
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Loaded, Use
from loxodrome.rules.measure import Place, position
from loxodrome.rules.quantities import Length, meters, mm
from loxodrome.rules.rule import AtMost, Example, Measured, draw, fails, no_verdict, rule
from loxodrome.rules.run import Judge, Live, Map, Outcome
from loxodrome.rules.schema import Line, Schema

from example.judge import judge
from example.playground.kinds import Swing
from example.playground.words import draw_swing
from tests.park.kinds import Chute, Frame, Post

USE = Use(Path("example/playground"))


#: Links, exceptions by links, and a quantity of its own.
PARK = Use(Path("tests/park"))


@pytest.mark.parametrize("use", [USE, PARK], ids=["playground", "park"])
def test_every_rule_says_what_its_examples_expect(use: Use) -> None:
    assert [said for rule in use.rules for said in check(use.schema, rule)] == []


def _with(rule: Loaded, **other: Any) -> Loaded:
    changed = copy(rule)
    vars(changed).update(other)
    return changed


def test_contract_swing_example() -> None:
    """Check the actual drawing against the playground rule, including its age exception."""
    section = json.loads(Path("contract.md").read_text().split("```json", 1)[1].split("```", 1)[0])
    [case] = section["examples"]
    [row] = case["things"]
    [fault] = case["expect"]
    swing = draw(Swing, row["id"], **row["values"])
    assert fault["value"]["unit"] == "m"
    expected = fails(fault["on"], meters(fault["value"]["count"]), at=tuple(fault["at"]))
    example = Example(case["name"], [swing], expected)
    assert check(USE.schema, _with(USE.rule(section["rule"]["id"]), examples=[example])) == []


def test_a_gap_example_requires_the_whole_link_key() -> None:
    rule = PARK.rule("post.near")
    missing = next(one for one in rule.examples if one.name == "The post is not there")
    partial = Example(missing.name, missing.things, no_verdict("S", "schema"))
    [problem] = check(PARK.schema, _with(rule, examples=[*rule.examples, partial]))
    assert "no schema on S" in problem and "post.near/S/P" in problem


def test_an_example_names_the_unexpected_crossing_gap() -> None:
    rule = PARK.rule("chute.crossings")
    one_gap = next(one for one in rule.examples if one.name == "Only the first partner lacks a survey")
    another = draw(Chute, "X", [(3, -1), (3, 0), (3, 1)], is_wet=False)
    two_gaps = Example("Two missing surveys", [*one_gap.things, another], *one_gap.expect)
    [problem] = check(PARK.schema, _with(rule, examples=[*rule.examples, two_gaps]))
    assert problem == (
        "Two missing surveys: unexpected gap on chute.crossings/C@X#3 (missing_height, X). "
        "If intended, expect this gap in the example."
    )


@pytest.mark.parametrize("seats", [2, 0], ids=["pass", "skip"])
def test_a_wrong_example_preserves_the_saved_stop_text(seats: int) -> None:
    """Kept runs compare the whole stop reason on replay, even for a skipped row."""
    rule = USE.rule("swing.room")
    swing = draw_swing("A", mm(2400), seats)
    for expected, missing in (
        (fails("A", mm(1), at=(0, 0)), "finding"),
        (no_verdict("A", "missing_value"), "missing_value"),
    ):
        wrong = Example("Room", [swing], expected)
        [said] = check(USE.schema, _with(rule, examples=[wrong, *rule.examples]))
        assert said == f"Room: no {missing} on A. It says: everything passes"


def test_a_rule_needs_examples() -> None:
    rule = USE.rules[0]
    assert check(USE.schema, _with(rule, examples=[])) == [
        "there is no example. Write one that passes and one that fails"
    ]


def test_place_messages_follow_longitude_latitude_order() -> None:
    assert repr(Place(core.place_at(4, 120, 0, 0, 0))) == "place at 120.0000000, 4.0000000"
    with pytest.raises(SchemaError, match="120, 90 is no place"):
        position(120, 90, meters(0), meters(0))
    position(12, 34, meters(12000), meters(16000))
    with pytest.raises(SchemaError, match="offset 25000.*20000 m") as error:
        position(12, 34, meters(15000), meters(20000))
    assert "12, 34" not in str(error.value)


def test_the_small_map() -> None:
    said = judge(USE, json.loads(Path("example/data/playground.json").read_text()))
    # A beam spanning 0.000022211 degrees of longitude at 10 degrees north is 2.435 m long.
    found = {one["key"]: (one["measured"], one["limit"]["value"]) for one in said["findings"]}
    assert found == {"swing.room/by-the-gate": (812, 1200)}
    assert [(one["subjects"][0], one["reason"]) for one in said["gaps"]] == [("new-one", "missing_value")]


def test_a_number_that_is_none_is_refused_with_its_name() -> None:
    with pytest.raises(SchemaError, match="swing A has nan as seats"):
        Map.of_rows(USE.schema, {"crs": "OGC:CRS84", "swing": [{"id": "A", "seats": float("nan")}]})


def test_rows_that_hold_themselves_are_refused() -> None:
    rows: dict[str, object] = {"crs": "OGC:CRS84"}
    rows["swing"] = rows
    with pytest.raises(SchemaError, match="the data does not fit: Circular"):
        Map.of_rows(USE.schema, rows)


def test_an_edit_is_judged_like_a_new_map() -> None:
    rows = json.loads(Path("example/data/playground.json").read_text())
    live = Live(Map.of_rows(USE.schema, rows), USE.rules)
    gate = {**rows["swing"][1], "seats": 2}
    again = live.change({"crs": "OGC:CRS84", "units": {}, "swing": [gate]})
    assert len(again) == 1 and live.outcome().findings == []


def test_a_list_with_nothing_in_it_says_that_there_is_none() -> None:
    """Else a park without any frame has no verdict on each post, and nothing in its data could change that."""
    post = {"crs": "OGC:CRS84", "post": [{"id": "P", "geometry": [0, 0], "age_group": None}]}
    net = {"id": "N", "geometry": [[0, 0], [0, 9000]], "posts": ["P"], "age_group": None}

    def gaps(rows: dict[str, Any], *edits: dict[str, Any]) -> list[Any]:
        live = Live(Map.of_rows(PARK.schema, rows), [PARK.rule("post.load")])
        for edit in edits:
            live.change(edit)
        return [one["reason"] for one in live.outcome().gaps]

    assert gaps(post) == ["missing_table"]
    # Slides hang between posts too, and nobody said anything of them.
    assert gaps({"crs": "OGC:CRS84", **post, "net": []}) == ["missing_table"]
    none: dict[str, Any] = {"crs": "OGC:CRS84", "net": [], "slide": []}
    assert gaps({**post, **none}) == []
    assert gaps(post, none) == []
    # Whoever takes the last one away knows that none is left.
    assert gaps({"crs": "OGC:CRS84", **post, "net": [net], "slide": []}, {"crs": "OGC:CRS84", "removed": ["N"]}) == []
    # In an edit it takes nothing away.
    assert gaps({"crs": "OGC:CRS84", **post, "net": [{**net, "posts": None}]}, none) == []
    # A net was there, and it was left out: nobody knows what it hung from.
    broken = {"crs": "OGC:CRS84", "net": [{"id": "N", "geometry": [[0, 0]]}]}
    assert gaps({"crs": "OGC:CRS84", **post, **broken, "slide": []}) == ["schema"]
    assert gaps({"crs": "OGC:CRS84", **post, "net": [net], "slide": []}, broken) == ["schema"]
    assert (
        gaps({"crs": "OGC:CRS84", **post, "net": [net], "slide": []}, broken, {"crs": "OGC:CRS84", "removed": ["N"]})
        == []
    )
    # Of a kind that nothing links from, it says nothing.
    assert gaps({"crs": "OGC:CRS84", **post, "pit": []}) == ["missing_table"]


def test_what_comes_near_after_an_edit_is_seen() -> None:
    """The post never read it before, so what it read does not say that it has to be judged again."""
    live = Live(
        Map.of_rows(
            PARK.schema,
            {
                "crs": "OGC:CRS84",
                "slide": [],
                "net": [],
                "post": [{"id": "P", "geometry": [0, 0]}, {"id": "Q", "geometry": [200000, 0]}],
            },
        ),
        [PARK.rule("post.clear")],
    )

    def after(edit: dict[str, Any]) -> list[Any]:
        live.change(edit)
        return [(one["subjects"], one["measured"]) for one in live.outcome().findings]

    def net(meters: float) -> dict[str, Any]:
        # On the equator, 10⁻⁹ degrees is 0.111 mm.
        east = round(meters / 0.00011132)
        return {"crs": "OGC:CRS84", "net": [{"id": "N", "geometry": [[east, -9000], [east, 9000]], "posts": ["Q"]}]}

    assert after({"crs": "OGC:CRS84"}) == []
    assert after(net(1)) == [(["P", "N"], 1000)]
    assert after(net(9)) == []
    assert after(net(0.5)) == [(["P", "N"], 500)]
    assert after({"crs": "OGC:CRS84", "removed": ["N"]}) == []


def _some_park(pick: random.Random) -> dict[str, Any]:
    """A few things anywhere, with links to what is there and to what is not."""

    # 5 cm or 5 m.
    wide = pick.choice([500, 50_000])

    def row(id: str, corners: int, **more: list[Any]) -> dict[str, Any]:
        at = [[pick.randrange(wide), pick.randrange(wide)] for _ in range(corners)]
        # "-" is what the row leaves out.
        some = {name: value for name, values in more.items() if (value := pick.choice(values)) != "-"}
        plan: Any = at
        if corners == 1:
            plan = at[0]
        elif corners == 4:
            plan = {"shell": at}
        elif id.startswith("C"):
            missing = pick.random() < 0.3
            plan = [[*pair, None if missing else pick.randrange(9) * 500] for pair in at]
        return {"id": id, **({"geometry": plan} if corners else {}), **some}

    corner = ["-", None, "old", "new", "ghost"]
    frame: dict[str, list[Any]] = {
        "corner": corner,
        "age_group": ["-", None, "toddlers", "all", "nobody"],
        "posts": ["-", [], ["P0"], ["P0", "P1"], ["P1", "N0"], ["P2", "gone"]],
    }
    return {
        "crs": "OGC:CRS84",
        "units": {"net": {"tested_with": "kg"}, "pit": {"depth": "mm"}},
        "corner": [row(id, 0, part_of=corner) for id in ("old", "new")],
        "net": [row(f"N{at}", 2, tested_with=["-", 1, 20, 49.9996, 80, 199.4], **frame) for at in range(3)],
        "slide": [row(f"S{at}", 3, **frame) for at in range(2)],
        "pit": [row(f"I{at}", 4, depth=["-", None, 100, 900]) for at in range(2)],
        "chute": [row(f"C{at}", 2, into=["-", "I0", "I1", "P0"]) for at in range(2)],
        "post": [row(f"P{at}", 1, age_group=["-", None, "toddlers"]) for at in range(pick.randrange(4))],
    }


KINDS = ("corner", "net", "slide", "pit", "chute", "post")


def test_any_edit_is_judged_like_a_new_map(monkeypatch: pytest.MonkeyPatch) -> None:
    # Only the maps differ. Read the settings of each rule once, not for each of its 600 judges.
    sections = {one.rule.id: one.section(PARK.schema) for one in PARK.rules}
    monkeypatch.setattr(Loaded, "section", lambda rule, schema: sections[rule.rule.id])
    pick = random.Random(1)
    found = 0
    for _ in range(300):
        before, edit = _some_park(pick), _some_park(pick)
        for kind in KINDS:
            edit[kind] = [row for row in edit[kind] if pick.random() < 0.3]
        edit["removed"] = [id for id in ("old", "N1", "P0") if pick.random() < 0.3]
        kept = {row["id"] for kind in KINDS for row in edit[kind]}
        edit["removed"] = [id for id in edit["removed"] if id not in kept]
        live = Live(Map.of_rows(PARK.schema, before), PARK.rules)
        # A replacement keeps its slot for incoming(). The engine also
        # retains rows hidden by a wrong target kind to recheck on edits.
        stored = {core.id_of(t) for k in range(len(PARK.schema.kinds)) for t in core.things(k)}
        stored.update(f["subjects"][0] for f in live.on.findings if f["rule"] == "schema.wrong_link_kind")
        drop = set(edit["removed"]) | (kept - stored)
        after = dict(edit)
        after.pop("removed")
        for kind in KINDS:
            rows = {row["id"]: row for row in before[kind] if row["id"] not in drop}
            rows.update((row["id"], row) for row in edit[kind])
            after[kind] = list(rows.values())

        live.change(edit)
        edited = live.outcome()
        live.on.close()
        new = Map.of_rows(PARK.schema, after)
        whole = Outcome()
        whole.findings.extend(new.findings)
        for one in PARK.rules:
            judge = Judge(PARK.schema, one)
            whole.add(judge.all())
            judge.close()
        new.close()
        whole = whole.sorted()

        # A diagnostic names its row in the edit or snapshot that supplied it.
        # Those source ordinals differ. Its identity and verdict must agree.
        def verdicts(outcome: Outcome) -> list[dict[str, Any]]:
            return [{k: v for k, v in f.items() if k not in {"text", "row", "detail"}} for f in outcome.findings]

        assert (verdicts(edited), edited.gaps, edited.not_in_data) == (verdicts(whole), whole.gaps, whole.not_in_data)
        found += len(whole.findings)
    assert found > 100


def _stops(_: Any) -> Any:
    raise KeyError("x")


def _keeps_a_place() -> Callable[[Swing], Measured]:
    """It shows a place of the thing before, which the core has forgotten."""
    kept: list[Place] = []

    def judge(swing: Swing) -> Measured:
        kept.append(swing.end())
        return Measured(mm(1)).show(here=kept[0 if len(kept) == 1 else -2])

    return judge


@pytest.mark.parametrize(
    ("judge", "wrong"),
    [
        (_stops, "swing.room: it stopped at "),
        (lambda _: 3, "Give back `Measured"),
        (lambda _: Measured(3), "min_room_mm is a Length"),
        (_keeps_a_place(), "is shown at no place"),
        (lambda swing: Measured(mm(1)).show(here=swing.start()), None),
    ],
)
def test_a_rule_that_does_wrong_is_told_and_leaves_nothing(judge: Callable[..., Any], wrong: str | None) -> None:
    on = Map.of_rows(USE.schema, json.loads(Path("example/data/playground.json").read_text()))
    one = Judge(USE.schema, _with(USE.rules[0], judge=judge))
    if wrong is None:
        assert all(set(found["shown"]) == {"here"} for found in one.all().findings)
    else:
        with pytest.raises(SchemaError, match=wrong):
            one.all()
    assert one.said()[0].findings == []
    on.close()


def test_a_rule_that_keeps_something_is_seen_by_its_examples() -> None:
    seen: list[int] = []

    def keeps(swing: Swing) -> Measured:
        seen.append(core.selected())
        # Right the first time on each map.
        return Measured(mm(1_000 if seen.count(core.selected()) == 1 else 5_000))

    one = Example("One meter", [draw(Swing, "A", [(0, 0), (1, 0)], age_group="all")], fails("A", mm(1_000), at=(0, 0)))
    on = Map.of_rows(USE.schema, json.loads(Path("example/data/playground.json").read_text()))
    assert len(check(USE.schema, _with(USE.rules[0], judge=keeps, examples=[one]))) == 1
    assert core.selected() == on.number, "the map in use is the one from before"
    on.close()


def test_a_map_on_another_schema_is_refused() -> None:
    on = Map.of_rows(PARK.schema, {"crs": "OGC:CRS84"})
    with pytest.raises(SchemaError, match="swing.room: the open map has another schema"):
        Judge(USE.schema, USE.rules[0]).all()
    on.close()


def test_one_rule_without_the_others_that_may_be_broken() -> None:
    file = Path("tests/park/rules/pit_size.py")
    assert [one.file for one in Use(Path("tests/park"), only=file).rules] == [file]


def test_a_rule_whose_examples_do_not_hold_judges_nothing() -> None:
    use = copy(USE)
    use.rules = [_with(USE.rules[0], examples=[])]
    said = judge(use, {"crs": "OGC:CRS84"})
    assert said["stopped"] == [
        {"rule": "swing.room", "why": "there is no example. Write one that passes and one that fails"}
    ]


def test_a_rule_that_stops_is_set_aside_and_the_others_go_on() -> None:
    sound = USE.rules[0]
    seen: list[Swing] = []

    def stops(swing: Swing) -> Measured:
        seen.append(swing)
        assert swing.id != "by-the-oak", "never seen"
        return sound.judge(swing)

    use = copy(USE)
    broken = _with(sound, judge=stops)
    broken.rule = copy(sound.rule)
    broken.rule.id = "swing.stops"
    use.rules = [broken, sound]
    said = judge(use, json.loads(Path("example/data/playground.json").read_text()))
    assert [one["key"] for one in said["findings"]] == ["swing.room/by-the-gate"]
    [stopped] = said["stopped"]
    assert "it stopped at" in stopped["why"] and "never seen" in stopped["why"]


def test_the_next_rule_judges_the_same_map(monkeypatch: pytest.MonkeyPatch) -> None:
    def stopped_in_the_middle(schema: Schema, _: Loaded) -> list[str]:
        Map.of_rows(schema, {"crs": "OGC:CRS84"})
        return []

    monkeypatch.setattr("example.judge.check", stopped_in_the_middle)
    said = judge(USE, json.loads(Path("example/data/playground.json").read_text()))
    assert [one["key"] for one in said["findings"]] == ["swing.room/by-the-gate"]


def test_a_rule_that_does_not_end_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    def ends_never(swing: Swing) -> NoReturn:
        while True:
            try:
                assert swing.seats < 0
            except Exception:  # Not even so.
                continue

    monkeypatch.setattr(importlib.import_module("loxodrome.rules.check"), "SECONDS", 0.2)
    line = ends_never.__code__.co_firstlineno
    [said] = check(USE.schema, _with(USE.rules[0], judge=ends_never, file=Path(__file__)))
    found = re.search(r"swing\.room: it takes more than 0\.2 s, and was at .*, line (\d+)\. Look for a loop", said)
    assert found and line < int(found[1]) < line + 7
    assert '["swing.room"] with times = 10 and why' in said
    [said] = check(USE.schema, _with(USE.rules[0], judge=ends_never, file=Path(__file__), times=2))
    assert "more than 0.4 s" in said and "times = 20" in said


def test_a_use_reads_what_its_rules_may_take(monkeypatch: pytest.MonkeyPatch) -> None:
    assert core.budgets("tests/park/budgets.toml")["post.counts"][0] == 3
    assert {one.times for one in PARK.rules} == {1}
    monkeypatch.setattr(core, "budgets", lambda file: {"swing.room": (5, "So")} if "playground" in file else {})
    assert Use(Path("example/playground")).rules[0].times == 5


def test_a_budget_without_a_reason_is_refused(tmp_path: Path) -> None:
    file = tmp_path / "budgets.toml"
    file.write_text('["swing.room"]\ntimes = 10\n')
    with pytest.raises(ValueError, match="needs `why`, for whoever reviews it"):
        core.budgets(file.as_posix())


def test_a_rule_is_stopped_also_if_something_catches_the_first_alarm(monkeypatch: pytest.MonkeyPatch) -> None:
    def ends_never(_swing: Swing) -> NoReturn:
        with suppress(BaseException):  # As the text of an `assert` of pytest does.
            while True:
                pass
        while True:
            pass

    monkeypatch.setattr(importlib.import_module("loxodrome.rules.check"), "SECONDS", 0.2)
    [said] = check(USE.schema, _with(USE.rules[0], judge=ends_never, file=Path(__file__)))
    assert "swing.room: it takes more than 0.2 s" in said


def _a_line(line: Line) -> Measured:
    """Any."""
    return Measured(mm(1))


def _both(frame: Frame, post: Post) -> Measured:
    """Both."""
    return Measured(mm(1))


def _turned(post: Post, frame: Frame) -> Measured:
    """Turned."""
    return Measured(mm(1))


def _two_frames(frame: Frame, other: Frame) -> Measured:
    """Both."""
    return Measured(mm(1))


def _silent(post: Post) -> Measured:
    return Measured(mm(1))


def _on(post: Post) -> Measured:
    """Judges a post."""
    return Measured(mm(1))


def _with_more(post: Post, most: int = 3) -> Measured:
    """One number more."""
    return Measured(mm(most))


def _named(*, post: Post) -> Measured:
    """By its name."""
    return Measured(mm(1))


@pytest.mark.parametrize(
    ("judge", "each", "wrong"),
    [
        (_a_line, None, "Line is no kind of a schema"),
        (_both, None, "say which link joins them"),
        (_both, Frame.age_group, "say which link joins them"),
        (_both, Post.carries, "say which link joins them"),
        (_turned, Frame.posts, "begins at a Frame, and `_turned` takes a Post first"),
        (_on, Frame.posts, "takes one Post, so leave out `each=`"),
        (_silent, None, "does not say what it measures"),
        (_with_more, None, "takes what it judges, with its type"),
        (_named, None, "leave out the"),
        (_two_frames, Frame.posts, "Frame.posts leads to a Post, and `_two_frames` takes a Frame there"),
        (lambda post: Measured(mm(1)), None, "takes what it judges, with its type"),
    ],
)
def test_a_function_that_is_no_rule_is_refused_where_it_stands(judge: Any, each: Any, wrong: str) -> None:
    with pytest.raises(SchemaError, match=wrong) as told:
        rule("any.rule", version=1, limit=AtMost("max_mm", Length), each=each)(judge)
    assert re.match(r".*test_example.py:\d+: any.rule: ", str(told.value))


def test_a_rule_stays_a_function_and_is_one_once() -> None:
    def near(post: Post) -> Measured:
        """Near."""
        return Measured(mm(1))

    above = rule("any.rule", version=1, limit=AtMost("max_mm", Length))
    assert above(near) is near
    with pytest.raises(SchemaError, match="is a rule already"):
        above(near)
    with pytest.raises(SchemaError, match="stands above a function"):
        above(Measured)


def test_each_file_has_one_rule(tmp_path: Path) -> None:
    module = types.ModuleType("some")
    with pytest.raises(SchemaError, match="has 0 functions"):
        Loaded(module, tmp_path / "some.py")
    imported = USE.rules[0].rule.judge
    vars(module).update(imported=imported)
    with pytest.raises(SchemaError, match="has 0 functions"):
        Loaded(module, tmp_path / "some.py")


_RULE = """
from functools import wraps
from loxodrome.rules import AtMost, Length, Measured, mm, rule
from tests.park.kinds import Post

def twice(judge):
    @wraps(judge)
    def other(post):
        return Measured(mm(2))
    return other

{above}
@rule("post.some", version=1, limit=AtMost("max_mm", Length))
def some(post: Post) -> Measured:
    \"\"\"Some.\"\"\"
    return Measured(mm(1))
{below}
"""


@pytest.mark.parametrize(
    ("above", "below", "wrong"),
    [
        ("", "", None),
        ("@twice", "", "changes the function after"),
        ("", "some = twice(some)", "changes the function after"),
        ("", "again = some", None),
        (
            "",
            '@rule("post.other", version=1, limit=AtMost("max_mm", Length))\ndef some(post: Post) -> Measured:\n'
            '    """Other."""\n    return Measured(mm(1))',
            "has a rule `some` already: post.some",
        ),
    ],
)
def test_what_is_judged_is_the_function_that_one_reads(above: str, below: str, wrong: str | None) -> None:
    module = types.ModuleType("some_rule")
    # The file is loaded twice, as an editor does.
    module.__file__ = "some_rule.py"

    def load() -> Loaded:
        exec(compile(_RULE.format(above=above, below=below), "some_rule.py", "exec"), module.__dict__)
        return Loaded(module, Path("some_rule.py"))

    if wrong is None:
        assert [load().rule.id, load().rule.id] == ["post.some", "post.some"]
    else:
        with pytest.raises(SchemaError, match=wrong):
            load()


def test_what_cannot_be_judged_is_refused_with_a_reason() -> None:
    wrong = Example("A thing in place of a text", [draw(Swing, "A", [(0, 0), (1, 0)], age_group=draw(Swing, "B", []))])
    with pytest.raises(SchemaError, match="Write a quantity, a number, a text, or the id of a thing"):
        Judge(USE.schema, _with(USE.rules[0], examples=[wrong]))


def test_a_rule_without_its_file_says_what_to_write(tmp_path: Path) -> None:
    module = types.ModuleType("some_rule")
    module.__file__ = "some_rule.py"
    exec(compile(_RULE.format(above="", below=""), "some_rule.py", "exec"), module.__dict__)
    with pytest.raises(SchemaError, match=r'some.toml: it needs `max_mm`(?s:.*)severity = "warning"'):
        Loaded(module, tmp_path / "some.py").said(PARK.schema)

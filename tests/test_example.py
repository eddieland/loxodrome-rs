"""The rule holds on its examples, also elsewhere on Earth, and judges the small map as worked out by hand."""

import json
import random
import re
import types
from collections.abc import Callable
from contextlib import suppress
from copy import copy
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import core
from loxodrome.rules.check import check
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Loaded, Use
from loxodrome.rules.measure import Place
from loxodrome.rules.quantities import Length, mm
from loxodrome.rules.rule import AtMost, Example, Measured, Rule, draw, fails, rule
from loxodrome.rules.run import Judge, Live, Map, Outcome
from loxodrome.rules.schema import Line, Schema

from example.judge import judge
from example.playground.kinds import Swing
from tests.park.kinds import Chute, Frame, Post

USE = Use(Path("example/playground"))


#: Links, exceptions by links, and a quantity of its own.
PARK = Use(Path("tests/park"))


@pytest.mark.parametrize("use", [USE, PARK], ids=["playground", "park"])
def test_every_rule_says_what_its_examples_expect(use: Use) -> None:
    assert [said for rule in use.rules for said in check(use.schema, rule)] == []


def _with(rule: Loaded, /, **other: Any) -> Loaded:
    changed = copy(rule)
    vars(changed).update(other)
    return changed


def test_a_wrong_example_is_told_once() -> None:
    rule = USE.rules[0]
    passes = next(one for one in rule.examples if not one.expect)
    wrong = _with(rule, examples=[Example(passes.name, passes.things, fails("A", mm(1), at=(0, 0))), *rule.examples])
    [said] = check(USE.schema, wrong)
    assert said == f"{passes.name}: no finding on A. It says: everything passes"
    assert check(USE.schema, _with(rule, examples=[])) == [
        "there is no example. Write one that passes and one that fails"
    ]


def test_the_small_map() -> None:
    said = judge(USE, json.loads(Path("example/data/playground.json").read_text()))
    # A beam spanning 0.000022211 degrees of longitude at 10 degrees north is 2.435 m long.
    found = {one["key"]: (one["measured"], one["limit"]["value"]) for one in said["findings"]}
    assert found == {"swing.room/by-the-gate": (812, 1200)}
    assert [(one["subject"], one["reason"]) for one in said["gaps"]] == [("new-one", "missing_value")]


def test_a_number_that_is_none_is_refused_with_its_name() -> None:
    with pytest.raises(SchemaError, match="swing A has nan as seats"):
        Map.of_rows(USE.schema, {"swing": [{"id": "A", "seats": float("nan")}]})


def test_an_edit_is_judged_like_a_new_map() -> None:
    rows = json.loads(Path("example/data/playground.json").read_text())
    live = Live(Map.of_rows(USE.schema, rows), USE.rules)
    gate = {**rows["swing"][1], "seats": 2}
    again = live.change({"units": {}, "swing": [gate]})
    assert len(again) == 1 and live.outcome().findings == []


def test_a_list_with_nothing_in_it_says_that_there_is_none() -> None:
    """Else a park without any frame has no verdict on each post, and nothing in its data could change that."""
    post = {"post": [{"id": "P", "at": [[0, 0]], "age_group": None}]}
    net = {"id": "N", "at": [[0, 0], [9000, 0]], "posts": ["P"], "age_group": None}

    def gaps(rows: dict[str, Any], *edits: dict[str, Any]) -> list[Any]:
        live = Live(Map.of_rows(PARK.schema, rows), [PARK.rule("post.load")])
        for edit in edits:
            live.change(edit)
        return [one["reason"] for one in live.outcome().gaps]

    assert gaps(post) == ["missing_link"]
    # Slides hang between posts too, and nobody said anything of them.
    assert gaps({**post, "net": []}) == ["missing_link"]
    none: dict[str, Any] = {"net": [], "slide": []}
    assert gaps({**post, **none}) == []
    assert gaps(post, none) == []
    # Whoever takes the last one away knows that none is left.
    assert gaps({**post, "net": [net], "slide": []}, {"removed": ["N"]}) == []
    # In an edit it takes nothing away.
    assert gaps({**post, "net": [{**net, "posts": None}]}, none) == gaps({**post, "net": [{**net, "posts": None}]})
    # A net was there, and it was left out: nobody knows what it hung from.
    broken = {"net": [{"id": "N", "at": [[0, 0]]}]}
    assert gaps({**post, **broken, "slide": []}) == ["missing_link"]
    assert gaps({**post, "net": [net], "slide": []}, broken) == ["missing_link"]
    assert gaps({**post, "net": [net], "slide": []}, broken, {"removed": ["N"]}) == []
    # Of a kind that nothing links from, it says nothing.
    assert gaps({**post, "pit": []}) == ["missing_link"]


def test_what_comes_near_after_an_edit_is_seen() -> None:
    """The post never read it before, so what it read does not say that it has to be judged again."""
    live = Live(Map.of_rows(PARK.schema, {"post": [{"id": "P", "at": [[0, 0]]}]}), [PARK.rule("post.clear")])

    def after(edit: dict[str, Any]) -> list[Any]:
        live.change(edit)
        return [(one["subjects"], one["measured"]) for one in live.outcome().findings]

    def net(meters: float) -> dict[str, Any]:
        # On the equator, 10⁻⁹ degrees is 0.111 mm.
        east = round(meters / 0.00011132)
        return {"net": [{"id": "N", "at": [[-9000, east], [9000, east]], "posts": []}]}

    assert after({}) == []
    assert after(net(1)) == [(["P", "N"], 1000)]
    assert after(net(9)) == []
    assert after(net(0.5)) == [(["P", "N"], 500)]
    assert after({"removed": ["N"]}) == []


def _some_park(pick: random.Random) -> dict[str, Any]:
    """A few things anywhere, with links to what is there and to what is not."""

    # 5 cm or 5 m.
    wide = pick.choice([500, 50_000])

    def row(id: str, corners: int, **more: list[Any]) -> dict[str, Any]:
        at = [[pick.randrange(wide), pick.randrange(wide)] for _ in range(corners)]
        # "-" is what the row leaves out.
        some = {name: value for name, values in more.items() if (value := pick.choice(values)) != "-"}
        return {"id": id, **({"at": at} if corners else {}), **some}

    corner = ["-", None, "old", "new", "ghost"]
    frame: dict[str, list[Any]] = {
        "corner": corner,
        "age_group": ["-", None, "toddlers", "all", "nobody"],
        "posts": ["-", [], ["P0"], ["P0", "P1"], ["P1", "N0"], ["P2", "gone"]],
    }
    return {
        "units": {"net": {"tested_with": "kg"}, "pit": {"depth": "mm"}},
        "corner": [row(id, 0, part_of=corner) for id in ("old", "new")],
        "net": [row(f"N{at}", 2, tested_with=["-", 1, 20, 49.9996, 80, 199.4], **frame) for at in range(3)],
        "slide": [row(f"S{at}", 3, **frame) for at in range(2)],
        "pit": [row(f"I{at}", 4, depth=["-", None, 100, 900]) for at in range(2)],
        "chute": [{**row(f"C{at}", 2, into=["-", "I0", "I1", "P0"]), **_heights(pick)} for at in range(2)],
        "post": [row(f"P{at}", 1, age_group=["-", None, "toddlers"]) for at in range(pick.randrange(4))],
    }


KINDS = ("corner", "net", "slide", "pit", "chute", "post")


def _heights(pick: random.Random) -> dict[str, Any]:
    return {} if pick.random() < 0.3 else {"heights_mm": [pick.randrange(9) * 500 for _ in range(2)]}


def test_any_edit_is_judged_like_a_new_map() -> None:
    pick = random.Random(1)
    found = 0
    for _ in range(300):
        before, edit = _some_park(pick), _some_park(pick)
        for kind in KINDS:
            edit[kind] = [row for row in edit[kind] if pick.random() < 0.3]
        edit["removed"] = [id for id in ("old", "N1", "P0") if pick.random() < 0.3]
        kept = {row["id"] for kind in KINDS for row in edit[kind]}
        after = dict(edit)
        for kind in KINDS:
            stays = [row for row in before[kind] if row["id"] not in kept and row["id"] not in edit["removed"]]
            after[kind] = stays + edit[kind]
        edit["removed"] = [id for id in edit["removed"] if id not in kept]
        after.pop("removed")

        live = Live(Map.of_rows(PARK.schema, before), PARK.rules)
        live.change(edit)
        edited = live.outcome()
        live.on.close()
        new = Map.of_rows(PARK.schema, after)
        whole = Outcome()
        for one in PARK.rules:
            judge = Judge(PARK.schema, one)
            whole.add(judge.all())
            judge.close()
        new.close()
        whole = whole.sorted()
        assert (edited.findings, edited.gaps, edited.not_in_data) == (whole.findings, whole.gaps, whole.not_in_data)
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
    on = Map.of_rows(PARK.schema, {})
    with pytest.raises(SchemaError, match="swing.room: the open map has another schema"):
        Judge(USE.schema, USE.rules[0]).all()
    on.close()


def test_one_rule_without_the_others_that_may_be_broken() -> None:
    file = Path("tests/park/rules/pit_size.py")
    assert [one.file for one in Use(Path("tests/park"), only=file).rules] == [file]


def test_a_rule_whose_examples_do_not_hold_judges_nothing() -> None:
    use = copy(USE)
    use.rules = [_with(USE.rules[0], examples=[])]
    said = judge(use, {})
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
    use.rules = [_with(sound, judge=stops), sound]
    said = judge(use, json.loads(Path("example/data/playground.json").read_text()))
    assert [one["key"] for one in said["findings"]] == ["swing.room/by-the-gate"]
    [stopped] = said["stopped"]
    assert "it stopped at" in stopped["why"] and "never seen" in stopped["why"]


def test_the_next_rule_judges_the_same_map(monkeypatch: pytest.MonkeyPatch) -> None:
    def stopped_in_the_middle(schema: Schema, _: Loaded) -> list[str]:
        Map.of_rows(schema, {})
        return []

    monkeypatch.setattr("example.judge.check", stopped_in_the_middle)
    said = judge(USE, json.loads(Path("example/data/playground.json").read_text()))
    assert [one["key"] for one in said["findings"]] == ["swing.room/by-the-gate"]


def test_a_rule_that_does_not_end_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    def ends_never(swing: Swing) -> Measured:
        while True:
            try:
                assert swing.seats < 0
            except Exception:  # Not even so.
                continue

    monkeypatch.setattr("loxodrome.rules.check.SECONDS", 0.2)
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
    def ends_never(_swing: Swing) -> Measured:
        with suppress(BaseException):  # As the text of an `assert` of pytest does.
            while True:
                pass
        while True:
            pass

    monkeypatch.setattr("loxodrome.rules.check.SECONDS", 0.2)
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


def test_height_input_is_exact_before_a_quantity_can_round_it() -> None:
    rule = PARK.rule("chute.steep")
    for bad in [mm(0.0001), Length(0.5, "um"), Length.of_base(-0.01), mm(1) + mm(0.0001)]:
        thing = draw(Chute, "A", [(0, 0), (1, 0)], heights=[mm(0), bad])
        example = Example("Small step", [thing])
        [said] = check(PARK.schema, _with(rule, examples=[example, *rule.examples]))
        assert re.search(r"Small step.*chute A.*heights\[1\].*micrometer", said), said


def test_non_json_height_names_the_row_and_vertex() -> None:
    with pytest.raises(SchemaError, match=r"chute C.*heights_um\[1\]"):
        Map.of_rows(PARK.schema, {"chute": [{"id": "C", "at": [[0, 0], [0, 1]], "heights_um": [0, float("nan")]}]})


def test_unserializable_height_names_the_row_and_vertex() -> None:
    from decimal import Decimal

    with pytest.raises(SchemaError, match=r"chute C.*heights_mm\[1\]"):
        Map.of_rows(PARK.schema, {"chute": [{"id": "C", "at": [[0, 0], [0, 1]], "heights_mm": [0, Decimal("1.2")]}]})


def test_one_micrometer_beyond_half_a_millimeter() -> None:
    def end(chute: Chute) -> Measured:
        """Height of the last point."""
        return Measured(chute.end().height()).at(chute.end())

    limit = Rule("chute.end", end, version=1, limit=AtMost("max_end_um", Length))
    at = [(0.0, 0.0), (1.0, 0.0)]
    examples = [
        Example("At the limit", [draw(Chute, "C", at, heights=[mm(0), mm(0.5)])]),
        Example("Over", [draw(Chute, "C", at, heights=[mm(0), mm(0.501)])], fails("C", mm(0.501), at=(1, 0))),
    ]
    loaded = _with(
        PARK.rule("chute.steep"),
        rule=limit,
        judge=end,
        examples=examples,
        settings='max_end_um = 500\nseverity = "error"\nwhy = "Fit under the cover"',
    )
    assert check(PARK.schema, loaded) == []


def test_fractional_millimeters_get_the_row_readers_advice() -> None:
    with pytest.raises(SchemaError, match=r"chute C.*heights_mm\[1\].*heights_um"):
        Map.of_rows(PARK.schema, {"chute": [{"id": "C", "at": [[0, 0], [0, 1]], "heights_mm": [0, 0.5]}]})

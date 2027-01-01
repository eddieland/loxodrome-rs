"""Rules in Python ask the module that rules in the other languages ask, and nothing that means nothing comes through."""

import gc
import importlib
import json
import math
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, suppress
from copy import copy
from pathlib import Path
from typing import Any, override

import pytest
from loxodrome.rules import Measured, core, meters, mm
from loxodrome.rules.errors import NoVerdict, SchemaError
from loxodrome.rules.load import Use
from loxodrome.rules.measurement import editions, named_in
from loxodrome.rules.run import Judge, Live, Map, Outcome
from loxodrome.rules.schema import Thing

from tests.park.kinds import (
    Chute,
    Pit,
    Post,
    Slide,
    border_distance,
    closest,
    drops,
    for_toddlers,
    how_many,
    leaning,
    sand,
    steepest,
    total,
)

PARK = Use(Path("tests/park"))
CHUTES = json.loads(Path("tests/park/chutes.json").read_text())
STOPS: dict[str, Any] = {
    "crs": "OGC:CRS84",
    "slide": [{"id": "S", "geometry": [[0, 0], [100, 0]], "posts": ["P", "P", "P", "P"]}],
    "post": [{"id": "P", "geometry": [0, 0], "age_group": "all"}],
}


def test_the_small_map_of_chutes() -> None:
    """As in `measured.mjs`, for the other languages. The reasons come out as if the rule had looked itself."""
    on = Map.of_rows(PARK.schema, CHUTES)
    said = Judge(PARK.schema, PARK.rule("chute.drops")).all().sorted()
    on.close()
    assert [(one["subjects"], one["measured"], one["at"]["lon_ndeg"]) for one in said.findings] == [
        (["A"], 1900, 20000)
    ]
    missing = [(one["subjects"][0], one["reason"], one["about"]) for one in said.gaps]
    assert missing == [("C", "missing_height", "C"), ("D", "missing_value", "unseen")]


def test_an_edit_of_what_only_a_measurement_read_is_judged_again() -> None:
    live = Live(Map.of_rows(PARK.schema, CHUTES), [PARK.rule("chute.drops")])
    assert [one["subjects"] for one in live.outcome().findings] == [["A"]]
    [pit] = [
        row for row in CHUTES["pit"] if row["id"] == next(one["into"] for one in CHUTES["chute"] if one["id"] == "A")
    ]
    live.change({"crs": "OGC:CRS84", "units": CHUTES["units"], "pit": [{**pit, "depth": 900}]})
    assert live.outcome().findings == []
    live.on.close()


def test_it_says_where_a_measurement_stopped_and_goes_on_with_the_next_map() -> None:
    judge = Judge(PARK.schema, PARK.rule("slide.total"))
    on = Map.of_rows(PARK.schema, STOPS)
    wrong = r"slide\.total: it stopped at slide S\. .*slide_total\.py:\d+: .*total stopped: measures/lib\.rs, line \d+: -1 is less"
    with pytest.raises(SchemaError, match=wrong):
        judge.all()
    on.change({"crs": "OGC:CRS84", "slide": [{**STOPS["slide"][0], "posts": ["P"]}]})
    assert judge.all().gaps == []
    other = Map.of_rows(PARK.schema, {"crs": "OGC:CRS84", **STOPS, "slide": []})
    assert judge.all().gaps == []
    other.close()
    on.close()


def test_modules_start_once_for_each_map_and_after_each_edit(monkeypatch: pytest.MonkeyPatch) -> None:
    """The texts have other numbers then. Whoever judges does not have to think of it."""
    judge = Judge(PARK.schema, PARK.rule("chute.drops"))
    starts: list[int] = []
    start = judge.asked._start

    def counted() -> None:
        starts.append(core.selected())
        start()

    monkeypatch.setattr(judge.asked, "_start", counted)
    on = Map.of_rows(PARK.schema, CHUTES)
    chute = _first(Chute)._n
    judge.all()
    judge.again(chute)
    assert len(starts) == 1
    on.change({"crs": "OGC:CRS84", "post": [{"id": "new", "geometry": [0, 0], "age_group": "all"}]})
    judge.again(chute)
    assert len(starts) == 2
    other = Map.of_rows(PARK.schema, CHUTES)
    judge.all()
    assert len(set(starts)) == 2
    judge.close()
    assert judge.asked._started == {}
    other.close()
    on.close()


def test_a_call_outside_of_a_rule_does_not_stop_the_next_rule() -> None:
    with suppress(LookupError):
        how_many([])
    on = Map.of_rows(PARK.schema, CHUTES)
    assert len(Judge(PARK.schema, PARK.rule("chute.drops")).all().findings) == 1

    def inner(_: Chute) -> Measured:
        # A whole judgement within another one leaves nothing of its own here.
        assert len(Judge(PARK.schema, PARK.rule("chute.drops")).all().findings) == 1
        return Measured(mm(9_000 + how_many([])))

    rule = copy(PARK.rule("chute.drops"))
    rule.judge, rule.measures = inner, ["how_many"]
    assert len(Judge(PARK.schema, rule).all().findings) == len(CHUTES["chute"])
    on.close()


def test_a_fault_on_another_thread_leaves_nothing_of_it_to_this_one() -> None:
    def stops() -> None:
        on = Map.of_rows(PARK.schema, STOPS)
        try:
            Judge(PARK.schema, PARK.rule("slide.total")).all()
        finally:
            on.close()

    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(stops)
        wrong = future.exception()
    assert isinstance(wrong, SchemaError)
    unraised: list[Any] = []
    before, sys.unraisablehook = sys.unraisablehook, unraised.append
    try:
        del future, wrong
        gc.collect()
    finally:
        sys.unraisablehook = before
    assert unraised == []


class _Fake:
    """In place of a module: it gives this, and says why if somebody told it."""

    def __init__(self, gives: float, why: bool = False) -> None:
        self.gives, self.why = gives, why

    def call(self, name: str, given: list[float]) -> float:
        if self.why:
            assert core.unknown(4, 1, core.things(core.kind(0))[0], 0) >= 0
        return self.gives


def _judge(judge: Callable[[Chute], Any], fakes: dict[str, _Fake]) -> Outcome:
    """Judge a chute, a slide and a post with other measurements."""
    on = Map.of_rows(
        PARK.schema, {"crs": "OGC:CRS84", **STOPS, "chute": [{"id": "C", "geometry": [[0, 0, None], [9, 0, None]]}]}
    )
    rule = copy(PARK.rule("chute.drops"))
    rule.judge = judge
    try:
        one = Judge(PARK.schema, rule)
        one.asked._start = lambda: one.asked._started.update(fakes)  # type: ignore[method-assign, arg-type]
        one.some(core.things(PARK.schema.kinds.index(Chute)))
        return one.said()[0]
    finally:
        on.close()


def _first(kind: type[Thing]) -> Any:
    number = PARK.schema.kinds.index(kind)
    return kind(core.things(number)[0])


def test_the_distance_and_the_pin() -> None:
    rows = {
        "crs": "OGC:CRS84",
        "slide": [{"id": "F", "geometry": [[0, 0], [10000, 4000]], "posts": ["Q"]}],
        "post": [{"id": "P", "geometry": [0, 14592]}, {"id": "Q", "geometry": [100000, 0]}],
        "net": [],
        "pit": [{"id": "A", "geometry": {"shell": [[-1000, 0], [10000, 0], [10000, 30000], [-1000, 30000]]}}],
    }
    with closing(Map.of_rows(PARK.schema, rows)):
        post, slide, pit = _first(Post), _first(Slide), _first(Pit)
        core.begin(post._n, -1)
        place = post.place()
        gap = place.distance_to(slide)
        assert gap == post.distance_to(slide) == slide.distance_to(place)
        assert gap.count("mm") == pytest.approx(1499.478, abs=0.0005)
        assert place.distance_to(slide.nearest(place)).count("mm") == pytest.approx(1499.540, abs=0.0005)
        assert place.distance_to(pit) == pit.distance_to(slide) == mm(0)
        assert border_distance(pit, place).count("mm") == pytest.approx(111.32, abs=0.01)
        for name in ("post.clear", "post.room"):
            with closing(Judge(PARK.schema, PARK.rule(name))) as judge:
                [finding] = judge.all().findings
                assert finding["measured"] == 1499
                assert finding["at"] == {"lon_ndeg": 4974, "lat_ndeg": 1989}


def test_distance_across_the_earth_has_no_local_plane() -> None:
    rows = {
        "crs": "OGC:CRS84",
        "post": [{"id": "P", "geometry": [0, 0]}],
        "slide": [{"id": "F", "geometry": [[-180000000000, 0], [-180000000000, 1000]], "posts": ["P"]}],
    }
    with closing(Map.of_rows(PARK.schema, rows)):
        post, slide = _first(Post), _first(Slide)
        core.begin(post._n, -1)
        for origin in (post, post.place()):
            with pytest.raises(NoVerdict):
                origin.distance_to(slide)
            with pytest.raises(TypeError, match="place or a thing"):
                origin.distance_to(mm(100))


#: Each measurement of the park, asked for something sound.
ASK: dict[str, Callable[[], Any]] = {
    "sand": lambda: sand(_first(Chute)),
    "steepest": lambda: steepest(_first(Chute)),
    "drops": lambda: drops(_first(Chute)),
    "total": lambda: total([mm(1)], 1, True, _first(Slide), 0.5),
    "for_toddlers": lambda: for_toddlers([_first(Post)]),
    "how_many": lambda: how_many([]),
    "closest": lambda: closest([_first(Post)], [_first(Slide).start()]),
}


@pytest.mark.parametrize(
    ("name", "gives", "wrong"),
    [
        ("sand", math.nan, "sand does not know, and says no reason"),
        ("sand", -math.inf, "-inf for a Length"),
        ("steepest", -1, "steepest does not know, and says no reason"),
        ("steepest", -3, "-3 for a Place"),
        ("drops", 1 << 30, "number of no list"),
        ("total", math.inf, "inf for a Length"),
        ("for_toddlers", 2, "2 for a bool"),
        ("for_toddlers", -2, "-2 for a bool"),
        ("how_many", 0.5, "0.5 for a int"),
        ("how_many", 2.0**53, "for a int"),
        ("closest", 1e10, "for a Post"),
        ("closest", 99, "for a Post"),
        ("closest", None, "for a Post"),
    ],
)
def test_what_means_nothing_stops_also_a_rule_that_catches_everything(
    name: str, gives: float | None, wrong: str
) -> None:
    fake = _Fake(gives or 0)

    def judge(chute: Chute) -> Measured:
        # The reason of something else, which nobody asked for.
        assert core.unknown(4, 1, chute._n, 0) >= 0
        if gives is None:
            fake.gives = chute._n
        with suppress(Exception):
            ASK[name]()
        return Measured(mm(0))

    with pytest.raises(SchemaError, match=wrong):
        _judge(judge, {name: fake})


def test_a_measurement_that_searches_names_the_missing_reach() -> None:
    class Searches(_Fake):
        @override
        def call(self, name: str, given: list[float]) -> float:
            assert core.near_thing(int(given[0]), core.list_new(), 2_000_000) < 0
            raise ValueError(f"{name} stopped: near needs a place from this judgement")

    with pytest.raises(SchemaError, match="sand stopped: near asks for 2000 mm but the rule declares no reach"):
        _judge(lambda chute: sand(chute), {"sand": Searches(0)})


def test_a_rule_can_go_on_without_what_nobody_knows() -> None:
    def judge(_: Chute) -> Measured:
        with suppress(NoVerdict):
            for_toddlers([])
        return Measured(mm(9_000))

    [found] = _judge(judge, {"for_toddlers": _Fake(-1, why=True)}).findings
    assert found["measured"] == 9_000


@pytest.mark.parametrize(
    ("ask", "wrong"),
    [
        (lambda: sand(None), "sand takes chute: a Chute, and not None"),  # type: ignore[arg-type]
        (lambda: sand(_first(Slide)), "a Chute, and not slide S"),
        (lambda: total([mm(1), 2], 1, True, _first(Slide), 0.5), "a Length, and not 2"),  # type: ignore[list-item]
        (lambda: total([], 1.0, True, _first(Slide), 0.5), "times: a int, and not 1.0"),  # type: ignore[arg-type]
        (lambda: total([], 1, 1, _first(Slide), 0.5), "is_twice: a bool, and not 1"),  # type: ignore[arg-type]
        (lambda: total([], True, True, _first(Slide), 0.5), "times: a int, and not True"),
        (lambda: total([], 1, True, _first(Slide), math.nan), "share: a float, and not nan"),
        (lambda: total([], 1), "missing a required argument"),  # type: ignore[call-arg]
        (lambda: how_many(3), "several Post, and not 3"),  # type: ignore[arg-type]
        (lambda: leaning(_first(Slide), _first(Slide).start()), "leaning measures only for a rule that judges"),
    ],
)
def test_it_gets_only_what_the_schema_says(ask: Callable[[], Any], wrong: str) -> None:
    fakes = {name: _Fake(0) for name in ("sand", "total", "how_many")}
    with pytest.raises(SchemaError, match=wrong):
        _judge(lambda _: ask(), fakes)


def test_a_rule_that_looks_farther_than_it_says_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    clear = PARK.rule("post.clear")
    Map.of_rows(PARK.schema, {"crs": "OGC:CRS84", "post": [{"id": "P", "geometry": [0, 0]}]})
    monkeypatch.setattr(clear.rule, "reach", meters(1.9))
    with pytest.raises(SchemaError, match="horizon is beyond reach"):
        Judge(PARK.schema, clear)
    # Without a measurement horizon the search itself still checks reach.
    monkeypatch.setattr(clear.rule, "horizon", None)
    for reach, message in [
        (meters(1.9), "2000 mm but reach is 1900 mm"),
        (None, "300 mm but the rule declares no reach"),
    ]:
        monkeypatch.setattr(clear.rule, "reach", reach)
        with pytest.raises(SchemaError, match=message):
            Judge(PARK.schema, clear).all()
    monkeypatch.setattr(clear.rule, "reach", mm(0))
    with pytest.raises(SchemaError, match="`reach` is a length above 0"):
        Judge(PARK.schema, clear)


def test_nothing_is_measured_while_no_rule_judges() -> None:
    with pytest.raises(LookupError, match="how_many measures only for a rule that judges"):
        how_many([])


def test_a_module_that_is_not_there_or_another_one_is_refused(tmp_path: Path) -> None:
    schema = copy(PARK.schema)
    schema.folder = tmp_path
    # What was opened for the same layout has the same bytes, so this has to be another one.
    schema.layout += " "
    rule = PARK.rule("chute.drops")
    with pytest.raises(SchemaError, match="measures drops in the edition"):
        Judge(schema, rule)
    (tmp_path / "measures").mkdir()
    [module] = Path("tests/park/measures").glob("*.wasm")
    (tmp_path / "measures" / "park.wasm").write_bytes(module.read_bytes() + b"\0\2\1x")
    with pytest.raises(SchemaError, match="measures drops in the edition that the schema found"):
        Judge(schema, rule)
    # One that is left from before does not hide the right one.
    (tmp_path / "measures" / "same.wasm").write_bytes(module.read_bytes())
    Judge(schema, rule).close()
    layout = json.loads(schema.layout)
    layout["measures"]["sand"]["edition"] = None
    schema.layout = json.dumps(layout)
    with pytest.raises(SchemaError, match="measures sand. Build it first"):
        editions(schema, ["drops", "sand"])


def test_a_module_that_does_not_start_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    class Traps:
        def start(self, rule: str, times: int) -> None:
            raise ValueError(f"{rule} may take {times}")

    on = Map.of_rows(PARK.schema, CHUTES)
    rule = PARK.rule("chute.drops")
    monkeypatch.setattr(rule, "times", 7)
    judge = Judge(PARK.schema, rule)
    monkeypatch.setattr(sys.modules["loxodrome.rules.measurement"], "_module", lambda *_: Traps())
    with pytest.raises(SchemaError, match="the module that measures drops does not start: chute.drops may take 7"):
        judge.all()
    on.close()


def test_a_rule_needs_the_measurements_that_it_imports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(tmp_path))
    (tmp_path / "rules").mkdir()

    def named(file: str, text: str) -> list[str]:
        (tmp_path / file).write_text(text)
        name = file.removesuffix(".py").replace("/", ".")
        sys.modules.pop(name, None)
        importlib.invalidate_caches()
        return named_in(importlib.import_module(name))

    assert named("rules/one.py", '"""Deep sand."""\nfrom tests.park.kinds import Pit, drops as falls\n') == ["drops"]
    assert named("park_words.py", "from tests.park.kinds import sand\ndef soft(chute): return sand(chute)\n") == [
        "sand"
    ]
    # A file with words can have everything of the schema, and is still no schema.
    words = "from tests.park.kinds import *\nfrom tests.park.kinds import SCHEMA\ndef soft(chute): return sand(chute)\n"
    assert "sand" in named("all_words.py", words)
    assert "sand" in named("rules/five.py", "from all_words import soft\n")
    # Files that lie elsewhere are not the author's to look at.
    assert named("rules/six.py", "import tests.test_measurement\n") == []
    assert named("rules/two.py", "from park_words import soft\nfrom tests.park.kinds import total\n") == [
        "sand",
        "total",
    ]
    assert named("rules/three.py", "import park_words\n") == ["sand"]
    assert named("rules/four.py", "import tests.park.kinds as park\ndef judge(one): return park.total([])\n") == [
        "total"
    ]

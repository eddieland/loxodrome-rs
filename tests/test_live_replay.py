"""After each edit a live report says the same as a fresh judgement of the whole map."""

from collections import Counter
from contextlib import ExitStack, closing
from copy import copy
from pathlib import Path
from random import Random
from typing import Any

import pytest
from loxodrome.rules import Measured, NoVerdict, SchemaError, core
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Live, Map, Outcome

from tests.park.kinds import Net
from tests.test_plain_build import SCHEMA, compile_rule
from tests.test_verdicts import SURVEY

Row = dict[str, Any]
CRS = "OGC:CRS84"
NAMES = ("post.clear", "post.load", "post.near", "post.entries", "post.tether", "slide.gap", "slide.total")
IDS = [("post", f"P{i}") for i in range(8)] + [("slide", f"S{i}") for i in range(4)] + [("net", "N0"), ("net", "N1")]
IDS += [("chute", "C0"), ("chute", "C1")]


def _tested(net: Net) -> Measured:
    """JSON rows bring every column of their kind, so the rule itself has to say that one is missing."""
    if net.age_group == "toddlers":
        raise NoVerdict("not_in_data", "net.tested_with")
    return Measured(net.tested_with)


def draw(pick: Random, kind: str, name: str) -> Row:
    """Few rows are refused, because all others are judged again as long as one is."""
    x, y = (pick.randrange(6) * 9000 for _ in range(2))
    row: Row = {"id": name, "geometry": [x, y] if kind == "post" else [[x, y], [x + 9000, y + 9000]]}
    if kind == "chute":
        # A short ride is skipped.
        long, height = pick.choice([500, 20000]), pick.choice([0, None])
        row["geometry"] = [[x, y, height], [x + long, y, height]]
        return row
    row["age_group"] = "nobody" if pick.randrange(40) == 0 else pick.choice(["all", "toddlers", None])
    if kind == "net":
        row.update(tested_with=pick.choice([20, 400]), corner=None)
    if kind != "post":
        # slide.total stops at four posts. P8 never has a row.
        row["posts"] = [f"P{pick.randrange(9)}" for _ in range(pick.choice([1, 1, 2, 4]))]
    return row


def answers(outcome: Outcome) -> Row:
    """A schema finding names its row in the edit or the snapshot that supplied it. All else has to agree."""
    said = vars(outcome)
    return {
        **said,
        "findings": [{k: v for k, v in f.items() if k not in {"text", "row", "detail"}} for f in said["findings"]],
    }


@pytest.mark.parametrize(("seed", "record"), [(3, True), (2, False)])
def test_every_edit_of_a_walk_is_judged_like_a_new_map(tmp_path: Path, seed: int, record: bool) -> None:
    park, pick = Use(Path("tests/park")), Random(seed)
    tested = copy(park.rule("net.tested"))
    tested.judge = _tested
    rules = [*map(park.rule, NAMES), tested, compile_rule(tmp_path, SURVEY)[0]]
    tables: dict[str, dict[str, Row]] = {"post": {}, "slide": {}, "net": {}, "chute": {}}
    units = {"net": {"tested_with": "kg"}}
    seen: Counter[str] = Counter()
    stopped, refused = False, set[str]()

    def whole() -> Outcome:
        rows = {"crs": CRS, "units": units, **{kind: list(table.values()) for kind, table in tables.items()}}
        with closing(Map.of_rows(SCHEMA, rows)) as fresh:
            out = Outcome()
            out.passed, out.skipped = ([], []) if record else (None, None)
            out.findings.extend(fresh.findings)
            for rule in rules:
                with closing(Judge(SCHEMA, rule)) as judge:
                    out.add(judge.all(record_passes=record, record_skips=record))
            return out.sorted()

    with ExitStack() as stack:
        on = stack.enter_context(closing(Map.of_rows(SCHEMA, {"crs": CRS, **{kind: [] for kind in tables}})))
        live = Live(on, rules, record_passes=record, record_skips=record)
        for judge in live.judges:
            stack.callback(judge.close)
        for _ in range(200):
            on.use()
            here = {core.id_of(thing) for kind in range(len(SCHEMA.kinds)) for thing in core.things(kind)}
            edit: Row = {"crs": CRS, "units": units, "removed": []}
            for kind, name in pick.sample(IDS, pick.choice([1, 1, 2, 4])):
                table = tables[kind]
                # A row that comes back stands last, like in the live map.
                old = table.get(name) if name in here else table.pop(name, None)
                if old and pick.randrange(4) == 0:
                    table.pop(name, None)
                    edit["removed"].append(name)
                else:
                    table[name] = draw(pick, kind, name)
                    edit.setdefault(kind, []).append(table[name])
            try:
                fresh = whole()
            except SchemaError as wrong:
                # The live map keeps the edit, and makes up for it once the rule can go on.
                assert "slide.total: it stopped" in str(wrong)
                with pytest.raises(SchemaError, match="slide.total: it stopped"):
                    live.change(edit)
                stopped = True
                seen["stopped"] += 1
                continue
            again = live.change(edit)
            assert answers(live.outcome()) == answers(fresh)
            bad = {f["subjects"][0] for f in fresh.findings if f["rule"] == "schema.invalid_choice"}
            seen["came back"] += stopped
            seen["refused"] += len(bad)
            seen["good again"] += len({name for table in tables.values() for name in table} & refused - bad)
            seen["no such column"] += bool(fresh.not_in_data)
            seen["skipped"] += len(fresh.skipped or ())
            seen["nothing to say"] += len(live.said) > len(live._reported)
            seen["left alone"] += len(again) < len(live.said)
            stopped, refused = False, bad
    expected = {"stopped", "came back", "refused", "good again", "no such column", "nothing to say", "left alone"}
    assert {what for what, count in seen.items() if count > 1} == expected | ({"skipped"} if record else set()), seen

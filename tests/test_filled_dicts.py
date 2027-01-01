"""Dicts that a rule fills itself: plain Python and the compiled module must agree.

Five park rules stand here with and without a dict. Random rules do what no author would write: they
change a dict under a loop, under a second name or inside an expression, on maps with unknown values.
Some give a name first a dict and then a view of one. Python allows that and the compiler has to refuse it.
"""

import json
import random
import re
from collections import Counter
from collections.abc import Container, Sequence
from contextlib import closing
from pathlib import Path
from textwrap import indent
from typing import Any

import pytest
from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

SCHEMA = """name = "yard"
version = 1
crs = "OGC:CRS84"

[kind.Lawn]
about = "Grass."
[kind.Lawn.number]
holds = "whole number"
about = "It is painted on a stone."

[kind.Mower]
about = "It cuts grass."
[kind.Mower.number]
holds = "whole number"
about = "It is painted on the lid."
[kind.Mower.width]
holds = "whole number"
about = "In centimetres."
[kind.Mower.blade]
choice = ["reel", "rotary", "robot"]
may_be_none = true
about = "None: nobody looked."

[kind.Round]
about = "One trip over some lawns."
[kind.Round.mower]
link = "Mower"
about = "What was pushed."
[kind.Round.day]
holds = "whole number"
about = "Of the month."
[kind.Round.early]
holds = "yes or no"
about = "Before noon."
[kind.Round.leaves]
holds = "yes or no"
about = "The mower goes out. Otherwise it comes back."
[kind.Round.lawns]
links = "Lawn"
about = "In the order of work."

[kind.Shed]
about = "Mowers sleep here."
[kind.Shed.number]
holds = "whole number"
about = "Below 2 only in the examples."
[kind.Shed.rounds]
links = "Round"
about = "Of its own mowers."
[kind.Shed.lent]
links = "Round"
about = "Of mowers from elsewhere."
"""
RULE = '''from collections.abc import Mapping
from typing import Literal

from loxodrome.rules import AtMost, Example, Links, Measured, draw, fails, rule
from {folder}.kinds import Lawn, Mower, Round, Shed


def _mix(total: int, more: int) -> int:
    return (total * 31 + more) % 1000003


{top}


@rule("{id}", version=1, limit=AtMost("most"))
def judge(shed: Shed) -> Measured:
    """Judge a shed."""
    if shed.number < 2:
        return Measured(shed.number - 1)
{body}


EXAMPLES = [
    Example("No rule is reached", [draw(Shed, "S", number=0)]),
    Example("Too many", [draw(Shed, "S", number=1)], fails("S", 0)),
]
'''
#: Name, helpers, with a dict, and as it is written without one.
FIVE = [
    (
        "same_lawn",
        "",
        """
times: dict[Lawn, int] = {}
for round in shed.rounds:
    for lawn in round.lawns:
        times[lawn] = times.get(lawn, 0) + 1
return Measured(max(times.values(), default=0))
""",
        """
passes: list[Lawn] = []
for round in shed.rounds:
    for lawn in round.lawns:
        passes.append(lawn)
return Measured(max([len([1 for other in passes if other == one]) for one in passes], default=0))
""",
    ),
    (
        "uneven_days",
        "",
        """
by_day: dict[int, list[int]] = {}
for round in shed.rounds:
    by_day.setdefault(round.day, []).append(round.mower.width)
return Measured(len([1 for widths in by_day.values() if max(widths) - min(widths) > 20]))
""",
        """
trips: list[tuple[int, int]] = []
days: list[int] = []
for round in shed.rounds:
    trips.append((round.day, round.mower.width))
    if round.day not in days:
        days.append(round.day)
uneven = 0
for day in days:
    widths = [width for other, width in trips if other == day]
    if max(widths) - min(widths) > 20:
        uneven += 1
return Measured(uneven)
""",
    ),
    (
        "same_order",
        "def _place(lawns: list[Lawn], wanted: Lawn) -> int | None:\n    found: int | None = None\n"
        "    for at, lawn in enumerate(lawns):\n        if lawn == wanted:\n            found = at\n    return found",
        """
turned = 0
for first, second in zip(shed.rounds, shed.rounds[1:], strict=False):
    place = {lawn: at for at, lawn in enumerate(first.lawns)}
    steps = [place[lawn] for lawn in second.lawns if lawn in place]
    turned += len([1 for one, other in zip(steps, steps[1:], strict=False) if other < one])
return Measured(turned)
""",
        """
turned = 0
for first, second in zip(shed.rounds, shed.rounds[1:], strict=False):
    lawns = list(first.lawns)
    steps: list[int] = []
    for lawn in second.lawns:
        at = _place(lawns, lawn)
        if at is not None:
            steps.append(at)
    turned += len([1 for one, other in zip(steps, steps[1:], strict=False) if other < one])
return Measured(turned)
""",
    ),
    (
        "same_slot",
        "def _add(rounds: Links[Round], slots: dict[tuple[int, bool], int]) -> None:\n    for round in rounds:\n"
        "        slot = (round.day, round.early)\n        slots[slot] = slots.get(slot, 0) + 1\n\n\n"
        "def _slots(rounds: Links[Round]) -> list[tuple[int, bool]]:\n"
        "    return [(round.day, round.early) for round in rounds]",
        """
slots: dict[tuple[int, bool], int] = {}
_add(shed.rounds, slots)
_add(shed.lent, slots)
return Measured(max(slots.values(), default=0))
""",
        """
slots = _slots(shed.rounds) + _slots(shed.lent)
most = 0
for day, early in slots:
    same = 0
    for other, other_early in slots:
        if other == day and other_early == early:
            same += 1
    most = max(most, same)
return Measured(most)
""",
    ),
    (
        "not_back",
        "",
        """
out: dict[Mower, bool] = {}
for round in shed.rounds:
    out[round.mower] = round.leaves
return Measured(len([1 for gone in out.values() if gone]))
""",
        """
gone: list[Mower] = []
for round in shed.rounds:
    mower = round.mower
    gone = [one for one in gone if one != mower]
    if round.leaves:
        gone.append(mower)
return Measured(len(gone))
""",
    ),
]
#: What a stop is called in plain Python, and in the report on a module.
STOPS = {
    "KeyError": "key missing from table",
    "changed size during iteration": "a dict got a new key while a loop went through it",
    "ValueError": "the list is empty",
}


def _map(dice: random.Random, unknown: bool) -> dict[str, Any]:
    """One shed with its rounds, in any order of rows and links."""
    mowers: list[dict[str, Any]] = [
        {"id": f"M{n}", "number": n, "width": dice.randrange(30, 70), "blade": dice.choice(["reel", "rotary", "robot"])}
        for n in range(4)
    ]
    rounds: list[dict[str, Any]] = [
        {
            "id": f"R{n}",
            "mower": f"M{dice.randrange(4)}",
            "day": dice.randrange(4),
            "early": dice.random() < 0.5,
            "leaves": dice.random() < 0.6,
            "lawns": [f"L{dice.randrange(5)}" for _ in range(dice.randrange(5))],
        }
        for n in range(dice.randrange(7))
    ]
    if unknown:
        for row in mowers:
            if dice.random() < 0.4:
                row["blade"] = None
            if dice.random() < 0.3:
                del row["width"]
        for row in rounds:
            if dice.random() < 0.3:
                del row[dice.choice(["day", "early", "mower", "lawns"])]
    names = [row["id"] for row in rounds]
    dice.shuffle(names)
    cut = dice.randrange(len(names) + 1)
    rows: dict[str, Any] = {
        "lawn": [{"id": f"L{n}", "number": n} for n in range(5)],
        "mower": mowers,
        "round": rounds,
        "shed": [{"id": "S", "number": 2, "rounds": names[:cut] + names[:1], "lent": names[cut:]}],
    }
    for table in rows.values():
        dice.shuffle(table)
    return {"crs": "OGC:CRS84", **rows}


#: What a loop over the keys would give instead shows only with the values.
VIEWS = ["", ".keys()", ".values()", ".values()"]


class _Author:
    """Writes the lines of a rule that fills five dicts.

    `a` and `b` hold whole numbers, `m` counts mowers, `t` has pairs as keys, `c` blades, and `g` holds lists.
    `v` is a dict or a view of one, and `w` is a list of these. `s` is a table of the file or a dict. `mixed` says that
    a name gets two types, or that something writes to what could be a table of the file.
    """

    def __init__(self, dice: random.Random) -> None:
        self.dice = dice
        self.view = dice.choice(VIEWS)
        self.mixed = False
        #: Whether `s` begins as a table, and so stays read-only.
        self.fixed = dice.random() < 0.8

    def swap(self) -> str:
        """Another table or dict for `s`, or what reads it. Seldom something that writes to it."""
        one, k, n = self.dice.choice("ab"), self.number(1), self.number(1)
        if self.dice.random() < 0.08:
            self.mixed |= self.fixed
            return self.dice.choice([f"s[{k}] = {n} % 97", f"total = _mix(total, _grow(s, {k}))", "s[r.day] = 1"])
        new = self.dice.choice(["SMALL", "LARGE", "LARGE", one, f"{{k: n + 1 for k, n in {one}.items()}}", "{2: 8}"])
        other = self.dice.choice(["SMALL", "LARGE", one])
        line = self.dice.choice(
            [
                f"s = {new}",
                f"s = {new} if {k} % 2 == 0 else {other}",
                f"if {k} % 2 == 0:\n    s = {new}",
                f"for s in [{new}, {other}]:\n    total = _mix(total, _read(s))",
                f"s, total = {new}, _mix(total, {n})",
                "total = _mix(total, _read(s))",
                f"for k, n in s.items():\n    total = _mix(total, k + n * {n})",
                f"for k in s:\n    total = _mix(total, _grow({one}, k))",
                f"total = _mix(total, s.get({k}, {n}))",
            ]
        )
        self.mixed |= not self.fixed and ("SMALL" in line or "LARGE" in line)
        return line

    def seen(self) -> str:
        """A new value for `v` or in `w`, mostly with the type that they have."""
        one = self.dice.choice("ab")
        view = self.view
        if not self.mixed and self.dice.random() < 0.25:
            # Once in a rule, since the compiler stops at the first mistake that it sees.
            view = self.dice.choice(VIEWS)
            self.mixed = view != self.view
        new = self.dice.choice(
            [
                one,
                f"{{k: n + 1 for k, n in {one}.items()}}",
                f"{{n: k for k, n in {one}.items() if n > 1}}",
                "{5: 40, 1: 30}",
            ]
        )
        return new + view

    def number(self, deep: int = 0) -> str:
        """A whole number. It can fill a dict, stop or need what is not known."""
        pick = self.dice.random()
        one = self.dice.choice("ab")
        if deep > 1 or pick < 0.45:
            return self.dice.choice(["r.day", "r.day", "r.mower.number", "len(r.lawns)", "total % 5", "2", "7"])
        inner = self.number(deep + 1)
        return self.dice.choice(
            [
                f"{one}.get({inner}, {self.number(deep + 1)})",
                f"{one}.setdefault({inner}, {self.number(deep + 1)})",
                f"_grow({one}, {inner})",
                f"(1 if {inner} in {one} else 2)",
                f"len({one})",
                f"max({one}, default={inner})",
                f"max({one}.values(), default={inner})",
                f"sum({one}.values())",
                f"m.get(r.mower, {inner})",
                f"len(g.get({inner}, [1]))",
                "r.mower.width",
                f"{one}[{inner}]" if self.dice.random() < 0.3 else f"{one}.get({inner}, 3)",
            ]
        )

    def line(self, deep: int = 0) -> str:
        """A statement inside of a loop over rounds."""
        one, other = self.dice.choice("ab"), self.dice.choice("ab")
        n, k = self.number(), self.number()
        if deep < 2 and self.dice.random() < 0.25:
            body = indent("\n".join(self.line(deep + 1) for _ in range(self.dice.randint(1, 2))), "    ")
            head = self.dice.choice(
                [
                    f"if {k} % 2 == 0:",
                    f"for k in list({one}):",
                    f"for k in {one}:\n    if {one}.get(k, 0) > 4:\n        break",
                    f"for k, n in {one}.items():\n    total = _mix(total, k * n)",
                    f"for at, n in enumerate({one}.values()):\n    total = _mix(total, at + n)",
                    f"for k, n in zip({one}, {other}.values(), strict=False):\n    total = _mix(total, k + n)",
                ]
            )
            return f"{head}\n{body}"
        if self.dice.random() < 0.15:
            return self.swap()
        if self.dice.random() < 0.3:
            line = self.dice.choice(
                [
                    "v = NEW",
                    f"v = NEW if {k} % 2 == 0 else NEW",
                    "w.append(NEW)",
                    "w[0] = NEW",
                    "w = [NEW, NEW]",
                    f"total = _mix(total, sum(v) + len(v) + (1 if {k} in v else 0))",
                    "total = _mix(total, max(w[-1], default=3))",
                    f"for k in v:\n    total = _mix(total, k + {n})",
                ]
            )
            # Only what stands there can mix the types.
            return re.sub("NEW", lambda _: self.seen(), line)
        return self.dice.choice(
            [
                f"{one}[{k}] = {n} % 97",
                f"{one}[{k}] = {one}.get({k}, 0) + 1",
                f"{one}[{k}] += {n} % 97",
                f"if {one}.get(r.day) is not None:\n    {one}[r.day] += {n} % 97",
                f"_grow({one}, {k})",
                f"total = _mix(total, {n})",
                f"{one} = {other}",
                f"{one} = {{}}",
                f"{one} = {{k: n for k, n in {other}.items() if n > 2}}",
                f"{one} = {{k % 3: n for k, n in {other}.items()}}",
                f"total = _mix(total, sum([_grow({one}, k) for k in {other}]))",
                f"total = _mix(total, max((_grow({one}, k) for k in {other}), default=_grow({other}, {k})))",
                f"total = _mix(total, 1 if any(_grow({one}, k) > 2 for k in {other}) else 0)",
                "m[r.mower] = m.get(r.mower, 0) + 1",
                f"m.setdefault(r.mower, {n} % 97)",
                f"t[{k}, r.early] = t.get(({k}, True), 1) + 1",
                f"t[1, r.early] = {n} % 97",
                "if r.mower.blade is not None:\n    c[r.mower.blade] = c.get(r.mower.blade, 0) + 1",
                'c["reel"] += 2',
                f"g.setdefault({k}, []).append({n} % 97)",
                f"if {k} not in g:\n    g[2] = []\nelse:\n    g[2] = list({one})",
                f"h.setdefault(r.early, {{}})[{k}] = {n} % 97",
                f"h[r.early] = {one}",
            ]
        )

    def rule(self) -> str:
        """Fill, and then mix every entry of every dict into one number, in order."""
        lines = "\n".join(self.line() for _ in range(self.dice.randint(2, 6)))
        return f"""total = 0
a: dict[int, int] = {{}}
b: dict[int, int] = {{9: 1, 3: 2}}
m: dict[Mower, int] = {{}}
t: dict[tuple[int, bool], int] = {{}}
c: dict[Literal["reel", "rotary", "robot"], int] = {{"reel": 0}}
g: dict[int, list[int]] = {{}}
h: dict[bool, dict[int, int]] = {{}}
v = b{self.view}
w = [b{self.view}]
s = {"SMALL" if self.fixed else "b"}
for r in shed.rounds:
{indent(lines, "    ")}
for mower, n in m.items():
    total = _mix(total, mower.number * 100 + n)
for (day, early), n in t.items():
    total = _mix(total, day * 1000 + n * 2 + (1 if early else 0))
for blade, n in c.items():
    total = _mix(total, n * 3 + (1 if blade == "reel" else 2 if blade == "robot" else 0))
for day, all in g.items():
    total = _mix(total, day)
    for n in all:
        total = _mix(total, n)
for early, inner in h.items():
    total = _mix(_mix(total, 1 if early else 0), _read(inner))
w.append(v)
for seen in w:
    for n in seen:
        total = _mix(total, n)
return Measured(_mix(_mix(_mix(_mix(total, _read(a)), _read(b)), _read(s)), _read(SMALL) + _read(LARGE)))"""


RANDOM_TOP = """SMALL = {1: 9, 4: 3}
LARGE: dict[int, int] = {3: 20, 1: 30, 8: 5}


def _grow(one: dict[int, int], key: int) -> int:
    one[key % 11] = one.get(key % 11, 0) + 1
    return one[key % 11]


def _read(one: Mapping[int, int]) -> int:
    total = len(one)
    for key, value in one.items():
        total = _mix(_mix(total, key), value)
    return total"""


def _project(folder: str, rules: list[tuple[str, str]]) -> Use:
    """Write these rules, each as helpers and lines, and load them in Python."""
    home = Path(folder, "rules")
    home.mkdir(parents=True)
    Path(folder, "schema.toml").write_text(SCHEMA)
    for at, (top, body) in enumerate(rules):
        text = RULE.format(folder=folder, id=f"shed.n{at}", top=top, body=indent(body.strip(), "    "))
        (home / f"n{at}.py").write_text(text)
        (home / f"n{at}.toml").write_text('severity = "warning"\nwhy = "A test."\nmost = -1\n')
    return Use(Path(folder))


def _build(use: Use, tmp: Path, mixed: Sequence[str] = ()) -> list[tuple[str, bytes, str | None, str]]:
    """Compile each rule. Only those in `mixed` can be refused, and then they are left out."""
    modules = []
    for one in use.rules:
        said, out = tmp / "said.json", tmp / "rule.wasm"
        said.write_text(one.said(use.schema))
        flags = ["--kinds", use.schema.module.__name__, str(one.file), str(said), str(out)]
        if core.command("compile", flags):
            assert one.rule.id in mixed, one.file.read_text()
            continue
        modules.append((one.file.with_suffix(".wasm").name, out.read_bytes(), one.source, ""))
    return modules


def _in_python(use: Use, on: Map, only: Container[str] | None = None) -> dict[str, object]:
    """What each rule says: a number, a gap or the kind of a stop."""
    answers: dict[str, object] = {}
    for one in use.rules:
        if only is not None and one.rule.id not in only:
            continue
        on.use()
        with closing(Judge(use.schema, one)) as judge:
            try:
                out = judge.all()
            except SchemaError as error:
                known = [name for name in STOPS if name in str(error)]
                assert len(known) == 1, error
                answers[one.rule.id] = known[0]
                continue
        answers[one.rule.id] = _answer(out.findings, out.gaps)
    return answers


def _answer(findings: list[Any], gaps: list[Any]) -> object:
    [one] = [*findings, *gaps]
    return one["measured"] if findings else (one["reason"], one.get("about"))


def _compiled(on: Map, modules: list[tuple[str, bytes, str | None, str]]) -> dict[str, object]:
    on.use()
    report = json.loads(core.Kept.capture(on.schema.layout, "", "", True, modules, None).output(False)[1])
    answers: dict[str, object] = {}
    for stop in report["stopped"]:
        [answers[stop["rule"]]] = [name for name, text in STOPS.items() if text in stop["why"]] or [stop["why"]]
    for id in {one["rule"] for one in report["findings"] + report["gaps"]}:
        answers[id] = _answer(*([one for one in report[part] if one["rule"] == id] for part in ("findings", "gaps")))
    return answers


def test_five_rules_say_the_same_without_a_dict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    use = _project("yard_five", [(top, body) for _, top, *both in FIVE for body in both])
    modules = _build(use, tmp_path)
    seen: dict[str, set[object]] = {name: set() for name, *_ in FIVE}
    dice = random.Random(7)
    for number in range(24):
        rows = _map(dice, unknown=number % 2 == 1)
        again = {name: dice.sample(rows[name], len(rows[name])) for name in ("lawn", "mower", "round")}
        answers = []
        for each in (rows, {**rows, **again}):
            with closing(Map.of_rows(use.schema, each)) as on:
                python = _in_python(use, on)
                assert python == _compiled(on, modules), each
                answers.append(python)
        assert answers[0] == answers[1], "the order of the rows must not matter"
        for at, (name, *_) in enumerate(FIVE):
            one, other = answers[0][f"shed.n{2 * at}"], answers[0][f"shed.n{2 * at + 1}"]
            assert one == other, (name, rows)
            seen[name].add(one)
    assert all(len(found) > 1 for found in seen.values()), seen


#: Each is read through a name that can hold a table of the file or a dict of the rule.
TABLES = """SMALL = {1: 9}
LARGE: dict[int, int] = {1: 20, 2: 30}


def _pick(big: bool) -> Mapping[int, int]:
    return LARGE if big else SMALL


def _add(one: dict[int, int], key: int) -> int:
    one[key] = one.get(key, 0) + 50
    return one[key]


def _sum(one: Mapping[int, int] = SMALL, big: bool = False) -> int:
    if big:
        one = LARGE
    return sum(one.values()) * 10 + len(one)


def _many(all: list[Mapping[int, int]] | None) -> int:
    return 0 if all is None else sum([sum(one.values()) for one in all])"""
READS = [
    "sizes = SMALL\nif BIG:\n    sizes = LARGE\nreturn Measured(sizes[1])",
    "sizes = SMALL\nif BIG:\n    sizes = {1: 4}\nreturn Measured(sizes[1] * 100 + SMALL[1])",
    """total = 0
sizes = SMALL
for r in shed.rounds:
    total = _mix(total, sum(sizes.values()))
    sizes = LARGE if r.early else SMALL
    for k in sizes:
        total = _mix(total, k)
return Measured(total)""",
    "one, two = SMALL, LARGE\nfor r in shed.rounds:\n    one, two = two, one\nreturn Measured(one[1] * 100 + two[1])",
    "seen = SMALL.values()\nif BIG:\n    seen = LARGE.values()\nreturn Measured(sum(seen))",
    "mine = {5: 6}\nsizes = SMALL\nif BIG:\n    sizes = mine\nn = _add(mine, 5)\nreturn Measured(_mix(n, _sum(sizes)))",
    "mine = {5: 6}\nsizes = SMALL\nif BIG:\n    sizes = mine\nfor k in sizes:\n    _add(mine, k + 1)\nreturn Measured(1)",
    "sizes = _pick(BIG)\nif shed.rounds:\n    sizes = {k: n + 1 for k, n in sizes.items()}\nreturn Measured(_sum(sizes))",
    "return Measured(_sum() * 1000000 + _sum(LARGE) * 1000 + _sum(big=BIG))",
    "return Measured(_many([{1: 2}, SMALL]) + _many([{3: 4}] if BIG else None))",
]
#: Each would put the 7 into a table of the file, at least if `BIG`.
WRITES = [
    "sizes = SMALL\nif not BIG:\n    sizes = {1: 4}\nsizes[1] = 7\nreturn Measured(1)",
    "sizes = {1: 4}\nif BIG:\n    sizes = SMALL\nsizes[1] = 7\nreturn Measured(1)",
    "if BIG:\n    sizes = SMALL\nelse:\n    sizes = {1: 4}\nsizes[1] = 7\nreturn Measured(1)",
    "sizes = {1: 4} if not BIG else SMALL\nsizes[1] = 7\nreturn Measured(1)",
    "sizes = {1: 4}\nfor r in shed.rounds:\n    sizes[1] = 7\n    sizes = SMALL\nreturn Measured(1)",
    "sizes = {1: 4}\nfor sizes in [sizes, SMALL]:\n    sizes[1] = 7\nreturn Measured(1)",
    "sizes = {1: 4}\nif BIG:\n    sizes = SMALL\nreturn Measured(_add(sizes, 1))",
    "sizes = _pick(BIG)\nreturn Measured(_add(sizes, 1))",
]


def test_a_name_goes_from_one_table_to_another(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    bodies = [body.replace("BIG", "len(shed.rounds) > 1") for body in READS + WRITES]
    use = _project("yard_tables", [(TABLES, body) for body in bodies])
    writes = [f"shed.n{at}" for at in range(len(READS), len(bodies))]
    modules = _build(use, tmp_path, writes)
    assert sorted(name for name, *_ in modules) == sorted(f"n{at}.wasm" for at in range(len(READS)))
    seen: dict[str, set[object]] = {f"shed.n{at}": set() for at in range(len(READS))}
    dice = random.Random(5)
    for number in range(16):
        rows = _map(dice, unknown=number % 2 == 1)
        with closing(Map.of_rows(use.schema, rows)) as on:
            python, guest = _in_python(use, on, set(seen)), _compiled(on, modules)
        assert python == guest, rows
        for id, answer in python.items():
            seen[id].add(answer)
    # Each name has held the one and the other.
    assert all(len(found) > 1 for found in seen.values()), seen


@pytest.mark.parametrize("seed", range(4))
def test_random_rules_agree_with_python(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, seed: int) -> None:
    monkeypatch.chdir(tmp_path)
    dice = random.Random(seed)
    authors = [_Author(dice) for _ in range(120)]
    use = _project(f"yard_random_{seed}", [(RANDOM_TOP, author.rule()) for author in authors])
    mixed = [f"shed.n{at}" for at, author in enumerate(authors) if author.mixed]
    modules = _build(use, tmp_path, mixed)
    names = {name for name, *_ in modules}
    # A mixed rule that compiles still has to agree.
    built = [one.rule.id for one in use.rules if one.file.with_suffix(".wasm").name in names]
    assert len(mixed) > 5 and len(built) > 60, (mixed, built)
    kinds: Counter[str] = Counter()
    for number in range(10):
        rows = _map(dice, unknown=number % 2 == 1)
        with closing(Map.of_rows(use.schema, rows)) as on:
            python, guest = _in_python(use, on), _compiled(on, modules)
        for id in built:
            assert python[id] == guest[id], f"{use.rule(id).file.read_text()}\n{json.dumps(rows)}"
            kinds[answer if isinstance(answer := python[id], str) else type(answer).__name__] += 1
    # A test in which nothing stops or lacks a value would not show that those agree.
    assert kinds["int"] > 100, kinds
    assert min(kinds[name] for name in ("tuple", "KeyError", "changed size during iteration")) > 4, kinds

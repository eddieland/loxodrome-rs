"""A unit on a recorded number means that unit times the number, on every host."""

import json
import math
import struct
import subprocess
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import SchemaError, core
from loxodrome.rules.load import Use
from loxodrome.rules.quantities import _BUILTINS
from loxodrome.rules.run import Map

from tests.test_plain_build import SCHEMA as PARK
from tests.test_plain_build import compile_rule
from tests.test_plain_park import build, compiled, interpreted
from tests.test_units_build import both
from tests.test_units_ratios import grade

SCHEMA = """name = "park"
version = 1
crs = "OGC:CRS84"

[kind.Ramp]
about = "An invented ramp in a park."
[kind.Ramp.size]
holds = "number"
about = "A recorded number, in the unit that a rule gives it."
[kind.Ramp.steps]
holds = "whole number"
about = "A recorded count."
"""

RULE = '''from loxodrome.rules import AtMost, Example, {kind}, Result, check, draw, fails, limit, rule{names}
from {folder}.kinds import Ramp


@rule("ramp.{name}", version=1, severity="error")
def ramp_size(ramp: Ramp, max_{word}: AtMost[{kind}] = limit({five}, exact=True, why="Gentle")) -> Result:
    """Keep every digit of the survey."""
    return check({reading} <= max_{word})


EXAMPLES = [
    Example("at the limit", [draw(Ramp, "R", size=5.0, steps=5)]),
    Example("over it", [draw(Ramp, "R", size=5.5, steps=6)], fails("R", {over})),
]
'''

# Both sides of the old rounding step of every unit, and the numbers of the finding.
NEAR = [5 + sign * part for part in (4e-1, 4e-2, 6e-2, 5e-3, 4e-4, 6e-4, 4e-7, 4e-10) for sign in (-1, 1)]
NEAR += [math.nextafter(5, 0), 5.0, math.nextafter(5, 9), -5.04, 0.0, 0.29, 1.001, 1.1, 3.0004, 4.35, 10.004]

PAGE = """
import {readFileSync} from "node:fs";
import {loadCore} from "./page/core.mjs";
import {Rule, openMap, report} from "./page/rules.mjs";
const core = await loadCore(readFileSync("page/engine.wasm"));
const {layout, rows, files} = JSON.parse(readFileSync(0, "utf8"));
openMap(core, layout, rows);
const rules = files.map(file => new Rule(core, layout, readFileSync(file)));
console.log(JSON.stringify(report(core, rules, "", [], { recordPasses: true })));
"""
UNITS = [(kind, unit, factor) for kind in _BUILTINS for unit, factor in kind.units.items()]


def _held(count: float, factor: float) -> float:
    """The nearest double to unit(1) * number, worked out apart from the code under test."""
    near = float(round(count * factor))
    return near if near / factor == count else count * factor


def judged(tmp_path: Path, folder: Path, sizes: list[float]) -> list[dict[str, Any]]:
    """What ordinary Python, the native host and the page say of each recorded number."""
    root = Path(__file__).parent.parent
    use = Use(folder)
    modules = build(use, tmp_path)
    ramps = [dict(id=f"R{i}", size=size, steps=i) for i, size in enumerate(sizes)]
    rows = json.dumps({"crs": "OGC:CRS84", "ramp": ramps})
    with closing(Map.of_rows(use.schema, rows)) as on:
        reports = [json.loads(interpreted(use, rows, "")), json.loads(compiled(on, "", modules))]
    if (root / "page/engine.wasm").exists():
        files = []
        for name, wasm, _, _ in modules:
            (tmp_path / name).write_bytes(wasm)
            files.append(str(tmp_path / name))
        inputs = json.dumps(dict(layout=use.schema.layout, rows=rows, files=files))
        run = ["node", "--input-type=module", "-e", PAGE]
        reports.append(json.loads(subprocess.check_output(run, input=inputs, text=True, cwd=root)))
    return reports


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    folder = Path(f"held_{tmp_path.name}")
    (folder / "rules").mkdir(parents=True)
    (folder / "schema.toml").write_text(SCHEMA)
    return folder


def test_constructors_keep_a_recorded_number(tmp_path: Path, folder: Path) -> None:
    factors = {}
    for kind, unit, factor in UNITS:
        word, of = unit.replace("/", "_per_"), kind.__name__
        ways = {"pair": f'{of}(ramp.size, "{unit}")', "steps": f'{of}(ramp.steps, "{unit}")'}
        if unit not in {"in", "ft"}:  # no words of their own
            ways |= {"call": f"{word}(ramp.size)", "times": f"ramp.size * {word}", "product": f"{word}(1) * ramp.size"}
        for way, reading in ways.items():
            name = f"{word}_{way}"
            five, over = (f'{of}({n}, "{unit}")' for n in (5, 6 if way == "steps" else 5.5))
            if factor == 1 and way != "steps":
                over = f"{of}(11, '{unit}') / 2"
            names = f", {word}" if way in {"call", "times", "product"} else ""
            source = RULE.format(
                folder=folder, name=name, kind=of, word=word, names=names, five=five, over=over, reading=reading
            )
            (folder / f"rules/{name}.py").write_text(source)
            factors[f"ramp.{name}"] = factor, way
    failed, passed = {}, set()
    for rule, (factor, way) in factors.items():
        for i, size in enumerate(NEAR):
            count = float(i) if way == "steps" else size
            if count > 5:
                base = count * factor if way == "product" else _held(count, factor)
                failed[f"{rule}/R{i}"] = struct.pack(">d", base / factor)  # a finding has the unit of its limit
            else:
                passed.add(f"{rule}/R{i}")
    for report in judged(tmp_path, folder, NEAR):
        assert {f["key"]: struct.pack(">d", f["measured"]) for f in report["findings"]} == failed
        assert set(report["passed"]) == passed


@pytest.mark.parametrize(
    ("kind", "word", "limit", "step", "below", "half"),
    [
        ("Slope", "pct", 5, 0.5, 5.2499, 5.25),
        ("Slope", "mm_per_m", 50, 5, 52.4999, 52.5),
        ("AreaSize", "m2", 10, 5, 12.4999, 12.5),
        ("Speed", "m_per_s", 3, 0.25, 3.1249, 3.125),
        ("Angle", "deg", 30, 15, 37.4999, 37.5),
        ("Duration", "s", 60, 10, 64.9999, 65),
        ("Length", "mm", 300, 0.5, 300.2499, 300.25),
    ],
)
def test_only_the_limit_rounds(
    tmp_path: Path, folder: Path, kind: str, word: str, limit: int, step: float, below: float, half: float
) -> None:
    source = RULE.format(
        folder=folder,
        name="step",
        kind=kind,
        word=word,
        names=f", {word}",
        five=f"{word}({limit})",
        over=f"{word}({2 * limit})",
        reading=f"{word}(ramp.size)",
    )
    source = source.replace("exact=True", f"round_to={word}({step})").replace("size=5.5", f"size={2 * limit}.0")
    (folder / "rules/step.py").write_text(source.replace("size=5.0", f"size={below}"))
    for report in judged(tmp_path, folder, [float(limit), below, half]):
        assert report["passed"] == ["ramp.step/R0", "ramp.step/R1"]
        assert [(f["key"], f["measured"]) for f in report["findings"]] == [("ramp.step/R2", limit + step)]


@pytest.mark.parametrize(
    ("written", "says"),
    [
        ("pct(5.04)", "pct cannot hold 5.04 exactly. The nearest number that it can hold is 5"),
        ("pct(5.06)", "pct cannot hold 5.06 exactly. The nearest number that it can hold is 5.1"),
        ("5.04 * pct", "pct cannot hold 5.04 exactly. The nearest number that it can hold is 5"),
        ("pct(-5.06)", "pct cannot hold -5.06 exactly. The nearest number that it can hold is -5.1"),
        ('Slope(50.4, "mm/m")', "mm/m cannot hold 50.4 exactly. The nearest number that it can hold is 50"),
        ("pct(FINE)", "pct cannot hold 5.04 exactly. The nearest number that it can hold is 5"),
        ("STEEP", "pct cannot hold 5.04 exactly. The nearest number that it can hold is 5"),
        ("slope(mm(1.0004), m(1))", "mm cannot hold 1.0004 exactly. The nearest number that it can hold is 1"),
    ],
)
def test_written_number_that_its_unit_cannot_hold(tmp_path: Path, written: str, says: str) -> None:
    helper = "FINE = 5.04\nSTEEP = pct(FINE)\n" if written in {"pct(FINE)", "STEEP"} else ""
    with pytest.raises(SchemaError) as refused:
        compile_rule(tmp_path, grade("", written, helper))
    assert says in str(refused.value)


@pytest.mark.parametrize(
    "written", ["mm_per_m(50.4)", "pct(0.1)", "pct(2.3) + pct(-0.7)", "slope(mm(0.001), m(1.001))"]
)
def test_written_number_that_its_unit_holds(tmp_path: Path, written: str) -> None:
    compile_rule(tmp_path, grade("", written))


def test_reach_refuses_too(tmp_path: Path) -> None:
    source = grade("", "mm_per_m(0)").replace("version=1", "version=1, reach=m(0.0000014)")
    with pytest.raises(
        SchemaError, match="m cannot hold 0.0000014 exactly. The nearest number that it can hold is 0.000001"
    ):
        compile_rule(tmp_path, source)


def test_constant_turn_may_be_worked_out(tmp_path: Path) -> None:
    """`K = deg(360 / 7)` is the same constant as `N = 360 / 7` and `deg(N)`, with all its digits."""
    ways = [("K = deg(360 / 7)\n", "K"), ("N = 360 / 7\n", "deg(N)"), ("K = deg(360) / 7\n", "K")]
    for helper, turn in ways:
        body = f"    turned = abs({turn} - mdeg(1) * (360000 / 7)) < mdeg(1) / 1000000"
        source = "from loxodrome.rules import mdeg\n" + grade(body, "(pct(5) if turned else pct(60))", helper)
        both(tmp_path, source)


@pytest.mark.parametrize(
    ("body", "count", "says"),
    [
        ("    n = 7", "deg(360 / n)", "write a.turn_to(b). To scale a known amount, write deg(360) / n."),
        ("    n = 7", 'Angle(360 / n, "deg")', 'To scale a known amount, write Angle(360, "deg") / n.'),
        ("    n = 7", "deg(5 * n)", "To scale a known amount, write deg(5) * n."),
        ("", "deg(360 / 7)", "To scale a known amount, write deg(360) / 7."),
        ("    n = 7", "m_per_s(n * 0.5)", "To scale a known amount, write m_per_s(0.5) * n."),
    ],
)
def test_refusal_shows_how_to_scale(tmp_path: Path, body: str, count: str, says: str) -> None:
    source = "from loxodrome.rules import Angle\n" + grade(f"{body}\n    x = {count}", "pct(5)")
    with pytest.raises(SchemaError) as refused:
        compile_rule(tmp_path, source)
    assert says in str(refused.value)


def test_refusal_of_a_ratio_shows_no_scaling(tmp_path: Path) -> None:
    with pytest.raises(SchemaError) as refused:
        compile_rule(tmp_path, grade("", "pct(mm(60) / m(1))"))
    assert "To scale" not in str(refused.value)


def test_new_units_belong_to_format_four(tmp_path: Path) -> None:
    """0.1.1 stops at the header. Under an older header no host takes such a rule either."""
    source = grade("", "slope(mm(60), m(1))").replace("round_to=mm_per_m(1)", "exact=True")
    _, wasm = compile_rule(tmp_path, source)
    assert wasm.count(b'{"format":4,') == 1
    older = wasm.replace(b'{"format":4,', b'{"format":3,')
    with pytest.raises(ValueError, match="Slope is a new kind of unit and needs rule format 4"):
        core.WatchRule(PARK.layout, older, [], 1)


FIRST = '''from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, meters, mm, rule
from {folder}.kinds import Ramp


def made(count: float) -> Length:
    return {made}


@rule(
    "ramp.first",
    version=1,
    limit=AtMost("max_mm", Length, value={five}, exact=True, why="Gentle"),
    severity="error",
)
def ramp_first(ramp: Ramp) -> Measured:
    """In the words of 0.1.1, through a local and a helper."""
    size = ramp.size
    return Measured(made(size))


EXAMPLES = [Example("Over", [draw(Ramp, "A", size=6.0)], fails("A", {over}))]
'''


@pytest.mark.parametrize("made, scale", [("mm({})", 1e3), ("meters({})", 1e6), ('Length({}, "ft")', 304_800)])
def test_first_constructors_round_only_in_format_three(tmp_path: Path, folder: Path, made: str, scale: float) -> None:
    """0.1.1 rounded a recorded number. A module declared for it still does, and a new build is exact."""
    five = f"{5 * scale / 1e3:g}"
    source = FIRST.format(folder=folder, made=made.format("count"), five=five, over=made.format("6"))
    file = folder / "rules/ramp_first.py"
    file.write_text(source)
    sizes = [5 + sign * part / scale for part in (0.4, 0.6) for sign in (-1, 1)]
    for report in judged(tmp_path, folder, sizes):
        assert [f["key"] for f in report["findings"]] == ["ramp.first/R1", "ramp.first/R3"]

    use = Use(folder)
    said, wasm = json.loads(use.rules[0].said(use.schema)), tmp_path / "three.wasm"
    said["format"] = 3
    (tmp_path / "three.json").write_text(json.dumps(said))
    kinds = ["--kinds", use.schema.module.__name__]
    assert core.command("compile", [*kinds, str(file), str(tmp_path / "three.json"), str(wasm)]) == 0
    assert wasm.read_bytes().count(b'{"format":3,') == 1
    ramps = [dict(id=f"R{i}", size=size) for i, size in enumerate(sizes)]
    with closing(Map.of_rows(use.schema, json.dumps({"crs": "OGC:CRS84", "ramp": ramps}))) as on:
        report = json.loads(compiled(on, "", [("ramp_first.wasm", wasm.read_bytes(), "", "")]))
    assert [f["key"] for f in report["findings"]] == ["ramp.first/R3"]


def test_usual_limit_rounds_a_first_constructor_once(tmp_path: Path, folder: Path) -> None:
    """0.1.1 took 5.4996 mm to 5.5 mm and then to 6, so this finding is a pass now."""
    source = FIRST.format(folder=folder, made="mm(count)", five=5, over="mm(6)").replace(", exact=True", "")
    (folder / "rules/ramp_first.py").write_text(source)
    for report in judged(tmp_path, folder, [5.4996, 5.5]):
        assert report["passed"] == ["ramp.first/R0"]
        assert [(f["key"], f["measured"]) for f in report["findings"]] == [("ramp.first/R1", 6)]

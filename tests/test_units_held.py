"""A unit on a recorded number means that unit times the number, on every host."""

import json
import math
import struct
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import Length, SchemaError, core
from loxodrome.rules.load import Use
from loxodrome.rules.quantities import _BUILTINS
from loxodrome.rules.run import Judge, Map

from tests.test_plain_build import SCHEMA as PARK
from tests.test_plain_build import compile_rule
from tests.test_plain_park import build, compiled, interpreted
from tests.test_python_subset import _lox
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


OLD = '''from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, meters, mm{names}, rule
from {folder}.kinds import {kinds}
{helper}

@rule("ramp.{name}", version=1, severity="error", limit=AtMost("max_mm", {of}, value={five}{exact}, why="Gentle"))
def ramp_size(ramp: Ramp) -> Measured:
    """In the style of 0.1.1."""
    return Measured({reading})


EXAMPLES = [Example("Over", [draw(Ramp, "A", size=7.0)], fails("A", {over}))]
'''


def old(
    folder: Path, name: str, reading: str, exact: bool = True, five: str = "5", over: str = "mm(7)", **more: str
) -> str:
    """The source of a rule that 0.1.1 took too."""
    words = dict(names="", kinds="Ramp", helper="", of="Length") | more
    choice = ", exact=True" if exact else ""
    return OLD.format(folder=folder, name=name, reading=reading, exact=choice, five=five, over=over, **words)


def new(folder: Path, name: str, reading: str, word: str = "mm", over: str = "", more: str = "") -> str:
    """The same with its limit in the signature."""
    source = RULE.format(
        folder=folder,
        name=name,
        kind="Length",
        word=word,
        names=f", {word}",
        five=f"{word}(5)",
        over=over or reading.replace("ramp.size", "5.5"),
        reading=reading,
    )
    return source.replace("\n\n\n@rule", f"\n{more}\n\n@rule", 1)


def test_an_old_rule_keeps_the_verdicts_of_its_release(tmp_path: Path, folder: Path) -> None:
    """What the released 0.1.1 said of these sources, also where it rounded twice (5.4996, 5.5, 6)."""
    for name, reading, exact in [
        ("exact", "mm(ramp.size)", True),
        ("scaled", "mm(ramp.size * 1.0)", True),
        ("usual", "mm(ramp.size)", False),
    ]:
        (folder / f"rules/{name}.py").write_text(old(folder, name, reading, exact))
    (folder / "rules/new.py").write_text(new(folder, "new", "mm(ramp.size)"))
    sizes = [5.0004, 5.0006, 5.4996, 5.4994, 5.0]
    once = {"R1": 5.001, "R2": 5.5, "R3": 5.499}
    failed = {f"ramp.{name}/{key}": size for name in ("exact", "scaled") for key, size in once.items()}
    failed["ramp.usual/R2"] = 6
    failed |= {f"ramp.new/R{i}": size for i, size in enumerate(sizes[:4])}
    for report in judged(tmp_path, folder, sizes):
        assert {f["key"]: f["measured"] for f in report["findings"]} == failed
        assert len(report["passed"]) == 4 * len(sizes) - len(failed)


FIRST = [("mm({})", 1e3), ("meters({})", 1e6), *((f'Length({{}}, "{unit}")', n) for unit, n in Length.units.items())]
FIRST += [('Weight({}, "g")', 1), ('Weight({}, "kg")', 1e3)]


def test_the_style_of_a_rule_decides_whether_a_first_constructor_rounds(tmp_path: Path, folder: Path) -> None:
    """Each constructor of 0.1.1, just beside its base unit and on both sides of an exact limit."""
    with (folder / "schema.toml").open("a") as schema:
        schema.write('\n[quantity.Weight]\nabout = "How heavy."\nunits = { g = 1, kg = 1000 }\n')
    sizes = [5.0]
    scales = {}
    for i, (made, scale) in enumerate(FIRST):
        five, reading = (made.format(n) for n in ("5", "ramp.size"))
        kinds = "Ramp, Weight" if "Weight" in made else "Ramp"
        side = f"(mm(6) if {reading} > {five} else mm(5) if {reading} == {five} else mm(4))"
        source = new(folder, f"new_{i}", side, over="mm(6)").replace("import Ramp", f"import {kinds}")
        source = source.replace("import AtMost, Example, Length,", "import AtMost, Example, Length, meters,")
        (folder / f"rules/new_{i}.py").write_text(source)
        (folder / f"rules/old_{i}.py").write_text(old(folder, f"old_{i}", side, over="mm(6)", kinds=kinds))
        scales[f"new_{i}"], scales[f"old_{i}"] = math.inf, scale
        sizes += [5 + sign * part / scale for part in (0.4, 0.6) for sign in (-1, 1)]
    over = {f"ramp.{name}/R{i}" for name, scale in scales.items() for i, n in enumerate(sizes) if n - 5 > 0.5 / scale}
    for report in judged(tmp_path, folder, sizes):
        assert {finding["key"] for finding in report["findings"]} == over


def test_a_helper_follows_the_rule_that_calls_it(tmp_path: Path, folder: Path) -> None:
    (folder / "shared.py").write_text(
        """from loxodrome.rules import Length, mm

HALF = mm(5 / 2)


def made(count: float, more: Length = mm(0)) -> Length:
    size = mm(count)
    return size + more + HALF - mm(2.5)
"""
    )
    helper = f"from {folder}.shared import made\n"
    # Read in both orders: the module of the helper is there only once.
    for name in ("a_old", "c_old"):
        (folder / f"rules/{name}.py").write_text(old(folder, name, "made(ramp.size)", helper=helper))
    for name in ("b_new", "d_new"):
        source = new(folder, name, "made(ramp.size)")
        (folder / f"rules/{name}.py").write_text(source.replace("\n\n\n@rule", f"\n{helper}\n\n@rule", 1))
    for report in judged(tmp_path, folder, [5.0004, 5.0006, 4.9996]):
        found = {f["key"]: f["measured"] for f in report["findings"]}
        assert found == {
            "ramp.a_old/R1": 5.001,
            "ramp.c_old/R1": 5.001,
            "ramp.b_new/R0": pytest.approx(5.0004, abs=1e-9),
            "ramp.b_new/R1": pytest.approx(5.0006, abs=1e-9),
            "ramp.d_new/R0": pytest.approx(5.0004, abs=1e-9),
            "ramp.d_new/R1": pytest.approx(5.0006, abs=1e-9),
        }


def test_only_the_first_constructors_round_in_an_old_rule(tmp_path: Path, folder: Path) -> None:
    """The kinds and operations that came later keep every digit in either style."""
    ways = {
        "pct": ("pct(ramp.size)", "Slope", "pct(5)"),
        "m2": ("m2(ramp.size)", "AreaSize", "m2(5)"),
        "speed": ("m_per_s(ramp.size)", "Speed", "m_per_s(5)"),
        "product": ("ramp.size * mm", "Length", "mm(5)"),
        "metres": ("m(ramp.size)", "Length", "m(5)"),
        # A new operation beside it changes nothing about mm.
        "beside": ("mm(ramp.size) * (mm(6) / mm(6))", "Length", "mm(5)"),
    }
    for name, (reading, of, five) in ways.items():
        names = ", m, m2, m_per_s, pct" + ("" if of == "Length" else f", {of}")
        side = f"mm(1 if {reading} > {five} else 0)"
        source = old(folder, name, side, five="0", over="mm(1)", names=names)
        (folder / f"rules/{name}.py").write_text(source)
    for report in judged(tmp_path, folder, [5.0000004, 5.0004]):
        keys = {f["key"] for f in report["findings"]}
        assert keys == {f"ramp.{name}/R{i}" for name in ways if name != "beside" for i in range(2)}


@pytest.mark.parametrize(
    ("made", "one"),
    [
        ("mm(10 / 7)", "mm(1) * the number"),
        ("meters(10 / 7)", "meters(1) * the number"),
        ('Length(COUNT, "ft")', 'Length(1, "ft") * the number'),
        ("mm(max(1, 2))", "mm(1) * the number"),
    ],
)
def test_a_shared_value_that_an_old_rule_rounds(tmp_path: Path, folder: Path, made: str, one: str) -> None:
    """Python works it out once for every rule, so the new style refuses it. The old one rounds."""
    imports = "from loxodrome.rules import Length, meters, mm\n\nCOUNT = 10 / 7\n"
    (folder / "shared.py").write_text(f"{imports}K = {made}\n\n\ndef size() -> Length:\n    return K\n")
    helper = f"from {folder}.shared import size\n"
    source = new(folder, "some", "size() * 0 + mm(ramp.size)", more=helper)
    default = f"from loxodrome.rules import meters\n\nCOUNT = 10 / 7\n\n\ndef size(k: Length = {made}) -> Length:\n    return k\n"
    for name, text in [
        ("shared", source),
        ("default", new(folder, "some", "size() * 0 + mm(ramp.size)", more=default)),
    ]:
        (folder / f"rules/{name}.py").write_text(text)
        with pytest.raises(SchemaError) as refused:
            Use(folder)
        assert "Rules that return Measured round this value and can share it" in str(refused.value)
        assert one in str(refused.value)
        (folder / f"rules/{name}.py").unlink()
    (folder / "rules/old.py").write_text(old(folder, "old", "size() * 0 + mm(ramp.size)", helper=helper))
    exact = "\n\ndef size() -> Length:\n    return mm(1) * (10 / 7)\n"
    (folder / "rules/some.py").write_text(source.replace(helper, exact))
    build(Use(folder), tmp_path)


def test_a_written_number_in_an_old_rule_still_builds(tmp_path: Path, folder: Path) -> None:
    (folder / "rules/some.py").write_text(old(folder, "some", "mm(ramp.size) + mm(1.0004) - mm(1)"))
    for report in judged(tmp_path, folder, [5.0004, 5.0006]):
        assert [f["key"] for f in report["findings"]] == ["ramp.some/R1"]


@pytest.mark.parametrize("default", [False, True])
@pytest.mark.parametrize(
    ("made", "fits"),
    [
        ("mm(10 / 7)", False),
        ("meters(1.0000004)", False),
        ('Length(1.0004, "mm")', False),
        ('Weight(10 / 7, "kg")', False),
        ("mm(10 / 4)", True),
        ("mm(1) * (10 / 7)", True),
    ],
)
def test_an_old_rule_reads_a_value_of_a_new_one(
    tmp_path: Path, folder: Path, made: str, fits: bool, default: bool
) -> None:
    """Python does not round it in the file of a new rule, and the compiler would for an old one."""
    kind = made.partition("(")[0] if "Weight" in made else "Length"
    value = f"\n\ndef size(k: {kind} = {made}) -> {kind}:\n    return k\n"
    if not default:
        value = f"\nK = {made}\n\n\ndef size() -> {kind}:\n    return K\n"
    with (folder / "schema.toml").open("a") as schema:
        schema.write('\n[quantity.Weight]\nabout = "How heavy."\nunits = { g = 1, kg = 1000 }\n')
    # Its own example stays exact.
    source = new(folder, "b_new", "mm(ramp.size)", over="mm(5.0004)").replace("size=5.5", "size=5.0004")
    source = source.replace("import Ramp", "import Ramp, Weight")
    source = source.replace("import AtMost, Example, Length,", "import AtMost, Example, Length, meters,")
    (folder / "rules/b_new.py").write_text(source + value)
    helper = f"from {folder}.rules.b_new import size\n"
    old_file = folder / "rules/a_old.py"
    old_file.write_text(old(folder, "a_old", "mm(ramp.size) if size() == size() else mm(0)", helper=helper))
    if fits:
        build(Use(folder), tmp_path)
        return
    with pytest.raises(AssertionError):
        build(Use(folder), tmp_path)
    run = _lox("check", "--text", str(folder), "ramp.a_old")
    assert run.returncode != 0 and "Put it into a helper file of its own" in run.stdout + run.stderr


@pytest.mark.parametrize("inside", [False, True])
@pytest.mark.parametrize(("made", "sign"), [("mm(1.0006)", ">"), ("mm(10 / 3)", ">=")])
def test_python_alone_does_not_judge_such_an_old_rule(
    folder: Path, monkeypatch: pytest.MonkeyPatch, made: str, sign: str, inside: bool
) -> None:
    """Imports begin at the current folder, which can be the one of the rules or one above it."""
    where = f"{folder}."
    if inside:
        monkeypatch.chdir(folder)
        monkeypatch.syspath_prepend(str(Path.cwd()))
        for name in [name for name in sys.modules if name == "kinds" or name.split(".")[0] == "rules"]:
            monkeypatch.delitem(sys.modules, name)
        folder, where = Path("."), ""
    reading = f"(mm(6) if mm(ramp.size) {sign} EDGE else mm(4))"
    made_by = {
        "fresh": new(folder, "fresh", "mm(ramp.size)") + f"\n\nEDGE = {made}\n",
        "stale": old(folder, "stale", reading, over="mm(6)", helper="from HERErules.fresh import EDGE\n"),
    }
    for name, source in made_by.items():
        source = source.replace(f"from {folder}.kinds", f"from {where}kinds").replace("HERE", where)
        (folder / f"rules/{name}.py").write_text(source)
    use = Use(folder)
    with pytest.raises(SchemaError, match="Put it into a helper file of its own"):
        Judge(use.schema, use.rule("ramp.stale"))
    with closing(Judge(use.schema, use.rule("ramp.fresh"))) as judge:
        assert judge.examples == 2


@pytest.mark.parametrize(
    ("line", "edge"),
    [
        ("import HERErules.fresh as fresh", "fresh.EDGE"),
        ("from HERErules import fresh", "fresh.EDGE"),
        ("from HEREevery import EDGE", "EDGE"),
        ("from .fresh import EDGE", "EDGE"),
        ("from HEREbetween import EDGE", "EDGE"),
        ("from HEREsizes import EDGE", "EDGE"),
    ],
)
def test_nor_one_whose_import_the_compiler_refuses(folder: Path, line: str, edge: str) -> None:
    """The compiler stops at such an import, before it sees that the other rule is a new one."""
    where = f"{folder}."
    (folder / "between.py").write_text(f"import {where}rules.fresh as fresh\n\nEDGE = fresh.EDGE\n")
    (folder / "every.py").write_text(f"from {where}rules.fresh import *\n")
    (folder / "sizes").mkdir()
    (folder / "sizes/__init__.py").write_text(f"from {where}rules.fresh import EDGE\n")
    (folder / "rules/fresh.py").write_text(new(folder, "fresh", "mm(ramp.size)") + "\n\nEDGE = mm(1.0006)\n")
    reading = f"(mm(6) if mm(ramp.size) > {edge} else mm(4))"
    source = old(folder, "stale", reading, over="mm(6)", helper=line.replace("HERE", where) + "\n")
    (folder / "rules/stale.py").write_text(source)
    use = Use(folder)
    with pytest.raises(SchemaError):
        Judge(use.schema, use.rule("ramp.stale"))

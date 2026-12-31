"""Check range stops before comparisons in plain Python, the native host and the page."""

import json
import subprocess
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import SchemaError, core
from loxodrome.rules.run import Judge, Map

from tests.test_plain_build import SCHEMA, compile_rule
from tests.test_units_build import GRADE

STOP = "Keep the magnitude of a quantity below 2^53 base units."
ROWS = json.dumps({"crs": "OGC:CRS84", "chute": [{"id": "C", "geometry": [[0, 0, 0], [10000, 0, 0]], "is_wet": False}]})
BAD = [
    "(um(1) * 9007199254740992 + um(1)) > um(0)",
    "um(1) * 9007199254740993 > um(0)",
    "len(in_order([chute], lambda c: um(1) * 9007199254740992)) > 0",
    "1000000000000000000 * um(1) > um(0)",
    "um(-9007199254740991) - um(1) < um(0)",
    "sum([um(9007199254740991), um(1)], Length.zero()) > um(0)",
    "m(1e308) > m(0)",
    "ms(9007199254740992) > ms(0)",
    "m(100000000) * m(100000000) > dm2(0)",
    "m(1e9) / (ms(1) / 10) > m_per_s(0)",
    "slope(m(1e9), um(1)) > mm_per_m(0)",
    "mm_per_m(1e9).over(m(1e9)) > m(0)",
    "deg(1e18) > deg(0)",
    "bearing(1e308) == bearing(0)",
    "bearing(1e18) == bearing(0)",
]
GOOD = [
    "bearing(270.0000000015) == bearing(270.0000000015 + 360)",
    "bearing(270.0000000015) == bearing(270.0000000015 - 360)",
    "bearing(x - 180).turn_to(bearing(x)) == deg(180)",
    "bearing(x - 360) == bearing(x)",
    "um(9007199254740991) - um(9007199254740990) == um(1)",
    "bearing(1) + mdeg(1) == bearing(1.001)",
    "bearing(180.123456789).turn_to(bearing(0.123456789)) == deg(180)",
    "bearing(0.123456789).turn_to(bearing(180.123456789)) == deg(180)",
]
PAGE = """
import {readFileSync} from "node:fs";
import {loadCore} from "./page/core.mjs";
import {Rule, openMap, report} from "./page/rules.mjs";
const core = await loadCore(readFileSync("page/engine.wasm"));
const {layout, rows, files} = JSON.parse(readFileSync(0, "utf8"));
openMap(core, layout, rows);
console.log(JSON.stringify(files.map(file => {
    const rule = new Rule(core, layout, readFileSync(file));
    return report(core, [rule], "", [], { recordPasses: true });
})));
"""


def check_report(condition: str, outcome: dict[str, Any]) -> None:
    if condition in GOOD:
        assert not outcome["stopped"] and len(outcome["passed"]) == 1, (condition, outcome)
    else:
        [failure] = outcome["stopped"]
        assert STOP in failure["why"], (condition, failure)


def test_quantity_boundaries(tmp_path: Path) -> None:
    files = []
    for at, condition in enumerate(BAD + GOOD):
        source = "from loxodrome.rules import bearing, deg, dm2, m, mdeg, ms\n" + GRADE
        if "in_order" in condition:
            source = "from loxodrome.rules import in_order\n" + source
        source = source.replace("READING", f"(mm_per_m(0) if {condition} else mm_per_m(501))").replace("EXPECT", "")
        source = source.replace("    if chute.is_wet:", "    x = 1 / 1024\n    if chute.is_wet:")
        rule, wasm = compile_rule(tmp_path, source)
        with closing(Map.of_rows(SCHEMA, ROWS)) as on, closing(Judge(SCHEMA, rule)) as judge:
            on.use()
            if condition in GOOD:
                passed = judge.all(record_passes=True).passed
                assert passed and len(passed) == 1, condition
            else:
                with pytest.raises(SchemaError) as wrong:
                    judge.all()
                assert STOP in str(wrong.value), (condition, wrong.value)
            on.use()
            run = core.Kept.capture(SCHEMA.layout, "", "", True, [("dual.wasm", wasm, rule.source, "")], None)
            check_report(condition, json.loads(run.output(False)[1]))
        file = tmp_path / f"{at}.wasm"
        file.write_bytes(wasm)
        files.append(str(file))

    if Path("page/engine.wasm").exists():
        inputs = json.dumps(dict(layout=SCHEMA.layout, rows=ROWS, files=files))
        output = subprocess.check_output(["node", "--input-type=module", "-e", PAGE], input=inputs, text=True)
        for condition, report in zip(BAD + GOOD, json.loads(output), strict=True):
            check_report(condition, report)


LEGACY = """
from loxodrome.rules import AtMost, Example, Measured, Length, draw, fails, rule, mm
from tests.park.kinds import Chute

@rule("chute.precision", version=1, limit=AtMost("max_count"))
def precision(chute: Chute) -> Measured:
    '''Check a single micrometre.'''
    if chute.is_wet:
        return Measured(1)
    if chute.length() < mm(100):
        return Measured(0)
    a = mm(1) * 10000000000000
    return Measured(1 if (a + Length(1, "um")) / a > 1 else 0)

EXAMPLES = [
    Example("small", [draw(Chute, "C", [(0, 0), (0.05, 0)], is_wet=False)]),
    Example("wet", [draw(Chute, "C", [(0, 0), (1, 0)], is_wet=True)], fails("C", 1, at=(0,0))),
]
"""


@pytest.mark.parametrize(
    "test",
    [
        '(a + Length(1, "um")) / a > 1',
        "a * mm(0) == mm(0) * mm(0)",
        "a.count(mm) > 0",
        "a > 1 * mm",
        "a > Length.zero()",
    ],
)
def test_legacy_imports_with_new_operations(tmp_path: Path, test: str) -> None:
    source = LEGACY.replace('(a + Length(1, "um")) / a > 1', test)
    rule, wasm = compile_rule(tmp_path, source, 'severity="error"\nmax_count=0\nwhy="Precision"')
    with closing(Map.of_rows(SCHEMA, ROWS)) as on, closing(Judge(SCHEMA, rule)) as judge:
        on.use()
        with pytest.raises(SchemaError, match=r"below 2\^53"):
            judge.all()
        on.use()
        run = core.Kept.capture(SCHEMA.layout, "", "", True, [("dual.wasm", wasm, rule.source, "")], None)
        check_report("legacy imports", json.loads(run.output(False)[1]))
    if Path("page/engine.wasm").exists():
        inputs = json.dumps(dict(layout=SCHEMA.layout, rows=ROWS, files=[str(tmp_path / "dual.wasm")]))
        output = subprocess.check_output(["node", "--input-type=module", "-e", PAGE], input=inputs, text=True)
        check_report("legacy imports", json.loads(output)[0])


def verdicts(tmp_path: Path, source: str, side: str | None = None) -> list[list[str]]:
    """Ask the same question of Python, a kept native run and the page."""
    rule, wasm = compile_rule(tmp_path, source, side)
    with closing(Map.of_rows(SCHEMA, ROWS)) as on, closing(Judge(SCHEMA, rule)) as judge:
        on.use()
        result = judge.all(record_passes=True)
        on.use()
        run = core.Kept.capture(SCHEMA.layout, "", "", True, [("dual.wasm", wasm, rule.source, "")], None)
        native = json.loads(run.output(False)[1])
    hosts = [native]
    if Path("page/engine.wasm").exists():
        inputs = json.dumps(dict(layout=SCHEMA.layout, rows=ROWS, files=[str(tmp_path / "dual.wasm")]))
        hosts.extend(
            json.loads(subprocess.check_output(["node", "--input-type=module", "-e", PAGE], input=inputs, text=True))
        )
    assert all(not h["stopped"] and not h["gaps"] for h in hosts), hosts
    assert not result.gaps and result.passed is not None
    assert all(h["passed"] == result.passed and h["findings"] == result.findings for h in hosts), hosts
    return [result.passed, [f["key"] for f in result.findings]]


@pytest.mark.parametrize("extra", ["", "from loxodrome.rules import pct\n"])
def test_old_search_sentinel(tmp_path: Path, extra: str) -> None:
    source = extra + LEGACY.replace("a = mm(1) * 10000000000000", "best = mm(1) * 1e20\n    best = min(best, mm(4000))")
    source = source.replace('(a + Length(1, "um")) / a > 1', "best > mm(4000)")
    assert verdicts(tmp_path, source, 'severity="error"\nmax_count=0\nwhy="Search"') == [["chute.precision/C"], []]


def exact_grade(fall: str, reading: str) -> str:
    source = "from loxodrome.rules import m, pct\n" + GRADE
    source = source.replace("max_mm_per_m", "max_pct").replace(
        "mm_per_m(500), round_to=mm_per_m(1)", "pct(5), exact=True"
    )
    source = source.replace("    if chute.is_wet:", f"    r = mm({fall}) / m(1)\n    if chute.is_wet:")
    expected = f'fails("C", slope(mm({fall}), m(1)), at=(0,0))' if reading.startswith("slope(") else ""
    return source.replace("READING", reading).replace("EXPECT", expected)


@pytest.mark.parametrize(
    ("fall", "expression"), [("60", "pct(abs(r))"), ("60", "mm_per_m(r)"), ("50.4", "pct(r * 100)")]
)
def test_no_grade_through_a_rounding_constructor(tmp_path: Path, fall: str, expression: str) -> None:
    source = exact_grade(fall, expression)
    with pytest.raises(SchemaError, match=r"slope\(fall, run\)"):
        verdicts(tmp_path, source)
    assert not (tmp_path / "dual.wasm").exists()
    right = exact_grade(fall, f"slope(mm({fall}), m(1))")
    assert verdicts(tmp_path, right) == [[], ["chute.edge/C"]]
    # Exercise the standalone compiler too, independently of the loader.
    declaration = json.loads((tmp_path / "dual.json").read_text())
    path = tmp_path / "wrong.py"
    path.write_text(source)
    declaration["plain_source"] = core.digest(path.read_bytes())
    said, wasm = tmp_path / "wrong.json", tmp_path / "wrong.wasm"
    said.write_text(json.dumps(declaration))
    assert core.command("compile", [str(path), str(said), str(wasm)]) != 0
    assert not wasm.exists()

"""Run the 4,124 inputs from bench/quantities/bits.py through a compiled rule."""

import json
import math
import random
import struct
import subprocess
from contextlib import closing
from pathlib import Path

import pytest
from loxodrome.rules import mm_per_m, slope, um
from loxodrome.rules.load import Use
from loxodrome.rules.run import Map

from tests.test_plain_park import build, compiled, interpreted

SCHEMA = """name = "park"
version = 1
crs = "OGC:CRS84"

[kind.Ramp]
about = "An invented ramp in a park."
[kind.Ramp.fall]
holds = "number"
about = "Fall in micrometres, including fractions."
[kind.Ramp.run]
holds = "number"
about = "Horizontal length in micrometres, including fractions."
"""

RULE = '''from loxodrome.rules import AtMost, Example, Length, Result, Slope, check, draw, fails, limit, mm_per_m, rule, slope, um
from {folder}.kinds import Ramp


@rule("ramp.grade", version=1, severity="error")
def grade(ramp: Ramp,
          max_{unit}: AtMost[{kind}] = limit({unit}(-1000000000000), exact=True, why="Record every reading")) -> Result:
    """Keep even the smallest signed fall."""
    return check(slope(um(1) * ramp.fall, um(1) * ramp.run){operation} <= max_{unit})


EXAMPLES = [
    Example("rising", [draw(Ramp, "R", fall=-1e12, run=1000.0)]),
    Example("falling", [draw(Ramp, "R", fall=1.0, run=1000.0)], fails("R", {unit}(1))),
]
'''


# The report writes both signed zeroes as the integer 0. Read the actual
# f64 slot first, before either host formats a number for display.
PROBE = """
const fs = require('node:fs');
const pairs = JSON.parse(fs.readFileSync(0, 'utf8'));
const moduleBytes = new WebAssembly.Module(fs.readFileSync('rule.wasm'));
const unexpected = () => { throw Error('a grade needs no search bound'); };
const core = { search_bound: unexpected, rule_bound: unexpected, number_of: (row, col) => pairs[row][col] };
const imports = { property: { 0: 0, 1: 1 }, core };
const { judge, memory } = new WebAssembly.Instance(moduleBytes, imports).exports;
console.log(JSON.stringify(pairs.map((_, row) => {
    const status = judge(row, -1);
    const data = new DataView(memory.buffer);
    if (status === 2 && data.getInt32(32, true) === 8) return 'gap';
    if (status !== 0) throw Error('unexpected judge status ' + status);
    return data.getBigUint64(16, true).toString(16).padStart(16, '0');
})));
"""


@pytest.mark.parametrize("reading", ["grade", "rounded", "fall"])
def test_bits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reading: str) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    folder = Path(f"{reading}_ramps")
    (folder / "rules").mkdir(parents=True)
    (folder / "schema.toml").write_text(SCHEMA)
    operation = {"grade": "", "rounded": ".rounded(mm_per_m)", "fall": ".over(um(1) * ramp.run)"}
    kind, unit = ("Length", "um") if reading == "fall" else ("Slope", "mm_per_m")
    source = RULE.format(folder=folder, operation=operation[reading], kind=kind, unit=unit)
    (folder / "rules/grade.py").write_text(source)
    use = Use(folder)
    modules = build(use, tmp_path)

    rng = random.Random(73)
    pairs = [(float(rng.randrange(-(10**8), 10**8)), float(rng.randrange(1, 20 * 10**9))) for _ in range(4096)]
    for x in (-501.5, -500.5, -0.5, -0.0, 0.0, 0.5, 500.5, 501.5):
        pairs.extend((y, 1000.0) for y in (math.nextafter(x, -math.inf), x, math.nextafter(x, math.inf)))
    pairs.extend([(1.0, 0.0), (1.0, -0.0), (500500.0, 1000000.0), (506506.0, 1012000.0)])
    ramps = [dict(id=f"R{i}", fall=a, run=b) for i, (a, b) in enumerate(pairs)]
    rows = json.dumps({"crs": "OGC:CRS84", "ramp": ramps})
    bits = []
    expected = {}
    for i, (a, b) in enumerate(pairs):
        if not b:
            bits.append("gap")
            continue
        value = (a * 1000.0) / b
        grade = slope(um(1) * a, um(1) * b)
        if reading == "rounded":
            rest, integer = math.modf(value)
            value = integer + (rest >= 0.5) - (rest <= -0.5)
            grade = grade.rounded(mm_per_m)
        if reading == "fall":
            value = (value * b) / 1000.0
            result = grade.over(um(1) * b).count(um)
        else:
            result = grade.count(mm_per_m)
        assert result.hex() == value.hex()
        bits.append(struct.pack(">d", value).hex())
        expected[f"ramp.grade/R{i}"] = value
    raw = subprocess.check_output(["node", "-e", PROBE], input=json.dumps(pairs), text=True)
    assert json.loads(raw) == bits
    with closing(Map.of_rows(use.schema, rows)) as on:
        for report in (interpreted(use, rows, ""), compiled(on, "", modules)):
            data = json.loads(report)
            assert {f["key"]: f["measured"] for f in data["findings"]} == expected
            assert [(gap["key"], gap["reason"]) for gap in data["gaps"]] == [
                ("ramp.grade/R4120", "arithmetic"),
                ("ramp.grade/R4121", "arithmetic"),
            ]

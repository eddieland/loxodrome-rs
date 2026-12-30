"""Check range stops before comparisons in plain Python, the native host and the page."""

import json
import subprocess
from contextlib import closing
from pathlib import Path

import pytest
from loxodrome.rules import SchemaError, core
from loxodrome.rules.run import Judge, Map

from tests.test_plain_build import SCHEMA, compile_rule
from tests.test_units_build import GRADE

STOP = "Keep the magnitude of a quantity below 2^53 base units."
ROWS = json.dumps({"crs": "OGC:CRS84", "chute": [{"id": "C", "geometry": [[0, 0], [10000, 0]], "is_wet": False}]})
BAD = [
    "(um(1) * 9007199254740992 + um(1)) > um(0)",
    "um(1) * 9007199254740993 > um(0)",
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
PAGE = """
import {readFileSync} from "node:fs";
import {loadCore} from "./page/core.mjs";
import {Rule, openMap, report} from "./page/rules.mjs";
const core = await loadCore(readFileSync("page/engine.wasm"));
const {layout, rows, files} = JSON.parse(readFileSync(0, "utf8"));
openMap(core, layout, rows);
console.log(JSON.stringify(files.map(file => {
    const rule = new Rule(core, layout, readFileSync(file));
    return report(core, [rule]).stopped;
})));
"""


def test_range_stops(tmp_path: Path) -> None:
    files = []
    for at, condition in enumerate(BAD):
        source = "from loxodrome.rules import bearing, deg, dm2, m, ms\n" + GRADE
        source = source.replace("READING", f"(mm_per_m(0) if {condition} else mm_per_m(1))").replace("EXPECT", "")
        rule, wasm = compile_rule(tmp_path, source)
        with closing(Map.of_rows(SCHEMA, ROWS)) as on, closing(Judge(SCHEMA, rule)) as judge:
            on.use()
            with pytest.raises(SchemaError) as wrong:
                judge.all()
            assert STOP in str(wrong.value), (condition, wrong.value)
            on.use()
            run = core.Kept.capture(SCHEMA.layout, "", "", True, [("dual.wasm", wasm, rule.source, "")], None)
            [failure] = json.loads(run.output(False)[1])["stopped"]
            assert STOP in failure["why"], (condition, failure)
        file = tmp_path / f"{at}.wasm"
        file.write_bytes(wasm)
        files.append(str(file))

    if Path("page/engine.wasm").exists():
        inputs = json.dumps(dict(layout=SCHEMA.layout, rows=ROWS, files=files))
        output = subprocess.check_output(["node", "--input-type=module", "-e", PAGE], input=inputs, text=True)
        for condition, stopped in zip(BAD, json.loads(output), strict=True):
            [failure] = stopped
            assert STOP in failure["why"], (condition, failure)

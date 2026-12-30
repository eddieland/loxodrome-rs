// Run the park survey through the public JavaScript host, including trial results.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { judge } from "../page/index.mjs";

// The checkout's types target discovers every */*/schema.toml.
mkdirSync("target/verdicts", { recursive: true });
const cwd = mkdtempSync("target/verdicts/survey_");
try {
  copyFileSync("tests/park/schema.toml", `${cwd}/schema.toml`);
  mkdirSync(`${cwd}/rules`);
  writeFileSync(`${cwd}/rules/chute_survey.py`, `
from loxodrome.rules import Example, Fail, Pass, Result, Skip, draw, fails, knows_height, mm, rule
from kinds import Chute


@rule("chute.survey", version=1, severity="warning", trial=True)
def survey(chute: Chute) -> Result:
    """Ask for the survey on long rides."""
    if chute.length() < mm(1000):
        return Skip("short ride")
    known = knows_height(chute, chute.start())
    return Pass() if known else Fail("survey missing", at=chute, end=chute.end())


EXAMPLES = [
    Example(
        "Missing",
        [draw(Chute, "C", [(0, 0), (2, 0)])],
        fails("C", "survey missing", at=(0, 0), end=(2, 0)),
    ),
    Example("Surveyed", [draw(Chute, "D", geometry=[(0, 0, mm(0)), (2, 0, mm(0))])]),
]
`);
  writeFileSync(`${cwd}/rules/chute_height.py`, `
from loxodrome.rules import AtMost, Example, Length, Result, check, draw, fails, height_at, limit, mm, rule
from kinds import Chute


@rule("chute.height", version=1, severity="error")
def height(
    chute: Chute,
    top_mm: AtMost[Length] = limit(mm(2000), round_to=mm(5), why="Platform height"),
) -> Result:
    """Check the height at the start of the chute."""
    return check(height_at(chute, chute.start()) <= top_mm)


EXAMPLES = [
    Example("Low", [draw(Chute, "A", geometry=[(0, 0, mm(2002)), (2, 0, mm(0))])]),
    Example(
        "High",
        [draw(Chute, "B", geometry=[(0, 0, mm(2003)), (2, 0, mm(0))])],
        fails("B", mm(2005), at=(0, 0)),
    ),
]
`);
  execFileSync(resolve(".venv/bin/lox"), ["--text", "compile", ".", "--out", "compiled"], {cwd});
  const layout = readFileSync(`${cwd}/compiled/schema.json`, "utf8");
  const height = readFileSync(`${cwd}/compiled/chute_height.wasm`);
  const rounded = await judge(layout, JSON.stringify({crs:"OGC:CRS84", chute:[
    {id:"A", geometry:[[0,0,2002],[20000,0,0]]},
    {id:"B", geometry:[[0,0,2003],[20000,0,0]]},
  ]}), [height], {recordPasses:true});
  assert.deepEqual(rounded.stopped, []);
  assert.deepEqual(rounded.passed, ["chute.height/A"]);
  assert.equal(rounded.pass_readings[0].readings[0].round_to, 5);
  assert.equal(rounded.findings[0].limit.round_to, 5);
  assert.deepEqual(rounded.findings.map(f => [f.key, f.measured]), [["chute.height/B", 2005]]);
  const modules = [readFileSync(`${cwd}/compiled/chute_survey.wasm`)];
  const map = JSON.stringify({crs:"OGC:CRS84", chute:[
    {id:"C", geometry:[[0,0,null],[20000,0,null]]},
    {id:"D", geometry:[[0,0,0],[20000,0,0]]},
    {id:"S", geometry:[[0,0,null],[1000,0,null]]},
  ]});
  // Reject unknown property constraints before checking the digest or judging rows.
  const changed = JSON.parse(layout);
  const pace = changed.kinds.flatMap(k => k.properties).find(p => p.name === "pace");
  pace.range = [1, 2];
  const refused = await judge(JSON.stringify(changed), JSON.stringify({crs:"OGC:CRS84", walk:[{id:"W", pace:9}]}), modules);
  assert.match(refused.problems[0].text, /unknown field .range./);
  assert.deepEqual(refused.findings, []);
  const silent = await judge(layout, map, modules);
  assert.deepEqual(silent.stopped, []);
  assert.deepEqual(silent.tried.stopped, []);
  assert.equal(silent.tried.skipped, undefined);
  const report = await judge(layout, map, modules, {recordPasses:true, recordSkips:true});
  assert.deepEqual(report.findings, []);
  assert.deepEqual(report.skipped, []);
  assert.deepEqual(report.tried.skipped, [{key:"chute.survey/S", rule:"chute.survey", subjects:["S"], reason:"short ride"}]);
  assert.deepEqual(report.tried.passed, ["chute.survey/D"]);
  assert.deepEqual(report.tried.findings, [{
    key:"chute.survey/C", rule:"chute.survey", subjects:["C"], version:1, severity:"warning",
    reason:"survey missing", at:{lat_ndeg:0,lon_ndeg:0}, shown:{end:{lat_ndeg:0,lon_ndeg:20000}},
  }]);
} finally {
  rmSync(cwd, {recursive:true, force:true});
}

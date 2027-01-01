"""Time lox fuzz's search on one wrong comparison at a time in the park."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tomllib
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.fuzz.search import Search
from loxodrome.rules.load import printed

PARK = Path("tests/park")
# Subject, expression, intended boundary, wrong boundary. Change only the
# number. Each pair shares its schema, settings and rule ID.
MISTAKES = [
    ("Chute", 'x.length().count("mm") < {}', 300, 301),
    ("Slide", 'x.length().count("mm") > {}', 3250, 3249),
    ("Chute", "x.length() < mm({})", 875, 876),
    ("Walk", "x.pace > {}", 120, 121),
    ("Slide", "len(x.posts) < {}", 4, 5),
    ("Net", 'x.tested_with.count("kg") > {}', 500, 501),
    ("Chute", 'x.length().count("mm") / 10 < {}', 80, 81),
    ("Slide", 'x.length().count("mm") / 4 > {}', 96, 95),
    ("Chute", 'x.length().count("um") < {}', 700000, 700001),
    ("Slide", 'x.length().count("cm") > {}', 137, 136),
    ("Chute", 'x.length().count("m") < {}', 7.5, 7.6),
    ("Slide", '2 * x.length().count("mm") < {}', 900, 901),
    ("Chute", 'x.length().count("mm") * 3 > {}', 960, 959),
    ("Slide", 'x.length().count("mm") + 17 < {}', 940, 941),
    ("Chute", 'x.length().count("mm") - 25 > {}', 620, 619),
    ("Slide", '1200 - x.length().count("mm") < {}', 475, 476),
    ("Chute", '{} < (x.length().count("cm") + 5) * 2', 150, 151),
    ("Slide", 'len(x.posts) * x.length().count("mm") > {}', 800, 799),
    ("Walk", 'x.length().count("mm") * x.pace < {}', 1350, 1351),
    ("Net", 'x.written(Net.posts) * x.length().count("cm") > {}', 126, 125),
    ("Walk", "x.pace * 2 > {}", 180, 179),
    ("Walk", "x.pace + 15 < {}", 112, 113),
    ("Slide", "len(x.posts) + 3 > {}", 8, 7),
    ("Pit", "x.geometry.square_meters() < {}", 30, 31),
    ("Pit", "x.square_meters() * 100 > {}", 1240, 1239),
    ("Pit", "{} > x.geometry.square_meters() / 2", 9, 10),
    ("Pit", 'x.depth is not None and x.depth.count("um") < {}', 225000, 225001),
    ("Chute", 'x.geometry.height_at(x.start()).count("cm") < {}', 165, 166),
    ("Chute", 'x.geometry.height_at(x.end()).count("mm") / 5 > {}', 148, 147),
    ("Chute", "len(drops(x)) >= {}", 3, 4),
    ("Chute", "len(drops(x)) < {}", 5, 6),
    ("Chute", "len(x.places()) > {}", 6, 5),
    ("Chute", "len(drops(x)) == 3 and max(drops(x)) > mm({})", 460, 459),
    ("Chute", "len(drops(x)) >= 3 and drops(x)[2] < mm({})", 372, 373),
    ("Chute", 'x.length().count("mm") / 10 < {}', 82, 83, "ts"),
    ("Slide", 'x.length().count("um") < {}', 880000, 880001, "ts"),
    ("Chute", 'x.length().count("mm") / 10.0 < {}', 78.0, 79.0, "rs"),
    ("Slide", '2.0 * x.length().count("mm") < {}', 920.0, 921.0, "rs"),
    ("Pit", "area(x) < m2({})", 30, 31, "plain"),
    ("Chute", 'x.geometry.height_at(x.start()).count("cm") == {}', 127, 128),
]
CONTROL = ("Chute", 'x.length().count("mm") / 10 < {}', 80, 80)
PLAIN = '''from loxodrome.rules import AtMost, Result, area, check, limit, m2, rule
from tests.park.kinds import Pit

@rule("pit.probe", version=1, severity="error")
def probe(x: Pit, max_hits: AtMost[int] = limit(0, why="Check the pit")) -> Result:
    """Check the pit."""
    if {test}:
        return check(1 <= max_hits)
    return check(0 <= max_hits)

EXAMPLES = []
'''

PYTHON = '''from loxodrome.rules import AtMost, Measured, mm, rule
from tests.park.kinds import {kind}, drops

@rule("{name}.probe", version=1, limit=AtMost("max_hits"))
def probe(x: {kind}) -> Measured:
    """Check the {name}."""
    if {test}:
        return Measured(1)
    return Measured(0)

EXAMPLES = []
'''
SCRIPT = """/** Check the {name}. */
import {{ atMost, rule }} from "loxodrome/rules";
import {{ {kind} }} from "../kinds.ts";
export default rule({{
  id: "{name}.probe", version: 1, each: {kind}, limit: atMost("max_hits"),
  judge(x) {{
    if ({test}) return 1;
    return 0;
  }},
  examples: [],
}});
"""


def rust(park: Path, kind: str, test: str) -> bytes:
    """Compile a private park rule. The checkout's rule registry stays untouched."""
    tool = Path("target/debug/lox-schema")
    schema = park / "schema.toml"
    if not (park / "kinds.rs").exists():
        subprocess.run(["cargo", "build", "-q", "--locked", "-p", "loxodrome-schema"], check=True)
        (park / "kinds.rs").write_bytes(subprocess.check_output([tool, "rust", schema]))
        manifest = (park / "Cargo.toml").read_text().split("[build-dependencies]")[0]
        manifest = manifest.replace("../../rust", str(Path("rust").resolve()))
        root = Path("Cargo.toml").read_text()
        for field, value in tomllib.loads(root)["workspace"]["package"].items():
            manifest = manifest.replace(f"{field}.workspace = true", f"{field} = {json.dumps(value)}")
        profiles = root[root.index("[profile.release]") :]
        (park / "Cargo.toml").write_text(manifest + "\n[workspace]\n" + profiles)
        (park / "Cargo.lock").write_bytes(Path("Cargo.lock").read_bytes())
        (park / "lib.rs").write_text("pub mod kinds; pub mod rules { loxodrome_rules::rules!(probe); }")
        (park / "build.rs").write_text("fn main() {}")
    source = park / "rules/probe.rs"
    source.write_text(f'''//! Check the {kind.lower()}.
use loxodrome_rules::{{AtMost, Example, Judged, Line, Rule, measured}};
use crate::kinds::{kind};
pub const RULE: Rule<i64> = Rule::new("{kind.lower()}.probe", 1, AtMost("max_hits"));
pub fn judge(x: {kind}) -> Judged<i64> {{
    Ok(measured(if {test} {{ 1 }} else {{ 0 }}))
}}
pub fn examples() -> Vec<Example> {{ vec![] }}
''')
    args = ["--offline", "-q", "--manifest-path", str(park / "Cargo.toml")]
    said = park / "said.json"
    said.write_bytes(subprocess.check_output(["cargo", "run", *args, "--bin", "park-says", "--", "probe"]))
    command = ["cargo", "build", *args, "--profile", "rule", "--target", "wasm32-unknown-unknown", "--lib"]
    subprocess.run(command, env=dict(os.environ, RULE="probe"), check=True)
    raw = park / "target/wasm32-unknown-unknown/rule/park.wasm"
    out = park / "probe.wasm"
    subprocess.run([tool, "finish", schema, said, source.with_suffix(".toml"), raw, out], check=True)
    return out.read_bytes()


def main() -> None:
    """Compile once outside the clock and print median search times in milliseconds."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--control-only", action="store_true", help="time just the correct rule")
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("--repeat must be positive")
    with TemporaryDirectory() as folder:
        work = Path(folder)
        builds = Builds(work)
        builds.stage(PARK)
        park = builds.root / PARK
        layout = printed("layout", park / "schema.toml")
        measures = [m.read_bytes() for m in (park / "measures").glob("*.wasm")]
        options = dict(seed=1, cases=64, faulty=False, skip=[], allowed=[], tolerance_mm=0, progress=work / "last")
        found, total, maps = 0, 0.0, 0
        print("case\tresult\tmaps\tms\trule (right → wrong)")
        for i, (kind, expression, right, wrong, *language) in enumerate([*MISTAKES, CONTROL], 1):
            if args.control_only and right != wrong:
                continue
            form = language[0] if language else "py"
            ext = "py" if form == "plain" else form
            modules = []
            for j, value in enumerate((wrong, right)):
                name = "probe.rs" if ext == "rs" else f"probe_{i}_{j}.{ext}"
                file = PARK / "rules" / name
                source = builds.root / file
                test = expression.format(value)
                if form != "plain":
                    source.with_suffix(".toml").write_text('severity = "error"\nmax_hits = 0\nwhy = "Check the park"\n')
                if ext == "rs":
                    modules.append(rust(park, kind, test))
                else:
                    template = {"py": PYTHON, "ts": SCRIPT, "plain": PLAIN}[form]
                    source.write_text(template.format(kind=kind, name=kind.lower(), test=test))
                    with builds.inside():
                        modules.append(builds.module(file))
            times = []
            outcomes = set()
            for _ in range(max(7, args.repeat) if right == wrong else args.repeat):
                search = Search(layout, modules, measures, {}, file.name, options)
                start = perf_counter()
                result = search.run()
                times.append(1000 * (perf_counter() - start))
                if result.get("incomplete") or result["refused"]:
                    raise RuntimeError(result)
                failure = result.get("failure")
                if failure and (right == wrong or failure["check"] != "against" or not failure["differences"]):
                    raise RuntimeError(failure)
                if not failure and result["cases"] != options["cases"]:
                    raise RuntimeError(result)
                outcomes.add((bool(failure), result["cases"]))
            if len(outcomes) != 1:
                raise RuntimeError(f"case {i} did not replay consistently: {outcomes}")
            ms = median(times)
            status = "control" if right == wrong else "hit" if failure else "miss"
            if right != wrong:
                found += bool(failure)
                total += ms
                maps += result["cases"]
            label = f"{kind}.{ext} {expression.format(right)} → {wrong}"
            print(f"{i}\t{status}\t{result['cases']}\t{ms:.1f}\t{label}", flush=True)
        if not args.control_only:
            print(f"{found}/{len(MISTAKES)} found in {maps} maps, {total:.1f} ms")


if __name__ == "__main__":
    main()

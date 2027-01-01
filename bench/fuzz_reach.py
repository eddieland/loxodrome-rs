"""Measure lox fuzz on changed limits and single edits to park rules."""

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
from loxodrome.rules.fuzz.maps import Record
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


# Change one piece of a park rule. A kind in place of a file stem means a
# complete guard in the small Python rule above. Keep three slips per family.
SLIPS = [
    ("unit", "chute_grade", 'fall.count("mm")', 'fall.count("cm")'),
    ("unit", "chute_run", 'length().rounded("mm")', 'length().rounded("cm")'),
    ("unit", "chute_enters", "+ meters(1)", "+ mm(1)"),
    ("strict", "chute_run", '< setting("min_run_mm"', '<= setting("min_run_mm"'),
    ("strict", "Chute", 'round(x.length().count("cm")) <= 80', 'round(x.length().count("cm")) < 80'),
    (
        "strict",
        "Chute",
        'x.geometry.height_at(x.start()).count("cm") <= 165',
        'x.geometry.height_at(x.start()).count("cm") < 165',
    ),
    ("setting", "Chute", "x.length()", "min_run_mm"),
    ("setting", "Slide", "x.length()", "min_run_mm"),
    ("setting", "Chute", "x.geometry.height_at(x.start())", "min_rise_mm"),
    ("link", "post_depth", "corner = corner.part_of", "corner = None"),
    ("link", "post_load", "in post.carries:", "in list(post.carries)[1:]:"),
    ("link", "slide_gap", "in slide.posts:", "in list(slide.posts)[:-1]:"),
    ("end", "chute_enters", "border_nearest(pit, chute.end())", "border_nearest(pit, chute.start())"),
    ("end", "chute_run", "height_at(chute.end())", "height_at(chute.start())"),
    ("end", "chute_ends", "end = chute.end()", "end = chute.start()"),
    ("extreme", "chute_drops", "max(drops(chute))", "min(drops(chute))"),
    ("extreme", "chute_shade", "turn = max(", "turn = min("),
    ("extreme", "post_depth", "max(longest, depth)", "min(longest, depth)"),
    ("round", "chute_steep", "mm(1))) * 1000)", "mm(1)))) * 1000"),
    ("round", "chute_grade", 'fall.count("mm")', 'round(fall.count("m")) * 1000'),
    ("round", "Slide", 'x.length().count("cm") < 125', 'round(x.length().count("cm")) < 125'),
    ("not", "permit_signed", "not permit.signed", "permit.signed"),
    ("not", "chute_ends", "not pit.holds(end)", "pit.holds(end)"),
    ("not", "post_room", "not frame.links_to(", "frame.links_to("),
]


def trial(search: Search, control: bool = False) -> tuple[bool, int, float]:
    """Count only disagreements. A miss must complete the whole budget."""
    start = perf_counter()
    result = search.run()
    ms = 1000 * (perf_counter() - start)
    failure = result.get("failure")
    if result.get("incomplete") or result["refused"]:
        raise RuntimeError(result)
    if failure and (control or failure["check"] != "against" or not failure["differences"]):
        raise RuntimeError(failure)
    if not failure and result["cases"] != search.options["cases"]:
        raise RuntimeError(result)
    return bool(failure), result["cases"], ms


def slips(builds: Builds, layout: str, measures: list[bytes], options: Record) -> None:
    """Replay identical edits and seeds on both checkouts. Reject any unrelated failure."""
    print("case\tfamily\trule\tseed\tresult\tmaps\tms")
    for i, (family, rule, before, after) in enumerate(SLIPS, 1):
        file = PARK / "rules" / f"slip_{i}.py"
        source = builds.root / file
        toml = source.with_suffix(".toml")
        if rule[0].isupper():
            template = PYTHON
            settings = 'severity = "error"\nmax_hits = 0\nwhy = "Check the park"\n'
            if family == "setting":
                template = template.replace("import AtMost", "import Input, Length, setting, AtMost").replace(
                    'AtMost("max_hits")',
                    'AtMost("max_hits"), numbers=[Input("min_run_mm", Length), Input("min_rise_mm", Length)]',
                )
                settings += (
                    '[numbers]\nmin_run_mm = { value=1000, why="Run" }\nmin_rise_mm = { value=300, why="Rise" }\n'
                )
                other = "min_rise_mm" if after == "min_run_mm" else "min_run_mm"
                before, after = (f'{before} < setting("{key}", Length)' for key in (after, other))
            toml.write_text(settings)
            original = template.format(kind=rule, name=rule.lower(), test=before)
        else:
            path = file.with_name(rule + ".py")
            original = path.read_text()
            if path.with_suffix(".toml").exists():
                toml.write_bytes(path.with_suffix(".toml").read_bytes())
        assert original.count(before) == 1, (rule, before)
        modules = []
        for text in [original.replace(before, after), original]:
            source.write_text(text)
            with builds.inside():
                modules.append(builds.module(file))
        assert modules[0] != modules[1], rule
        for seed in range(1, 6):
            search = Search(layout, modules, measures, {}, file.name, dict(options, seed=seed))
            hit, maps, ms = trial(search)
            status = "hit" if hit else "miss"
            print(f"{i}\t{family}\t{rule}\t{seed}\t{status}\t{maps}\t{ms:.1f}", flush=True)


def main() -> None:
    """Compile once outside the clock and print median search times in milliseconds."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--control-only", action="store_true", help="time just the correct rule")
    parser.add_argument("--slips", action="store_true", help="try eight families of park mistakes on seeds 1 through 5")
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
        if args.slips:
            slips(builds, layout, measures, options)
            return
        found, total, maps = 0, 0.0, 0
        print("case\tresult\tmaps\tms\trule (right → wrong)")
        for i, (kind, expression, right, wrong, *language) in enumerate([*MISTAKES, CONTROL], 1):
            if args.control_only and right != wrong:
                continue
            form = language[0] if language else "py"
            ext = "py" if form == "plain" else form
            modules = []
            # The Python loader checks that an imported rule still matches its source.
            files = [PARK / "rules" / ("probe.rs" if ext == "rs" else f"probe_{i}_{j}.{ext}") for j in range(2)]
            for file, value in zip(files, (wrong, right), strict=True):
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
                search = Search(layout, modules, measures, {}, files[0].name, options)
                hit, tried, ms = trial(search, right == wrong)
                times.append(ms)
                outcomes.add((hit, tried))
            if len(outcomes) != 1:
                raise RuntimeError(f"case {i} did not replay consistently: {outcomes}")
            hit, tried = outcomes.pop()
            ms = median(times)
            status = "control" if right == wrong else "hit" if hit else "miss"
            if right != wrong:
                found += hit
                total += ms
                maps += tried
            label = f"{kind}.{ext} {expression.format(right)} → {wrong}"
            print(f"{i}\t{status}\t{tried}\t{ms:.1f}\t{label}", flush=True)
        if not args.control_only:
            print(f"{found}/{len(MISTAKES)} found in {maps} maps, {total:.1f} ms")


if __name__ == "__main__":
    main()

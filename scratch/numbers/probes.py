"""Build isolated rule fixtures from the same sources used for plain Python."""

import json, subprocess, textwrap
from pathlib import Path
from example.judge import judge
from loxodrome.rules.load import Use


def run(args):
    return subprocess.run(list(map(str, args)), capture_output=True, text=True)


def compile_py(use, dest):
    (rule,) = use.rules
    said = dest.with_suffix(".json")
    said.write_text(rule.said(use.schema))
    result = run(["lox-compile", rule.file, said, dest])
    if result.returncode:
        raise ValueError(result.stderr.strip())


def native(use, dest, rows):
    schema = dest.with_suffix(".layout")
    schema.write_text(use.schema.layout)
    path = dest.with_suffix(".rows")
    path.write_text(json.dumps(rows))
    result = run(["lox-judge", schema, path, dest])
    if not result.stdout:
        raise ValueError(result.stderr)
    return json.loads(result.stdout)


def short(report):
    assert not report["problems"], report
    assert not report["not_in_data"], report
    if report["stopped"]:
        return report["stopped"]
    return [("finding", f["subjects"], f["measured"]) for f in report["findings"]] + report["gaps"] or "pass"


def fixture(name, schema, code, settings):
    base = Path("target") / name
    # Keep imports relative to the working directory.
    (base / "rules").mkdir(exist_ok=True, parents=True)
    (base / "schema.toml").write_text(schema)
    (base / "rules/test.py").write_text(code.replace("from FOLDER.", f"from target.{name}."))
    (base / "rules/test.toml").write_text(settings)
    return Use(base)


SCHEMA = """name = "audit"
version = 1
limits_by = ["group"]
[kind.Rail]
is = "line"
about = "Route."
[kind.Rail.counted]
holds = "whole number"
about = "Count."
[kind.Rail.group]
choice = ["a", "b"]
about = "Category."
[kind.Rail.width]
holds = "Length"
unit = "mm"
about = "Width."
[kind.Zone]
is = "area"
about = "Region."
[kind.Zone.other]
link = "Zone"
about = "Another region."
[kind.Post]
is = "point"
about = "Marker."
"""
LIMIT = 'severity = "warning"\nmax_count = 0\nwhy = "No excess allowed"\n'


def probe(name, body, helper="", rows=None, settings=LIMIT):
    code = (
        """from loxodrome.rules import AtMost, Example, Measured, draw, fails, mm, rule
from FOLDER.kinds import Rail

"""
        + helper
        + '''

@rule("rail.count", version=1, limit=AtMost("max_count"))
def check_rail(rail: Rail) -> Measured:
    """Count excess."""
    if rail.counted == 9:
        return Measured(9)
'''
        + textwrap.indent(body, "    ")
        + """

EXAMPLES = [Example("Nine", [draw(Rail, "R", [(0,0),(1,0)], counted=9, group="a")], fails("R",9,at=(0,0)))]
"""
    )
    use = fixture(name, SCHEMA, code, settings)
    if rows is None:
        rows = {"rail": [{"id": "R", "at": [[0, 0], [0, 1]], "counted": 1}]}
    dest = use.folder / "test.wasm"
    plain = judge(use, rows)
    compile_py(use, dest)
    actual = native(use, dest, rows)
    if plain == actual and len(rows["rail"]) > 1:
        print(name, "identical reports for", len(rows["rail"]), "rows")
    else:
        print(name, "plain", short(plain), "module", short(actual))
    return plain, actual

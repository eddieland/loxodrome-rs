"""Two rules whose names sort differently as UTF-16."""

import json
from pathlib import Path
from shutil import copyfile

from loxodrome.rules import core
from loxodrome.rules.load import Use

from example.judge import judge

folder = Path("target/everywhere/order")
rules = folder / "rules"
rules.mkdir(parents=True, exist_ok=True)
copyfile("tests/park/schema.toml", folder / "schema.toml")
for i, suffix in enumerate(("Ｚ", "🌳")):
    path = rules / f"word{i}.py"
    path.write_text(f'''from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule
from target.everywhere.order.kinds import Slide

@rule("park.{suffix}", version=1, limit=AtMost("max_count"))
def measure(it: Slide) -> Measured:
    """Count a slide without an age group."""
    if it.age_group is None:
        return Measured(1)
    return Measured(0)

EXAMPLES = [
    Example("Known", [draw(Slide, "A", [(0,0),(1,0)], age_group="all")]),
    Example("Absent", [draw(Slide, "B", [(0,0),(1,0)], age_group=None)], fails("B",1,at=(0,0))),
]
''')
    path.with_suffix(".toml").write_text('severity="warning"\nmax_count=0\nwhy="Count slides"\n')
use = Use(folder)
(folder / "schema.json").write_text(use.schema.layout)
rows = {
    "crs": "OGC:CRS84",
    "slide": [
        {"id": "S", "age_group": None, "geometry": [[0, 0], [1, 0]]},
        {"id": "T", "geometry": [[0, 0], [1, 0]]},
    ],
}
(folder / "map.json").write_text(json.dumps(rows))
for rule in use.rules:
    said, wasm = rule.file.with_suffix(".json"), rule.file.with_suffix(".wasm")
    said.write_text(rule.said(use.schema))
    assert core.command("compile", [str(rule.file), str(said), str(wasm)]) == 0
print(json.dumps(judge(use, rows, record_passes=True)))

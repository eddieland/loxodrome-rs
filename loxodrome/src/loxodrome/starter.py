"""Small project shared with the bin example in lox-write."""

from pathlib import Path


def create(folder: Path) -> list[str]:
    """Create only new files. Never merge into an existing project."""
    name = folder.resolve().name
    if "-" in name:
        raise ValueError(f"Python cannot import {name}. Use {name.replace('-', '_')} for the project folder.")
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        raise ValueError(f"{folder} is not empty. Run lox init in an empty folder.")
    (folder / "rules").mkdir()
    names = []
    for name, content in _FILES.items():
        path = folder / name
        with path.open("x", encoding="utf-8") as out:
            out.write(content)
        names.append(str(path))
    return names


_FILES = {
    "schema.toml": """name = "mill"
version = 1
crs = "OGC:CRS84"
limits_by = ["open_top"]

[kind.Bin]
about = "A grain bin."

[kind.Bin.geometry]
holds = "point"
required = true
about = "Centre of the base."

[kind.Bin.level]
holds = "Length"
unit = "mm"
about = "Grain depth."

[kind.Bin.open_top]
holds = "yes or no"
about = "Does it lack a lid?"
""",
    "rules/bin_fill.py": '''\
from loxodrome.rules import AtMost, Example, Length, Result, When, check, draw, fails, limit, mm, no_verdict, rule

from kinds import Bin


@rule(
    "bin.fill",
    version=1,
    severity="warning",
    exceptions=[When({"open_top": True}, limits={"max_level_mm": mm(700)})],
)
def bin_fill(
    bin: Bin,
    max_level_mm: AtMost[Length] = limit(
        mm(800), round_to=mm(1), range=(mm(700), mm(900)), why="Leave room to shut the lid."
    ),
) -> Result:
    """Is the bin too full?"""
    return check(bin.level <= max_level_mm)


EXAMPLES = [
    Example("Lid", [draw(Bin, "A", [(0, 0)], level=mm(800), open_top=False)]),
    Example("Over", [draw(Bin, "B", [(0, 0)], level=mm(801), open_top=False)], fails("B", mm(801), at=(0, 0))),
    Example("Open", [draw(Bin, "C", [(0, 0)], level=mm(700), open_top=True)]),
    Example("Spill", [draw(Bin, "D", [(0, 0)], level=mm(701), open_top=True)], fails("D", mm(701), at=(0, 0))),
    Example("No depth", [draw(Bin, "E", [(0, 0)], open_top=True)], no_verdict("E", "missing_value")),
    Example("No flag", [draw(Bin, "F", [(0, 0)], level=mm(750))], no_verdict("F", "missing_value")),
]
''',
    "map.json": """{"crs":"OGC:CRS84","units":{"bin":{"level":"mm"}},"bin":[
  {"id":"A","geometry":[0,0],"level":800,"open_top":false},
  {"id":"B","geometry":[10000,0],"level":801,"open_top":false},
  {"id":"F","geometry":[20000,0],"level":750}
]}
""",
}

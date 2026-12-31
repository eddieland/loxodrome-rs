# Is the bin too full?

In an empty folder make a `rules/` directory. In an existing folder
use the kinds and fields it declares. The build generates `kinds.py`.
Use underscores in Python folder names.

`schema.toml`

```toml
name = "mill"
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
```

A lid allows 800 mm. An open bin allows 700 mm. At 750 mm a missing
flag matters. At 801 mm either limit fails.

`rules/bin_fill.py`

```python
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
```

The bin comes first and its limit after it. The engine compares, so an
unknown level is a gap without a line of code. Choose `error`, `warning`
or `info`. Add `trial=True` to keep results
under `tried` during review. A range permits local overrides.
Bump the rule version when its answers change.

`map.json`

```json
{"crs":"OGC:CRS84","units":{"bin":{"level":"mm"}},"bin":[
  {"id":"A","geometry":[0,0],"level":800,"open_top":false},
  {"id":"B","geometry":[10000,0],"level":801,"open_top":false},
  {"id":"F","geometry":[20000,0],"level":750}
]}
```

Map positions are longitude first in integer nanodegrees. For local
offsets, import `position` and `meters` from `loxodrome.rules` in the map
loader. Use `position(lon_deg, lat_deg, meters(east), meters(north))`
before judging. Draw examples in metres. The default pin is the first
position. Check the compiled draft against existing rules too.

```sh
lox find --like rules/bin_fill.py
lox judge . --map map.json --record-passes --json
```

Expect a pass on A, a finding on B and a gap on F.

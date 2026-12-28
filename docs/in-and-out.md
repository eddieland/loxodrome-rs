# Data in, verdicts out

A landing has 25 cm of sand. Is that enough? Start with two pits in the west of the [park](../example/nightly/schema.toml).
Work out the answers before loading the rest.

## One kind, one rule

From a checkout, run `uv sync` and `source .venv/bin/activate` at the
repository root. Keep that environment active when you move to an empty
folder. Save the linked park schema there as `schema.toml`. Make a `rules`
directory beside the schema and save this as `rules/pit_depth.py`.
Use a docstring and uppercase `EXAMPLES`. A lowercase list gave our second park **zero examples**.

```python
from kinds import Pit
from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, mm, rule


@rule("pit.depth", version=1, limit=AtLeast("min_depth_mm", Length))
def pit_depth(pit: Pit) -> Measured:
    """Check the sand at the landing."""
    depth = pit.depth
    if depth is None:
        return Measured.nothing()
    return Measured(depth)


EXAMPLES = [
    Example("Enough", [draw(Pit, "P", [(0, 0)], depth=mm(300))]),
    Example("Shallow", [draw(Pit, "P", [(0, 0)], depth=mm(299))], fails("P", mm(299), at=(0, 0))),
]
```

Put the number and its reason in `rules/pit_depth.toml`.

```toml
severity = "warning"
min_depth_mm = 300
why = "Ask for the inspection record below this depth of sand."
```

Run this beside your schema. It generates `kinds.py` and checks two examples.

```bash
lox check .
```

Return to the repository root. Run the west and two-night examples in one session with the checkout's [park files](../example/nightly).

```python
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import mkdtemp
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map
from example.nightly.source import seed, west

folder = Path(mkdtemp())
source = folder / "park.sqlite"
seed(source)
park = Use(Path("example/nightly"), only=Path("example/nightly/rules/pit_depth.py"))
with closing(sqlite3.connect(source)) as db:
    rows = west(db)  # covers.shell gives the surveyed west boundary in longitude, latitude nanodegrees.
with closing(Map.of_rows(park.schema, rows)) as on:
    with closing(Judge(on.schema, park.rule("pit.depth"))) as rule:
        out = rule.all(record_passes=True)
    assert not on.findings and not out.gaps
    assert [(f["key"], f["measured"]) for f in out.findings] == [("pit.depth/PA", 250)]
    assert out.passed == ["pit.depth/PB"]
```

## Bring in the rest

**Objects already in memory?** With `uv pip install shapely`, pass [columns](tables.md) of Shapely points and lines in degrees.
For your own lists `pits` and `chutes` numbered separately, leave the pit ids in `into` alone. The loader prefixes links too.

```python
from loxodrome.ext.tables import Table, open_map


def columns(rows, *names):
    return {name: [getattr(row, name) for row in rows] for name in ("id", "geometry", *names)}


points = Table(columns(pits, "depth_mm"), prefix="P", crs="OGC:CRS84", nulls={"depth_mm": "none"})
lines = Table(columns(chutes, "into"), prefix="C", crs="OGC:CRS84")
with closing(open_map(park.schema, recover=True, pit=points, chute=lines)) as on:
    issues = on.findings
```

To repeat the judgement after the connection closes, call [`on.keep("run.lox", judges)`](keep.md#from-an-open-map) inside the block. It returns the compiled report and saves the map with its coverage and schema findings.

Here a null depth means a mat. Judge inside the block as above. When a gap has a `cause`, find that `key` in `issues`. For a [window](coverage.md), keep every row touching it, with full drawings and links. Add `covers={"shell": corners}` in integer nanodegrees to declare the extent.

For JSON rows write one function per kind like [pits](../example/nightly/source.py). Use your schema's names. Copying `geometry` into a park with `foot` and `path` broke all five rows.
Write `[longitude, latitude]` in integer nanodegrees. Multiply `sand_cm` by ten for `depth`. Omitting the map's `units` gave `schema.missing_unit` even though the schema says mm.
A mat has **no sand depth** (write `"depth": None`), even if the export still has an old depth. An SQL NULL on sand means **unknown** (omit the key). This gives a gap on PD.
Both source tables had an A. Give the pit id PA and the chute CA. Sort track rows by slide and sequence before grouping. The exit came first in the file. Make one line with `"into": "PA"`.

The [nightly program](../example/nightly/run.py) asks the register only
about pits named by `pit.depth` findings. Outside the engine, save one
Search per question. Link every matching Visit by id. PE's empty list
measures zero. PF timed out and PG exceeded the request budget. Both
give gaps. Cache successes including empty lists by the full question.

Judge again with those rows. A [rule](../example/nightly/rules/search_recent.py)
has no clock. Subtract the original `asked_s` from the supplied `as_of_s`,
even on cache hits. A future reply or one over a day old gives a gap.
Visits themselves must be within 30 days.

## Compare two nights and send a CSV

```python
import json
import sys
from example.nightly.run import night
from example.nightly.sheet import sheet

first = night(source, folder, 1780354800)
with closing(sqlite3.connect(source)) as db, db:
    db.execute("UPDATE landing SET sand_cm=30 WHERE tag='A'")
    db.execute("UPDATE export SET taken_utc='2026-06-02T15:00:00Z'")
second = night(source, folder, 1780441200)
run = json.loads(second.read_text())
assert run["changes"]["fixed"] == ["pit.depth/PA"]
sheet(second, sys.stdout)
```

Save one JSON object per run. Keep `rows`, survey time, `versions`,
first report (`plan`), final `report` and `changes`. For each `one` in
`park.rules` keep `one.rule.version` and `one.settings` even on a quiet night.
[The runner](../example/judge.py) adds schema findings, fatal `problems`,
`stopped`, `tried` and `builds` (version and source digest by rule id) to the individual outcomes. It sums `not_in_data`
by column because JSON cannot use the original (rule, column) pairs as keys.

Group findings and gaps by [key](results.md#when-a-finding-disappears),
keeping repeats. A key is new, still there, changed or gone.
**Gone alone never means fixed.** A passing pit, a deleted pit and a mat
gave identical ordinary reports. Save `passed` and require a matching
active pass for each occurrence under unchanged terms.
For a window of the same survey, record passes on both runs. With `from collections import Counter`, `Counter(window.passed) - Counter(whole.passed)` must be empty.
Only a strictly newer survey (`data_utc`) can prove a fix. Equal, older or missing survey times leave it unconfirmed.

Schedule `python -m example.nightly target/nights`. Pass the printed path
to [`python -m example.nightly.sheet`](../example/nightly/sheet.py) for
CSV or [`python -m example.nightly.gate`](../example/nightly/gate.py) for yes or no.
List required rules in [required.txt](../example/nightly/required.txt) before the run. Allow a deliberate switch-off by name with `--allow-off pit.depth`.
Both read only the saved run. Copy the loaders, service calls, storage,
comparison and receivers. The library handles row recovery and records
passing measurements without knowing anything about the park.

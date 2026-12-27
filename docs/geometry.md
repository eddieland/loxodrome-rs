# A surveyed slide in the park

Create a Python package `park/` with empty `__init__.py` files in it and in
`park/rules/`. Work in its parent directory. Put this in `park/schema.toml`.

```toml
name = "park"
version = 2
crs = "OGC:CRS84"

[kind.Chute]
about = "A slide in the park."

[kind.Chute.run]
about = "From the platform down to the sand."
holds = "line_z"
required = true
unit = "mm"
datum = "park-bench-1"
severity = "error"
height_severity = "warning"
```

Choose a property name such as `run`. One kind has room for one drawing, including
any it inherits. Each kind and property needs an `about`. The file's version
is yours. The compiler writes layout 3. Use the same vertical datum for the
park, with whole heights in `m`, `mm` or `um`. The range in mm is −2147483648
through 2147483647. The engine does no datum conversion.

Put this in `park/data/park.json`. Every map and edit needs the same
`crs`. The table name is the class name in snake_case. Use unique string ids.

```json
{"crs":"OGC:CRS84","chute":[
  {"id":"west","run":[[2000000000,51000000000,900],[2000030000,51000000000,50]]}
]}
```

Positions give **longitude, latitude** in integer billionths of a degree.
Use at least two distinct positions for a line. Keep longitude in [−180°, 180°)
and latitude in [−90°, 90°]. Use longitude zero at a pole. Keep all vertices
within 20 km of the first. In Python, `position()` checks the combined east
and north offset against the same 20 km bound. An omitted or different
coordinate system refuses the map. Flat coordinates are reserved for later.

| holds | data for one vertex | type of a height in Python |
| --- | --- | --- |
| line | [longitude, latitude] | no height method |
| line_z | [longitude, latitude, height] | int |
| line_maybe_z | [longitude, latitude, height or null] | int or None |

Omit unit, datum and height_severity on a plain line. A `point` takes one
pair and has `place()`. A `polygon` takes `{"shell":[[0,0],[20000,0],[0,20000]]}`
and has `holds(place)` and `square_meters()`. With `required = false` the
property itself can be absent. Test for None before use.

Write `park/rules/chute_drop.py`. The module name matches the rule id with
dots replaced by underscores. The checker generates `park/kinds.py` for you.

```python
from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule
from park.kinds import Chute


@rule("chute.drop", version=1, limit=AtMost("max_drop_um"))
def chute_drop(chute: Chute) -> Measured:
    """The fall down a park slide stays small."""
    run = chute.run
    return Measured(run.start().height_um() - run.end().height_um()).at(run.end())


EXAMPLES = [
    Example("At the limit", [draw(Chute, "C", run=[[0, 0, 800], [2, 0, 0]])]),
    Example("One mm over", [draw(Chute, "C", run=[[0, 0, 801], [2, 0, 0]])], fails("C", 801000, at=(2, 0))),
]
```

Examples use **meters east and north** on the park drawing and the declared
unit for the third coordinate. Include a pass and a failure. The failure
gives the measured value and the pin in drawing meters. `height_um()` always
returns micrometers. For a place between vertices use `run.height_at(place)`
for a Length, or `run.heightAt(place)` in TypeScript. A missing sample
needed for interpolation gives a gap. The place must belong to this survey.
Use `run.knows_height(place)` in Python or Rust, `run.knowsHeight(place)`
in TypeScript, to check first. Zero is a known height. At an original
vertex only that observation matters. Between vertices both must be
known. A rejected survey still has its schema finding. The probe alone
adds no gap. See [two crossings](../tests/park/rules/chute_surveys.py).
A `whole number` property can also use `required = true` and `severity`.
A missing required number gives `schema.required`. `length()` gives a Length measured in plan.

Put the limit in `park/rules/chute_drop.toml`.

```toml
severity = "error"
max_drop_um = 800000
why = "One platform step"
```

Run `lox check park`, then `lox try park/rules/chute_drop.py --map park/data/park.json`.
For the map here, expect one failure on west at 850000 um against a limit of
800000 um. A successful check of the rule exits with status 0, even when
`lox try` finds a slide over the limit.
In a checkout prefix each command with `uv run`. Rust uses
`chute.run().start().height_um()`, TypeScript `chute.run.start().heightUm()`.
Their optional values use Option and null. The compiler takes the reads
from the rule. A branch that skips a broken height can still measure length.

A broken survey gives one `schema.height` finding per slide. A blocked
judgement has a gap whose `cause` is that finding's key. If a required drawing
is missing or unusable, `schema.geometry` names the thing to fix and every
applicable rule gives it a linked gap, even a rule that reads only a number.
Both severities default to error. Changing severity leaves the gap in place.
For a temporary exception in a profile, write

```toml
["schema.height"]
severity = "warning"
why = "Survey in progress"
[["schema.height".except]]
where = { kind = "chute", id = "west", property = "run" }
severity = "info"
why = "West is fenced off"
```

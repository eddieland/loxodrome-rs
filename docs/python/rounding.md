# How rounding works

## Current behaviour

By default the engine rounds a measured length to the limit’s unit
**before** comparing it. You can [compare the full reading](#exact-comparison)
and keep the same unit in settings and reports.

```{include} ../wiki/Exact-positions.md
:start-after: "## Two grids and a limit"
:end-before: "![Side view"
```

```{include} ../../contract.md
:start-after: "(engine/src/session.rs) says it."
:end-before: "## Measurements in a module of their own"
```

## A half in two units

```python
from loxodrome.rules import Length, mm

assert Length(500.5, "um").count("um") == 501
assert mm(0.5005).count("um") == 500
assert mm(-2.5).rounded("mm").count("mm") == -3

length = mm(3700)
assert length.rounded("m").count("m") == 4
assert length.rounded("mm").count("mm") < 4000
```

With the default comparison and a minimum of four metres,
3.7 metres rounds to four and passes. At a minimum of 4,000 millimetres,
the same length rounds to 3,700 and fails.

## Exact comparison

Use `AtLeast("min_room_m", Length, exact=True)` to compare the full
reading. With a minimum of 4 m, 3.7 m now fails and 4 m still passes.
The engine uses the value the rule returns. It cannot restore precision
lost when loading a row or drawing a point on the grid.

If the rule leaves `exact` unset, you can put `min_room_m = "exact"`
under `[comparison]` in its TOML file. Keep the number in the usual
place. An explicit choice in code and one in the file must agree.
Counts stay whole.

For an exact maximum of 1500 mm, a finding can show 1500.3 mm.
In the [report](read.md), check `limit.comparison`. With
`--record-passes`, a rule with an exact limit also gives
`pass_readings` beside `passed`.

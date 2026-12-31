# How rounding works

## Current behaviour

By default the engine rounds a measured length to the limit’s unit
**before** comparing it. You can [compare the full reading](#exact-comparison)
and keep the same unit in settings and reports.

In a plain check, `round_to=mm(5)` rounds directly to the nearest 5 mm.
A reading of 12.5 mm becomes 15 mm and −12.5 mm becomes −15 mm.
Choose a positive step in the named unit. For example, `round_to=mm(0.5)`
rounds 12.25 mm to 12.5 mm. Keep the limit, its range endpoints, exceptions
and profile values in whole units that are multiples of the step.

```{include} ../wiki/Exact-positions.md
:start-after: "## Two grids and a limit"
:end-before: "![Side view"
```

```{include} ../../contract.md
:start-after: "(engine/src/session.rs) says it."
:end-before: "## Measurements in a module of their own"
```

## What the height check can still see

In a new example, a millimetre survey accepts `2000.0` and refuses
`2000.5`. Two steps can lose a fraction before the check.

- Python keeps the original count for a height drawn directly with
  `mm(2000.0000001)`, so the example fails the check. In a rule that returns
  `Measured`, the `Length` itself has already rounded to whole micrometres.
  Arithmetic such as
  `mm(2000.0000001) + mm(0)` uses that rounded value and gives 2000 mm.
  Arithmetic can also produce a fraction. The check sees any fraction
  that survives, as it does with `Length.of_base(2000000.25)`.
- A JSON decoder or a floating-point column can round a decimal to
  the nearest representable float. For example, `2000.00000000000001`
  becomes `2000.0` in a double. The check sees only the decoded value.
  Check the original digits before converting if they matter.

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

Use `AtLeast("min_room_m", Length, value=4, exact=True)` to compare the full
reading. With a minimum of 4 m, 3.7 m now fails and 4 m still passes.
The engine uses the value the rule returns. It cannot restore precision
lost when loading a row or drawing a point on the grid.

If you keep settings in a TOML file, you can put `min_room_m = "exact"`
under `[comparison]` there. An explicit choice in code and one in the file must agree.
Counts stay whole.

For an exact maximum of 1500 mm, a finding can show 1500.3 mm.
In the [report](read.md), check `limit.comparison`. With
`--record-passes`, a rule with an exact limit also gives
`pass_readings` beside `passed`.

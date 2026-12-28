# How rounding works

## Current behaviour

The engine rounds a measured length to the limit’s unit **before**
comparing it. Choose the unit to match the precision the rule requires.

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

Choose the unit in the limit name with care. At a minimum of four metres,
3.7 metres rounds to four and passes. At a minimum of 4,000 millimetres,
the same length rounds to 3,700 and fails.

## Proposed exact comparison

A proposed change would compare the unrounded measurement with the limit
by default. A measured 3.7 m would then fail either minimum above.
That proposal is separate from the behaviour of this checkout.
It would not restore precision already lost when loading a row.

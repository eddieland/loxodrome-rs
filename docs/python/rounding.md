# How rounding works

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
```

Choose the unit in the limit name with care. At a minimum of four metres,
3.7 metres rounds to four and passes. At a minimum of 4,000 millimetres,
the same length rounds to 3,700 and fails.

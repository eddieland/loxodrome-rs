# Write a Python rule as plain checks

Put the map subjects first, then the numbers. A limit tells the engine how to
compare a reading. A setting gives the rule a value it can use in ordinary
Python. These are the checks for the [park chute](../tests/plain/rules/chute_run.py).

```python
from loxodrome.rules import AtMost, Height, Length, Result, Skip, check, height_at, limit, mm, rule, setting
from loxodrome.rules import Example, draw, fails, no_verdict
from tests.park.kinds import Chute


@rule("chute.run", version=1, severity="error")
def chute_run(
    chute: Chute,
    max_start_mm: AtMost[Height] = limit(
        mm(2000), round_to=mm(1), range=(mm(1500), mm(2500)), why="Height of the platform"
    ),
    max_end_mm: AtMost[Height] = limit(mm(300), round_to=mm(1), range=(mm(100), mm(500)), why="One step down"),
    min_run_mm: Length = setting(mm(1000), range=(mm(500), mm(1500)), why="Exclude short steps"),
) -> Result:
    """Both ends of a ride must be low enough."""
    if chute.length().rounded("mm") < min_run_mm:
        return Skip("short ride")
    start = height_at(chute, chute.start())
    end = height_at(chute, chute.end())
    return check(start <= max_start_mm, end <= max_end_mm)


EXAMPLES = [
    Example("At both limits", [draw(Chute, "C", geometry=[(0, 0, mm(2000)), (2, 0, mm(300))])]),
    Example(
        "Platform one millimetre too high",
        [draw(Chute, "C", geometry=[(0, 0, mm(2001)), (2, 0, mm(300))])],
        fails("C", mm(2001), at=(0, 0)).breaking("max_start_mm"),
    ),
    Example(
        "High exit",
        [draw(Chute, "C", geometry=[(0, 0, mm(2000)), (2, 0, mm(301))])],
        fails("C", mm(301), at=(0, 0)).breaking("max_end_mm"),
    ),
    Example("No heights", [draw(Chute, "C", [(0, 0), (2, 0)])], no_verdict("C", "missing_height")),
]
```

These two limits refer to levels above the survey datum. For a drop,
[subtract two heights](heights.md) and compare the length with a length limit.

The high platform example expects a finding on chute C at its start.
`fails` gives the measured height, and `breaking` names the limit it exceeds.

Give `check` every comparison once, separated by commas. Python's `and` and
`or` can discard a reading. A comparison with a limit raises if used as a
truth value. The first limit in the signature leads the finding even if the
comparisons are written in another order. Write examples where only one end
fails, and one where both fail. Types alone cannot catch swapped readings.

| Limit | Sign | Word |
| --- | --- | --- |
| `AtMost` | `x <= high` | `at_most(x, high)` |
| `AtLeast` | `x >= low` | `at_least(x, low)` |
| `Below` | `x < high` | `below(x, high)` |
| `Above` | `x > low` | `above(x, low)` |

Import the words you use directly from `loxodrome.rules`. For a point,
`distance(a, b)` uses its place. Pin a finding with `at=post` and show a
second place with `beside=place`. A [local helper](../tests/plain/rules/post_apron.py)
can take a limit of the same type.

If a reading can be `None`, assign it to a local variable and test it before
comparing it. Import `Gap` from `loxodrome.rules` to report missing evidence.

```python
depth = pit.depth
if depth is None:
    return Gap("cannot_measure", pit)
return check(depth <= depth_mm)
```

Use `Skip("short ride")` when the rule doesn't apply. Give every `Skip` a reason.
Format 3 omits that reason from reports and needs a numeric verdict. Use
`emit(other, lambda: check(…), along=place)` at a station and finish with `Done()`.

## Choose the numbers

Write literals so the build can read them before importing the examples.
Keep the unit suffix for bare numbers in profiles and reports. With
`round_to=mm(1)`, a reading of 300.4 mm passes a maximum of 300 mm.
With `exact=True` it fails. Format 3 can round only to one named unit.
Other positive steps need format 4 in 0.2.0. See [units](units.md) for
slope, area and speed limits.
A count such as `crowded_at: Below[int] = limit(2, why="Two at once")`
takes neither option. A setting also takes neither.

Keep all values, reasons and ranges together. For [a settings file](limits.md)
or shared limits, move the settings including severity and exceptions to
TOML. Leave `limit(exact=True)` or `limit(round_to=mm(1))` in the signature,
`limit()` for a count and `setting()` for an input. Profiles override the same
names as before. Existing `Measured` rules and forbidden bands continue to work.

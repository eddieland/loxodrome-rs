# Write a Python rule as plain checks

Put the map subjects first, then the numbers. A limit tells the engine how to
compare a reading. A setting gives the rule a value it can use in ordinary
Python. These are the checks for the [park chute](../tests/plain/rules/chute_run.py).
To bring a rule from 0.1.1 to this form, see [old and new side by side](rewrite-0.2.md).

```python
from loxodrome.rules import AtMost, Height, Length, Result, Skip, check, height_at, limit, mm, rule, setting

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
```

Its examples go below it. They also import `Example`, `draw`, `fails` and
`no_verdict` from `loxodrome.rules`.

```python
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

## Decide without a number

When the question is whether a survey exists, the absence of a survey
can itself be the fault. Give the rule no limits and return a decision.

```python
from loxodrome.rules import Fail, Pass, Result, Skip, knows_height, mm, rule

from tests.park.kinds import Chute


@rule("chute.survey", version=1, severity="error")
def survey(chute: Chute) -> Result:
    """Check the survey at the start of a ride."""
    if chute.length() < mm(1000):
        return Skip("short ride")
    known = knows_height(chute, chute.start())
    return Pass() if known else Fail("survey missing", at=chute)
```

Expect `fails("C", "survey missing", at=(0, 0))` for an unsurveyed ride
starting at the origin. A line pins its start. Use a place to pin another
point or add witnesses such as `end=chute.end()`. A failure names the reason
in the report. It has no reading, unit, limit or difference.

Give `Fail` and `Skip` literal text, one line of at most 512 UTF-8 bytes,
with some visible text and no control characters. This keeps reasons in the
rule and lets changing map details stay in the subjects and pins.
Use `Skip("short ride")` when the rule doesn't apply. Request `--record-skips`
to keep these reasons and `--record-passes` for successful checks. A `Gap`
means there was too little evidence to decide. Gaps are always reported.

A rule with limits must use `check` on every path that decides. Even a
single `Pass()` there could silently bypass a comparison. Both kinds may
use settings, severity exceptions, trial, off, gaps and skips. For separate
answers use `emit(other, lambda: Fail("survey missing", at=place), along=place)`
at each station. Finish with `return Done()` or a bare `return`. Returning
a separate answer such as `Skip("late")` could discard earlier emissions.
Declare `-> Result` on a helper that decides without limits. Return its answer
with `return decide(chute)` or write `emit(other, lambda: decide(chute))`.
The lambda keeps any gap on that emission. Rebuild the rules for 0.2.0.
Every pair rule uses format 4, even a numeric check with `exact=True`.
The 0.1.1 host cannot run the pair search. The new host still reads
format 3 modules and replays their original answers.

## Choose the numbers

Write literals so the build can read them before importing the examples.
Keep the unit suffix for bare numbers in profiles and reports. With
`round_to=mm(1)`, a reading of 300.4 mm passes a maximum of 300 mm.
With `exact=True` it fails. With `round_to=mm(5)`, 302 mm rounds to 300 mm
and 302.5 mm to 305 mm. Half steps round away from zero. Use a positive
step in the named unit. For a half millimetre write `round_to=mm(0.5)`.
Give the limit, range endpoints, exceptions and profile values in whole
units that are multiples of the step.
See [units](units.md) for slope, area and speed limits.
A count such as `crowded_at: Below[int] = limit(2, why="Two at once")`
takes neither option. A setting also takes neither.

Keep all values, reasons and ranges together. For [a settings file](limits.md)
or shared limits, move the settings including severity and exceptions to
TOML. Leave `limit(exact=True)` or `limit(round_to=mm(1))` in the signature,
`limit()` for a count and `setting()` for an input. Profiles override the same
names as before. Existing `Measured` rules and forbidden bands continue to work.

## Judge both ends of a link

If a rule is about a chute and the pit it leads into, name the link in
`each=` and take both. The kind that declares the link comes first.

```python
from loxodrome.rules import AtMost, Example, Length, Result, check, distance, draw, fails, limit, mm, rule

from tests.park.kinds import Chute, Pit


@rule("chute.reach", version=1, each=Chute.into, severity="error")
def chute_reach(
    chute: Chute,
    pit: Pit,
    max_gap_mm: AtMost[Length] = limit(mm(200), round_to=mm(1), why="One step"),
) -> Result:
    """A chute ends close to its pit."""
    return check(distance(chute.end(), pit) <= max_gap_mm, at=chute.end())


SAND = draw(Pit, "P", [(2, 0), (4, 0), (4, 2), (2, 2)])
EXAMPLES = [
    Example("Ends at the sand", [draw(Chute, "C", [(0, 0), (2, 0)], into="P"), SAND]),
    Example(
        "Ends one metre before it",
        [draw(Chute, "C", [(0, 0), (1, 0)], into="P"), SAND],
        fails("C/P", mm(1000), at=(1, 0)),
    ),
]
```

The key of a finding now names both ends. With `chute: Chute` alone it is
`chute.reach/C`, and with `each=Chute.into` it is `chute.reach/C/P`. If you
change a rule that is in use, raise its version and expect the new keys in
its examples and in a comparison with an earlier report.

A list such as `each=Frame.posts` gives one check for each post of a frame,
as in the [tether rule](../tests/plain/rules/post_tether.py).

## Judge a pair

Use `each=pairs(…)` when two things belong together because they are near each
other. It judges all of them within the distance, also those that a link joins.
Use `each=Frame.posts` when the link decides, however far apart its two ends are.

```python
from loxodrome.rules import AtLeast, Length, Result, check, distance, limit, m, mm, pairs, rule

from kinds import Post


@rule("post.pair", version=1, each=pairs(Post, within=m(2)), severity="error")
def post_pair(
    post: Post,
    other: Post,
    min_apart_mm: AtLeast[Length] = limit(
        mm(1000), round_to=mm(1), range=(mm(500), mm(1500)), why="Leave room to walk."
    ),
) -> Result:
    """Posts stand far enough apart."""
    return check(distance(post, other) >= min_apart_mm, at=post, beside=other)
```

Two different posts at most two metres apart get one check, even if they
stand at the same spot. The smaller map id comes first, in UTF-8 byte order.
For posts B and A, the key is `post.pair/A@B`. The pin is on A and `beside`
points to B. When replacing a loop, keep any existing witness name, such
as `other=other` in the [tested rule](../tests/plain/rules/post_pair.py).
That rule leaves out `at=post` so `explain` still shows the default pin.
A lone post has no comparison and earns no pass.

`within` chooses which pairs the rule judges, including the boundary.
A pair farther apart gets no verdict. `m(2)` means `meters(2)` and supplies
the rule's reach. For `could_grow=Gap("horizon", other)`, `within` also
supplies the horizon. Leave out the `reach` and `horizon` decorator options.

For two posts the engine searches a little wider, then measures in each
post's local plane. The shorter distance decides membership and gives
the same reading for `distance(post, other)` and `distance(other, post)`.
Changing ids can move the pin but leaves that distance alone.

A loop using `near` measures from the searching post's plane. Moving a rule
from a loop to `pairs` can change a verdict right at the search or rounding
boundary. The pair distance can differ from `post.distance_to(other)` by
about a micrometre. For example, at `[0, 45000000000]` and
`[6355, 45000007782]` the loop starting at the first post measures
999.500184 mm and the pair measures 999.499319 mm. Rounded to millimetres,
the loop passes a 1000 mm minimum and the pair fails.

The build and profiles check only limits compared directly with
`distance(post, other)` in either order. Defaults, range ends and exceptions
must all fit within the radius.
For a rounded `>` or `<=`, allow another half step. For instance, 1000.094 mm
rounds to 1000 mm and fails `> 1000`, so use at least `within=m(1.0005)`
when rounding to millimetres. For `>=` or `<` the change happens below
the limit. Exact comparisons need no rounding allowance.

A 2000 mm height difference limit is fine with a one-metre radius.
The guard skips calculations such as `distance(a, b) - mm(250) >= min_mm`,
so set `within` wide enough to cover the extra 250 mm.

For `each=pairs(Post, Slide, within=m(2))`, take `post: Post, slide: Slide`.
Every post gets each slide within two metres of it, even a slide with a
smaller id. The order follows the two kinds. The kinds must be disjoint.
Since every slide is a frame, use `pairs(Frame, within=m(2))` to check all
frames, including slides, once per pair.

Each kind must declare a drawing in the schema. Optional drawings work
as in `near`. A post without its drawing cannot start the search and gets
a `missing_value` gap. An undrawn neighbour leaves known matches available.
A breach still stands, but a pass or an empty answer becomes a gap naming
the undrawn neighbour.

A pair can also have a verdict without a number. For example, check
whether nearby signs agree on who can play.

```python
from loxodrome.rules import Fail, Pass, Result, Skip, m, pairs, rule

from kinds import Post


@rule("post.signs", version=1, each=pairs(Post, within=m(2)), severity="warning")
def signs(post: Post, other: Post) -> Result:
    """Check the age signs on nearby posts."""
    if post.age_group is None or other.age_group is None:
        return Skip("no age sign")
    return Pass() if post.age_group == other.age_group else Fail("different age signs", at=post)
```

A skip moves on to the next partner. `--record-skips` keeps its pair key
and reason. A decision rule can also use `emit(other, lambda: decide(post, other))`
and finish with `return Done()`. Send the answer to the second member of
the pair. For a numeric pair, return the check directly.

Suppose A is near B and C. A and B have different age signs, and the
survey omits C’s `age_group` value. Returning the answer above gives
**only a gap on A**. That gap discards all of A’s answers, including the
known failure on A@B. To keep both the failure on A@B and a gap on A@C,
read the signs inside the `emit` lambda. For the same scope with a numeric
check, use a loop with `emit(other, lambda: check(…))`.

An explicit `null` means the post has no sign. The rule skips that pair.
A missing value or a missing column leaves the question unanswered.

A search across the survey edge gives the searching post an `outside_coverage`
gap. Selecting B alone can leave an `owner_not_selected` gap on A@B.

### When to keep the loop

To count **all** neighbours of each post, use ordinary `near(Post, post, m(2))`.
For a loop that only visits pairs owned by this post, use the following form.
Here the first matching partner ends the search.

```python
for other in near(Post, post, m(2), once_per_pair=True):
    emit(other, check(distance(post, other) >= min_apart_mm, other=other))
    break
return Done()
```

Use this option directly in a `for` loop over the same kind. It yields only
larger ids, nearest first. Existing `post.precedes(other)` guards still work.

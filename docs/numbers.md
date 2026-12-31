# Write a rule with several numbers

For Python write the number where you declare the limit, as in the
[tree example](tree-example.md). The park shares a [settings file](settings-decorator.md)
across languages. Read [the three reviews](limits.md) to see edits to those files.
A **profile** is a separate file that chooses local values without changing the examples.

## Full readings

A quantity rounds to the nearest unit in its limit name by default.
Halfway values round away from zero. At a maximum of 1500 mm, a
reading of 1500.3 mm passes. Choose the full reading to make it fail.

A compiled rule keeps its comparison when an adjacent settings file
changes only the value. This also holds on replay. To change a choice
made in settings, name the limit under `[comparison]`. A choice in
code still applies. Use an updated reader for a module that uses this
option. Older readers can reject the new fields.

If the primary count itself is named `comparison`, keep its value
and choose the mode of any other limits in code.

| Language | Full reading | Nearest mm |
| --- | --- | --- |
| Python | `AtMost("max_gap_mm", Length, exact=True)` | `AtMost("max_gap_mm", Length, exact=False)` |
| TypeScript | `atMost("max_gap_mm", Length, { exact: true })` | `atMost("max_gap_mm", Length, { exact: false })` |
| Rust | `AtMost("max_gap_mm").exact()` | `AtMost("max_gap_mm").rounded()` |

The same choice works for `AtLeast`, `Below`, `Above` and `Band`.
In Rust put it before `.number()` for an additional limit.
Or leave the choice out of the code and put it at the end of the
rule's TOML file. For two limits you can mix the two comparisons.

```toml
[comparison]
max_start_mm = "exact"
max_end_mm = "rounded"
```

Name a band by its first end. Both ends use one reading. A conflict
with code is an error. Inputs have no comparison. Counts stay whole.
An exception or profile can change the number and keeps the comparison.

Full precision means the number the rule returned. A distance can
contain fractions of a micrometre. At 1500.03 mm the maximum fails.
Measured equality passes. The map has already placed the points on a
grid. A line drawn to be 1500 mm can measure a little more or less
after a move or turn. No extra allowance applies. See [the six
readings](exact-limits.md).

See the same tether limit in [Python](../tests/park/rules/post_tether.py),
[TypeScript](../tests/park/rules/post_tether.ts) and
[Rust](../tests/park/rules/post_tether.rs). The [map](../tests/park/tethers.json)
gives one post at 1499.696 mm and another at 1500.253 mm.

For an exact finding use `fails("C", mm(1500.3), at=(0, 0))`.
If a drawing varies between test locations, append `.within(mm(0.2))`
to the expected finding in Python or TypeScript, or `.within(mm(0.2))`
after `.fails(…)` in Rust. This allows variation in the example's
number alone. The checker compares in base units. Both ends of the
tolerance pass. The verdict must hold at every test location. Use a
known quantity to test equality. Leave room for the grid when testing
a drawing on either side. Where the checker requires an edge pair,
give a pass and a failure within one named unit of each exact edge.

## Angular limits

Use [the Angle table and helpers](geometry.md#turns-at-corners).
On `@rule`, a limit of
`AtMost("max_bend_deg", Angle, value=90, why="Leave a rider room to turn")`
passes 90.286° by default. At 90.5° it compares 91°. A signed −90.5°
compares −91°. For finer settings name the limit `max_bend_mdeg` and
write `value=90000` for 90°. Both settings take whole numbers.

As with lengths, a unit on a recorded number [keeps every digit](units.md).
The helpers scale one degree by the measured number and retain fractional
millidegrees. With `exact=True` on the 90° limit, 90° passes and
90.286° fails. Even 90.00000000000006° fails. If the rule
allows for [grid error](geometry.md#how-short-is-too-short), use an
exact `max_bend_mdeg` of 90019 for legs of at least 1 m or 90002 for
legs of at least 10 m.

The [example](../tests/park/rules/chute_bend.py)
uses `fails("C", Angle(90.286, "deg"), at=(10, 0)).within(Angle(5, "mdeg"))`.
That tolerance checks the example reading only.

## When equality fails

Write the condition that passes. `AtMost` permits equality and `Below`
requires less. `AtLeast` permits equality and `Above` requires more.
The [post load](../tests/park/rules/post_load.py) rule uses
`Below("crowded_at")` with `crowded_at = 2`. One passes and two fail.
Give both examples. Rust uses the same names and TypeScript uses
`below` and `above`. These also work in `numbers`.

## Fail between two values

At a crossing, up to 1 m counts as one level and 3 m leaves room to pass.
Use `Band("level_mm", "room_mm", Length)` in Python,
`band("level_mm", "room_mm", Length)` in TypeScript or
`Band("level_mm", "room_mm")` on a Rust `Rule<Length>`.
[The file](../tests/park/rules/chute_band.toml) sets the first end
at the top and the second under `[numbers]`. Give each its own reason
and range. An exception or profile can set either or both by name.
For an exact quantity the lower end must be below the upper end.
For counts or rounded quantities leave a whole value inside. Check exceptions together,
including a place and its parent when the schema allows nested places.

Return the clearance once. For an additional band use `also` with its first
name. Test passes at 1000 and 3000 and findings at 1001 and 2999.
With an unknown selector, try each possible pair together. A finding
gives the lower end in `limit` and the matching upper end in `limit.upper`,
each with the exception that set it.

## Share a number

Use the settings file to reference a number by name. This keeps a single
value, range and reason in the schema. In Python declare the limit as
`AtLeast("min_room_mm", Length)` and leave all settings in the file.

Review walking space once in the folder's `schema.toml`.

```toml
[shared]
passage_mm = { of = "Length", value = 1500, range = [500, 2000], why = "Walking space around a post" }
```

Both [post.room](../tests/park/rules/post_room.toml) and
[post.clear](../tests/park/rules/post_clear.toml) write
`min_room_mm = "passage_mm"`. Use a quoted name in place of the whole
entry under `[numbers]` for another limit or a band's upper end.
Keep `why` and `range` with the shared value. Omit `of` for counts.
Names must match the quantity and unit. Use no expressions or chains.
Rebuild after changing the schema.

A profile changes both rules together. Use the **schema version** here.

```toml
[shared]
version = 2
passage_mm = 1800
why = "More visitors at weekends"
```

A choice under a rule's own id overrides the shared default for that rule.
Exceptions still apply. Examples keep the original values.

## Change a number

Here is the entire file `rules/chute_run.toml` in the invented park.

```toml
severity = "error"
max_start_mm = 2000
range = [1500, 2500]
why = "Height of the platform"
except = [{ any = [{ staffed = true }, { has_rail = true }], max_end_mm = 450 }]

[numbers]
min_run_mm = { value = 1000, range = [500, 1500], why = "Exclude short steps" }
max_end_mm = { value = 300, range = [100, 500], why = "One step down" }
```

The first limit and its range and reason stay at the top. Put each further
number under `[numbers]`. Every value is a whole number in the unit at the
end of its name. A count needs no unit. A range includes both ends. Without
a range only the author can set that number. To change an author default,
edit its value and reason, update the edge examples and bump the rule version
when verdicts change. Run `make try rule=tests/park/rules/chute_run.py`.

To choose a different minimum run locally, save this as `short.toml`.

```toml
["chute.run"]
version = 1
min_run_mm = 700
why = "Count the short rides too"
```

After `make try` above, judge just this rule on the park rides.

```bash
cargo run -q --locked -p loxodrome-host --bin lox-judge -- \
  --profile short.toml target/try/tests/park/schema.json \
  tests/park/rides.json target/try/tests/park/chute_run.wasm
```

Ride `h` now counts and breaks `max_start_mm`.
Keep `[numbers]` in the rule file. In a profile, `["chute.run".numbers]` would create a nested table.
Put `min_run_mm = 700` directly under `["chute.run"]` as above. One reason and version cover all changes to that
rule. The engine refuses a profile for another rule version. Check the
values again when the rule changes. The schema has its own version.

## Add an exception

In the park, each Chute has required yes-or-no properties including
`staffed` and `has_rail`. Each can still be missing from incomplete data.
The schema lists both names at the top in `limits_by`. For another schema add
the names there first. Here is an exception in a profile.

```toml
["chute.run"]
version = 1
why = "Keep the exit low without help"
except = [{ where = { staffed = false, has_rail = false }, max_end_mm = 200 }]
```

Use `where` for all entries together. Use `any` for alternatives, each of
which can itself require several entries. Give an exception exactly one of
the two. Use bare booleans for flags and quoted text for choices and link
ids. Put `except` **above** `[numbers]` in the rule file. You can change
either limit, both, severity or `off`. Profile exceptions extend the rule's
list. At the same place only fields the profile sets replace earlier ones.
For example, setting the platform limit for staff leaves the exit exception
in force. Inputs apply to the whole rule.
Use `where = { style = false }` for a gate whose optional choice has no
style, or `where = { corner = false }` for an optional link to no corner.
A missing field still leaves all possible answers open, including none.
A flag keeps its boolean meaning. An explicit null on an optional flag
matches neither boolean. An earlier
selector in `limits_by` takes precedence between two single-property matches.
Naming both together takes precedence over either.

## When the flag is missing

Suppose a ride starts at 2000 mm and ends at 300 mm. Replace the exception
in the rule file above with these two.

```toml
except = [
  { where = { staffed = true }, max_start_mm = 1900, max_end_mm = 350, severity = "info" },
  { where = { staffed = false }, max_start_mm = 2100, max_end_mm = 250, severity = "error" },
]
```

| Staffed | Platform | Exit | Verdict |
| --- | --- | --- | --- |
| Yes | 2000 exceeds 1900 | 300 fits | Finding, info |
| No | 2000 fits | 300 exceeds 250 | Finding, error |

With staffing unknown, **the ride fails either way**. Keep the limits
together for each possible answer. Combining 2100 and 350 would invent a
place where this ride passes.

* Give one finding. Prefer a limit that breaks in every case. If none does,
  name the first possible breach in declaration order, primary first. This
  works even when one limit counts posts and another measures a length.
* Here `limit.name` is `max_start_mm`, `limit.certain` is false and
  `limit.alternatives` is `["max_end_mm"]`. The list contains every other
  limit that can break, in declaration order, including simultaneous
  breaches. It is empty when there are no others. The verdict is certain
  even if the named limit varies.
* Give the measurement and unit of that limit. Show the loosest setting
  it actually breaks and the exception that supplied it. Here those are
  2000 mm, 1900 mm and `{"staffed":"true"}`. Use the highest severity
  among possible failures, here `error`. A pass contributes no severity.
* The engine checks each end of a link separately. If either end must
  fail, the link fails. Prefer an individually certain breach, then the
  failing end with higher severity, then declaration order.
  For the same limit at both ends, prefer the stricter setting on a tie.

If every case passes, the ride passes. If some pass and some fail, the gap
names the first unknown in `limits_by` whose value can change pass to fail
while all other values stay fixed. For example, if staffing changes only
severity and the rail alone changes the verdict, `about` is `has_rail`.
Switching the rule off counts as a pass for this comparison.

[The park test](../tests/test_combinations.py) checks every completion of
three flags, including nested places, against fresh runs and settings edits.

### When both ends share an unknown parent

In the [width test](../engine/src/judge_tests.rs), a 90 mm link joins A
and B in the same court. The court's parent sets the minimum at each end.

| Court's parent | Minimum at A | Minimum at B | Failing end |
| --- | ---: | ---: | --- |
| North | 100 mm | 80 mm | A |
| South or explicitly no parent | 80 mm | 100 mm | B |

The link fails either way. If the court's `within` field is omitted, the
engine reports **one `missing_link` gap** for the pair with `about` set to
`within`. It checks the two ends separately, so it allows A to pass outside
North and B to pass inside North. The court cannot be in both places.
Supplying the parent, including an explicit `null` when there is none,
gives one finding.

## Write the code

A rule returns the primary measurement. Declare additional inputs and limits
in `numbers`. Read an input with `setting`. Give each additional limit its
own measurement with `also`, once on every path that returns a measurement.
Write each setting as a literal. A band takes `value` and `upper_value`.
For a limit in millimetres you can spell `2000` as `mm(2000)`.
The engine applies each comparison separately at the same place.
For each subject or emitted target, the engine compares all limits together.
Here is a Python-only version of the park rule. In a copy of the park,
save it as `tests/park/rules/chute_run.py` without a TOML file.

```python
from loxodrome.rules import (
    AtMost,
    Drawn,
    Example,
    Input,
    Length,
    Measured,
    When,
    also,
    draw,
    fails,
    mm,
    no_verdict,
    rule,
    setting,
)
from tests.park.kinds import Chute


@rule(
    "chute.run",
    version=1,
    severity="error",
    limit=AtMost("max_start_mm", Length, value=2000, range=(1500, 2500), why="Height of the platform"),
    numbers=[
        Input("min_run_mm", Length, value=1000, range=(500, 1500), why="Exclude short steps"),
        AtMost("max_end_mm", Length, value=300, range=(100, 500), why="One step down"),
    ],
    exceptions=[When(any_of=[{"staffed": True}, {"has_rail": True}], limits={"max_end_mm": 450})],
)
def chute_run(chute: Chute) -> Measured:
    """Both ends of a ride must be low enough."""
    if chute.geometry.length().rounded("mm") < setting("min_run_mm", Length):
        return Measured.nothing()
    also("max_end_mm", chute.geometry.height_at(chute.end()))
    return Measured(chute.geometry.height_at(chute.start()))


def ride(start: int, end: int, rail: bool = False) -> Drawn:
    """Draw a two-metre ride with no staff at the exit."""
    return draw(Chute, "C", geometry=[(0, 0, mm(start)), (2, 0, mm(end))], staffed=False, has_rail=rail)


EXAMPLES = [
    Example("At both limits", [ride(2000, 300)]),
    Example("Platform", [ride(2001, 300)], fails("C", mm(2001), at=(0, 0)).breaking("max_start_mm")),
    Example("Exit", [ride(1900, 301)], fails("C", mm(301), at=(0, 0)).breaking("max_end_mm")),
    Example("Rail", [ride(1900, 450, True)]),
    Example("Short step", [draw(Chute, "C", [(0, 0), (0.999, 0)])]),
    Example("Just long enough", [draw(Chute, "C", [(0, 0), (1, 0)])], no_verdict("C", "missing_height")),
]
```

Drawing coordinates are metres east and north. The last two drawings omit
vertex heights. The short one passes without needing heights. The next one needs
them and expects an explicit gap. A drawing can move by a fraction of a
millimetre when rotated. Here the rule counts the run to the nearest
millimetre before applying the cutoff, so 1 m reliably counts.

For each `AtMost` or `AtLeast` show a pass at its default and a finding
one unit beyond. Keep the other limits satisfied. One pass can demonstrate two edges.
Test each exception, missing data, and the input's effect as well.
`AtLeast` reverses the boundary. For counts omit `Length` in declarations
and reads. A search with `near` still needs a fixed `reach` covering the
largest permitted distance. See [the rule guide](../RULES.md) for drawings,
missing values and commands.

| Operation | Rust | TypeScript |
| --- | --- | --- |
| Declare | `.numbers(&[input::<Length>("min_run_mm"), AtMost::<Length>("max_end_mm").number()])` | `numbers: [input("min_run_mm", Length), atMost("max_end_mm", Length)]` |
| Read | `RULE.setting::<Length>("min_run_mm")` | `setting("min_run_mm", Length)` |
| Measure | `RULE.also("max_end_mm", chute.geometry().height_at(chute.end())?);` | `also("max_end_mm", chute.geometry.heightAt(chute.end()));` |
| Expect | `.fails("C", mm(301.0), (0.0, 0.0)).breaking("max_end_mm")` | `fails("C", mm(301), [0, 0], {}, "max_end_mm")` |

See the complete [Python](../tests/park/rules/chute_run.py),
[Rust](../tests/park/rules/chute_run.rs) and
[TypeScript](../tests/park/rules/chute_run.ts) versions.

## When to run again

For repeated review, keep the same whole map and the same loaded rule. Call
`remember` once before the first pass. After each edit, give `lay` the whole
replacement profile or settings text and judge again. An invalid edit leaves
the last working settings in place.

| What changed | Does the rule measure again? |
| --- | --- |
| Either height limit, including an exception | No. Compare the saved heights again. |
| The minimum run, or another input such as a search distance | Yes. The rule may look at different things. |
| Severity, trial or reason | No. A previously disabled subject needs a first call if enabled. |
| Map or module | Yes. Discard the old readings. |

In Python use `judge.remember()`, `judge.all()`, `judge.lay(profile=text)`,
then `judge.all()`. On the page use `rule.remember()`, `rule.all()`,
`rule.lay({ profile: text })`, then `rule.all()`. In Rust use
`rule.remember(true)` before judging and `rule.lay(schema, "", profile)?`
between passes. Retaining readings costs memory per candidate. Pass false to
`remember` to release them. A new command-line process starts fresh. For
checked pieces, make a new plan after editing settings.

### Three readings from one post

On [this map](../tests/park/three.json), [post.room](../tests/park/rules/post_room.py)
measures three frames from post `P@/%`. Its age group is unknown. The [first
profile](../tests/park/room-unknown.toml) asks for 1500 mm of space, or
800 mm for toddlers. Edit only the general minimum, then try the
[busy profile](../tests/park/room.toml).

| Target and distance | 1500 or 800 mm | 1800 or 800 mm | 1800 mm for everyone |
| --- | --- | --- | --- |
| `A@/%` at 498 mm | Finding | Finding | Finding |
| `B%40/@` at 995 mm | No verdict | No verdict | Finding |
| `C/%2F@` at 1659 mm | Pass | No verdict | Finding |

The gap for `B%40/@` becomes a finding with the same key,
`post.room/P%40%2F%25@B%2540%2F%40`. The unescaped `@` separates the
judged post from the target. The literal `%40` in the id becomes `%2540`.
The [replay test](../tests/test_replay.py) checks the whole report against
a fresh run after each edit.

A pass has no report row, but its reading is still needed. Each target
keeps its own names, location, shown places and any extra measurements
given with `also`.
A gap raised by the rule cancels that call's pending readings. In that case
review reuses the gap itself until an input or the map changes.

## Bounds and horizons

The [longest walk](../tests/park/rules/post_depth.py) follows each frame's
chain of corners. A known null ends a chain. When an outgoing link is
missing, keep the longest prefix seen on **any** branch and the frame whose
chain could continue.

| Language | Lower bound on depth | Declaration on the rule |
| --- | --- | --- |
| Python | `Measured(depth).lower_bound("missing_link", frame)` | `horizon=4` |
| TypeScript | `{ value: depth, lowerBound: ["missing_link", frame] }` | `horizon: 4` |
| Rust | `measured(depth).lower_bound(Reason::MissingLink, frame)` | `.horizon(4)` |

With a maximum of two levels, three already break the limit. Two with
an unknown remainder give a gap about that frame. At depth four the rule
stops even on a cycle and gives a lower bound with reason `horizon`.
A maximum of four then gives a gap. A maximum of five is refused on
loading, even as the upper end of a range, in an exception or in a profile.

The [chute](../tests/park/rules/chute_bare.py) counts only fully surveyed circles.
When `near_if_covered` gives `None` (`nearIfCovered` gives `null`), stop before counting that mark.
Return `Measured(n).so_far()`, `{ value: n, soFar: true }` or `Ok(measured(n).so_far())` in Rust.
The count must never decrease as the survey grows.
Six already break a maximum of five. Five leave `outside_coverage` about `post`.

For an upper bound write `upper_bound` or `upperBound`. The primary reading
may have one bound. Every additional reading is a complete measurement. With the
chosen comparison, a verdict holds only if every possible completion
agrees. A finding reports `bound` if the reading shown is bounded.
Replaying with a different limit can turn it into a gap.

| Limit | Evidence | Verdict |
| --- | --- | --- |
| `Below` 1500 | At least 1500 | Finding, since equality fails |
| `Above` 1500 | At most 1500 | Finding for the same reason |
| Fail inside 1000 to 3000 | At least 1500 | Gap, since 3000 could still pass |
| Fail inside 1000 to 3000 | At most 1500 | Gap, since 1000 could still pass |
| Fail inside 1000 to 3000 | At least 3000 or at most 1000 | Pass |

Even a lower bound of zero can leave that band open. The reading could
be 1500. A single bound cannot prove the reading is *inside* a finite
band. An additional reading can still prove a failure.

The horizon applies to both ends of the primary band. A [shared
number](#share-a-number) brings its entire range. If `headroom_mm`
allows 4000, a horizon of 3500 is too short even with a default of 3000.

For a distance obtained from a search, use the same length for the search,
`reach` and `horizon` as in [post pair](../tests/park/rules/post_pair.ts).
A length horizon cannot exceed the declared reach. Reach alone constrains
where a rule can look. For instance, the vertical clearance between two
crossing chutes can exceed their horizontal search radius.

`lox try` labels bounded findings “at least” or “at most”. For rules that
can return a bound or have a minimum with a horizon, the preview omits
the overall range. Its list of near misses can leave out passing readings
at the horizon. The rule still judges them against the real limit.

# Rewrite a rule from 0.1.1

For whoever has a folder of Python rules that work on 0.1.1 and wants
them as [plain checks](plain-checks.md). Every old and new block below is
built and judged on one map by [a test](../tests/test_rewrite_guide.py).

## What happens to old rules

**Nothing has to be rewritten.** 0.2.0 builds a rule that returns `Measured`
and gives the same answers, without a warning or an end date. It also
judges modules and kept runs from 0.1.1. Only Python has to be
[3.12 or newer](rule-stability.md#python-310-and-311).

Two things to know even if you rewrite nothing.

- Whatever 0.2.0 builds has module format 4, old source included.
  A 0.1.1 host sets it aside. Update every host that judges your compiled
  rules first.
- No command rewrites a rule. `lox upgrade` only repairs what old examples
  expect. Old and new rules can stand in one folder,
  so take one rule at a time.

## The words

| | Old | New |
| --- | --- | --- |
| Limit | `limit=AtMost("max_mm", Length, value=300, why="…")` | `max_mm: AtMost[Length] = limit(mm(300), round_to=mm(1), why="…")` |
| Further limits | `numbers=[AtMost(…)]` and `also("name", reading)` | More parameters, and one `check` with a comma |
| Other numbers | `numbers=[Input(…)]` and `setting("name", Length)` | `name: Length = setting(mm(5), why="…")`, a count `floors: int = setting(1, why="…")` |
| Answer | `Measured(reading)` | `check(reading <= max_mm)` |
| Pin | `.at(place).show(end=other)` | `check(…, at=place, end=other)` |
| Nothing to compare | `Measured.nothing()` | `Skip("reason")`. In a rule that uses `emit`, always `Done()` |
| Yes or no | A count of 0 or 1 | `Pass()` or `Fail("reason", at=place)` |
| No evidence | `raise NoVerdict("reason", thing)` | `return Gap("reason", thing)` |
| Unfinished count | `.lower_bound("reason", thing)` | `check(…, could_grow=Gap("reason", thing))` |

The function returns `Result`. The subjects come first and the numbers
after them. The comparison follows the type.

| `AtMost` | `AtLeast` | `Below` | `Above` |
| --- | --- | --- | --- |
| `reading <= limit` | `reading >= limit` | `reading < limit` | `reading > limit` |

Keep the rule's id, its version, the names of its numbers and its
examples. Profiles, reports and reviews refer to them.

**Everything that finds or measures can stay as it is**: `near`, `nearest_gap`,
`heights`, `.distance_to(…)`, `.places()`, helpers that give a number, and
`reach=` and `horizon=` on `@rule`. Some new blocks below write `distance(post, frame)`
and `at=post`. That is a shorter spelling of `post.distance_to(frame)` and
`at=post.place()` with the same answer. An `emit` without a `lambda` stays without one.

## Old and new

The blocks leave out imports and examples. Import the kinds and generated
measurements from `kinds` and every other name from `loxodrome.rules`,
directly and without an alias. Most rules now need `Result`, `check` and
`limit`, and no longer need `Measured`. If your rules import from a package,
as in `from park.kinds import Post`, run each command from its parent.

### One limit

Old

```python
@rule(
    "post.depth",
    version=1,
    severity="error",
    limit=AtLeast("min_depth_mm", Length, value=600, range=(400, 900), why="Below the frost"),
)
def post_depth(post: Post) -> Measured:
    """Does the post reach deep enough into the ground?"""
    return Measured(post.depth)
```

New

```python
@rule("post.depth", version=1, severity="error")
def post_depth(
    post: Post,
    min_depth_mm: AtLeast[Length] = limit(mm(600), round_to=mm(1), range=(mm(400), mm(900)), why="Below the frost"),
) -> Result:
    """Does the post reach deep enough into the ground?"""
    return check(post.depth >= min_depth_mm)
```

Give the number and both ends of its range the unit that ends the name.
A depth that nobody recorded is a gap in both.

### Rounding

The old form rounds unless you say otherwise. The new form makes you say it.

| Old | New | Compares |
| --- | --- | --- |
| Nothing, `exact=False` or `"rounded"` under `[comparison]` | `round_to=` **one unit of the name** | The nearest whole unit, halves away from zero |
| `exact=True` or `"exact"` under `[comparison]` | `exact=True` | The full reading |
| A count | Neither | The whole number |

For a name in metres that is `m(1)`, in centimetres `cm(1)`. For a quantity of your own schema it is
one of its units, `Weight(1, "kg")` for `_kg` and `Angle(1, "deg")` for `_deg`. A rope of 10.4 m passes in both
of these and would fail with `exact=True`.

Old

```python
@rule(
    "chute.rope",
    version=1,
    severity="warning",
    limit=AtMost("max_rope_m", Length, value=10, why="A longer rope sags"),
)
def chute_rope(chute: Chute) -> Measured:
    """Does one rope reach along the chute?"""
    return Measured(chute.length())
```

New

```python
@rule("chute.rope", version=1, severity="warning")
def chute_rope(
    chute: Chute, max_rope_m: AtMost[Length] = limit(m(10), round_to=m(1), why="A longer rope sags")
) -> Result:
    """Does one rope reach along the chute?"""
    return check(chute.length() <= max_rope_m)
```

Any other step, such as `round_to=mm(5)`, changes verdicts. Do that later,
as a change of its own.

### A recorded number that gets its unit in the rule

This can change a verdict close to a limit. No message warns you, and the
reports show it only if the map has such a number. It is about a bare number
of the map that the rule gives a unit, as in `mm(post.depth_mm)`. A field that
has its unit in the schema, such as `post.depth`, reads the same in both forms.

The old form rounds such a number at once, to the smallest unit of its kind.
That is the micrometre for a length, and the unit that counts 1 for a quantity
of your schema. The new form keeps every digit, and only the limit rounds.
Here `Weight` has the units `{ kg = 1 }`.

| Recorded | Written | Old reading | New reading |
| --- | --- | --- | --- |
| 200.4 | `Weight(n, "kg")` | 200 | 200.4 |
| 600.4 | `mm(n)` | 600.4 | 600.4 |
| 5.0004 | `mm(n)` | 5 | 5.0004 |
| 5.4996 | `mm(n)` | 5.5 | 5.4996 |

At an exact limit of 200 kg the first one passes in the old form and fails in
the new one. With `round_to=mm(1)` and a limit of 5 mm the last one fails in the
old form, which rounds twice, to 5.5 and then to 6. The new form rounds once,
to 5, and passes.

**To keep the old answer, round to the smallest unit yourself.** Write
`.rounded("kg")` here and `.rounded("um")` after `mm(…)`, `meters(…)` or
`Length(…)`.

Old

```python
@rule(
    "frame.load",
    version=1,
    severity="error",
    limit=AtMost("max_load_kg", Weight, value=200, exact=True, why="The hooks bend"),
)
def frame_load(frame: Frame) -> Measured:
    """Do the hooks hold what hangs on the frame?"""
    return Measured(Weight(frame.load_kg, "kg"))
```

New

```python
@rule("frame.load", version=1, severity="error")
def frame_load(
    frame: Frame, max_load_kg: AtMost[Weight] = limit(Weight(200, "kg"), exact=True, why="The hooks bend")
) -> Result:
    """Do the hooks hold what hangs on the frame?"""
    return check(Weight(frame.load_kg, "kg").rounded("kg") <= max_load_kg)
```

The full reading is often the better one. Take the `.rounded("kg")` out later,
as a change of its own with a new version.

- **Several readings.** The old form rounds each number before you add or
  compare it, so round each one, not the sum.
- **Helpers.** A helper follows the rule that calls it. With `.rounded(…)` inside
  it answers an old rule and a new one alike.
- **Written numbers.** A new rule refuses `mm(1.0004)`, and `mm(10 / 7)` in a
  constant. The old form took the nearest micrometre, so write
  `Length(1000, "um")` and `Length(1429, "um")` to keep that.

### Several limits, a setting and a skip

Old

```python
@rule(
    "chute.run",
    version=1,
    severity="error",
    limit=AtMost("max_start_mm", Length, value=2000, why="Height of the platform"),
    numbers=[
        AtMost("max_end_mm", Length, value=300, range=(100, 500), why="One step down"),
        Input("min_run_mm", Length, value=1000, why="Leave out short steps"),
    ],
    exceptions=[When({"staffed": True}, limits={"max_end_mm": 450})],
)
def chute_run(chute: Chute) -> Measured:
    """Are both ends of a ride low enough?"""
    if chute.length() < setting("min_run_mm", Length):
        return Measured.nothing()
    also("max_end_mm", chute.geometry.height_at(chute.end()))
    return Measured(chute.geometry.height_at(chute.start()))
```

New

```python
@rule(
    "chute.run",
    version=1,
    severity="error",
    exceptions=[When({"staffed": True}, limits={"max_end_mm": mm(450)})],
)
def chute_run(
    chute: Chute,
    max_start_mm: AtMost[Length] = limit(mm(2000), round_to=mm(1), why="Height of the platform"),
    max_end_mm: AtMost[Length] = limit(mm(300), round_to=mm(1), range=(mm(100), mm(500)), why="One step down"),
    min_run_mm: Length = setting(mm(1000), why="Leave out short steps"),
) -> Result:
    """Are both ends of a ride low enough?"""
    if chute.length() < min_run_mm:
        return Skip("short ride")
    end = chute.geometry.height_at(chute.end())
    start = chute.geometry.height_at(chute.start())
    return check(start <= max_start_mm, end <= max_end_mm)
```

- **Order.** Put the limit from `limit=` first. The first one in the
  signature leads the finding when several break.
- **Reads.** Read in the old order, here the end before the start. If two
  values are missing, the first one read names the gap.
- **Settings.** A setting takes neither `round_to` nor `exact`. Compare it as
  the old rule did. If that said `.rounded("mm")`, keep it, in a reading too.
- **Exceptions.** `When` stays, and its limits get units too.
- **A constant reading** is compared like any other. `return Measured(mm(0))` becomes
  `return check(mm(0) >= min_room_mm)`.
- **Skips.** Each `Measured.nothing()` becomes a `Skip`. Only a rule that uses
  `emit` [says `Done()`](#findings-on-several-things) there.
  `--record-skips` lists them. Neither form counts as a pass.

### Numbers in a file

Old

```python
@rule("post.load", version=1, limit=Below("crowded_at"))
def post_load(post: Post) -> Measured:
    """How many frames hang on this post?"""
    return Measured(len(post.carries))
```

New

```python
@rule("post.load", version=1)
def post_load(post: Post, crowded_at: Below[int] = limit()) -> Result:
    """How many frames hang on this post?"""
    return check(len(post.carries) < crowded_at)
```

Both read the same file.

```toml
severity = "warning"
crowded_at = 2
why = "Two frames pull it over"
```

Keep the file for a number that [the schema shares](numbers.md#share-a-number)
or that rules in other languages use. Then write `limit(round_to=mm(1))`,
`limit(exact=True)`, `limit()` for a count and `setting()`, all without a
number. Leave `[comparison]` out of the file or let it say the same.
A file that already works can simply stay, with its ranges, exceptions and
shared names. That is the smallest rewrite. To drop it, move everything into
the rule, severity and exceptions too, and delete the file. Keep the order
of the exceptions. An entry `{ where = { corner = "old" }, off = true }` of the
file is `When({"corner": "old"}, off=True)` on `@rule`.

### A count or a whole number

A count has type `int`, a bare number and no rounding. A reading that the
old rule rounded itself stays as it was, `round(…)` included.

Old

```python
@rule(
    "chute.grade",
    version=1,
    severity="error",
    limit=AtMost("max_fall_mm_for_each_m", value=500, why="Slow enough to stop"),
)
def chute_grade(chute: Chute) -> Measured:
    """How steep is the chute on average?"""
    fall = chute.geometry.height_at(chute.start()) - chute.geometry.height_at(chute.end())
    return Measured(round(fall.count("mm") / chute.length().count("m")))
```

New

```python
@rule("chute.grade", version=1, severity="error")
def chute_grade(chute: Chute, max_fall_mm_for_each_m: AtMost[int] = limit(500, why="Slow enough to stop")) -> Result:
    """How steep is the chute on average?"""
    fall = chute.geometry.height_at(chute.start()) - chute.geometry.height_at(chute.end())
    grade = round(fall.count("mm") / chute.length().count("m"))
    return check(grade <= max_fall_mm_for_each_m)
```

### Yes or no

Old

```python
@rule(
    "permit.signed",
    version=1,
    severity="error",
    limit=AtMost("max_unsigned", value=0, why="The inspector signs every permit"),
)
def permit_signed(permit: Permit) -> Measured:
    """Has the inspector signed the permit?"""
    return Measured(int(not permit.signed))
```

New

```python
@rule("permit.signed", version=1, severity="error")
def permit_signed(permit: Permit) -> Result:
    """Has the inspector signed the permit?"""
    return Pass() if permit.signed else Fail("not signed")
```

This is the one rewrite that changes what a finding says. It carries
`"reason": "not signed"` in place of `measured`, `unit` and `limit`, so
change `fails("P", 1)` to `fails("P", "not signed")` in its examples. The
number is gone, so take it out of profiles and exceptions too. The `why` goes into
the docstring. If something still reads `measured` or sets the number,
keep a count and write `check(int(not permit.signed) <= max_unsigned)`.

### Findings on several things

Old

```python
@rule(
    "post.room",
    version=1,
    severity="warning",
    limit=AtLeast("min_room_mm", Length, value=1500, why="Room to walk past"),
    reach=meters(2),
)
def post_room(post: Post) -> Measured:
    """Is there room between a post and each frame that it does not carry?"""
    for frame in near(Frame, post, meters(2)):
        if not frame.links_to(Frame.posts, post):
            emit(frame, lambda: Measured(post.distance_to(frame)).at(frame.nearest(post.place())))
    return Measured.nothing()
```

New

```python
@rule("post.room", version=1, severity="warning", reach=meters(2))
def post_room(
    post: Post, min_room_mm: AtLeast[Length] = limit(mm(1500), round_to=mm(1), why="Room to walk past")
) -> Result:
    """Is there room between a post and each frame that it does not carry?"""
    for frame in near(Frame, post, meters(2)):
        if not frame.links_to(Frame.posts, post):
            emit(frame, lambda: check(distance(post, frame) >= min_room_mm, at=frame.nearest(post.place())))
    return Done()
```

End with `Done()`, not `Skip`. The same goes for every early way out of such
a rule, so `if not chute.is_wet:` is followed by `return Done()` too. `emit` has
to stand in the rule itself. If a helper sent the answers, move the `emit`
into the rule and let the helper return `Checked`. Keep each `lambda`, because it keeps a gap
on its own frame. For one answer at each of several places, a third argument
`emit(frame, lambda: …, place)` becomes `along=place`. If the helper also chose the
place, choose it in the rule: `emit(post, lambda: _deep(post, place, min_mm), along=place)`. A check with several
limits goes into a [helper](#a-helper) first.

### A link, a pin and a second place

Old

```python
@rule(
    "frame.tether",
    version=1,
    each=Frame.posts,
    severity="error",
    limit=AtMost("max_tether_mm", Length, value=1500, exact=True, why="The tether is this long"),
)
def frame_tether(frame: Frame, post: Post) -> Measured:
    """Does the tether reach from the start of a frame to each post?"""
    start = frame.start()
    return Measured(start.distance_to(post.place())).at(post.place()).show(start=start)
```

New

```python
@rule("frame.tether", version=1, each=Frame.posts, severity="error")
def frame_tether(
    frame: Frame,
    post: Post,
    max_tether_mm: AtMost[Length] = limit(mm(1500), exact=True, why="The tether is this long"),
) -> Result:
    """Does the tether reach from the start of a frame to each post?"""
    start = frame.start()
    return check(distance(start, post) <= max_tether_mm, at=post, start=start)
```

Keep the names of the shown places. Where the old rule had no `.at(…)`,
leave out `at=`. Both then pin the first position of the first subject.
Never measure to the pin. It lies on the grid of the map, so the distance
to it can differ.

### A pair

Old

```python
@rule(
    "post.pair",
    version=1,
    severity="error",
    limit=AtLeast("min_apart_mm", Length, value=1000, range=(500, 1500), why="Room to walk between"),
    reach=meters(2),
)
def post_pair(post: Post) -> Measured:
    """Do two posts stand far enough apart?"""
    for other in near(Post, post, meters(2)):
        if post.precedes(other):
            emit(other, Measured(post.distance_to(other)).show(other=other.place()))
    return Measured.nothing()
```

New

```python
@rule("post.pair", version=1, each=pairs(Post, within=m(2)), severity="error")
def post_pair(
    post: Post,
    other: Post,
    min_apart_mm: AtLeast[Length] = limit(
        mm(1000), round_to=mm(1), range=(mm(500), mm(1500)), why="Room to walk between"
    ),
) -> Result:
    """Do two posts stand far enough apart?"""
    return check(distance(post, other) >= min_apart_mm, other=other)
```

The keys stay, here `post.pair/A@B` with the smaller id first. `within`
replaces `reach` and `horizon`. The new distance is the shorter of the two
that the ends measure, so a reading can move by about a micrometre and a
pair right at a limit can [change its verdict](plain-checks.md#judge-a-pair).

The reading need not be `distance(…)`. With `gap = nearest_gap(post, other).min()`
write `check(gap.value >= min_apart_mm, at=gap.at)`, and take for `within` what
`near` had.

If not one verdict may change, keep the loop. Leave `near`, `reach` and
`post.precedes(other)` as they are, write
`emit(other, check(post.distance_to(other) >= min_apart_mm, other=other))`
and end with `Done()`. Keep the loop too if the old one stops at the first
partner, counts neighbours, or has no `precedes`. Without it both ends
report, and `pairs` reports once. And keep it if the old one reads a field
inside a `lambda`. There a gap stays on one partner. In `pairs` it takes
[all answers of the first post](plain-checks.md#judge-a-pair).

### A gap

Old

```python
@rule(
    "chute.wet",
    version=1,
    severity="warning",
    limit=AtMost("max_end_mm", Length, value=200, why="Water adds speed"),
)
def chute_wet(chute: Chute) -> Measured:
    """Does a chute end low enough for water?"""
    if chute.staffed:
        raise NoVerdict("cannot_measure", chute)
    sand = chute.into.sand
    if sand is None:
        return Measured.nothing()
    return Measured(chute.geometry.height_at(chute.end()) - sand).at(chute.end())
```

New

```python
@rule("chute.wet", version=1, severity="warning")
def chute_wet(
    chute: Chute, max_end_mm: AtMost[Length] = limit(mm(200), round_to=mm(1), why="Water adds speed")
) -> Result:
    """Does a chute end low enough for water?"""
    if chute.staffed:
        return Gap("cannot_measure", chute)
    sand = chute.into.sand
    if sand is None:
        return Skip("no sand")
    return check(chute.geometry.height_at(chute.end()) - sand <= max_end_mm, at=chute.end())
```

Do not turn a skip into a gap or a gap into a skip on the way, even where
the old choice looks wrong. That changes the rule, and its owner decides it.
`raise NoVerdict(…)` still works in a helper that returns a number or a place.
Leave it there. In the rule itself it becomes `return Gap(…)`, in a loop with `emit`
too. Both take back what was sent before and leave one gap. Only a gap inside the
`lambda` stays on its own partner.

### A count that could be larger

Old

```python
@rule(
    "post.signs",
    version=1,
    severity="warning",
    limit=AtMost("max_signs", value=1, why="More than one confuses"),
)
def post_signs(post: Post) -> Measured:
    """How many frames on this post carry a sign?"""
    signs = 0
    unknown: Frame | None = None
    for frame in post.carries:
        if not frame.knows(Frame.has_sign):
            unknown = frame
        elif frame.has_sign:
            signs += 1
    if unknown is not None:
        return Measured(signs).lower_bound("missing_value", unknown)
    return Measured(signs)
```

New

```python
@rule("post.signs", version=1, severity="warning")
def post_signs(post: Post, max_signs: AtMost[int] = limit(1, why="More than one confuses")) -> Result:
    """How many frames on this post carry a sign?"""
    signs = 0
    unknown: Frame | None = None
    for frame in post.carries:
        if not frame.knows(Frame.has_sign):
            unknown = frame
        elif frame.has_sign:
            signs += 1
    if unknown is not None:
        return check(signs <= max_signs, could_grow=Gap("missing_value", unknown))
    return check(signs <= max_signs)
```

`could_grow` is `.lower_bound(…)`: the reading can only be larger. It takes a `check`
with one comparison. A distance to the nearest of several can only shrink when one is
unknown. That was `.upper_bound(…)`, and it has no new form.

### A helper

A helper that only measures stays as it is. So does a call such as
`frame.name_in_finding()`. One that returned `Measured`
returns `Checked` and takes the limit, with the same type as in the rule.

- **It must stand in the file of the rule** to take a limit. One in another file
  returns the reading and the place, `-> tuple[Length, Place]`, and the rule itself
  says `return check(reading <= max_mm, at=place)`.
- **`-> Result` if it can also skip or give a gap.** `Checked` promises a `check` on
  every path.
- **Give it each argument once and in order**, without names. It has no defaults.

Old

```python
@rule(
    "frame.ends",
    version=1,
    severity="warning",
    limit=AtMost("max_posts", value=1, why="One post for each end"),
    reach=meters(1),
)
def frame_ends(frame: Frame) -> Measured:
    """How many posts stand at the start of a frame?"""
    return _posts(frame.start())


def _posts(end: Place) -> Measured:
    return Measured(len(near(Post, end, meters(1)))).at(end)
```

New

```python
@rule("frame.ends", version=1, severity="warning", reach=meters(1))
def frame_ends(frame: Frame, max_posts: AtMost[int] = limit(1, why="One post for each end")) -> Result:
    """How many posts stand at the start of a frame?"""
    return _posts(frame.start(), max_posts)


def _posts(end: Place, most: AtMost[int]) -> Checked:
    return check(len(near(Post, end, meters(1))) <= most, at=end)
```

## What stays in the old form

Leave a rule alone if it uses one of these. They have no new form, and
nothing asks you to change them.

- `Band`, a forbidden band around a level.
- `.upper_bound(…)`, and `.so_far()` after an incomplete search.
- `.lower_bound(…)` in a rule with several limits. `could_grow` takes one comparison.
- A path that compares only some of the limits. A new `check` compares all
  of them each time.

## Rewrite one rule

You need the untouched folder, the folder you work in and a real map.
Here they are `before/`, `park/` and `map.json` side by side.

```sh
cp -r park before
```

If the rules import from a package, as in `from park.kinds import Post`, copy the
folder above `park/`. Run each command there, with `park` in place of `.` and
`park/rules/…` for a file. Inside `park/` the import is not found.

**1. Judge the old rules once.** Exit 4 only says that there are findings.
If 0.1.1 is still installed somewhere, judge there too. Its report must
be the same.

```sh
cd before
lox judge . --map ../map.json --record-passes --json > ../before.json
```

**2. Rewrite one file** in `park/`. Leave the id, the version, the names of
the numbers and the examples alone. Do not improve the rule on the way.

If other files import a constant such as `STEP = mm(10 / 7)` from this one, change it
first. Write `STEP = Length(1429, "um")`, the value that the old form rounded it to. Old and
new rules can both read that, so the files can follow one at a time. Left as it is, an old
rule that imports it is refused as soon as this file has a new rule: ``This value comes from
the file of a rule that returns Result``. In a helper file of its own the old rules can read
it again, but a new rule refuses it there too, also once the last old rule is rewritten.

**3. Check, then try the examples.** `lox check` names the line of a mistake,
runs the examples as Python and compiles the rule, without changing a file.
`lox try` also runs the examples in the compiled rule and tries the map. It can
tidy the file with Ruff, and so can `judge`, `compile` and `fuzz`, in `before/` too.
That changes no answer.

```sh
cd park
lox check .
lox try rules/post_depth.py --map ../map.json
```

**4. Judge the same map again** and compare the reports with the script
below. Save it as `same.py` beside the map. It ends with exit 1 on any difference,
also in the reading of a pass. To change what a rule says and read what becomes of
each finding, use [`lox shadow`](results.md#try-a-candidate-folder) instead.

```sh
cd park
lox judge . --map ../map.json --record-passes --json > ../after.json
python ../same.py ../before.json ../after.json
```

```python
"""Compare two reports about one map. Print every difference."""

import json
import sys
from collections import Counter

PARTS = ("stopped", "findings", "gaps", "passed", "pass_readings", "not_in_data")


def entries(report, part):
    """Count each entry, because a key can be there twice."""
    found = report.get(part, [])
    found = found.items() if isinstance(found, dict) else found
    return Counter(json.dumps(one, ensure_ascii=False, sort_keys=True) for one in found)


old, new = (json.load(open(name)) for name in sys.argv[1:])
assert old["map_digest"] == new["map_digest"], "judge the same map with both"
missing = old["builds"].keys() ^ new["builds"].keys()
assert not missing, f"only one folder judged {', '.join(sorted(missing))}. See problems in its report"
same = True
for title, first, second in (("", old, new), ("tried ", old["tried"], new["tried"])):
    for part in PARTS:
        was, now = entries(first, part), entries(second, part)
        print(title + part, was.total(), now.total())
        for sign, more in (("-", was - now), ("+", now - was)):
            for line in more.elements():
                same = False
                print(sign, line)
if old["stopped"] or new["stopped"]:
    same = False
    print("a rule stopped, so nothing was compared for it. Read `why` in the report")
print("the same" if same else "different")
sys.exit(not same)
```

Give both runs the same options. Put a rule that is refused back in its old form
before you go on, because the script wants the same rules on both sides.

**5. See whether the map says anything about your rule.** Look for its key in
`findings`, `gaps` and `passed` of `before.json`. Two reports without one of
each are equal and prove little. Take a second map then, or put rows for the
missing cases into a copy of the first. For a pass the report has the key, and the
reading only if the limit is exact.

**6. Compare on invented maps too.** `lox fuzz` draws maps around the
limits. Build the old rule and hold the new one against it. This compares
findings, gaps and passes.

```sh
cd before
lox compile rules/post_depth.py --out ../park/old/post_depth.wasm
cd ../park
lox fuzz rules/post_depth.py --against old/post_depth.wasm
```

**Fuzz does not see a lost rounding.** It draws whole numbers for a column that
[gets its unit in the rule](#a-recorded-number-that-gets-its-unit-in-the-rule).
For such a rule put rows close to its limit into a copy of your map, and compare the
reports as in step 4. For whole kilograms and a limit of 200 take 199.6, 200.4 and
200.5. For `mm(…)` and an exact limit of 600 take 599.9996 and 600.0004. If that
limit has `round_to=mm(1)`, take 599.4999996 and 600.4999996.

It counts each new `Skip` and `Fail` as a difference. For a rule with a `Skip`
save this as `before.py` in `park/` instead. It judges each drawn map with
the old folder and compares only findings, also those of a rule on trial. If the
old rule stops or does not build, it says so and fuzz ends with exit 2.

```python
"""Judge one map from `lox fuzz` with the old folder. Print what it found for one rule."""

import json
import subprocess
import sys

folder, rules, rule = sys.argv[1:]
with open(f"{folder}/fuzz.json", "wb") as file:
    file.write(sys.stdin.buffer.read())
judge = ["lox", "judge", rules, "--map", "fuzz.json", "--json", "--make"]
report = json.loads(subprocess.run(judge, cwd=folder, stdout=subprocess.PIPE).stdout)
# A rule with trial = true reports under `tried`.
parts = (report, report["tried"])
for part in parts:
    for one in part["stopped"]:
        if one["rule"] == rule:
            sys.exit(f"the old {rule} stopped: {one['why']}")
if rule not in report["builds"]:
    sys.exit(f"{folder} has no {rule} that builds")
print(json.dumps([one for part in parts for one in part["findings"] if one["key"].startswith(f"{rule}/")]))
```

```sh
cd park
lox fuzz rules/chute_run.py --against 'cmd:python before.py ../before . chute.run' --seconds 100
```

Its three words are the old folder, what `lox judge` takes there, and the rule. With
imports from the package `park`, put `before.py` beside `park/`, run fuzz from there and
write `before.py ../before park chute.run`.

If fuzz finds something, look at `check` under `failure`. Only `against` speaks
about the rewrite. For any other, run fuzz on the old rule alone. If that
fails too, the fault is old. Tell the owner, and go on with `--skip` and the
name of the check. A rule that stops ends the search in any case.

With `before.py` gaps and passes are compared only in step 4, so use a map that
has some. Look at `cases` in the answer. Read [the fuzz guide](fuzz.md) before you
trust a short run. For a rule that now says `Fail`, step 4 has to do.

**7. Go on with the next file.** Commit one rule at a time. When all are
done, run steps 3 and 4 once more for the whole folder and with every
profile you use, given to `lox judge` with `--profile`. A profile is a TOML file
that sets numbers for one run. It needs no change, because the names stay.
Each rule in it has its version and a reason. It gives a bare number in the unit
of the name, and only for a number that has a `range`.

```toml
["post.depth"]
version = 1
why = "Soft ground"
min_depth_mm = 700
```

## What may differ

| Difference | When |
| --- | --- |
| `reason` in place of `measured`, `unit` and `limit` | The rule now returns `Fail` |
| New entries under `skipped` | Only with `--record-skips` |
| About a micrometre in a reading | A loop became `pairs` |
| Digests under `builds` | Always |

Everything else has to be the same: every key, reading, pin, limit, shown place,
gap reason and pass. Keep `version=1` then, so that profiles and reviews
still fit. If a verdict changes on purpose, make that a commit of its own
and [raise the version](rule-changes.md).

## Traps

`lox check` stops these. Each line starts with the file and the line number.
The last column says what belongs there.

| You wrote | It says | Write |
| --- | --- | --- |
| `check(a <= x_mm and b <= y_mm)` | ``` `and` would drop a comparison. Give check(…) both, with a comma ``` | `check(a <= x_mm, b <= y_mm)` |
| A `check` with one limit of two | `Each check needs every limit of its rule` | All of them in one `check`. If a path compares only some, keep the old rule |
| `limit(m(10), why=…)` | `say how it compares: round_to=m(1) as an old limit without exact does` | `round_to=m(1)`, in the unit of the name. `exact=True` only if the old rule had it |
| `limit(10, …)` for a length | `max_rope_m is a Length, so give the number its unit: m(10)` | `limit(m(10), …)`. The unit is the one in the name, not always `mm` |
| `round_to=mm(1)` for a limit in metres | `round_to must use the quantity and unit of the limit` | `round_to=m(1)`. The old rule rounded to that unit too |
| `max_rope_m` with `limit(mm(10000), …)` | `max_rope_m is given in mm. Write it in the unit of its name, m(10)` | `limit(m(10), round_to=m(1), …)`. Keep the name |
| `limit(mm(500), …)` for a count | `is a count, so mm(500) does not fit. Write a bare number` | `limit(500, …)` without `round_to` |
| `limits={"max_end_mm": 450}` in `When` | `the exception for max_end_mm needs a number like the limit's own: mm(450)` | `limits={"max_end_mm": mm(450)}` |
| `limit(…)` for a plain number | `min_run_mm is a plain Length` | `setting(mm(1000), why=…)` for a number that no `check` compares with |
| `setting(…, round_to=mm(1))` | `only a limit on a quantity takes exact or round_to` | `setting(mm(1000), why=…)` |
| `if end <= max_end_mm:` | `a comparison with the limit max_end_mm is no yes or no. Return check(…) and let the engine decide` | `return check(…)` alone, without `Fail` and `Pass` |
| `>=` against `AtMost` | `max_rope_m is AtMost, so compare with <=, not >=` | `check(reading <= max_rope_m)` |
| `limit=` left on the decorator | `the numbers stand in the signature now. Remove limit= and numbers= from @rule` | `max_rope_m: AtMost[Length] = limit(m(10), round_to=m(1), why=…)` as a parameter |
| A number in the rule and in its file | `crowded_at has a number here, and there is a .toml file beside the rule. Keep one` | All in the rule and no file, or `limit(round_to=m(1))` and the rest in the file |
| `return Measured(…)` left in | `Measured(…) belongs to the old form` | `return check(reading <= max_rope_m)` |
| `return Measured.nothing()` left in | `write return Skip("why there is nothing to compare")` | `return Skip("reason")`, or `return Done()` after `emit` |
| `Pass()` beside a limit | `a rule with limits must return check(…). Pass or Fail would bypass a comparison` | `return Skip("reason")` if the path compares nothing |
| `Skip()` | `Skip needs its reason as a text: Skip("…")` | `Skip("short ride")`, a literal text |
| `Skip` anywhere in a rule with `emit` | `this rule sends its answers with emit(…), so write return Done() on every path` | `return Done()` on every path |
| `emit` only in a helper | `Done() ends a rule that calls emit(…) itself, not in a helper` | `emit(other, lambda: _helper(…))` in the rule. The helper returns `check(…)` |
| `.at(place)` or `.show(end=place)` after `check(…)` | `check(…) has no .show(…). Write each place by its name inside` | `check(…, at=place, end=other)`, all inside |
| `distance = post.distance_to(other)` | `distance is a word of loxodrome.rules. Give your variable another name` | Another name for your variable. You need no import |
| `most: int` in a helper | `max_posts is AtMost[int]. Give most in _posts(…) that type to pass it on` | `most: AtMost[int]` |
| `_posts(end, most=max_posts)` | `pass each helper argument once in order, without its name` | `_posts(end, max_posts)`, each argument in order and without its name. Keep `-> Checked` |
| `more: int = 0` in a helper that takes a limit | `and give the helper no defaults` | No default. Give the value in the call |
| `posts(end, max_posts)` from another file | `max_posts is a limit. Compare a reading with it inside check(…)` | `count, place = posts(end)` and `check(count <= max_posts, at=place)` in the rule |
| `return Skip("no post")` in a helper `-> Checked` | `Incompatible return value type (got "Skip", expected "Checked")` | `-> Result` on the helper |
| `Gap(WHY, chute)` with a constant | `give Gap a literal reason, such as Gap("cannot_measure", chute)` | The text itself |
| `limit(MOST, …)` with a constant | `max_rope_m: write a literal here, one number such as m(…)` | `limit(m(10), …)`. Share a number in a [file](#numbers-in-a-file) |
| `emit(…)` in a rule about pairs | `pairs sends each answer. Return a check instead of calling emit` | `return check(…, other=other)` |
| `reach=` beside `pairs` | `within sets the search bounds for pairs. Leave out reach and horizon` | `within` alone |
| `within` below the limit or its range | `Increase within or lower min_apart_mm` | A larger `within` |
| `max_rope_m: Length = limit(…)` | `max_rope_m is a plain Length` | `max_rope_m: AtMost[Length] = limit(…)`. A setting would lose the limit |
| `limit(value=m(10), …)` | `the number comes first, without value=` | `limit(m(10), …)`, the number first and without a name |
| `When({…}, max_end_mm=mm(450))` | `write an exception as When({"age_group": "toddlers"}, limits={"max_gap_mm": mm(200)})` | `When({"staffed": True}, limits={"max_end_mm": mm(450)})` |
| `setting("min_run_mm", Length)` in the body | `write min_run_mm itself. It is a parameter of the rule now` | `min_run_mm` |
| No `severity` after the file is gone | ``` it needs `severity` ``` | The severity from the old file. Do not copy the one in the message |
| `within=2` | `within needs a unit, such as within=m(2)` | `within=m(2)` |
| `fails("C", 11)` for a length | `Give it the unit: m(11)` | `fails("C", m(11))` |
| `fails("P", 1)` for a `Fail` | `Expect that reason in place of the number` | `fails("P", "not signed")` |
| `.breaking("max_unsigned")` after it | `leave out .breaking(…) and .within(…)` | The reason alone |
| `-> Measured` on a yes or no | `a plain check returns Result. Write -> Result here` | `-> Result` |

Local variables must not be called
`limit`, `check`, `distance` or `m` either, whatever the old rule called them.

No refusal stops these, and your examples can miss them. Compare the reports.

- Two limits in the other order. The finding names the other one.
- Two readings in the other order. The gap names the other thing.
- `exact=True` where the old rule rounded, or the other way round.
- `mm(post.depth_mm)` or `Weight(frame.load_kg, "kg")` without `.rounded(…)`. The new
  form [keeps digits](#a-recorded-number-that-gets-its-unit-in-the-rule) that the old one rounded away.
- `Skip` for a gap, or `Gap` for a skip.
- `at=` where the old rule had no pin.
- `emit(frame, check(…))` where the old rule had a `lambda`. A gap on one
  frame then takes all answers of the post.

A profile that still sets the number of a rule that now says `Fail` stops that rule. `lox judge` says
``there is no `max_unsigned` here`` and ends with exit 1. Take the number out of the
profile, or keep the count.

## Units and heights

[Slopes, speeds, areas, turns and bearings](units.md) and [heights](heights.md) are
kinds of their own in 0.2.0, for plain checks. An old rule that counts millimetres for
each metre goes on as a count.

A height is a level above the datum of the survey. In a new rule it can no longer be
mistaken for a length.

Old

```python
@rule(
    "chute.drop",
    version=1,
    severity="warning",
    limit=AtMost("max_top_mm", Length, value=2000, why="The crane reaches no higher"),
    numbers=[AtMost("max_drop_mm", Length, value=1500, why="A short ride")],
)
def chute_drop(chute: Chute) -> Measured:
    """Is the top low enough in the survey, and the drop to the exit short enough?"""
    top = chute.geometry.height_at(chute.start())
    also("max_drop_mm", top - chute.geometry.height_at(chute.end()))
    return Measured(top)
```

New

```python
@rule("chute.drop", version=1, severity="warning")
def chute_drop(
    chute: Chute,
    max_top_mm: AtMost[Height] = limit(mm(2000), round_to=mm(1), why="The crane reaches no higher"),
    max_drop_mm: AtMost[Length] = limit(mm(1500), round_to=mm(1), why="A short ride"),
) -> Result:
    """Is the top low enough in the survey, and the drop to the exit short enough?"""
    top = height_at(chute, chute.start())
    return check(top <= max_top_mm, top - height_at(chute, chute.end()) <= max_drop_mm)
```

Both report the same. A level has the limit `AtMost[Height]`, and two levels subtracted
are a `Length`. In the module and in a profile a height is a length as before.

- **You need not change the reading.** `chute.geometry.height_at(place)` still gives the
  length above the datum and fits `AtMost[Length]`. Do that first if the rule is hard.
- **To keep a length limit with the new word**, write
  `height_at(chute, place).above_datum() <= max_top_mm`.
- **A refusal can uncover an old mistake.** A new rule refuses to double a height, to add
  two or to compare one with a length. If the old rule did that, its answer hangs on the
  datum. [Mend it](heights.md) as a change of its own, with a new version.
- **A slope is a change of its own.** `slope(fall, run)` does not round to a whole
  millimetre for each metre, so verdicts at the limit can move. Rewrite first,
  compare, then change the kind with a new name, a new unit and a new version.
- **A column of the map holds what it held in 0.1.1.** With a unit that is
  `Length` or a quantity of your own, and no slope, area, speed, angle, bearing or
  duration. For a slope record a plain number, `holds = "number"`, and write
  `pct(chute.grade)` in the rule. That keeps every digit.

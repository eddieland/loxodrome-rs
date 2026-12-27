# Write a rule

**With the Python package** start with the [four files in the wheel README](loxodrome/README.md#rules-on-a-map-of-your-own).
From a new directory run `uv init --bare`, then `uv add loxodrome==0.1.0` after release, or `uv add /path/to/the.whl`
for a local build. From the folder with `schema.toml`, import the generated classes from `kinds`. The commands below
have these equivalents without a checkout.

```bash
uv run lox try rules/tree_load.py
uv run lox judge . --map data/rows.json --json
uv run lox compile rules/tree_load.py --out out/tree_load.wasm
uv run lox profile rules/tree_load.py --against clean
```

The judge commands return 2 for usage or setup errors, 3 for a refused map, 1 for a rule set aside,
4 for findings and 0 otherwise, in that order. Trial rules do not affect the status.
Use [the park survey guide](docs/geometry.md) for named geometry. Give every map and edit `"crs":"OGC:CRS84"` with longitude first. A schema finding appears once. Follow a gap’s `cause` to its key.
Give an explicit empty table for a kind known to have no members. Read `gaps` even on 0. A refused map prints JSON with a fatal problem and no verdicts.

`compile` puts `schema.json` beside the module. `--profile FILE` sets overrides for `judge`. Pass `--map FILE` to choose
a map. The wheel compiles Python rules. Use the checkout for Rust and TypeScript sources, building custom measurements
and `make show`. Only run source commands on code that you trust. They import your rule and can reformat it.

*To change the engine, a library or a tool of this repository, read [`CONTRIBUTING.md`](CONTRIBUTING.md) instead.*

Use the current schema, modules and report fields together. The project does not maintain backward compatibility.

All that you need to write one rule, for a person or an agent. Read `schema.toml` of your folder, this page and the one example that is nearest to your rule. You need no source of the engine.

1. Copy the example with the shape of your rule into `rules/` of your folder, and change it. One rule to a file. For several limits or a number used while measuring, follow [the guide to numbers](docs/numbers.md).
2. Copy the `.toml` of the same name with it. **The code names the limit and what it is**, `AtMost("max_gap_mm", Length)`, or `AtMost("max_posts")` for a count. The file has the number, `severity` (`error`, `warning` or `info`) and `why` the number is this one. Add `trial = true`: what a new rule finds is seen and counts for nothing until somebody takes that out. Add `range = [100, 500]` if somebody else may want another number.
3. Write the examples **before** you run anything, and work them out by hand from what was asked: one exactly at each limit, one beyond each by one unit of its name, one for each exception, and one where nobody knows the value if a read can be unknown. If it is what an exception goes by that nobody knows, such as the age group, there is only no verdict for a value between the two limits, or for each value that would be a finding, if the exception is `off`.
4. Run it. A warm build takes a few seconds. A first build can spend several minutes compiling dependencies without printing anything. It looks at types and lints (and sets the format, in Python), builds the module, checks the examples, and judges a map if it finds one. In a new folder add `map=FILE` to try more than the examples.

```bash
make try rule=example/playground/rules/swing_room.py
```

5. Correct what stands behind `wrong`. Think about what stands behind `look`, and about the numbers above: does it find what you see on the map?
6. Say in your answer what you decided for whoever asked, and what the map does not know.

For a folder `tests/park`, Python imports the generated kinds from `tests.park.kinds`. Replace the slashes of your folder with dots. TypeScript uses `../kinds.ts`. Import `Length`, `mm` and the rule helpers from `loxodrome.rules` in Python or `loxodrome/rules` in TypeScript. Use a quantity like `mm(299)` in `fails` for a length and a bare number for a count. Draw an area with one position per corner. The engine closes it. The default finding points at the first position.

An ending `.rs` or `.ts` works the same, and `map=FILE` takes another map, of the form of [`chutes.json`](tests/park/chutes.json): what no example can say, such as the names in a finding, is seen there. A Rust file also needs its name in `loxodrome_rules::rules!(…)` of `lib.rs`, and a new folder with rules in Rust its name in `members` of `Cargo.toml`. You need none of the other commands, and no script of your own.

With several rules, judge the map with all of them at once, or look at it in a page, with each finding on it:

```bash
make judge use=example/playground
```

```bash
make show use=example/playground
```

Both take `map=FILE` and `profile=FILE`, and any folder that has `schema.toml` and `rules/`. They build each rule as `make try` does, so they set the format of rules in Python too, and stop at a rule that cannot be built.

## If it is slow

```bash
make profile rule=example/playground/rules/swing_room.py map=FILE
```

It says which lines take the time, which things on the map are the slow ones, what the rule asks the engine how often, and at `Try next` what the numbers show. Take a map as large as the real ones: on a small one there is nothing to see. The first run builds for a few minutes, and each later one compares itself with the last: `finds the same` has to stand there, or what differs is what you meant, and the rule gets a new `version`. Change one thing at a time, and nothing if `Nothing stands out`. `json=1` prints everything, for a program.

## Which one to copy

| Your rule | Copy, as `.py`, `.rs` or `.ts` |
| --- | --- |
| Two flag alternatives, a length to check and a limit at each end | [`chute_run`](docs/numbers.md) |
| A value of a thing, with other limits for some | [`net_tested`](tests/park/rules/net_tested.py) |
| Two linked things, or how near they are to each other | [`post_near`](tests/park/rules/post_near.py) |
| A count or a sum over all links of a thing | [`post_load`](tests/park/rules/post_load.py) |
| The worst stretch along a line, or a slope or another ratio | [`chute_steep`](tests/park/rules/chute_steep.py) |
| The least room between two sides | [`post_passage`](tests/park/rules/post_passage.py) |
| The size of an area | [`pit_size`](tests/park/rules/pit_size.py) |
| The corners and sides of an area | [`pit_sides`](tests/park/rules/pit_sides.py) |
| Heights, and a place in an area | [`chute_ends`](tests/park/rules/chute_ends.py) |
| Places along a line, or where two lines or borders cross | [`chute_enters`](tests/park/rules/chute_enters.py) |
| A separate finding for each nearby thing, also with a profile | [`post_room`](tests/park/rules/post_room.py) |
| A gap on just one crossing partner | [`chute_clearance`](tests/park/rules/chute_clearance.py) |
| Each crossing of a pair, with or without heights | [`chute_surveys`](tests/park/rules/chute_surveys.py) |
| A bound on a walk along links | [`post_depth`](tests/park/rules/post_depth.py) |
| Count entries even when a target is missing | [`frame_posts`](tests/park/rules/frame_posts.py) |
| Report a symmetric pair once | [`post_pair`](tests/park/rules/post_pair.py) |
| Cannot measure here, or a division that may fail | [`chute_grade`](tests/park/rules/chute_grade.py) |
| What lies near, linked or not | [`post_clear`](tests/park/rules/post_clear.py) |
| A direction, or a turn between two | [`chute_shade`](tests/park/rules/chute_shade.py) |

## The words

| | Python | TypeScript | Rust |
| --- | --- | --- | --- |
| A property | `net.tested_with` | `net.testedWith` | `net.tested_with()?` |
| Does it have one? | `is None` | `=== null` | `None` of an `Option` |
| Each link, with both ends, by the kind that declares it | `each=Frame.posts` | `each: Frame.posts` | `.each(Frame::POSTS)` |
| Does this link name that thing? | `frame.links_to(Frame.posts, post)` | `frame.linksTo(Frame.posts, post)` | `frame.links_to(Frame::POSTS, post)?` |
| Places of a point and a line | `.place()`, `.start()`, `.end()`, `.places()` | the same | the same |
| Between places, and from a line | `.distance_to(place)`, `.nearest(place)` | `.distanceTo(place)`, `.nearest(place)` | `.distance_to(place)`, `.nearest(place)?` |
| Length of a line, seen from above | `.length()` | `.length()` | `.length()` |
| Is the height known here? | `run.knows_height(place)` | `run.knowsHeight(place)` | `run.knows_height(place)` |
| Count written entries | `frame.written(Frame.posts)` | `frame.written(Frame.posts)` | `frame.written(Frame::POSTS)?` |
| Earlier end of a symmetric pair | `post.precedes(other)` | `post.precedes(other)` | `post.precedes(other)` |
| Interpolated height on a survey | `run.height_at(place)` | `run.heightAt(place)` | `run.height_at(place)?` |
| An area, and its corners | `.holds(place)`, `.square_meters()`, `.places()` | `.holds(place)`, `.squareMeters()`, `.places()` | `.holds(place)`, `.square_meters()`, `.places()` |
| Quantities | `a + b`, `a * 2`, `a.part_of(b)`, `max(a, b)`, `abs(a)` | `a.plus(b)`, `a.times(2)`, `a.partOf(b)`, `a.max(b)`, `a.abs()` | `a + b`, `a * 2.0`, `a.part_of(b)`, `a.max(b)`, `a.abs()` |
| Which one is more | `a > b`, `a == b` | `a > b`, `a.equals(b)` | `a > b`, `a == b` |
| As a plain number | `a.count("mm")` | `a.count("mm")` | `a.count("mm")` |
| The limit, in the unit of its name | `AtMost("max_gap_mm", Length)`, `AtLeast(…)` | `atMost("max_gap_mm", Length)`, `atLeast(…)` | `Rule<Length>` and `AtMost("max_gap_mm")`, `AtLeast(…)` |
| Not for this rule | `return Measured.nothing()` | `return null` | `return nothing()` |
| The answer | `Measured(value).at(place)` | `{ value, at: place }` | `Ok(measured(value).at(place))` |
| One answer for each other thing | `emit(other, Measured(value).at(place))` | `emit(other, { value, at: place })` | `RULE.emit(other, measured(value).at(place))` |
| Cannot measure here | `raise NoVerdict("cannot_measure", post)` | `throw noVerdictOn("cannot_measure", post)` | `return Err(NoVerdict::on(Reason::CannotMeasure, post));` |
| Name another thing in the finding | `post.name_in_finding()` | `post.nameInFinding()` | `post.name_in_finding()` |
| Show another place | `.show(next=place)` | `{ value, at, show: { next: place } }`, and `shows: ["next"]` in the rule | `.show("next", place)`, and `.shows(&["next"])` on the rule |
| In an example | `fails("N", 501, at=(0, 0), next=(8, 0))` | `fails("N", 501, [0, 0], { next: [8, 0] })` | `.fails("N", 501, (0.0, 0.0)).showing("next", (8.0, 0.0))` |

More is measured by functions that you import from `kinds`: `place_along`, `length_before`, `direction_deg`, `line_direction_deg`, `turn_deg`, `left_of`, `border_nearest`, `crossings`, `own_crossings`. In TypeScript they are `placeAlong` and so on, and in Rust a `?` comes after each. [`engine.toml`](schema/src/engine.toml) says what each gives.

**A rule in Python is compiled, and not all of Python goes**: no dictionaries, no `key=` in `sorted`, and of `math` only `ceil`, `floor` and `sqrt`. When unpacking, give each value a different name. `_` counts as a name too. If you need more, such as an angle from a height or the shortest way through a net, take TypeScript or Rust.

Use `links_to` when you only need to check membership. A frame can name a different post whose height or age is wrong. The answer still holds. An unknown or too short list leaves a gap. Reading the targets themselves still needs those rows.

**`near(Kind, to, within)` finds what lies near** a place or a thing, the nearest first: `near::<Kind>(to, within)?` in Rust. It comes from `loxodrome.rules`, and the rule says how far it looks: `reach=meters(2)`, `reach: meters(2)`, `.reach(meters(2))`. That counts from what is judged: from a thing that a link leads to, less of it is left, and beyond it there is no verdict, `beyond_reach`. A place finds also the thing that it is on. What crosses there can be 0.1 mm away, as fine as the map is, so never look exactly 0 or 1 m far: an example that needs that fails at some place on Earth.

Count [written entries](tests/park/rules/frame_posts.py) on a forward list with `written`, including repeats. Omission gives a gap. A standalone list count still works when a missing target causes a schema finding. Keep it separate from reads of other columns. Taking the length of the things still follows them. For a [symmetric search](tests/park/rules/post_pair.py), guard `emit` with `if post.precedes(other)`. Use this only when either end would give the same verdict. Judging only the later end skips the pair, even when the earlier one is visible. A piece containing the earlier end's job owns the answer.

**On [pieces](contract.md#checked-pieces) the same rule file works.** Give `make try` a small example that exercises the farthest search. The engine checks `reach` there and again on the real map. It works out which links to follow from the compiled rule and its measurements. A search around a list member can need rows far from the first member. The native host checks aggregate fuel separately on each piece.

For the distance from one place to a line, use `place.distance_to(line.nearest(place))`. For the least distance between two lines with length, use [the whole walk](#room-all-along-a-strip). They might cross between drawn places.

Lengths, distances, `nearest` and `place_along` use the plan. A line needs two distinct plan positions. A measured vertex on `line_z` has a whole height in micrometers, `run.start().height_um()`. On `line_maybe_z` check for None. Zero is a measurement.

**Size counts the same inside as `holds`**. Each crossing of the outline changes inside to outside or back again. Drawing a loop twice leaves only its border, which counts for `holds` and adds nothing to the size.

**Two areas can overlap without a corner of one in the other**, and one can lie in the other without a crossing. Ask for both: `crossings`, and whether each `holds` a corner of the other.

## More than one answer

Import `emit` from `loxodrome.rules` or `loxodrome/rules`. In Rust use the constant `RULE`. Normally give one measurement per partner. Finish the loop with `return Measured.nothing()`, `return null` or `nothing()` in Rust. A single measurement returned as well stops the rule. A call with no emissions and an empty return passes.

The engine names the judged thing, both ends for a link, and the other thing. Any names you add before an emission belong to that emission only. Give each its own place and any places to show. In an example use `fails("P@A", mm(250), at=(0, 1))` for post P and frame A. Give a second `fails("P@B", …)` for B. Use `S/P` for a finding or gap on the link from S to P, and `S/P@A` for an emission about A. The key follows those ids even when the search order changes. In every expected key write `%25` for `%`, `%2F` for `/`, `%40` for `@` and `%23` for `#` inside an id. Keep the original ids when drawing the map.

When a rule has additional limits, supply each `also` reading before **each** `emit`. The readings belong to that target alone. An input such as a search distance stays the same throughout the call. See [how a limit change affects three readings](docs/numbers.md#three-readings-from-one-post).

**Give every candidate.** A rule cannot ask which limit holds. The engine compares each measurement, even where the limit depends on something unknown. Search far enough for the highest distance in the range of profiles. See [`post_room`](tests/park/rules/post_room.py) on [this map](tests/park/results.json) with [another limit](tests/park/room.toml).

**A gap means no verdict.** When the rule cannot measure this case, use the line above for `cannot_measure` and expect `no_verdict("P", "cannot_measure")`, `noVerdict("P", "cannot_measure")` or `.no_verdict("P", "cannot_measure")`. Leave missing data to the engine.

**Choose the scope of a missing answer.** An ordinary read still ends the whole call on failure and discards pending answers. When only one partner depends on it, make the read inside `emit(other, lambda: Measured(value_for(other)))`, `emit(other, () => ({ value: valueFor(other) }))` or `RULE.emit_with(other, || Ok(measured(value_for(other)?)))`. A gap now names just that partner. Always return a measurement inside the callback. A probe followed by `continue` can silently skip a missing answer. See [chute clearance](tests/park/rules/chute_clearance.py).

**Two crossings of one pair** need two distinct places on the first judged thing. Pass each place as the third argument after the callback, or use `RULE.emit_at(other, at, || Ok(measured(value).at(at)))`. A repeat at the same place stops the rule. See the [survey example](tests/park/rules/chute_surveys.ts) and [how to split a key](docs/results.md#two-places-for-one-partner).

**When the answer is at least this much**, give `Measured(n).lower_bound("missing_link", frame)`, `{ value: n, lowerBound: ["missing_link", frame] }` or `measured(n).lower_bound(Reason::MissingLink, frame)`. An upper bound uses `upper_bound` or `upperBound`. For a walk that stops at four, declare `horizon=4`, `horizon: 4` or `.horizon(4)` and name `horizon` as the reason. Give a search distance the same horizon as the search. [Post depth](tests/park/rules/post_depth.rs) shows both a broken branch and a cycle. [Bounds and horizons](docs/numbers.md#bounds-and-horizons) explains which limits can decide the result.

Use `square_root(value, post)` and `logarithm(value, post)` for a root and natural logarithm. TypeScript spells the first `squareRoot`. In Rust use the Python names with `?` and `f64` values. These helpers give `arithmetic` for a negative root input or a nonpositive logarithm input. A bare Python `ValueError` stops the interpreted rule, including one raised by `math.sqrt` or `math.log`. Division by zero gives `arithmetic` in Python and compiled TypeScript. In Rust use `divide(a, b, post)?` to request the same gap. A panic or bad index still stops the rule.

In Rust use `checked_round(grade, chute)?` from `loxodrome_rules` for a whole count, as in [chute grade](tests/park/rules/chute_grade.rs). It rounds halves away from zero. NaN or infinity gives an `arithmetic` gap. With `grade.round() as i64`, Rust turns NaN into zero and the rule can silently pass. A finite count outside the `i64` range stops the rule with the checked helper.

## Room all along a strip

Two frames hang from a post. They can cross halfway along, even if their ends are far apart. In [`post_passage`](tests/park/rules/post_passage.py) the rule marks both places. Import `nearest_gap` from `loxodrome.rules`.

```python
least = nearest_gap(frames[0], frames[1]).min()
return Measured(least.value).at(least.at).show(beside=least.beside)
```

Walk the first side, measuring to the nearest place anywhere on the second. A side can be several lines in order, meeting end to end, each drawn either way. For matching places the same fraction of the way along both sides, use `paired_gap`. In TypeScript these are `nearestGap` and `pairedGap`. Rust uses the Python names with `?` after the calls.

Keep the result as `p` for [more than one question](README.md#a-value-all-along-a-line). To count the fraction of a walk with less than 850 mm of room, ask `p.share_below(mm(850))`. For a walk of at most 10 m use `p.up_to(meters(10))` (`upTo` in TypeScript). To require all 10 m use `p.first(meters(10))`. Trimming 1 m from each end of a 10 m stretch leaves 8 m. A missing or empty stretch gives no verdict, `too_short`. Multiply the share by the stretch's `.length()` for the total length under the limit. Separate narrow patches all contribute to that total.

## Where the languages differ

Check intermediate results too. A count can overflow or lose precision before the rule compares anything.

| | Python | TypeScript | Rust |
| --- | --- | --- | --- |
| Whole numbers | Plain Python integers have no fixed bound. Compiled rules stop on signed 64-bit overflow. | JavaScript represents every integer through ±2⁵³. Beyond that it skips some. Compiled integer operations stop on signed 64-bit overflow. | The rule build checks `i64` overflow and stops the rule. |
| A half, rounded | To the even one: `round(2.5)` is 2 | Up: `Math.round(2.5)` is 3, of -2.5 it is -2 | Away from zero: 3, and -3 |
| The rest of -7 by 3 | `-7 % 3` is 2 | Refused: write `a - b * Math.floor(a / b)`, which is 2 | `-7 % 3` is -1, `rem_euclid` gives 2 |
| Two counts divided | `/` gives 2.5, `//` 2 | `/` gives 2.5, and wants `Math.round(…)` where a whole number goes | `/` gives 2 |
| Divided by zero | No verdict | No verdict in a compiled rule | `divide(a, b, post)?` gives no verdict. Plain integer division panics and floating point can give infinity or NaN |
| A place that a list has not | Stops the rule | `list[0]` is `undefined`, and `list[0]!` stops the rule | Stops the rule, `.first()` gives an `Option` |
| "It has none" | `None` | `null`. Only what looks in a list gives `undefined`: `list[0]`, `find`, `at` | `None` |
| The same length, the same thing | `==` | `a.equals(b)`; `===` is refused | `==` |

**In TypeScript `judge` and what it calls have a part of the language**, and the examples have all of it. There are `const` and `let`, `if`, `for (const one of list)`, `for (let i = 0; …)`, `while`, functions at the top of the file, lists with `map`, `filter`, `find`, `some`, `every`, `reduce`, `entries`, `at`, `includes`, `indexOf`, `slice` and `[...a, ...b]`, `push` to a list that is made in the same function, a fixed table of numbers, texts or quantities at the top, `new Set([…]).has(…)`, and of `Math` `abs`, `ceil`, `floor`, `max`, `min`, `round`, `sqrt` and `trunc`. There is no `try`, `switch`, `class`, `Map`, object of your own, text that is put together, function in a function, or function that calls itself. The message has the place and what to write instead.

- **Only numbers and quantities can be sorted:** `toSorted((a, b) => a - b)`, and `toSorted((a, b) => a.count("mm") - b.count("mm"))`. To sort things by what is measured on them, make a list of that with `map`, sort it, and look with `find` for the thing that has the value.
- **A list `[thing, value]` takes the place of an object of your own**, as in `posts.map((post): [Post, Length] => [post, …])`.
- **`!` stops the rule if there is nothing**, behind `list[0]`, `at` and `find`. It is refused behind anything else: ask with `if`.

## What goes wrong most

- **A row near half a base unit can round differently in different units.** The engine multiplies in binary. If the decimal tie matters, round in decimal first and give the whole count in the smallest unit.
- **The name of the limit ends in a unit, and the measured value is rounded to it.** With `min_gap_m`, 3.7 m counts as 4 m and passes. Call it `min_gap_mm`.
- **Do not catch or replace what nobody knows.** Read the value: if it is missing, the rule ends there and says "no verdict", on the thing that is judged and with its reason (`missing_value`, `missing_link`, `missing_thing`, `missing_height`). What a row leaves out is not known. `null` is an answer, "it has none", and only that you compare.
- **A link says what somebody wrote down, not what is there.** A rule that only follows links passes what nobody linked: for what crosses, lies near or lies in something, use `near` and `crossings`.
- **Give an example all that the rule reads**, also in the linked things. A link turned around (`reverse` in the schema) is known only if the example has a thing of the other kind.
- **A ratio, a percentage or an area is a whole number** in a unit that is small enough, and the name says so: `max_fall_mm_for_each_m`, `min_size_dm2`. **Round to the nearest one, never down or up**: a position lies on 0.1 mm, so exactly 10 square meters are measured as 9.99999, and `floor` makes that too little. Give examples sizes that are whole in this unit.
- **A property that the schema lacks** goes into `schema.toml`, with `about` and its unit. Say it: until the map has it, the rule has no verdict on anything. Do not guess it from something else.
- **A check that you translate from somewhere else can be wrong.** Write what it was meant to do, which its text says. Give an example for each place where it does something else, and list the things on the map on which both differ.
- **It takes too many steps, or too much memory.** Mostly that is a loop in a loop, or one that does not end: mend it. If the rule has a real reason, write what the message says into `budgets.toml` beside `schema.toml`, with a `why` that a reviewer can judge, and tell whoever asked.
- **Never make an example fit** what `make try` said. If the two differ, work it out again by hand: one of them is wrong.

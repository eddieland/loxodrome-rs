# Write a rule

For changes to the engine, libraries or tools, read [CONTRIBUTING.md](CONTRIBUTING.md).

## Start with one rule

Before writing a new rule, [search with `lox find FOLDER Kind.field`](docs/find.md) and `lox find FOLDER --words "the question"`. Compare a draft with `lox find --like rules/name.py`. Put the question in the first sentence of the rule text.

1. Read your folder's `schema.toml` and [choose an example](#which-one-to-copy). Starting from scratch? Follow the [wheel README](loxodrome/README.md#rules-on-a-map-of-your-own). Use underscores in Python folder names. The build generates `kinds`.
2. Copy one rule and its TOML into `rules/`. Use one source file per rule. Code names the limit and its quantity, as in `AtMost("max_gap_mm", Length)` or `AtMost("max_posts")` for a count. The file gives the value, `why` and `severity` (`error`, `warning` or `info`). Use `trial = true` to report findings without counting them. Give a `range` for local overrides. Put `except` above `[numbers]`. See [numbers](docs/numbers.md) for bands, shared values, inputs and profiles.
3. Work out examples by hand. Test a pass and a failure one unit apart at **each** edge. A band passes at either end and fails one unit inside. Test every exception and an unknown read. In an optional choice or link, `where = { style = false }` selects explicit `null`. An omitted field is unknown. It gives a gap if it can change the verdict.
4. Run `try` on the examples, then on a [map](tests/park/chutes.json). Fix each `wrong` and investigate each `look`. If the rule and the example disagree, check both against the request. Explain what you decided and what remains unknown.

Only run source commands on code you trust. They import the rule. Ruff can rewrite Python files to format them and fix lint errors, including removing unused imports. Rebuild the schema and modules together when the contract changes.
Before changing a schema, run [`lox schema-change OLD NEW`](docs/schema-change.md) and review the affected rules and data.

**With the Python package**, run `uv init --bare` and `uv add /path/to/the.whl` (after release, `uv add loxodrome==0.1.0`). Import from `kinds` in the folder with `schema.toml`. Give `judge` and `profile` a map with `--map FILE`. Override settings for `judge` with `--profile FILE`. `compile` writes `schema.json` beside the module.

```bash
uv run lox try rules/tree_load.py
uv run lox fuzz rules/tree_load.py
uv run lox judge . --map data/rows.json --json
uv run lox compile rules/tree_load.py --out out/tree_load.wasm
uv run lox profile rules/tree_load.py --against clean
```

Run [`lox watch RULE [FOLDER] --map FILE`](docs/watch.md) to see what changed on save, or add `--once --json` for one comparison.
Use [`lox explain KEY`](docs/explain.md) with the same folder, map and profile to check one comparison or trace a stop. Add `--report run.json` to compare `builds` or `--html FILE` to draw it.
[`lox report [FOLDER] --map FILE`](docs/report-file.md) writes one offline list, map and inspection sheet. For a saved run give `--report run.json` with the same map and profile.
Only [`lox report --to louvre`](docs/louvre.md) publishes a copy. Try `--dry-run` first.
To [repeat a whole judgement](docs/keep.md) without the folder or loader, add `--keep run.lox` to `lox judge`, then run `lox replay run.lox`. The file contains the whole map and compiled rules.

For Python loaders and reports follow [the nightly park](docs/in-and-out.md). Read schema findings on the map when using `open_map(..., recover=True)`. Add `--record-passes` to `lox judge` to include `passed` and `tried.passed`. Require a matching active pass before calling a disappearance a fix.

**From a source archive or checkout**, install make, uv and rustup. For TypeScript add Node 22.15 or later and npm. Run these commands at the repository root. The first build can take several minutes. Add `map=FILE` to try a particular map, or `profile=FILE` to `judge` or `show`.

```bash
make try rule=example/playground/rules/swing_room.py
make judge use=example/playground
make show use=example/playground
make profile rule=example/playground/rules/swing_room.py map=example/data/playground.json
```

[Search small maps with `lox fuzz`](docs/fuzz.md) to check a rule or compare two versions. For a slow reference, [start it once with `stream:`](docs/fuzz.md#compare-with-a-command) and echo the ID of each map. Build time is separate. Read advice about missing values or tied locations even on exit 0. Keep the seed with a failing example. If judging times out, copy the printed line to save the last map and try it again. Use `--json` for every missed branch side in `try` or `fuzz`. If fuzz flags a number in the code, check the proposed answer before adding the example.

From `tests/park` import the generated types from `tests.park.kinds` in Python and `../kinds.ts` in TypeScript. Get rule helpers from `loxodrome.rules` or `loxodrome/rules`. Register Rust rules in `loxodrome_rules::rules!(…)` in `lib.rs` and new Rust folders in `members` in `Cargo.toml`. Use the checkout to build custom measurements.

Give each map and edit `"crs":"OGC:CRS84"` with longitude first. Keep `"units": {"swing": {"height": "m"}}` in the map for plain quantities. Give `[]` for a known empty table. See the [park survey guide](docs/geometry.md) for named geometry. In examples draw one position per corner. The engine closes an area. A finding points at the first position by default. In `fails` use `mm(299)` for a length and a plain number for a count.

Exit codes for `lox judge` and `lox-judge` in priority order are 2 for setup or usage errors, 3 for a refused map, 1 for a rule set aside, 4 for findings and 0 otherwise. A refused map gives a fatal problem and no verdicts. Trial rules leave the status unchanged. `make judge` treats 4 as success. Read `gaps` and [`missing_tables`](docs/results.md) even on 0.

## If it is slow

For a [large nightly run](docs/large-maps.md), give the native `lox-judge` compiled modules and `--jobs auto --timings`. Read each rule’s time and step count on stderr. A cap set by `--rule-steps ID=N` can leave a whole-rule `budget` gap.

Profile a representative map. A small one can finish too quickly for line timings. Look for the busiest lines, slowest things, calls to the engine and any suggestions under `Try next`. Change one thing at a time. Look for `finds the same` on the next run. If the change in results is intentional, give the rule a new `version`. Use `json=1` for machine-readable output.

## Which one to copy

| Your rule | Copy, as `.py`, `.rs` or `.ts` |
| --- | --- |
| A fault between two values | [`chute_band`](tests/park/rules/chute_band.py) |
| Two flag alternatives, a length to check and a limit at each end | [`chute_run`](docs/numbers.md) |
| A value of a thing, with other limits for some | [`net_tested`](tests/park/rules/net_tested.py) |
| Two linked things, or how near they are to each other | [`post_near`](tests/park/rules/post_near.py) |
| A count or a sum over all links of a thing | [`post_load`](tests/park/rules/post_load.py) |
| Something must never happen | Count occurrences as in `post_load` and use `AtMost("max_faults")` with `max_faults = 0`. |
| A kind with no drawing | Omit geometry as for [`Corner`](tests/park/schema.toml), use `draw(Corner, "C")` and pin the measurement with `.at(…)` on a linked thing. |
| Compare two versions of a map | Put old and new rows with distinct ids in one snapshot. Link each new row to its old one and compare the pair as in [`post_near`](tests/park/rules/post_near.py). |
| The worst stretch along a line, or a slope or another ratio | [`chute_steep`](tests/park/rules/chute_steep.py) |
| The least room between two sides | [`post_passage`](tests/park/rules/post_passage.py) |
| Do two sides enclose one simple area? | [`post_strip`](tests/park/rules/post_strip.py) |
| The size of an area | [`pit_size`](tests/park/rules/pit_size.py) |
| The corners and sides of an area | [`pit_sides`](tests/park/rules/pit_sides.py) |
| Heights, and a place in an area | [`chute_ends`](tests/park/rules/chute_ends.py) |
| Places along a line, or where two lines or borders cross | [`chute_enters`](tests/park/rules/chute_enters.py) |
| A separate finding for each nearby thing, also with a profile | [`post_room`](tests/park/rules/post_room.py) |
| A count proved by earlier searches at a survey edge | [`chute_bare`](tests/park/rules/chute_bare.py) |
| A search for each partner, including at a survey edge | [`post_apron`](tests/park/rules/post_apron.py) |
| A gap on just one crossing partner | [`chute_crossings`](tests/park/rules/chute_crossings.py) |
| Each crossing of a pair, with or without heights | [`chute_surveys`](tests/park/rules/chute_surveys.py) |
| A walk along links that can cycle or stop early | [`post_depth`](tests/park/rules/post_depth.py) |
| Count entries even when a target is missing | [`frame_posts`](tests/park/rules/frame_posts.py) |
| Report a symmetric pair once | [`post_pair`](tests/park/rules/post_pair.py) |
| Cannot measure here, or a division that may fail | [`chute_grade`](tests/park/rules/chute_grade.py) |
| What lies near, linked or not | [`post_clear`](tests/park/rules/post_clear.py) |
| A direction, or a turn between two | [`chute_shade`](tests/park/rules/chute_shade.py) |

## The words

| | Python | TypeScript | Rust |
| --- | --- | --- | --- |
| A property | `net.tested_with` | `net.testedWith` | `net.tested_with()?` |
| Is the property known? | `frame.knows(Frame.corner)` | `frame.knows("corner")` | `frame.corner().is_ok()` |
| Explicitly none | `is None` | `=== null` | `None` of an `Option` |
| A helper parameter for `frame.posts` | `posts: Links[Post]` | `posts: readonly Post[]` | `posts: &[Post]` |
| Each link, with both ends, by the kind that declares it | `each=Frame.posts` | `each: Frame.posts` | `.each(Frame::POSTS)` |
| Does this link name that thing? | `frame.links_to(Frame.posts, post)` | `frame.linksTo(Frame.posts, post)` | `frame.links_to(Frame::POSTS, post)?` |
| Places of a point and a line | `.place()`, `.start()`, `.end()`, `.places()` | the same | the same |
| From a place or drawing to another | `p.distance_to(q)`, `p.distance_to(frame)`, `a.distance_to(b)` | `p.distanceTo(q)`, `p.distanceTo(frame)`, `a.distanceTo(b)` | `p.distance_to(q)`, `p.distance_to(frame)?`, `a.distance_to(b)?` |
| Distance to the border, and a pin on a line | `border_distance(pit, p)`, `line.nearest(p)` | `borderDistance(pit, p)`, `line.nearest(p)` | `border_distance(pit, p)?`, `line.nearest(p)?` |
| Length of a line, seen from above | `.length()` | `.length()` | `.length()` |
| Is the height known here? | `run.knows_height(place)` | `run.knowsHeight(place)` | `run.knows_height(place)` |
| Was the [list supplied](tests/park/rules/frame_sheet.py)? | `frame.knows(Frame.posts)` | `frame.knows("posts")` | `frame.knows(Frame::POSTS)` |
| Count written entries | `frame.written(Frame.posts)` | `frame.written(Frame.posts)` | `frame.written(Frame::POSTS)?` |
| Earlier end of a symmetric pair | `post.precedes(other)` | `post.precedes(other)` | `post.precedes(other)` |
| Interpolated height on a survey | `run.height_at(place)` | `run.heightAt(place)` | `run.height_at(place)?` |
| An area, and its corners | `.holds(place)`, `.square_meters()`, `.places()` | `.holds(place)`, `.squareMeters()`, `.places()` | `.holds(place)`, `.square_meters()`, `.places()` |
| Quantities | `a + b`, `a * 2`, `a.part_of(b)`, `max(a, b)`, `abs(a)` | `a.plus(b)`, `a.times(2)`, `a.partOf(b)`, `a.max(b)`, `a.abs()` | `a + b`, `a * 2.0`, `a.part_of(b)`, `a.max(b)`, `a.abs()` |
| Which one is more | `a > b`, `a == b` | `a > b`, `a.equals(b)` | `a > b`, `a == b` |
| As a plain number | `a.count("mm")` | `a.count("mm")` | `a.count("mm")` |
| The limit, in the unit of its name | `AtMost("max_gap_mm", Length)`, `AtLeast(…)` | `atMost("max_gap_mm", Length)`, `atLeast(…)` | `Rule<Length>` and `AtMost("max_gap_mm")`, `AtLeast(…)` |
| Failure inside a band | `Band("level_mm", "room_mm", Length)` | `band("level_mm", "room_mm", Length)` | `Band("level_mm", "room_mm")` on `Rule<Length>` |
| Equality also fails | `Below("crowded_at")`, `Above(…)` | `below("crowded_at")`, `above(…)` | `Below("crowded_at")`, `Above(…)` |
| Not for this rule | `return Measured.nothing()` | `return null` | `return nothing()` |
| The answer | `Measured(value).at(place)` | `{ value, at: place }` | `Ok(measured(value).at(place))` |
| One answer for each other thing | `emit(other, Measured(value).at(place))` | `emit(other, { value, at: place })` | `RULE.emit(other, measured(value).at(place))` |
| Cannot measure here | `raise NoVerdict("cannot_measure", post)` | `throw noVerdictOn("cannot_measure", post)` | `return Err(NoVerdict::on(Reason::CannotMeasure, post));` |
| Name another thing in the finding | `post.name_in_finding()` | `post.nameInFinding()` | `post.name_in_finding()` |
| Show another place | `.show(next=place)` | `{ value, at, show: { next: place } }`, and `shows: ["next"]` in the rule | `.show("next", place)`, and `.shows(&["next"])` on the rule |
| In an example | `fails("N", 501, at=(0, 0), next=(8, 0))` | `fails("N", 501, [0, 0], { next: [8, 0] })` | `.fails("N", 501, (0.0, 0.0)).showing("next", (8.0, 0.0))` |

`place.distance_to(area)` is zero inside the area and on its edge. Use `border_distance(area, place)` to measure how far away the outline is from either side. Two drawings have distance zero when they touch, overlap or lie one inside the other. A drawing has distance zero to itself. A search around a drawing skips the drawing itself.

Import these functions from `kinds` as needed. They include `place_along`, `length_before`, `direction_deg`, `line_direction_deg`, `turn_deg`, `left_of`, `border_distance`, `border_nearest`, `crossings`, `own_crossings`. In TypeScript they are `placeAlong` and so on, and in Rust a `?` comes after each. [`engine.toml`](schema/src/engine.toml) says what each gives.

**A rule in Python is compiled, and not all of Python goes**: no dictionaries, no `key=` in `sorted`, and of `math` only `ceil`, `floor` and `sqrt`. When unpacking, give each value a different name. `_` counts as a name too. If you need more, such as an angle from a height or the shortest way through a net, take TypeScript or Rust.

## Links and searches

For a helper that counts linked posts, import `Links` from `loxodrome.rules` in Python. The compiler takes `def count(posts: Links[Post]) -> int` and rejects `tuple[Post, ...]`. In TypeScript write `function count(posts: readonly Post[]): number`. Call either with `count(frame.posts)`. In Rust use `fn count(posts: &[Post]) -> i64` and call `count(&frame.posts()?)`.

For a forward list, `knows` is true even for `[]`. Then `written` counts entries, including repeats, without needing any targets. Membership with `links_to` still requires the schema minimum. Repeated links from one source count once in reverse. Following targets, even for `len`, needs their rows. With an absent id, `each` still judges the available ends. A wrong kind rejects the source.

`near(Kind, to, within)` returns neighbours nearest first. Rust uses `near::<Kind>(to, within)?`. A place can find its own thing. A thing skips itself. Ties come in id order. [post_clear](tests/park/rules/post_clear.py) names and pins the first frame the post does not carry. Declare `reach=meters(2)`, `reach: meters(2)` or `.reach(meters(2))`. Exercise the farthest search in an example.

For posts and frames, try this map with a `covers` header in nanodegrees. `{"crs":"OGC:CRS84","covers":{"shell":[[-200000,-200000],[200000,-200000],[200000,200000],[-200000,200000]],"kinds":{"net":{"shell":[[-200000,-200000],[100000,-200000],[100000,200000],[-200000,200000]]},"slide":"world"},"incoming_m":{"frame.posts":3}},"post":[{"id":"P","geometry":[99000,0]}],"slide":[],"net":[]}`

**A [window](contract.md#map-coverage) can run out of map.** Survey corners can reach 600 km from the first corner. Drawings and rule reach keep their 20 km limits. Check `outside_coverage` and the table in `about`. The whole search must fit, even around a linked thing. Tell the host about any proven maximum link distance for `covers.incoming_m`. A rule's `reach` limits spatial searches only.

When counting across searches, use `near_if_covered` (`nearIfCovered` in TypeScript, `near_if_covered::<Post>(place, meters(1.))?` in Rust). On `None` or `null`, stop before counting that circle. If the count can only grow, return `Measured(n).so_far()`, `{ value: n, soFar: true }` or `Ok(measured(n).so_far())`. An ignored search or an inconclusive [lower bound](docs/numbers.md#bounds-and-horizons) keeps the gap.

For a symmetric search guard `emit` with `if post.precedes(other)` only when both ends would give the same verdict. On [pieces](contract.md#checked-pieces), the earlier end's job owns the answer. The planner follows the links used by the compiled rule and its measurements. The native host checks aggregate fuel on each piece.

For a known neighbour, `end.distance_to(line) <= mm(1)` uses the same plane and inclusive limit as `near`. Direct distances to known drawings need no declared reach or search coverage, including in pieces. Keep `line.nearest(end)` for a pin on the 0.1 mm grid and use `crossings` to locate contacts. Draw a T with the end midway along the other line and another stopping 2 mm short.

Lengths, distances, `nearest` and `place_along` use the plan. A line needs two distinct plan positions. A measured vertex on `line_z` has a whole height in micrometers, `run.start().height_um()`. On `line_maybe_z` check for None. Zero is a measurement.

**Size counts the same inside as `holds`**. Each crossing of the outline changes inside to outside or back again. Drawing a loop twice leaves only its border, which counts for `holds` and adds nothing to the size.

## More than one answer

Give every candidate. The engine applies the limits and exceptions. An empty return with no emissions gives no comparison key. Call `also` once per additional limit for each measurement, including each `emit`. Inputs stay fixed throughout the call. Finish with `return Measured.nothing()`, `return null` or `nothing()` in Rust. Mixing emissions with a returned measurement stops the rule.

**Choose where a missing answer ends the work.** An unanswered read outside an emission discards all pending answers for this call. To keep the gap on one partner, read inside a callback.

| Python | TypeScript | Rust |
| --- | --- | --- |
| `emit(other, lambda: Measured(value_for(other)))` | `emit(other, () => ({ value: valueFor(other) }))` | `RULE.emit_with(other, \|\| Ok(measured(value_for(other)?)))` |

Inside a partner’s callback, a search from a point at distance `d` from the first judged drawing has `reach - d` left. For a whole drawing allow for its farthest point. In [post_apron](tests/park/rules/post_apron.py) a foot 2 m away leaves 1.1 m of 3.1 m. Exceeding what remains gives that partner `beyond_reach`.

A probe followed by `continue` could silently skip that partner. For [two crossings](tests/park/rules/chute_crossings.py), give each distinct place along the first judged thing as the third argument, or use `RULE.emit_at(other, at, || Ok(measured(value).at(at)))`. Repeating a place stops the rule.

In examples `P@A` means an emission about A, `S/P` judges a link, and `S/P@A` does both. Add `#1` for vertex 1. Inside ids escape `%`, `/`, `@` and `#` as `%25`, `%2F`, `%40` and `%23` in expected keys. Draw the original ids. See [how to split a key](docs/results.md#two-places-for-one-partner).

## Gaps and bounds

In `post.clear`, a missing support list on a nearer frame gives a gap naming that frame and no pass, even when filling in the list can only reveal a finding. For independent pairs keep each uncertain read inside its partner’s callback, as in [post_room](tests/park/rules/post_room.py) and [post_apron](tests/park/rules/post_apron.py).

| What the rule needs | Reason |
| --- | --- |
| A value the row omits | `missing_value` |
| An unknown link or too few links | `missing_link` |
| A reverse read when a source omits its forward list, such as `post.carries` when slide S omits `posts` | `unknown_incoming` about S. Give `"posts": []` for a known empty list. |
| A missing id | `missing_table` about an omitted destination table, or `schema` with `cause` pointing to `schema.missing_target` if all are supplied and global |
| An absent target that could be outside a window | `outside_coverage` about a possible destination table |
| A height the survey lacks | `missing_height` |
| A property absent from the live columns | `not_in_data`, counted by property outside an emission |

If A precedes B and only B is selected by `some` or `again`, the gap is `post.pair/A@B`, `owner_not_selected` about A. If the survey ends before B can see A, it is `post.pair/B`, `outside_coverage` about `post`.

For your own reason use `cannot_measure` as above and expect `no_verdict("P", "cannot_measure")`, `noVerdict("P", "cannot_measure")` or `.no_verdict("P", "cannot_measure")`.

For a [walk with an unfinished branch](tests/park/rules/post_depth.rs), return `Measured(n).lower_bound("missing_link", frame)`, `{ value: n, lowerBound: ["missing_link", frame] }` or `measured(n).lower_bound(Reason::MissingLink, frame)`. Use `upper_bound` or `upperBound` for an upper bound. If completing the branch could change the verdict, the engine gives a gap about that frame. If the walk left the survey through a forward link, the gap names the uncovered table instead.

Declare `horizon=4`, `horizon: 4` or `.horizon(4)` when stopping after four steps. Give `horizon` as the reason. For a search distance, cover the largest allowed limit and declare that search radius as the horizon. [Bounds and horizons](docs/numbers.md#bounds-and-horizons) covers both ends of a band and shared numbers.

Use `square_root(value, post)` and `logarithm(value, post)` for a root and natural logarithm. TypeScript spells the first `squareRoot`. In Rust use the Python names with `?` and `f64` values. These helpers give `arithmetic` for a negative root input or a nonpositive logarithm input. A bare Python `ValueError` stops the interpreted rule, including one raised by `math.sqrt` or `math.log`.

In Rust use `checked_round(grade, chute)?` from `loxodrome_rules` for a whole count, as in [chute grade](tests/park/rules/chute_grade.rs). It rounds halves away from zero. NaN or infinity gives an `arithmetic` gap. With `grade.round() as i64`, Rust turns NaN into zero and the rule can silently pass. A finite count outside the `i64` range stops the rule with the checked helper.

## Room all along a strip

Draw both sides from the same end. To check for one simple area, ask the park's [`strip_crossings(left, right)`](tests/park/rules/post_strip.py) (`stripCrossings` in TypeScript) for the whole outline, including both joins.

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
| A negative count divided | `-3 // 2` is -2, rounded down | `Math.trunc(-3 / 2)` is -1, towards zero. `Math.floor(-3 / 2)` is -2 | `-3 / 2` is -1 for integers. `(-3_i64).div_euclid(2)` is -2 |
| Divided by zero | No verdict | No verdict in a compiled rule | `divide(a, b, post)?` gives no verdict. Plain integer division panics and floating point can give infinity or NaN |
| A place that a list has not | Stops the rule | `list[0]` is `undefined`. An empty lookup with `!` stops the rule. Use `!` only after an index, `at` or `find` | Stops the rule, `.first()` gives an `Option` |
| "It has none" | `None` | `null`. Only what looks in a list gives `undefined`: `list[0]`, `find`, `at` | `None` |
| The same length, the same thing | `==` | `a.equals(b)`; `===` is refused | `==` |

**In TypeScript `judge` and what it calls have a part of the language**, and the examples have all of it. There are `const` and `let`, `if`, `for (const one of list)`, `for (let i = 0; …)`, `while`, functions at the top of the file, lists with `map`, `filter`, `find`, `some`, `every`, `reduce`, `entries`, `at`, `includes`, `indexOf`, `slice` and `[...a, ...b]`, `push` to a list that is made in the same function, a fixed table of numbers, texts or quantities at the top, `new Set([…]).has(…)`, and of `Math` `abs`, `ceil`, `floor`, `max`, `min`, `round`, `sqrt` and `trunc`. There is no `try`, `switch`, `class`, `Map`, object of your own, text that is put together, function in a function, or function that calls itself. The message has the place and what to write instead.

- **Only numbers and quantities can be sorted:** `toSorted((a, b) => a - b)`, and `toSorted((a, b) => a.count("mm") - b.count("mm"))`. To sort things by what is measured on them, make a list of that with `map`, sort it, and look with `find` for the thing that has the value.
- **A list `[thing, value]` takes the place of an object of your own**, as in `posts.map((post): [Post, Length] => [post, …])`.
- Check `let widest = widths[0]` with `if (widest === undefined) return null` before the loop. Each `widest = one` keeps that check if `one` is present. Check a possibly absent candidate before assigning it.

## What goes wrong most

- **A row near half a base unit can round differently in different units.** The engine multiplies in binary. If the decimal tie matters, round in decimal first and give the whole count in the smallest unit.
- **The name of the limit ends in a unit, and the measured value is rounded to it.** With `min_gap_m`, 3.7 m counts as 4 m and passes. Call it `min_gap_mm`.
- **A link says what somebody wrote down, not what is there.** A rule that only follows links passes what nobody linked: for what crosses, lies near or lies in something, use `near` and `crossings`.
- **Testing just the sides of a strip can give a false pass.** Even when `crossings(left, right)` and both `own_crossings` are empty, a join can cut a side or the other join. Use [`strip_crossings`](#room-all-along-a-strip).
- **A search or reverse read sees an unmentioned table as empty in an example and gets `missing_table` on a map.** For `reverse`, give every source its forward field. Use `[]` for none. An omitted field gives `unknown_incoming` about that source.
- **A ratio, a percentage or an area is a whole number** in a unit that is small enough, and the name says so: `max_fall_mm_for_each_m`, `min_size_dm2`. **Round to the nearest one, never down or up**: a position lies on 0.1 mm, so exactly 10 square meters are measured as 9.99999, and `floor` makes that too little. Give examples sizes that are whole in this unit.
- **A property that the schema lacks** goes into `schema.toml`, with `about` and its unit. Say it: until the map has it, the rule has no verdict on anything. Do not guess it from something else.
- **A check that you translate from somewhere else can be wrong.** Write what it was meant to do, which its text says. Give an example for each place where it does something else, and list the things on the map on which both differ.
- **It takes too many steps, or too much memory.** Mostly that is a loop in a loop, or one that does not end: mend it. If the rule has a real reason, write what the message says into `budgets.toml` beside `schema.toml`, with a `why` that a reviewer can judge, and tell whoever asked.

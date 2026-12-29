# loxodrome

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/logo-dark.svg">
    <img src="docs/brand/logo.svg" width="320" alt="A linocut salmon leaping over waves shaped like contour lines, above the word loxodrome">
  </picture>
</p>

Distances on the Earth, and rules on a map of your own.

**Start without a checkout** with the [Python package example](loxodrome/README.md#rules-on-a-map-of-your-own).
It builds a Python rule, checks its examples, judges a map and writes WebAssembly for another host.
For Node or a browser, run `npm install --save-exact @eddieland/loxodrome@0.1.0`.
The [JavaScript example](page/README.md) uses the layout and rule compiled with Python
`loxodrome==0.1.0` and the same JSON map. You only need Python to compile the rule.
[Package contents, sizes and platforms](docs/packages.md) and [release instructions](docs/publishing.md).

**To write or review a rule**, [choose a guide](AGENTS.md)
or [install the skills in your project](docs/skills.md).

[Find rules by what they use or ask](docs/find.md) with `lox find FOLDER Swing.seats`. Compare a draft with `lox find --like rules/name.py`.

[Watch one rule on save](docs/watch.md) to see which examples, findings and gaps changed.
[Check one key with `lox explain`](docs/explain.md) to see the measurements, applicable limits, source lines and an offline drawing.
[Send one inspection file with `lox report`](docs/report-file.md) to filter the list, locate findings on a map and print a check sheet offline.
[Publish versions to Louvre](docs/louvre.md) so readers can comment on a finding.
[Keep and replay a judgement](docs/keep.md) with `lox judge --map map.json --keep run.lox` or `on.keep("run.lox", judges)`. Only the file and the installed package need to travel.

[Find a counterexample with `lox fuzz`](docs/fuzz.md) on small maps drawn from your own schema, including maps cut at a coverage boundary. Both `lox try` and `lox fuzz` show how many branch sides they reached. The search clock starts after the build. To compare with a program that takes time to start, [keep it running across maps](docs/fuzz.md#compare-with-a-command).
[Check a proposed schema with `lox schema-change OLD NEW`](docs/schema-change.md) to see which rules and loaders need work before merging.

**To change what is in here, read [`CONTRIBUTING.md`](CONTRIBUTING.md).**

- [`loxodrome/`](loxodrome/README.md): distances, bearings, areas and how far two sets of points differ, for Python. It is on PyPI.
- `loxodrome-rs/`: the same in Rust, which does the work.
- `engine/`: points, lines, areas, links between things and typed columns, and what can be measured on them. It knows no kind of thing by name.
- `schema/`: you say in a TOML file what there is on your map. Everything else follows from it.
- `loxodrome.rules`, in [`loxodrome/`](loxodrome/README.md): rules in Python on that schema. `python/` has everything that the package needs from the crates, as one library.
- `digest/`: short names for a schema and a file, by which a rule says what it was built for.
- `compiler/`: makes a WebAssembly module from the same rule file.
- `rust/`: rules in Rust on the same schema.
- `typescript/`: rules in TypeScript on the same schema.
- `page/`: judges with such modules in a browser. It needs neither Python nor the compiler. `index.html` is the example, and `show.html` takes any schema, map and rules (`make show`).
- `host/`: judges with the same modules outside of a browser, in Rust, with limits on memory and steps. It needs neither of them either. See [large nightly runs on one machine](docs/large-maps.md) and the [sixty-rule benchmark](bench/full-size.md).
- `profile/`: says where a rule spends its time, by the names and lines that its author wrote: `make profile rule=FILE map=FILE`.
- [`contract.md`](contract.md): what a rule from any other language has to give, and what a host does with it.
- `example/`: a playground with one kind, one rule and one small map.

## What there is on a map

Start with [a surveyed slide in the park](docs/geometry.md) for a complete schema, map and rule.
Use format 3 for the schema layout, rules and measurements. See the [earlier layout 2 benchmarks](bench/lines/README.md) for the park verdicts and the 100,000-line comparison with main.

[`schema.toml`](example/playground/schema.toml) has a table for each kind of thing and for each property:

```toml
crs = "OGC:CRS84"

[kind.Swing]
about = "A frame with seats that hang from its beam."

[kind.Swing.geometry]
holds = "line"
required = true
about = "The beam, from post to post."

[kind.Swing.height]
holds = "Length"             # or text, number, whole number, yes or no, or a quantity of your own
unit = "m"                   # the one that people see. Every quantity needs it
may_be_none = true           # it can have none, which is an answer
about = "From the ground to the beam. None: it hangs from a tree."
```

- Without `may_be_none`, a value that is missing means that nobody knows it, and a rule that reads it gives no verdict.
- `choice = ["wood", "steel"]` in place of `holds`: one of these texts.
- `link = "Swing"` or `links = "Swing"`: one or several things of a kind. `at_least = 1` if none is not enough. `reverse = "swing"` below `links`: a link of the other kind from its other end, which the data does not have.
- Use current names in maps and profiles. When names change, update the data and rebuild the layout and modules together.
- `[quantity.Weight]` with `units = { g = 1, kg = 1000 }`: a quantity of your own. The smallest unit counts 1.
- There is no value for a day. Take a whole number that counts from a fixed day, and not 20261225: then two of them can be subtracted. A rule does not know today either, so a thing on the map has to say it.
- **What is measured again and again is two kinds**: the thing, and one for each time, with a link to the thing. With links only to the time before, nobody sees that the last one is missing.
- `limits_by = ["age_group"]` on top: a rule may have another limit for one age group. For an optional choice or link, `where = { age_group = false }` selects an explicit null.

`kinds.py` beside it is printed from it by `lox check`, so run that after a change. A page is built with the schema and the modules: `make page` after a change of either. Never change or commit `kinds.py`.

The loader refreshes a changed schema automatically when the bytes of
`kinds.py` still match its last generation recorded in `__pycache__`.
If they differ or that record is gone, it leaves the file alone.
This includes stale files generated before upgrading to this version.
Close editors and stop other writers before generation. Refresh needs
exclusive access and a writable file. Each refresh keeps the old file
in `__pycache__/kinds-*/original` until cache cleanup. Look there for
late saves before clearing the cache. This cannot coordinate other
writers or make the source and cache changes atomic across a crash.
Move the old file to a safe unused name outside the rules folder, run
`lox check <folder>` again and compare the two before discarding anything.

What rules ask again and again is a function beside them, as in [`words.py`](example/playground/words.py), [`words.rs`](example/playground/words.rs) and [`words.ts`](example/playground/words.ts).

## A map

[Data in, verdicts out](docs/in-and-out.md) follows a park survey through a nightly Python run, an inspection lookup and a comparison with the last run. See [which fixes can be proved](docs/results.md#when-a-finding-disappears).

In Python, [open a map from coordinates, Shapely or Arrow](docs/tables.md) with one table per kind. The same page shows how to save findings and gaps as GeoParquet.

All hosts take JSON rows of each kind, with the names and the units that you have.

```json
{
  "crs": "OGC:CRS84",
  "units": { "swing": { "height": "m" } },
  "swing": [
    { "id": "A", "geometry": [[20000000000, 10000000000], [20000022211, 10000000000]], "height": 2.5 },
    { "id": "B", "geometry": [[20000000000, 10000060000], [20000022211, 10000060000]], "height": null }
  ]
}
```

- Each position is longitude then latitude in integer billionths of a degree. At a pole longitude is zero.
  Use `position(lon_deg, lat_deg, meters(3), meters(4))` for a point 3 m east and 4 m north of a park landmark.
  Include `"crs":"OGC:CRS84"` on every map and edit.
- If a decimal half step matters, round it before writing the map and give a whole number in the smallest unit. The engine scales in binary floating point. It reads `500.5 um` as 501 µm but `0.5005 mm` as 500 µm.
- `null` says that there is none, if the schema allows it. What a row leaves out, nobody knows.
- **`"swing": []` says that there is no swing in the area supplied.** Without it nobody knows, and a rule that asks which swings lead to something has no verdict. If several kinds have that link, say it for each of them. Missing tables also leave gaps in searches. A missing outgoing list can make a reverse count uncertain anywhere on the map.
- An id is there once on the whole map, not once for each kind. It has 1 to 64 letters, digits or signs, and no spaces.
- A link is an id or a list of ids. An id missing from a globally complete set of destinations gives a schema finding on the source property. A read that needs the absent or rejected target gives a gap. A wrong-kind target rejects the source row. To check just one id in a known list, use `frame.links_to(Frame.posts, post)`. If `frame.knows(Frame.posts)` is true, `frame.written(Frame.posts)` counts every entry even when an end is absent. A supplied `[]` counts as zero. Both rows claiming the same id are rejected.
- An area closes from its last position to its first. Its size and what it holds follow the even-odd rule. Each crossing of the outline changes inside to outside or back again, in either direction. The border belongs to the area.
- **Keep each drawing within 20 km of its first position.** Something longer comes in pieces, each with a link to the whole and with how far along it begins.
- An edit replaces rows by id. `"removed": ["A"]` takes A away. An empty list marks the table as supplied and keeps its rows. In an edit, `"swing": null` withdraws the whole table. Omitting it leaves it unchanged. Each anonymous occurrence stays separate until a new id matches its usable drawing and other fields, you withdraw its table or you open a fresh map. See [anonymous edits](docs/wiki/Missing-values.md#anonymous-edits).

`lox-schema layout` prints the schema as JSON, for programs. The engine opens a map with that text and takes rows as above, so whoever has the engine needs no Python: see [`page/core.mjs`](page/core.mjs).

## Judge a window

Give [`covers.shell`](contract.md#map-coverage) alongside `crs` for a window cut from a larger map. Use the same longitude and latitude pairs as a drawing. Survey corners can be up to 600 km from the first corner. Each edge follows the shorter arc cut from WGS84 by a plane through both corners and Earth's center. Include every shape that touches the window. Use `covers.kinds` for a smaller or larger outline per table, or `"world"` for a complete table. Without `covers` the engine assumes global scope.

When a slide names a post beyond the survey, the written count still includes it. If the `post` table is absent, following the id gives `missing_table` about `post`. If supplied and windowed, it gives `outside_coverage`. If supplied and complete, even as `[]`, the same absence gives a `schema.missing_target` finding.

In [chute.bare](tests/park/rules/chute_bare.py), six surveyed marks without a post already break a limit of five. When `near_if_covered` reaches the survey edge, [return the count so far](docs/numbers.md#bounds-and-horizons). Five or fewer leave a gap about `post`.

A post half a meter inside the window needs more map for a two-meter search. The gap says `outside_coverage` and names the table. Even an interior post can carry a slide outside the window. If the host knows that every frame comes within 3 m of each post it names, give `"incoming_m": {"frame.posts": 3}` inside `covers` to allow interior counts. [Worked example and measurements](docs/coverage.md).

## Judge a map in pieces

A host with one snapshot can send work to several workers. Each job gets findings, a pass, or a reason for no verdict and the ids of any missing rows. A worker that lost the far end of a linked line cannot pass it. Rule files stay the same.

```python
from loxodrome.rules.pieces import Pieces

host = Pieces(layout_text, module_bytes)  # a list of compiled rules and measurements
cut = host.cut(map_text, [[0], [0]])
plan = cut["plan"]
replies = [host.work(piece, rows) for piece, rows in zip(plan["pieces"], cut["rows"])]
result = host.join(plan, replies)
```

For a gate drawn only by its posts, the host can pass `owners={"gate7": [1, 0]}` to `cut` to give its jobs to another piece. Other jobs follow their first drawn position or default to (0, 0) without one.

Keep the plan at the source. Each call of `work` can run elsewhere with the same modules and settings. Read `result["jobs"]` as well as `result["report"]`. Run whole when the native host's map-wide fuel limit matters. [Host calls in Rust, Python and TypeScript](docs/wiki/Hosts.md#checked-pieces) · [What is checked](contract.md#checked-pieces) · [When cutting pays](bench/pieces/README.md).

## Rules

Before writing a set of rules, see [what stays stable](docs/rule-stability.md)
and [how older sources fared](docs/rule-history.md).
For an old rule, [review the changes](docs/rule-changes.md).
Run `lox upgrade FOLDER` for a diff. Add `--write` to apply it.

For [a folder of Python rules](docs/many-rules.md), use
`lox check FOLDER`, `lox compile FOLDER --out DIR`, `lox try FOLDER`
or `lox judge FOLDER --map FILE --json`. Check `stopped` before using
a partial result.

A rule can measure once, [once for each neighbour](tests/park/rules/post_room.py), or give [a reason for no verdict](tests/park/rules/chute_grade.py). The engine compares each value against the applicable limits. [Below and Above](docs/numbers.md#when-equality-fails) fail at equality. A [band](docs/numbers.md#fail-between-two-values) checks one value against two ends together. An empty return with no measurements gives no comparison key.

By default a quantity rounds to the unit in its limit name. Use `AtMost("max_gap_mm", Length, exact=True)` to flag 1500.3 mm against 1500 mm. See [full readings and the map grid](docs/numbers.md#full-readings).

The [park rules](docs/results.md) show how to keep a missing height local to one crossing, give two faults on one pair different keys, compare a bound, count the entries in a list and report a symmetric pair just once. Each example has Python, TypeScript and Rust sources in [tests/park/rules](tests/park/rules). A finding with `bound` gives a lower or upper bound on the reported value.

Look up the version and digests by rule id in `builds`. Both `findings` and `gaps` have a `key` and an ordered list of `subjects`. A gap on a link names both ends when known. A finding names the limit and lists [other possible breaches](docs/numbers.md#when-the-flag-is-missing). Use `--record-passes` to keep each passing key in `passed`, including under `tried`. Read [the report guide](docs/results.md) and [how to write the rule](RULES.md#more-than-one-answer).

It may take only so many steps, so much memory and so much time, because more is mostly a mistake. One that has a reason to take more says so in [`budgets.toml`](tests/park/budgets.toml) beside the schema: how many times as much, and why.

Everything around the measuring is in the engine: which things are judged, which limit holds where, what a finding says, and whether the rule does what its examples expect. So it is the same for a rule that runs as Python and for a module from any language.

A rule is one file, in Python ([`swing_room.py`](example/playground/rules/swing_room.py)), in Rust ([`swing_room.rs`](example/playground/rules/swing_room.rs)) or in TypeScript ([`swing_room.ts`](example/playground/rules/swing_room.ts)). Here it stands in all three, which shows that they do the same. You need only one.

In Python it is one function with `@rule(…)` above it. The type of its parameter says what is judged, and its text what it measures:

```python
@rule(
    "swing.room",
    version=1,
    limit=AtLeast("min_room_mm", Length),
)
def swing_room(swing: Swing) -> Measured:
    """Seats of a swing hang far enough apart."""
    if swing.seats == 0:
        return Measured.nothing()
    return Measured(room(swing))
```

The code says what is measured. What is allowed, and how bad it is to break it, stands beside it in a TOML file of the same name, [`swing_room.toml`](example/playground/rules/swing_room.toml), which all three share:

```toml
severity = "error"
min_room_mm = 1200
range = [500, 3000]
why = "Two children who swing side by side do not touch"
except = [
  { where = { age_group = "toddlers" }, min_room_mm = 900 },
]
```

A rule on a link takes both ends, and `each=Slide.ladders` says which link. `EXAMPLES` below it is a list of small maps and what the rule says about them. A file has one rule.

A rule in Rust belongs to a crate like [`example/playground`](example/playground/Cargo.toml): `build.rs` prints the kinds of the schema, and `lib.rs` lists the rules. The crate is built twice, as a program that says what a rule is, and as its module. `rust` in the [`Makefile`](Makefile) has the three commands. A workspace of your own needs the profile `rule` of [`Cargo.toml`](Cargo.toml), or a whole number that no longer fits is a wrong verdict. Neither they nor what judges with the module need Python.

A rule in TypeScript is compiled as one in Python is, by the same compiler, for the part of the language that rules need: [`RULES.md`](RULES.md#where-the-languages-differ) has it. `make types` prints `kinds.ts` and checks the types; it also refuses `===` between two lengths, which is never true: write `a.equals(b)`. Building a module needs Node 22.15 or later, and nothing of Python. `script` in the [`Makefile`](Makefile) has the steps.

### Several numbers in one rule

A chute has a maximum platform height, a maximum exit height and a minimum
run worth checking. Put the extra values, reasons and ranges in `[numbers]`
in the same file. A reviewer can allow a higher exit when either flag is true
by putting this line above that table.

```toml
except = [{ any = [{ staffed = true }, { has_rail = true }], max_end_mm = 450 }]
```

The rule reads the minimum run. The engine compares both heights and names
the broken limit in a single finding. When a rule emits several measurements,
a reviewer can [compare every target again](docs/numbers.md#three-readings-from-one-post)
after a limit edit without repeating the search.

[Share a number across rules](docs/numbers.md#share-a-number) · [Three reviews](docs/limits.md) ·
[Write and test the rule in Python, Rust or TypeScript](docs/numbers.md).

### Limits for others, and rules on trial

Whoever runs the rules for somebody else writes a profile, one file for many rules. It lies on top of the files beside them and needs no build:

```toml
["swing.room"]
version = 1
min_room_mm = 1300
trial = true
why = "In winter they wear thick coats. First we want to see what it finds"
```

- **`range`** in the file of the rule says what others may set. Without it, nobody else may set the limit.
- **`version`** is that of the rule for which the number was chosen. The engine refuses a profile for another version.
- **`except`** works as beside the rule: another limit or severity by one of the `limits_by` of the schema, or `off = true`. A profile that would loosen an exception of the rule without naming it is refused, with what to write.
- **`trial = true`**, here or beside the rule: its findings stand in `tried` in the report, and count for nothing. A new rule begins so.
- **To try a new version beside the old one**, give it a file and an id of its own, `swing.room-next`, on trial.

```bash
target/debug/lox-judge --profile example/data/busy.toml page/schema.json example/data/playground.json page/swing_room.py.wasm
```

If a file such as `swing_room.py.toml` lies beside `swing_room.py.wasm`, it holds in place of what the module was built with. A page hands both over as texts: `new Rule(core, schema, bytes, [], { file, profile })`. If the profile does not fit, that throws: hand what it threw to `report(core, rules, profile, refused)`, which names it in `stopped`. All that these files can say is in [`contract.md`](contract.md#the-file-beside-a-rule-and-a-profile).

### When a rule runs

`when` in the file of the rule is the first time that makes sense for it. A page runs each rule at its time ([`page/when.mjs`](page/when.mjs)), and measures:

| `when` | Starts | All rules of this time together may take |
| --- | --- | --- |
| `instant`, also if it is left out | with each change | 16 ms |
| `debounced` | when nothing changed for 300 ms | 300 ms |
| `on demand` | when somebody asks | 30 s |
| `batch` | not in a page. `lox-judge` runs all rules | anything |

```js
const rounds = new Rounds(core, rules, { show });  // show() is called when debounced answers are there
rounds.changed();                                  // after each edit, with the new map open
rounds.ask();                                      // somebody wants to know the rest
rounds.report();                                   // as report(core, rules), with `rules` beside it
```

If the middle of five rounds is over that, the dearest rule goes to the next time. `rules` in the report says so, with what it took, and whether the answers of each rule are up to date, out of date, or not there. Show it: a thing without a finding is not clean if the rule has not seen it yet. After `rounds.opened()`, for another map, each rule starts at its own time again.

A rule that asks for more than the usual steps in [`budgets.toml`](tests/park/budgets.toml) gets them. A run that is in a hurry says how much it grants, and names in `stopped` what it left out: `lox-judge --budgets budgets.toml --grants 5`.

### What the engine measures

Use `post.place().distance_to(frame)` for a clearance and `a.distance_to(b)` for two whole drawings. TypeScript spells it `distanceTo`. In Rust add `?` when either argument is a drawing. A point inside an area is at distance zero. For clearance to the edge use `border_distance(area, place)` from `kinds`. Keep `frame.nearest(place)` for the pin. Measuring to that pin can change a verdict because it lies on a 0.1 mm grid.

A Python rule can join places from different drawings with
`line_through([a, b])` from `loxodrome.rules`. Use the line in this
judgement, including for a pin between the drawings. A missing height
stays unknown and a gap identifies the source drawing. See the
[walk outline and middle](docs/python/write.md#join-places).
TypeScript has `lineThrough` and Rust has `AnyLine::through`.

The files `kinds.py`, `kinds.ts` and `kinds.rs` have functions for every schema: `place_along` and `length_before` along a line, `direction_deg`, `line_direction_deg` and `turn_deg`, `left_of`, `border_distance`, `border_nearest`, `crossings` and `own_crossings`. [`schema/src/engine.toml`](schema/src/engine.toml) says what each gives. In Python:

```python
for place in crossings(chute, pit):  # where the chute comes over the border of the pit
    after = place_along(chute, length_before(chute, place) + meters(1))
```

`near(kind, to, within)` comes from `loxodrome.rules` itself. It finds everything of a kind that is so near to a place or a thing, the nearest first. The rule says how far it looks, and is stopped if it looks farther: whoever judges only a part of a map needs that much around it.

```python
@rule("post.clear", version=5, limit=AtLeast("min_room_mm", Length), reach=meters(2), horizon=meters(2))
def post_clear(post: Post) -> Measured:
    """A post stands apart from other posts and from what it does not carry."""
    place = post.place()
    # The post itself is there too.
    if len(near(Post, place, mm(300))) > 1:
        return Measured(mm(0)).at(place)
    # On a tie, near visits frames in id order. The first free frame gets the pin.
    for frame in near(Frame, post, meters(2)):
        if frame.links_to(Frame.posts, post):
            continue
        frame.name_in_finding()
        return Measured(post.distance_to(frame)).at(frame.nearest(place))
    return Measured.nothing()
```

An example is judged at several places on Earth and turned there. For a rule that compares with north, add `north_up=True` to it, `.north_up()` in Rust and `northUp(example(…))` in TypeScript.

### A value all along a line

A garden stream opens from a point. How much of its first 12 m is narrower than 850 mm? Take what there is if the stream is shorter. Leave out a meter at each end of that stretch, where the banks meet the garden walls.

```python
from loxodrome.rules import meters, mm, nearest_gap

water = nearest_gap(stream.left, stream.right).up_to(meters(12)).trim(meters(1))
share = water.share_below(mm(850))
```

Walk the left bank. At every place, `nearest_gap` measures to the closest place anywhere on the right bank, even around a bend. Only the walk gets shorter when you trim it. If the rule means halfway along one bank with halfway along the other, write `paired_gap` instead. It pairs equal fractions of the original lengths, turning the second bank to match the ends. [A detour can change a verdict](bench/along/design.md). Each bank can be one line or several in order, joined end to end, each drawn either way.

Keep `water` to find the pinch with `water.min()`. The reading has the distance `.value` and both places, `.at` and `.beside`. The engine finds the least and greatest even between drawn places. The share and `water.mean()` count length. Multiply the share by `water.length()` for the total length below the threshold across all narrow patches.

If all 12 m must be there, write `.first(meters(12))` in place of `.up_to(meters(12))`. A missing or empty stretch gives no verdict, `too_short`. Each new distance starts at the beginning of the current stretch. For example, `water.at(meters(2)).after` is 3 m from the original start.

For a calculation of your own, `for reading in water.readings():` visits both ends, the breaks including changes of nearest place, and interior minima. The gap can curve between readings. Use `.at(…)` to ask there. The values are computed in a local plane. Remeasuring the displayed places can differ on long edges. The same questions work on signed `height_above(a, b)` and on `heights(a)`, where `.rate_at(…)` gives slope and `.max_rate()` the steepest absolute slope.

See how to show the pinch in [Python](tests/park/rules/post_passage.py), [TypeScript](tests/park/rules/post_passage.ts) and [Rust](tests/park/rules/post_passage.rs). [How the engine measures](docs/wiki/Engine.md#values-along-a-line) covers corners, errors and cost.

### Measurements for all three

If rules in several languages need the same measurement, write it once, as a module that they call. The schema says what it takes and gives:

```toml
[measure.sand]
about = "How deep the sand is into which a chute leads. None if there is no sand."
takes = { chute = "Chute" }
gives = "Length"
may_be_none = true
```

A crate beside it has the function, here in [`tests/park/measures`](tests/park/measures/lib.rs). `lox-schema` prints a function `sand(chute)` with the same types for rules, and units that do not fit do not compile:

```rust
kinds::make!(sand);

pub fn sand(chute: Chute) -> Known<Option<Length>> {
  chute.into()?.depth()
}
```

A measurement can also give a line that is not on the map, such as several lines as one: `AnyLine::through(places)`. Rules measure on it as on any other line, but `near` does not look around it.

In the park, `strip_crossings(left, right)` (`stripCrossings` in TypeScript) makes a closed line and asks `own_crossings` about it. A join can cross a side even when the sides never meet. Draw both sides from the same end. An empty list means [one simple area](docs/wiki/Engine.md#does-a-strip-enclose-one-area). [`post.strip`](tests/park/rules/post_strip.py) takes the two frames in ID order, so renaming them can change which crossing it marks first.

`measures` in the [`Makefile`](Makefile) builds it into the folder `measures` beside the schema. A rule remembers the edition that it was built with, so after a change build the measurement first and then its rules. What a value is between the modules, and what "nobody knows" is, stands in [`contract.md`](contract.md#measurements-in-a-module-of-their-own). A rule in Python takes it from `kinds.py`, `from example.playground.kinds import sand`, and `loxodrome.rules` finds the module in that folder.

A host gets the module beside those of the rules: `lox-judge` as one more file, and a page as `new Measures(core, schema, bytes)`: `new Rule(core, schema, bytes, [measures])`.

A program of your own judges with [`host/`](host/src/lib.rs), or runs its command: it checks the examples of each rule, judges the map and prints the report. `make test-native` builds what it needs.

```bash
target/debug/lox-judge page/schema.json example/data/playground.json page/swing_room.py.wasm
```

**Exit codes for `lox-judge` and `lox judge`**, first match wins.

| Code | What happened |
| --- | --- |
| 2 | Usage or setup error. Read stderr. |
| 3 | Map refused. Read the fatal problem in the JSON report on stdout, even with `--text`. |
| 1 | A regular rule was set aside. Check `stopped`. Other rules can still have findings. |
| 4 | At least one regular finding. |
| 0 | No regular findings. Check `problems`, `gaps`, `not_in_data` and [`missing_tables`](docs/results.md) before claiming a pass. |

Trial results in `tried` never set the status. A source that fails to build counts
as an active stop even if its settings request a trial.
For scripts use `lox-judge` or `lox judge --json` directly.
The `make judge` recipe treats 4 as a successful build.

The engine adds each broken promise once to `findings` with a `schema.` rule,
`key`, `subjects`, `property`, `found`, `expected`, `severity` and `detail`.
A rejected row includes its one-based source `row`. A gap caused by the finding
names its key in `cause`. A usable plan can still be measured after a bad survey.
A refused map has one problem with `fatal: true`. It keeps the code and key, with nulls for unavailable fields. All verdict lists are empty. See the [park comparison](docs/bad-rows.md).

With `--cost` it also says how often each rule called each measurement, and what that took.

```bash
make judge use=example/playground   # any folder: its map and all of its rules, as lines. json=1 for the whole report
```

```bash
make show use=example/playground    # the same in a page of its own, with the map drawn, in target/show/
```

```bash
make bench       # open, judge and edit three invented maps in the native host and in Node
```

```bash
make check       # the rule on its examples, and the small map
```

```bash
make quick       # Rust formatting and Ruff, without building the Python extension
make lint test   # lint, types, documentation and the Rust and Python tests
```

```bash
make test-wasm   # what a page loads, in Node
```

```bash
make test-native # the same modules outside of a browser
```

Compare [generated rules](tests/random_rules/README.md) across Python, TypeScript and Rust with `make test-random-rules`. This also runs in `make test-native`.

```bash
make test-page   # drags a swing in Chromium and compares with Python
```

# Flat maps

**Planned, not built.** Schemas and maps with a flat frame are refused today.
This page holds the design, the order of work and what to review.

Some surveys only agree with themselves. A mower measures posts from where
it stands. A shed has a floor plan and no known corner on Earth. Giving
either a made-up longitude puts false places in the report. It also moves
each point to a grid of about 0.1 mm that the survey never had.

## What it should do

The schema names the frame and the size of one count.

```toml
crs = { flat = "mower", resolution = "1 mm" }
```

The map names the same frame and says which origin it was measured from.
Positions are `[x, y]` in whole counts of the resolution.

```json
{"crs": {"flat": "mower", "origin": "round-42/001715"}, "post": [{"id": "A", "geometry": [1500, 0]}]}
```

| Question | Answer |
| --- | --- |
| Which rules run on which map? | One schema per frame, one frame and one origin per map. The schema digest already ties a rule to its schema, including `crs`. A map with another frame is refused with exit 3. It never gives an empty list of findings. |
| Why an origin? | Two rounds of the mower share the name `mower` and no position. Edits and pieces must repeat the origin of their map. Reports and kept runs record it. |
| What may the resolution be? | A whole number of micrometres, at least one. An inch is 25,400. A sixteenth of an inch is 1587.5 and is refused. The layout stores that number, so `1 mm` and `1000 um` give one digest. |
| What about heights? | They keep the unit and datum of their own column. The resolution covers x and y only. |
| Where is it measured? | On the 1 µm plane the engine already uses. Counts convert exactly. Crossings, nearest points and other new places round to 1 µm, whatever the resolution. |
| Which way is north? | Nowhere. y lies 90° to the left of x. Turns along one line and sides work. `direction_deg` and `line_direction_deg` are refused, so `angle_between` has no bearings from the map. For an [opening at B](geometry.md#turns-at-corners) take `turns(line_through([a, b, c]))`. It is 180° minus the size of the turn. |
| How far does it reach? | Coordinates stay within ±500 km. The map stores micrometres, not counts, and five bytes hold about ±549.755 km of them at any resolution. A feature stays within 20 km of its first point and a search reaches 20 km, as now. A corner of a [coverage shell](coverage.md) stays within 600 km of the first one. The full square is 1,414 km across, so one shell cannot cover it. |
| How does it meet other maps? | It does not. A loader brings data into one frame first and uses the rules of that frame. The engine transforms nothing. |

Resolution is the step of the numbers, not the accuracy of the survey. A
survey good to 2 cm still needs that room in its limits.

### Tolerances

Three allowances assume the grid of longitude and latitude. Three more do not.
All of them stand in [`Space`](../engine/src/space.rs). The links lead to
where each is used.

| Allowance | Now | On a flat map |
| --- | --- | --- |
| [A line that runs back on itself](../engine/src/meet.rs) (`retrace_um`) | 100 µm | follows the resolution |
| [Nearly tied places](../engine/src/measure.rs) (`pin_tie_um`) | 320 µm | follows the resolution |
| [A pin beside its line](../engine/src/session/geometry.rs) (`grid_um`) | 200 µm | follows the 1 µm grid |
| [A length that ends at a drawn point](../engine/src/geometry.rs) (`ROUNDING_UM`) | 1 µm | stays |
| [A pin that an example expects](../engine/src/example.rs) (`NEAR_UM`) | 2 mm | stays, because examples are drawn in micrometres |
| [Room for the curve of the Earth](../engine/src/nearby.rs) (`CURVATURE`) | grows with the distance | not needed, and harmless because it only adds candidates |

E1 derives the first three from how far rounding can move a vertex and tests
each at that distance. The first can change a verdict.

### What is settled

The owner agreed to these. The target is 0.3.0, and nothing of flat maps goes
into main before v0.2.0.

1. `crs` is spelled as above, with `resolution` as text with a unit.
2. There is no default resolution. Leaving it out is an error.
3. A flat frame has no bearings and no declared north. The cost: a rule cannot
   compare a line with a fixed direction, and one that takes the angle between
   two lines from `direction_deg` has to join their places into one path first.
   `bearing()` stays allowed on a recorded number, because it reads no map.
4. `origin` is required, with the characters allowed in an id.
5. A finding on a flat map gives `at` as `x_um` and `y_um`. `lon_ndeg` and
   `lat_ndeg` never hold anything but nanodegrees.

## Order of work

Each row is one pull request. Start it when everything under "After" has
merged. Some rows edit the same file. The notes give their order.

#112 and the branch `next/heights` edit the schema reader, `rule.rs`, the
Python rule library and `contract.md`. P3, E5 and E7 start when both are on
main. P1 can start earlier. It meets them in `rule.rs` and
`python/src/lib.rs`, on other lines.

Paths that start with `rules/` or `ext/` are in `loxodrome/src/loxodrome/`.

### Stage 1: make room

No change to any answer. These touch the busy files once, so that later
work moves less of them.

| | Title | After | Files |
| --- | --- | --- | --- |
| P1 | Keep the shape of the Earth in one module | | new `engine/src/space.rs`, then `frame`, `grid`, `measure`, `geometry`, `along`, `made`, `meet`, `nearby`, `rule`, `map`, `map/window/outline`, `session`, `session/geometry`, `judge/explain/distance`, `example`, `fuzz`, `fuzz/scenarios` in `engine/src/`, `profile/src/explain.rs`, `profile/src/measure.rs`, `python/src/lib.rs` |
| P2 | Write every pin in one place | P1, #108 | new `engine/src/pin.rs`, then `judge`, `judge/explain/reads`, `map` (`diagnostic_pin`), `map/lines`, `map/omitted`, `map/snapshot`, `rows/named` in `engine/src/`, `profile/src/explain.rs` |
| P3 | Read a flat frame in the schema | #112, `next/heights` | `schema/src/layout.rs`, `schema/src/tables.rs`, `schema/tests/park_lines.rs`, `engine/src/schema.rs`, a test in `digest/src/lib.rs`, `schema/src/lib.rs`, `host/src/judging.rs`, `rules/describe.py`, `rules/schema_change.py`, `rules/command.py`, `rules/unwritten.py`, `schema/src/rows.rs`, `cli/src/rows.rs`, `python/src/lib.rs`, the test opening below |
| P4 | Name the numbers of `GridPosition` for any plane, because `lon_ndeg` and `lat_ndeg` hold micrometres on a flat one | P2 | `engine/src/grid.rs` and the 183 lines that name them, in `engine/src/`, `profile/src/set/count.rs`, `python/src/lib.rs` and tests |

- **P1** gives the map a `Space` with one variant, WGS84. It checks
  coordinates, places them, makes the local plane, divides a segment and
  holds the tolerances. The name `Ground` is taken by the rule
  libraries. #108 also adds a few lines to `map.rs`, so merge that first
  if it is ready.
- **P2** follows P1 because both edit `map.rs` and `profile/src/explain.rs`.
  `engine/src/pin.rs` names the two numbers of a pin, and every function there
  takes the space. A place and a map know theirs. The reader of rows knows
  none, so a failed height keeps its vertex until the map writes the pin.
- Hosts that keep the order of fields show two orders today: longitude first in
  the pin of a failed height, in the border of a survey and in some places of
  an explanation, latitude first elsewhere. P2 keeps both.
- P2 found these outside its files. They still name the numbers of a pin
  themselves, or read them.
  - E3: `engine/src/session.rs:994` writes the key inside a segment.
    `host/src/judging.rs:459` would call a flat pin "place unknown".
  - E3: `pin::from_row` keeps the numbers as the row has them. On a flat map
    those are counts and not micrometres. It writes the pin of a failed height
    and the border of a survey.
  - E3: `page/index.d.mts:10` declares the two numbers. `rules/measure.py:61`
    prints a place from them, and `position()` at `:84` returns them for CRS84
    only.
  - E2: `engine/src/map.rs:899` and `:902` list refused positions in `found`,
    the first with longitude first and the second with latitude first.
  - E4: `engine/src/example.rs:612` can ask `pin::read`.
  - T1: `rules/explain/text.py`, `rules/report/data.py` and
    `rules/report/plan.js` read `lon_ndeg`. T3: `rules/fuzz/compare.py` refuses
    a pin without it, and `rules/fuzz/example.py` reads and writes it.
  - T2: `ext/_arrow.py:426` and `:451` name columns after them, and `:522`
    makes a point of them. T6: `page/show.mjs:83`, `:87` and `:93` read them.
    E6 puts a guard before both until then.
- **P3** makes `crs` a type in the layout. The text `OGC:CRS84` keeps its
  JSON and its digest. A flat frame stores its resolution as whole
  micrometres. The engine still refuses to open a flat schema. This refusal
  is the gate that E7 lifts.
- P3 also makes `lox describe` and `lox types` refuse a flat schema. They read
  it without the engine and would call it CRS84. T6 lifts this.
- `lox schema-change` refuses a flat schema on either side. It reads both
  without the engine and would say "No loader changes" from CRS84 to a flat
  frame. T6 lifts this and compares the frame and the resolution.
- `lox` and `lox-rs` share this refusal, `refuse_flat` in
  `schema/src/rows.rs`. In `lox-rs` `schema-change` calls it as well, while
  `explain`, `find` and `report` ask the engine about the schema. A command that
  `lox-rs` gets later needs this check too if it reads a layout without the
  engine and speaks of positions or compares schemas. It also needs a flat case
  in `tests/test_rust_command.py`.
- P3 sets two limits that the owner decides on when he merges. A resolution is
  at most 20 km, as far as a drawing may reach. The name of a frame has 1 to 64
  ASCII letters, digits, dots, `_` or `-` and starts with a letter or digit, so
  `OGC:CRS84` is no name. Both can be widened later without breaking a schema.
- **The test opening** is a Cargo feature of the engine, `flat-maps`, off by
  default. The host, the profiler and the Python extension pass it on in
  their `Cargo.toml`. The page has none. The `Makefile` builds its engine,
  as it does `page/pieces.wasm` with `--features pieces`, so the feature goes
  there. One target in the `Makefile` and one job in
  `.github/workflows/ci.yml` build with it and run the flat tests. No release
  build has it: `tests/closed.mjs` and `.github/scripts/wheel.py` ask the
  ordinary builds. Without it E3 to E6 cannot test a host or a tool, because
  `cfg(test)` ends at the engine crate. E7 removes the feature and these two
  checks.

### Stage 2: judge a flat map

| | Title | After | Files |
| --- | --- | --- | --- |
| E1 | Measure on a flat plane | P1, P3 | `engine/src/space.rs`, `engine/src/frame.rs` and new tests |
| E2 | Read the frame and origin of a map | P2, P4, E1 | `engine/src/rows.rs`, `rows/named`, `rows/advice`, `rows/packed`, `rows/refusal`, `rows/snapshot`, `map`, `host/src/diagnostics.rs`, and `tests/geometry.mjs` and `tests/test_geometry.py`, which expect today's message |
| E3 | Give flat pins, keys and the origin in a report | E2 | `engine/src/pin.rs`, `engine/src/judge.rs`, `engine/src/session.rs`, `host/src/lib.rs`, `host/src/judging.rs`, `host/src/trying.rs`, `page/rules.mjs`, `page/index.d.mts`, `rules/run.py`, `rules/measure.py` |
| E4 | Try the examples of a rule on a flat plane | E3 | `engine/src/example.rs` |
| E5 | Refuse bearings in a flat frame | E3, #112, `next/heights` | `engine/src/session/geometry.rs`, `engine/src/measures.rs`, `engine/src/rule.rs`, `host/src/lib.rs`, `page/rules.mjs`, `rules/rule.py`, `rules/run.py`, `rules/find/uses.py`, `rules/find/measurements.py`, the message in `compiler/` |
| E6 | Refuse flat maps where a tool cannot read them yet | E2 | `engine/src/fuzz.rs`, `engine/src/map/window.rs`, `engine/src/map/snapshot.rs`, `engine/src/judge/pieces.rs`, `profile/src/explain.rs`, `profile/src/measure.rs`, `python/src/columns.rs`, `ext/_arrow.py`, `rules/report/data.py`, `page/show.mjs` |
| E1 lengths | Keep flat lengths the same at every origin | E1 | `engine/src/space.rs`, `map/flat_tests.rs`, `map.rs`, `map/lines.rs`, `measure.rs`, `geometry.rs`, `along.rs` |
| E7 | Judge flat maps | E1 to E6, E1 lengths | the gate in `engine/src/schema.rs`, the test opening, new `tests/mower/`, `Makefile`, `contract.md`, `docs/geometry.md`, `docs/results.md`, `docs/rule-stability.md` |

- **E1** adds the second variant of `Space`. A flat point is `[x, y, 0]` in
  metres for the search tree.
- **E1 lengths** subtracts whole micrometres before taking the root and
  adds the lengths in micrometres. A mower lane of exactly 20 km meets
  a limit of at most 20 km wherever the mower started. On Earth the
  engine still adds chords in metres before converting the sum.
- E1 must not take the 200 µm of `grid_um` for a bound on longitude and
  latitude. A place on a long edge stands on the curve and not on the chord. A
  reader found one 421 µm beside its projected segment. On edges of 20 km a
  sweep found 121 µm with the plane at one end, and 25 mm with the plane
  20 km away. A flat plane has no such curve, so there rounding is all.
- `meet_itself` (`engine/src/meet.rs:168`) takes the WGS84 allowance and is
  told no space. The engine asks `meet_itself_within`. Only tests and other
  crates call the short form.
- **E2** also closes a hole in test builds. With `flat-maps` on, the reader still
  takes a CRS84 map for a flat schema. E2 refuses it with exit 3.
- **E2** converts counts to micrometres and stores those. A packed map has no
  room for an origin, so `rows/packed` refuses a flat schema until T5.
- **E3** also changes the key of a finding inside a segment. `#i:lon:lat`
  holds nanodegrees today, and [the contract](../contract.md) promises that.
  A flat key gives micrometres. E7 writes both forms into the contract.
- E3 gives Python's `Place` a flat text form too. The Python function
  `position()` takes degrees and stays for CRS84 only. Its text says so.
- **E4** needs the origin from E2 to open an example and the pins from E3 to
  compare one. It draws at several origins and at quarter turns.
- E4 places an example on the 1 µm plane and not on the counts of the map.
  Otherwise `draw()` in metres falls between two counts of most schemas in
  inches. The tolerances still follow the resolution of the schema. Otherwise
  `lox check` could pass a rule that `lox judge` answers differently.
  `north_up` follows point 3.
- E4 also hands a space to `engine/src/example.rs:341` and to `drawn_at` in
  `engine/src/measure.rs:97`, which say WGS84 themselves.
  `engine/src/example.rs:612` reads a pin back in billionths of a degree.
- **E5** cannot rely on `reads`. An interpreted rule records it only for pair
  searches and a measurement module never does. In `tests/park`, `slide_total`
  calls `leaning`, and only the module of `leaning` imports `direction_deg`.
- So E5 refuses twice. Opening a rule or a measurement module reads its real
  imports, for which `imports` in `digest/src/module.rs` exists. The two words
  also stop the rule on a flat map, which covers interpreted rules. It never
  becomes a gap or a pass.
- E5 also keeps `lox find` from offering bearings for a flat schema.
- **E6** follows E2, because the reader refuses every flat map until then.
  It comes before the gate opens, so no tool can show a flat count as a
  longitude. Each guard says which tool cannot read flat maps yet. The
  author looks for tools that this list misses.
- **E7** is the first change that a user can see. Its test folder has the
  same rules in Python, TypeScript and Rust and compares the hosts. It also
  tries another frame, another origin in an edit, and a CRS84 map.

### Stage 3: the tools

All start after E7. Each lane removes its own guard from E6 and updates its
own page. No lane edits `contract.md`, `README.md` or `AGENTS.md`. If one
needs to, it says so in its pull request and that text goes into Z.

| | Title | After | Files | Page |
| --- | --- | --- | --- | --- |
| T1 | Explain, draw and profile flat findings | T5 | `engine/src/judge/explain.rs`, `engine/src/judge/explain/`, `profile/src/explain.rs`, `profile/src/measure.rs`, `profile/src/set.rs` (line 289 opens an empty map with a literal CRS84), `rules/explain/`, `rules/report/` | `docs/explain.md`, `docs/report-file.md` |
| T2 | Open flat tables | | `ext/`, `python/src/columns.rs`, `load_tables` and `open_tables` in `python/src/lib.rs`, `rules/run.py` | `docs/tables.md` |
| T3 | Fuzz rules on flat maps | T5 | `engine/src/fuzz.rs`, `engine/src/fuzz/`, `host/src/fuzz.rs`, `rules/fuzz/`, `fuzz_xy` in `python/src/lib.rs` | `docs/fuzz.md` |
| T4 | Window and cut flat maps | | `engine/src/map/window.rs`, `engine/src/map/window/`, `engine/src/judge/pieces.rs`, `engine/src/judge/pieces/replies.rs`, `host/src/pieces.rs`, `page/pieces.mjs`, `rules/pieces.py` | `docs/coverage.md`, `docs/large-maps.md` |
| T5 | Keep and pack flat maps | T2 | `engine/src/map/snapshot.rs`, `engine/src/rows/packed.rs`, `host/src/keep.rs`, `host/src/keep/`, `Kept` in `python/src/lib.rs`, `rules/keep.py`, `bench/full_size/packed.py` | `docs/keep.md`, the packed part of `docs/tables.md` |
| T6 | Show flat maps in the page | | `page/show.mjs`, `rules/describe.py`, `rules/schema_change.py`, `schema/src/rows.rs`, `lox json-schema` in `schema/src/json_schema.rs`, `cli/`, `refuse_flat` in `python/src/lib.rs` | `page/README.md`, `docs/schema-change.md`, `docs/json-schema.md` |

- T2, T5 and T3 edit `python/src/lib.rs` and merge in that order. T5 also
  edits `docs/tables.md` after T2. T6 only removes a function from
  `python/src/lib.rs` and can merge at any time.
- **T1** explains kept runs from the snapshot that T5 changes. `lox profile`
  never asks `pin.rs`. Its `at` comes from `Space::degrees`
  (`profile/src/measure.rs:430`).
- **T4** cuts the original map and keeps its header, so each piece already
  carries the origin. Joining already refuses a reply from another origin,
  because the run stamp digests the whole map. T4 tests that and puts the
  origin into the joined report.
- T4 and T5 both read omitted rows, T4 in a piece and T5 in a kept map.
  `engine/src/map/omitted.rs:67` checks their coordinates through
  `check_grid` (`engine/src/map.rs:1554`) while it reads them, before there is
  a map to ask, so it says WGS84. Whichever comes first moves the check behind
  the header.
- **T5** has two formats without room for an origin. The snapshot refuses
  unknown fields and a packed map starts with only the schema digest. Old
  CRS84 files must still open.
- **T3** hands a space to `engine/src/fuzz.rs:792`,
  `engine/src/fuzz/scenarios.rs:294` and `fuzz_xy`
  (`python/src/lib.rs:767`). They draw on WGS84 today.
- **T2** writes no longitude, latitude or CRS84 label for a flat finding.

### Stage 4: tell a new reader

**Z. Say how to judge a flat map.** After T1 to T6. `README.md`, `AGENTS.md`,
`contract.md` with the text that the lanes collected, `skills/`, the wiki
pages on the engine, exact positions and hosts, and this page, which then
describes what there is.

### Left for later

- **Features longer than 20 km.** The limit bounds the error of a plane on a
  curved Earth, so a flat map does not need it. Lifting it needs proof that
  the integer products in `engine/src/meet.rs` and
  `engine/src/along/nearest.rs` cannot overflow.
- **Several frames in one map,** transforms, units finer than 1 µm and a
  declared north.

### A nearest end to check before E7

From (0, 0) on a flat map, take the nearest place on a shed wall through
(N, 1), (N + 1, 1), (N, 0), with N = 67,108,864 µm. The squared distances
to the two ends are N² + 1 and N². Both roots round to N, so the first
end wins and the length before it is zero. Only the display pin may
prefer that end. The measurement should give the last end and 1 + √2 µm.

Both the short scan and the cached search must agree even when the cache
starts at a later edge. Comparing squares just for two ends leaves the
order ambiguous when a third distance rounds to N at an interior foot.
Its squared distance is a fraction. Keep drawing order for true ties.

The search rounds each square on its own, so it can also read a whole
distance a little too long. From (0, 0) to (643,877,520, 6,468,343,342) it
gives 6,500,311,058.000001 µm and a limit of 6,500,311,058 µm misses it.
Lengths take the exact sum. The Earth shares this search, so a mend has to
leave its answers alone. **E7 waits for both,** with a test of each.

### Older faults in `Space::offset`

Both were there before P1, which changes no answer. They need a change of
their own.

- **Hosts can disagree at 20 km.** `drawn_at(0, 0, 0, [2431, 19851.706198712494])`
  gives a place natively and none in WebAssembly. `hypot` differs there in its
  last bit, and the limit is compared without room.
- **Longitude 180 stays 180.** An offset from longitude 180 that is zero, or too
  small for one step of the grid, gives +180°, which `check` refuses.
  Everything larger is wrapped.

## Reviews

Every pull request needs a reader who did not write it. Give them this page
and the diff, without the author's conclusions.

| Always ask | How to find out |
| --- | --- |
| Can a flat map pass a rule that did not run? | Try a wrong frame, a wrong origin, no resolution and a missing table. |
| Did an answer on a CRS84 map change? | Compare whole reports before and after. In P1 and P2 every byte stays. |
| Do all hosts still agree? | `make test-native` |
| Do old modules, layouts and kept runs still open? | `make test-frozen` and the digest tests |
| Can a flat count be read as a longitude? | Search the output for `lon_ndeg`, `lat_ndeg` and `CRS84`. |

| Pull request | Look hardest at | Second reader |
| --- | --- | --- |
| P1 | Speed (`make bench`), and calls that still go around `Space` | geometry |
| P3 | The spelling, which is hard to change later. That no release build opens the gate | the owner |
| E1 | Factors of the tolerances, a coarse grid, the ±500 km edge where five bytes would wrap | geometry |
| E2 | Every reader in `engine/src/rows/` gives the same refusal, also for an edit | |
| E5 | An interpreted rule, a compiled one and a measurement that a rule calls | |
| E7 | Everything above on the merged result, before the gate opens | the owner |
| T4 | A lost row or a mixed origin in a joined report | pieces |
| T5 | Old files, and a file whose origin is missing | |

The owner reviews P3, E2, E3 and E7, because they set what others will write
and read.

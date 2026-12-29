# Rust reference review

## What the checks cover

The initial checkout had 1,757 lines starting with `pub ` after
indentation. The fetched main at `15904d5` had 1,834. A text search
includes examples and code inside private modules. It also misses
generated items. Neither checkout enabled `missing_docs`. The old
`make lint` ran Clippy without building the reference.

I counted the local items in rustdoc's all-feature library index before
and after the change. This counts the crate root, modules, types, named
fields, variants, constants, macros, functions, trait members and inherent
methods with source locations. It excludes imports, implementations and
copies of trait methods. A missing body means rustdoc had no text on
that item. A body alone says nothing about accuracy.

| Library | Items | Missing before | Missing now | Doctests |
| --- | ---: | ---: | ---: | ---: |
| loxodrome-rules | 216 | 45 | 0 | 15 |
| loxodrome-rs | 242 | 51 | 11 | 17 |
| loxodrome-engine | 471 | 130 | 0 | 12 |
| loxodrome-host | 125 | 9 | 0 | 9 |
| loxodrome-compiler | 18 | 5 | 0 | 2 |
| loxodrome-digest | 27 | 10 | 0 | 4 |
| loxodrome-profile | 31 | 0 | 0 | 3 |
| loxodrome-schema | 63 | 17 | 0 | 4 |
| loxodrome-python | 1 | 0 | 0 | shared |
| **Nine libraries** | **1,194** | **267** | **11** | **66** |
| park | 274 | 125 | 122 | 1 |
| park-measures | 154 | 37 | 26 | 1 |
| playground | 32 | 6 | 5 | 1 |
| survey | 29 | 7 | 6 | 1 |

* PyO3 generates 11 exception classes. Its documentation argument
  changes the Python classes at runtime. Their conditions are on
  [the bindings page](../loxodrome-rs/src/python.rs) instead.
* The four fixtures have 489 entries. Of the 159 without individual
  text, 54 come from generated kinds. The other 105 are the declaration,
  judge and cases of 35 rules. The registry macro stamps the exact text
  of each source file into the module. See [park](../tests/park/rules.md),
  [playground](../example/playground/lib.rs) and
  [survey](../tests/survey/lib.rs) for those contracts.
* The original four fence lines enclosed one JSON block and a single
  compile-fail test. Rustdoc now shows 76 blocks, including two JSON
  blocks, three TOML blocks and one shared Rust example printed twice.
  Of the 70 tests, 65 run. Four compile without running
  because they need WebAssembly imports. The host still tests a required
  compiler error. None are ignored. Cargo skips the Python `cdylib`.
  The engine runs [the same example](../engine/src/grid-to-point.md).
* Before the changes a diagnostic build with `-W missing_docs` reported
  429 warnings for missing docs, 11 private links, three unresolved
  links and one bare URL across the workspace. The compiler and index
  count generated and nested items differently. All 13 libraries now
  deny missing docs and the three requested rustdoc lints. The same
  diagnostic build reports no warnings.

## Cost in the checks

The rules job already runs `make lint test test-native`. Both `lint`
and `test` depend on `check-docs`, so that invocation builds the pages
and runs doctests once. The remaining Cargo test step uses `--tests`
to avoid a second doctest run. Rustdoc checks links within each crate.

Build the libraries before the fixtures. Otherwise rustdoc can copy the
text of a trait method into a generated kind before its links exist.
For example, `park::kinds::Chute` lost the link to `Place::distance_to`
when both crates built at once. Cargo reuses the libraries on the
second pass.
[The local page check](../.github/scripts/rustdoc.py) also catches a
cross-crate reference left as a literal Rust path in the HTML.

On this four-core Linux workspace, medians of three offline runs with
dependencies built gave these wall times for the 68 tests at `7a11edf`.
The two later tests for comparison units and module revisions are
outside this estimate.
A clean runner can spend additional time compiling optional features.

| Work | Time | Added to the combined check |
| --- | ---: | ---: |
| Previous doctest step on `1838b09` | 1.09 s | — |
| `make check-docs` with current pages | 5.05 s | 3.96 s |
| Same check with pages rebuilt | 6.45 s | 5.36 s |

The baseline used `cargo test --locked --doc --features loxodrome-host/replay`.
For the last row a fresh unused `--cfg` in `RUSTDOCFLAGS` forced rustdoc
to rebuild every page without rebuilding dependencies. Running lint
alone adds the full check time.

## What to compare after a change

Run `make test-native` on both revisions with the same input maps,
pinned toolchain and absolute checkout and target paths. Save the
first set of outputs elsewhere and compare each pair with `cmp`.
The measurements module embeds the generated file path. Moving it
can also change the digest in a rule that calls a measurement.

All 39 ordinary modules matched the baseline at `fda3eb2`.

* `page/engine.wasm` and `page/pieces.wasm`
* `tests/park/measures/park-measures.wasm`
* `page/swing_room.rs.wasm` and the 33 park and two survey rules
  under `target/*.rs.wasm`

Rust embeds some panic locations even in stripped modules. The longer
comments on those paths use `include_str!` to keep the source positions
stable. Profile builds intentionally carry source locations. This
comparison covers the ordinary modules loaded by the hosts.

One [profile check](../tests/profile.mjs) varied between runs. It
expects the three slowest calls for `post_near.py` all to use the
9,000-position slide. On the first run a 40-position slide took
3.175 µs and placed third. The check failed twice and then passed
without edits. In the passing run the third long-slide call took
2.634 µs. Use the step and position counts as well as the ranking
when investigating this test.

## Checking rule bytes and reports after the input fixes

I used the pinned toolchain on `e55fac8` and `18c7478`. After
`make test-native`, I saved these files under the same relative paths
and ran `cmp` on each pair. All 108 matched. This covers 34 Python,
36 Rust and 37 TypeScript rule modules, plus the park measurements.
The engine and pieces modules contain the changed host interface and
are outside this comparison.

```sh
find page target tests/park/measures -maxdepth 1 -type f \
  \( -name '*.rs.wasm' -o -name '*.py.wasm' -o -name '*.ts.wasm' \
     -o -name 'park-measures.wasm' \) | LC_ALL=C sort | xargs sha256sum | sha256sum
# 3955595bcf244b8e45b3af3cbbfac031eb3b911881b2b0d5478567ffcdad91d2
```

I saved `target/debug/lox-judge` standard output unchanged, including
whitespace, and compared all 39 pairs byte for byte. Each language
gave the same bytes as its own earlier build.

* Run `swing_room` on `example/data/playground.json` with `page/schema.json`.
  Use the default report, `--profile example/data/busy.toml`, `--text`
  and `--record-passes` separately.
* Use `target/park.json` with the park maps `rides`, `strip`, `chutes`,
  `empty`, `single`, `three`, `say-more`, `tethers` and `results`.
  The last also checks a schema finding. Supply these modules from
  `target` in order, then the park measurements. Use one language
  throughout each run.

```text
net_tested post_near chute_steep post_clear pit_size chute_ends
post_passage post_load chute_turns post_strip chute_drops slide_total
```

The six rule modules and all three `target/bench/*.report.json` files
from `make bench` also matched byte for byte. Each file has the report,
the result of the edit and the new report. The complete window reports
in `make test-native` gave the same SHA-256 on both builds,
`d3a277c590329c8940e9d1c5ef2cd1655581e86507214eb39e97d52c3a19834a`.

### Time on the same maps

I used seed 42 on Linux x86-64 with Node 24.22.3. Converting every
unsigned difference to floating point slowed down nearest-edge searches.
The engine now tries checked signed subtraction first. It also skips a
distance calculation when both ends of an edge lie beyond the same side
of the search square. An edge crossing the square can still win a tie.

The two standard runs were hours apart. For example, judging the
large map took 90 ms then 120 ms natively and 145 ms then 164 ms in
WebAssembly. Short batches also varied, especially on the smallest
map. I checked the timing again with both saved builds on the same
machine, verifying that the binaries matched the final builds.

I alternated native executables every nine runs, discarding
the first three in each batch. I alternated WebAssembly engines on each
map after eight warmups per engine. I repeated both checks with the
starting order reversed. Every run also checked the answers.

I added the times for opening, judging and editing within each run.
The table gives the median total and median absolute deviation in ms.

| Host | Things | Samples per revision | Main | Branch |
| --- | ---: | ---: | ---: | ---: |
| Native | 96 | 96 | 3.43 ± 0.88 | 2.96 ± 0.48 |
| Native | 768 | 96 | 23.01 ± 3.11 | 21.97 ± 2.38 |
| Native | 6,144 | 96 | 191.50 ± 17.02 | 187.62 ± 21.85 |
| WebAssembly | 96 | 256 | 4.68 ± 0.78 | 4.56 ± 0.74 |
| WebAssembly | 768 | 256 | 26.62 ± 2.90 | 25.56 ± 2.94 |
| WebAssembly | 6,144 | 96 | 224.00 ± 23.60 | 200.08 ± 19.75 |

All six median totals were lower in these pairs. Some individual
stages took slightly longer, within the observed variation. The
measurements cannot rule out small regressions.

## Which reading decides a limit?

**Default.** Send the reading in base units. The engine divides
by the limit's unit factor and rounds halves away from zero before
comparing. For a 1 mm maximum, 1,499 µm passes and 1,500 µm fails.
The [gate doctest](../engine/src/docs/judge-judge_measured.md) checks
both return codes and the reported 2 mm.

**Opt in per limit.** Use `AtMost::<Length>("max_gap_mm").exact()`
to compare the full reading with no automatic allowance. At the
same maximum, 1,000 µm passes and both larger readings fail.
An exact comparison still inherits survey and calculation errors.
See [the comparison choices](exact-limits.md).

## Which callers could reach the input errors?

These checks used the park at `e55fac8` and the same inputs after the
fixes. Python names here refer to `loxodrome.rules.core`. Run the
[Python checks](../tests/test_results.py) and the
[command checks](../tests/test_commands.py) with `uv run --locked pytest`.

* **Vertices.** Draw two single points in one batch. In Rust, index 1
  of the first point read the next point with `Map::position` and
  panicked with `Place::drawn`. Both now return a `Result`. Python's
  `place_on` already returned −1 for that index. A slide naming itself
  as a post exposed a different error to both languages. After the
  link check, `ecef` and `position_count` still counted the rejected
  slide. They now give an empty slice and zero. The command has no
  vertex argument. It reports the link error and keeps its original pin.
* **Declarations.** Give `[]` to `settings::fill`, `fill_settings` or
  `fill_for_compiler`, or use that file with `lox-schema fill`. All
  reached the panic. Python now raises `ValueError` and the command
  names the file and exits with 2. A WebAssembly header and a `rule`
  section containing `?` reached `says` and Python's `rule_section`.
  Both now reject it. The judge already stopped that module. Loading
  against a schema still checks the imports and signatures.
* **Starting tables.** Give a rule on gates only
  `{"crs":"OGC:CRS84"}`. Rust and Python `rule_texts` used to succeed.
  They now ask for the gate table. Supply `"gate": []` for a known
  empty one. The judge can still run other tables and list missing
  ones separately in `missing_tables`.
* **No source files.** Passing `&[]` to `compile` or
  `compile_with_lines` reached a panic. Both now ask for the rule
  file first. Python's command entry point and `lox-compile` already
  returned usage status 2 before reaching the compiler.
* **Measurements.** Change just `format` or `words_of_core` from 3 to 2.
  Rust discovery, Python `print_schema` and `lox-schema layout` used to
  assign an edition. All now ask for a rebuild. Give a second module
  the same measurement and a different digest. All three refused it,
  but only a Rust caller could reuse the partly changed layout. A
  failed `Layout::take` now preserves every edition. Rust alone also
  exposes `layout.is("other", "other")`, now false for an unknown kind.
* **Plane arithmetic.** The Rust helper `plane_distance_um` takes a
  floating-point square root. The diagonal from [0, 0] to [1, 1] is
  √2 µm. Subtracting opposite signed 64-bit extremes panicked in a
  checked build and gave 1 µm in release. A checked subtraction now falls
  back to the unsigned difference on overflow. Neither Python nor
  the command takes arbitrary plane coordinates.

For a map file, `lox judge` and `lox try` give the path and a repair
on the error stream. A row number counts from one in the supplied
table, including earlier rejected rows. An empty file has no row.
A cut JSON row gets its table, row, line and column when recoverable.
A short packed file identifies the header or frame. A missing value
still gives a gap. The command names the subject being judged since
the missing value can belong to a linked row.

## Findings to settle before release

The original review recorded the behaviour before release work.
The updates below describe the fixes. The distance checks use invented
`Point::new(latitude, longitude)` pairs in degrees.

| Previous claim or assumption | Small check and result |
| --- | --- |
| [A hole outside its exterior is rejected](../loxodrome-rs/src/polygon.rs) | Close the exterior `[(0,0),(0,1),(1,1),(1,0),(0,0)]`. Give the clockwise hole `[(0.2,0.2),(0.8,0.2),(0.8,2),(0.2,0.2)]`. The old first-vertex check accepted this hole. The constructor now rejects it, contact with the exterior, edges across a concavity and zero signed area. |
| [A sample cap always limits the output](wiki/Distances.md#lines) | With default steps and cap 0, `densify_polyline` on `[(90,0),(90,10)]` used to return one point. This now exceeds the cap. Cap 1 still allows these coordinates for a single position. |
| Spacing bounds the distance between samples | Set the metre step to `Some(0.0)` and the angular step to `None`. From `(0,0)` to `(0,1)` the sampler used to emit just the endpoints. Both steps now reject zero, negatives, NaN and infinity. The error names all invalid steps and gives the cap. With both steps absent and cap 2, neither default would fit. A single 180° step gives two samples. |
| The [cap is checked before a request can grow too large](../loxodrome-rs/src/polyline.rs) | The same line with metre step `1e-300` and cap 2 used to overflow when adding the endpoint. Counts now saturate across segments and parts. The sampler counts arcs without storing them and checks the cap before allocating samples. Comparisons sample and clip each input in order. With cap 1, two collapsed polar parts against three report the first input’s minimum of 2. At cap 2 the second reports 3. A triangle against a square at 180° needs 4 and 5 respectively, including the closing vertices. At `1e-12` m the count for the line can fit a vector layout without fitting in memory. At `1e-14` m even the layout fails. Storage errors give no cap. |
| [Bearings are below 360°](../loxodrome-rs/src/distance.rs) | From `(0,0)` to `(1,-1e-16)`, `geodesic_with_bearings` returned an initial 360°. Both the sphere and WGS84 now return 0° when adding a turn rounds up to 360°. |
| [Maximum Chamfer equals Hausdorff](wiki/Distances.md#lines) | Use one equatorial part per side. Give the first longitudes `[0,1e-18]` and the second `[0,-0.00001]`. With default sampling, directed Chamfer Max gives 0 m and directed Hausdorff about 1.112 × 10⁻¹³ m. Each candidate is compared with the current winner. For `[0,8e-18,1.2e-17]` against the same target, index 1 ties with 0. Index 2 then beats 0 by more than 10⁻¹² m, even though 1 and 2 differ by only about 4.45 × 10⁻¹³ m. |
| [An empty rule answer passes](../rust/src/answer.rs) | A beam with zero seats returns `nothing()`. With no emissions there is no passing comparison key. The [crate example](../rust/src/lib.rs) explains why a bare example accepts both a skip and a pass. Turn on pass recording to distinguish them. |
| [Only a module can reach the low-memory writer](../rust/src/answer.rs) | A compile-only native call to `run` with `Ok(measured(1_i64))` used to reach a write to address 16. Both `run` and `printed::made` could install the module panic hook. Native builds now forbid unsafe code and refuse both calls before the callback or hook. Build for `wasm32-unknown-unknown` to run a module. |

Two further cases concern distances. At either pole, the 3D chord between
longitudes 0° and 180° at height zero was about 7.84 × 10⁻¹⁰ m through
rounding. The two surface positions coincide.

For finite ordered axes the mean radius lies between the axes. When
`2a + b` overflows, `mean_radius()` now uses `a - (a - b) / 3`. This
keeps equal axes of `6e307` or even `f64::MAX` usable. The one-degree
equatorial distance at `6e307` is still `1.0471975511965977e306` m.

The distance solver can itself produce a non-finite result. With axes
`(1,1e-20)`, try `(0,0)` to `(1,1)` for NaN. With equal axes of
`5.9e307`, try the equatorial antipodes for infinity. Python's
`geodesic_distance_batch` and `geodesic_distance_to_many` now reject
the entire batch with the scalar `InvalidDistanceError` in both cases.

### Polygon checks on the supplied coordinates

Use the exact sign of the signed area for orientation and of each
triangle for side tests. Sum positive and negative products separately
in integer units of 2⁻²¹⁴⁸ square degrees. The existing 10⁻⁹ degree
closure allowance applies only to the endpoints. An open ring now
reports which ring to close and how. Rings must still be simple and
holes disjoint.

For a regression check, set `u = 2⁻⁵³`. In latitude, longitude order,
`(-3,-1)`, `(3,1)` and `(3u,u)` lie on one line. Moving the last
latitude to `2.5u` puts it to the right of the directed edge.
Conversely, the triangle `(4,4), (0,0), (1,1+2⁻⁵²)` has positive
doubled area `2⁻⁵⁰`. See [the tests](../loxodrome-rs/src/polygon.rs).

We compared `Polygon::new` on the same 300,000 invented inputs
(Python random seed 943849, 15,000 per family). They included tiny
rectangles, nearly flat triangles, concave shells, holes touching or
crossing an edge, and holes one representable step inside or outside.
An independent Python check scaled each coordinate's exact integer
ratio to a common denominator, then used integer area sums, winding
numbers at every hole vertex and segment intersections. The check
classified 180,000 as valid and 120,000 as invalid.

| Revision | Valid refused | Invalid accepted | Valid accepted by main but lost |
| --- | ---: | ---: | ---: |
| Main `e55fac8` | 45,166 | 92,797 | 0 |
| `9438b49` | 51,091 | 4,364 | 30,572 |
| Exact signs | 0 | 0 | 0 |

These are counts on deliberately difficult inputs. All 134,834 valid
polygons that main accepted still passed.

### Distance findings still open

* [Batch area](../loxodrome-rs/src/python.rs). Draw the unit square
  above with the clockwise hole `[(0.25,0.25),(0.75,0.25),(0.75,0.75),
  (0.25,0.75),(0.25,0.25)]`. The polygon constructor accepts it.
  With ring offsets `[0,5,10]` and polygon offsets `[0,2]`, Python's
  `area_batch` gives 0 m². Reversing the hole gives about
  9,231,614,224.81 m². The batch area calculation is separate from
  the constructor's planar area sign.
* [Absent steps](../loxodrome/src/loxodrome/ops.py). Pass the unit
  square to both sides of `hausdorff_polygon_boundary` and set both
  steps to `None`. The settings constructor raises `InvalidDistanceError`.
  The documented `InvalidGeometryError` is what line sampling raises.
* [A step equal to the arc](../loxodrome-rs/src/polyline.rs). On
  `[(0,0),(0,3)]`, use only a 3° step with cap 2. The computed angle
  is `3.0000000000000004` degrees. Rounding the subdivision count up
  still asks for three samples where two should suffice.

## Other traps for maintainers

The old pages did not specify these cases. Do not assume that every
failed operation returns an error or leaves its inputs intact.

* [Module reader](../digest/src/module.rs). `imports(b"bad", "core")`
  and `exports(b"bad")` both return `Some(vec![])`. A host must still
  validate the module.

## Candidates for a smaller public surface

* `is`, `stamp`, `Native::new`, `Judge`, `imports!` and the `printed`
  helpers support macro expansion or generated kinds. Move them behind
  an explicit support interface when changing the generator. For
  example, `Thing::at(0)` can fabricate a row without checking its kind.
  Downstream expansions still need access today.
* Keep the Python classes in the extension when the bindings can move
  together. A distance caller needs `Point::new`, not two types called
  `Point` with different validation. Review the unchecked constructors
  before exposing them as long-term shortcuts. For example,
  `Distance::from_meters_unchecked(-1.0)` breaks the checked invariant.
* Review `Map::position` and the public fields on `Place` and `Columns`.
  A caller can give a place the wrong index or invalidate the link
  between a row and its id. Prefer checked access through the map.
* Keep engine calls such as `session::emit_gap`, `session::geometry_of`
  and `judge::pieces::observe_link` together behind the host interface.
  For example, the same property is numbered locally on emission and
  globally at judgement. A normal caller should not need to translate it.
* Review `host::asked`, `limit_profile`, `charge_profile` and `checked_read`
  as a single operation for watch implementations. Calling just one
  can omit either a fuel charge or the check for a blocked read. Keep
  `budgets_given`, `grants_given` and `profile_given` with the command
  parsers once their cross-crate users move.
* Keep `Problem::new` with the compiler's parser. It takes a span from
  a private module. A caller can reuse `problem.at` but cannot name
  the type through that module. Review `fill_for_compiler` with the
  compiler and `literals::shifted` with the fuzz tools. One assumes a
  checked declaration. The other needs byte offsets from the exact
  build and discards old debug locations.

## What readers could do

Fresh readers received only a crate's built pages. A second reader
tried the same task after each change.

* **Rules.** The first reader inferred that `Swing` implements `Line`
  and had to guess the pin tolerance. The pages now give the trait,
  import, comparison unit, 2 mm tolerance and difference between a
  skipped comparison and a pass. The next reader used `nothing()` for
  zero seats and `?` for a missing count. In a separate checkout
  `make try` passed all five reader examples and the three from the
  crate page, including the failure one unit past each limit.
* **Distances.** Both readers chose WGS84 for gates at latitude 0°
  and longitudes ±179.9995°. Neither claimed a global error bound.
  The first wanted a pasteable program and help separating survey error
  from calculation error. The next explained why four decimal places
  can lose about 11.1 m. The computed 111.31949079064123 m differed
  from the ideal decimal equatorial arc by about 2.63 nm. The default
  sphere gave 111.19508023090353 m.
* **Engine.** The first reader had to infer what `stricter: 1` meant
  and noticed that the example skipped `rule_texts`. We added the
  compatibility check, explained equality, and separated missing tables
  from missing cells. The next reader first expected `optional: false`
  to reject an omitted count. The explanation cleared that up. Both
  programs ran with one pass at four steps and one finding at five.
  Removing the count in the second program gave one `missing_value`
  gap and no pass. We also exposed the reason numbers, exact keys and
  the `main` wrapper that was missing from the visible example.

## Repeat the setup checks

* Follow [Copy the playground](../rust/src/lib.rs) from a clean checkout.
  The copied `orchard` crate passed its doctest. Its seven examples ran
  on the host. The map gave one finding and one gap in four judgements.
  Leaving `playground::` in `say.rs` failed to compile. Leaving the new
  package out of `Cargo.lock` stopped the locked build.
* Copy the visible dependencies and program from `report_recording` on
  [the host page](../host/src/lib.rs) into a sibling project. The program
  ran offline with the cached dependencies. The east gate passed and the
  west gate gave a finding.
* For the [park measurements](../tests/park/measures/lib.rs), change
  only `format` from 3 to 2 in a copy of the `measures` section. Repeat
  with only `words_of_core` set to 2. With one file at a time, only the
  original now passes both discovery and `open_measures`.

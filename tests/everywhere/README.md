# Does the same rule say the same thing?

From the root of a trusted checkout, with the [build tools](../../CONTRIBUTING.md) and Chromium or Chrome on your path, run

```sh
make test-everywhere seed=0 count=256
make test-everywhere seed=0 count=11008
```

Set `CHROMIUM` to the browser executable if necessary. No browser automation package, driver or server is needed. The first command also runs in `make test-native`. After building, use `node tests/everywhere/run.mjs --seed 0 --count 256 --json target/results.json` to keep the counts and times.

One case is one [program](generate.mjs) on one park. Each seed gives eight parks, numbered 0 through 7. The next seed gives the next program. A partial final group starts at park 0. The two settings, source runs, languages and hosts never multiply the case count. Run `make test-everywhere seed=3 count=8` to try the first exact limit. In one park, (6,505 mm + 16 mm) / 8 gives 815.125 mm. It exceeds an exact 815 mm. With the default comparison the same reading would pass.

The [measurements and fault witnesses](results.md) cover both runs. The following cases exercise the boundaries added since the original run.

| Seed / park | What to check | Fixed replay |
| --- | --- | --- |
| 0 / 0 | A finding on a slide starting 1,000 nanodegrees north of the equator keeps its positive latitude. | [Latitude](latitude.case.json) |
| 6 / 6 | The only post omits its age group. | [Omitted value](omitted.case.json) |
| 6 / 7 | Two links to that post give two gaps with the same key. A third link to a post with explicit null gives a reading. | [Repeated gap](repeated-gap.case.json) |
| 12 / 0 | Summing one per linked post starts at zero. One post gives one. | [Sum](sum.case.json) |
| 20 / 0 | Multiplying 2⁵² by two reaches 2⁵³. The conversion for division must still succeed. | [Exact integer](exact-integer.case.json) |

[An omitted value](../../RULES.md#gaps-and-bounds) gives `missing_value`, even if every JSON row omits the property. The [named row loader](../../engine/src/rows.rs) creates each declared column. A missing link gives `missing_link`. Only a column absent from the live data gives `not_in_data`.

## What runs

* The [printers](print.mjs) spell the same description in Python, TypeScript and Rust. The [build](build.mjs) shares the toolchain of [random_rules](../random_rules/README.md). It type-checks the sources, builds individual WebAssembly modules and keeps the sources, settings and modules in `target/everywhere/park/rules/`.
* [Plain Python](source.py) runs the function and [Node](../reference.mjs) runs TypeScript. The Rust library has no native map access. Its native build reads the declaration. Its rule body runs in WebAssembly.
* [Wasmtime](native.rs) and [headless Chromium](chromium.mjs) run the same bytes of all three modules with the ordinary host and page engine. For every successful report a second run records the set of row ids read by each first subject. A link list loads its targets even when a loop breaks before reading their properties.
* The [independent answer](reference.py) is a standalone standard-library Python program. It reads only the description, map and which limit to use. It calculates with fractions, follows the two binary64 conversions specified for survey input before rounding to micrometres and compares before converting numbers for JSON. The distance cases use a short part of the equator where longitude differences give the order. Co-located posts tie and the earlier id must get the earlier rank.
* The [comparison](compare.mjs) keeps report order, repeated keys, measurements, limits, subjects, positions, gaps, causes, missing columns and row dependencies. A profile sets the generated limit. The built-in low upper limit exposes measurements on the passing side of rounded limits. Stops discard the whole rule's answers. Schema findings survive a stop. Stopped rules have no dependency report.

The summary separates completed agreements, matching duplicate-partner stops, [specified](../../RULES.md#where-the-languages-differ) overflow differences, refusals, unfinished comparisons and unexpected differences. The last three fail the command. An agreement under one limit cannot hide a stop under the other. An intermediate product of 2⁶³ followed by subtraction from itself is representable in both source runs. All three compiled rules must stop at that product. The overflow test also checks the same expression at zero and 2⁶².

As in the existing random rules test, the build puts an [example](examples.mjs) into the common rule section. At the low limit even a constant answer gives a finding. Both hosts check this example before judging any generated maps. The separate [two-rule test](order.mjs) uses both passing and failing examples and the native command line. It checks the order of findings and gaps for `park.Ｚ` and `park.🌳` in both module orders. JavaScript would otherwise put the tree first by UTF-16 code unit, unlike the Unicode code point order in Python and Rust.

This checks a small shared language. It cannot prove agreement for arbitrary rules, input data, geometric calculations, fuel budgets or machines. It observes row dependencies, not how often an individual field was fetched.

The ordinary check builds the small `*.case.json` replays in the first batch and counts them separately under `regressions`. Run just these files with `node tests/everywhere/run.mjs --regressions`. Try `node tests/everywhere/run.mjs --replay tests/everywhere/product.case.json`. One slide links to a post twice. Both sources and the Python and Rust modules read 4503599627370497. The TypeScript module stops in both hosts when the intermediate product must convert to a floating point number for division. Replace the count with 2 and the [smallest rule](precision.case.json) needs just a slide. That reduced TypeScript rule stops on every input, so this one replay uses the execution APIs without a bundled example.

## Isolate a difference

The runner writes the description and map for each mismatch under the build folder. Use only trusted cases. Replay and reduction generate, import and run code.

```sh
node tests/everywhere/run.mjs --shrink target/everywhere/park/failure-3-0.json
node tests/everywhere/run.mjs --replay target/everywhere/park/small-3.json
```

Substitute the file from the failing run. The [reducer](shrink.mjs) removes rows, fields, link occurrences and arithmetic steps, and simplifies constants. It keeps the same comparison and differing field. It stops at a local minimum under these edits.

## Plant a single fault at a time

After `make test-everywhere`, run the ten review edits against 256 generated cases with

```sh
.venv/bin/python tests/everywhere/faults.py --review --seed 0 --count 256
```

Run the original 25 edits with

```sh
.venv/bin/python tests/everywhere/faults.py --seed 0 --count 96
```

The [script](faults.py) takes a private copy of the relevant source under `target/`. It builds with Cargo offline and first compares unmodified copies. Each edit must match exactly once. The review set has four compiler edits and six engine edits. The original set has ten and fifteen respectively. Compiler edits change the translator that builds the Python and TypeScript modules. Engine edits change only the engine loaded in Chromium, leaving Wasmtime as a control. Building the private engine uses incremental compilation, optimization level 1 and no link-time optimization to keep the run short.

Every edit starts from restored source. Each group ends with another clean build and comparison. After the first build the script reuses checked source files, compiler inputs and Rust modules. It recompiles the Python and TypeScript modules on every turn. The ordinary example checks run on the initial clean build. Only an unexpected difference on a generated map in an affected host counts as detecting a fault. A missed edit, a build error, an incomplete run, a refusal or a surviving fault fails the command.

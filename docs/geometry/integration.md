# What runs and what to merge

From a checkout with the [repository prerequisites](../../CONTRIBUTING.md), run `make test-geometry`. For reader tests with column support use `uv run --locked --package loxodrome --all-extras pytest -q tests/test_geometry.py`. The schema and rows are in [tests/garden](../../tests/garden). This is a disposable end-to-end experiment. Nothing on this branch assigns a public format number.

## Evidence

[One test](../../tests/geometry.mjs) checks the full report as parsed JSON, including keys, places, subjects, notes, trial lists and gaps, both with and without [the review profile](../../tests/garden/review.toml). Object key order and whitespace are immaterial. The profiled run also matches [this saved report](report.json). The Python reference interprets Python versions of the five rules. The native Rust host and a WebAssembly engine in Node load the same mixed set of compiled modules. Every module's examples run through the host. Use the Node test to reproduce the mixed run since the Python and compiled versions of two rules share ids.

| Source in the mixed run | Evidence in the report |
| --- | --- |
| [Python bed](../../tests/garden/rules/bed_size.py) | `soil` excludes the pond, 1,196 dm² of planting room. |
| [TypeScript walk](../../tests/garden/rules/walk_length.ts) | Both stretches give 2,226 mm, excluding the 40,000 ndeg gap. A one-vertex spur has a geometry finding and no length verdict. |
| [Rust door](../../tests/garden/rules/door_height.rs) | The outline sets the default, the measured handle pins the result. Height over a required sill is 900,001 µm. The hut lacks its sill. |
| [Python drop](../../tests/garden/rules/chute_drop.py) and [plan](../../tests/garden/rules/chute_length.py) | Both slides get length verdicts. Only the complete survey gets a drop verdict. The exception on `old/@` changes the check severity while preserving the cause. |

There are six rule findings, three schema findings, three gaps and no stopped rule. The separate [reader and compiler tests](../../tests/test_geometry.py) exercise the three survey types, zero, signed limits, repair, missing id, required scalar, order, ring containment, open rings, holes and rims, direct binary and column input, primary choice and forbidden words. The mixed-plan test reads [the schema](mixed.toml) and [data](mixed.json) from the writing trial.

## Interface and migration

**Today.** A numbered thing is the operand of geometry words, also the identity for links, names, edits and spatial search. There is one position range, one kind shape and a row-wide height flag. The ordinary map reader takes a fast path through typed rows. Serialized layouts, compiled rule sections, property numbers and measurement editions are checked before use. The layout digest excludes some metadata, including the format number. Never use the digest as the sole version test.

**Sketch.** TOML printing, generated kinds, the shared compiler and Rust bindings agree on required fields and typed views. An experimental layout numbered 2026 adds `crs`, `required`, `primary`, `datum` and severity to the appropriate records. The rule section carries `needs`. The existing core word set and rule section version stay at 1. No old layout acquires any of the new keys. A geometry cell temporarily uses `number_of` for an exact handle in [0x70000000, 0x80000000), alongside the existing made-line space. The map associates each [drawing](../../engine/src/drawing.rs) with its owner. It stores positions, Earth-centred coordinates, optional Z and part ends. Handle dispatch reuses length, place, height, area and holds. There are no nested objects crossing into a rule. Validation runs once as cells arrive and the hosts merge schema findings once per report. The host-side `subjects` operation includes rejected known subjects for gaps. `things` stays live-only.

**For release.** A handle masquerading as a number is easy to forge or confuse with a transient made line. Repeated edits also retain stale drawings in the experiment. Allocate a separate generation-checked arena. Add an explicit `geometry_of(thing, property)`, part/ring counts and typed ranges, safe vertex access and operation capabilities. Keep a back-reference to the owner for reads, links, caching and reporting. Validate type, owner, bounds, version and lifetime at every import boundary. Make new imports additive behind a negotiated core revision and a new layout version. Bind schema, primary, coordinate and survey semantics to the module digest. Add a separate versioned host path for validation, source evidence and new pins. Reject unrecognized combinations before execution. Keep accepting v1 with its existing word meanings, or ship a matching v1 engine for it. Deploy host and engine together.

1. Leave old `is = "point" | "line" | "area"` schemas, `at` rows, parallel `heights_mm`, generated Thing methods and existing examples on v1. Original axis order stays latitude first. Reuse neither `at` nor the presence of a third ordinate to guess the format. The new reader never changes an old map in place.
2. Supply a deliberate converter. Verify the source CRS and vertical reference, swap XY once, unwrap a point, preserve order, zip heights after checking counts, choose total, optional or plan from the **schema author's promise**, and turn an old area into a shell with no holes. Audit legacy crossings, collapsed segments and repeated closure first. Some old even-odd areas have no single valid polygon equivalent. Ask for a repair, never invent a survey, datum or hole.
3. Rebuild rule sources using `walk.geometry.length()` and named places. Use adapters for older single-shape measurements only when the value meets their contract. An old traversal of one flat list cannot safely consume multiple parts. Re-run examples, profiles, whole-map reports, live edits and cut/rejoin equality before changing a deployment.

## Names that are really taken

The reader, TOML grammar and three code generators reserve different things. Keep the distinction even when a single author name usually works. This audit follows [layout.rs](../../schema/src/layout.rs) and [tables.rs](../../schema/src/tables.rs).

| Scope | Decision |
| --- | --- |
| Row identity | Keep `id` as the only indispensable reserved **row** member in a flat object. To make even that arbitrary would require a separate properties envelope or configurable identity mapping. There is no need to reserve report members such as `key` in a row. |
| Old geometry | Release `at`, `heights_mm` and any `heights_um` synonym in the new reader. Also stop stealing `heights` in new example values. Recommend `geometry` without reserving it. |
| Built-in measurements | Move `place`, `places`, `start`, `end`, `length`, `nearest`, `distance_to`, `holds`, `square_meters` to the geometry view. The sketch frees these names and the two old row names in explicit geometry kinds. The same thing may have a property named `length` and an operation `geometry.length()`. |
| Thing, descriptor and helper names | Keep `table`, `shape`, `schema`, `value`, `draw`, `link`, `reverse`, `renamed`, `name_in_finding`, `knows`, `not_known`, `equals` and primitive type names away from generated members while helpers or imports need them. Move metadata and helpers into a private namespace over time. None of these needs reserving as data. |
| Language and generated identifiers | Check `TAKEN` keywords, `PRINTED` types and helper names, generated enum/choice names, constant names and snake-to-camel collisions for **code**. Retain JS prototype guards such as `constructor`, `to_string`, `prototype`, `value_of` and `has_own_property`. Decode wire names into safe dictionaries. `RESERVED` for function arguments and `PRINTED_BESIDE` for measurement functions are separate checks. |
| Map and schema headers | `units`, `removed`, `format` and new `crs` occupy the map/table namespace. `is`, `about` and `was` and the other TOML keys are syntax within their own tables. Scope a restriction to where it can conflict. Reserve `schema.*` only for built-in rule identifiers in new layouts. |

Proposed wire mapping, **not implemented** in the trial

```toml
[kind.Gate.sort]
holds = "text"
map_name = "type"
about = "What sort of gate this is."
```

Read `{"id":"G","type":"garden"}`. Rules use `gate.sort`, `gate.sort()` or `gate.sort`. Use the same mapping in units, column metadata, edits, diagnostics and export. Keep the canonical property identity for module slots and result keys, and show the data name in diagnostics. Treat `was` as a migration alias, never a second property. Refuse collisions of current and old spellings, derived unit suffixes, ambiguous aliases on inherited kinds, two keys for one field in one row and collisions after language spelling. Do this before constructing code. New generated view names must be hygienic imports too. Explicit wire names handle punctuation and keywords without three sets of escaping rules.

## Where the other branches meet

Read against `main` at `5e103c5`. These are integration points, not merges of unfinished histories.

* `results/one-shape` at `72aec47` is tree-identical to that main. Reuse `judge::result_key` and its escaping for subjects and property targets. A schema finding shares measurement, limit and place fields. A rule gap uses the same cause key in all hosts. Preserve staged emissions and discard them on a blocking read.
* `judge/bad-rows` at `8afcf54` includes the earlier `dd62901` revision of `limits/flags-and-numbers`. The sketch adapts its `Map::subjects`, Python, page and native work lists, one-based source keys and rejected-subject gap at `Rule::begin`. Keep its separation of rejected evidence and live things. Its `map/omitted.rs`, `rows/refusal.rs` and `Session::blocked` give the production home for these checks. Extend `Defect` to carry a view dependency and multiple broken promises. Project recoverable ones to findings, leave global refusal fatal. Keep its duplicate handling, known ends, empty search checks, reverse uncertainty, cache invalidation and source evidence on pieces. Its current whole-row exclusion alone would prevent the slide plan verdict.
* `limits/flags-and-numbers` at `6af8678` adds flag selectors, alternatives, numbered inputs and extra readings, and remembers calls under profile changes. Include selector and measurement reads even when no result is emitted. Never compare a fabricated number for a denied read. Reapply severity to existing evidence without remeasuring, invalidate readings on data and input changes, and keep blocked calls out of the pass cache. Follow its compatibility check for a legacy primary limit named `any`. Give an existing count limit named `needs` precedence too. Keep the dependency list out of profile edits and reserve its spelling among new additional numbers. A flag that can be unknown in a selector differs from a validated required property.
* `heights/finer` at `3e671ec` widens storage to integer micrometers and keeps mm and µm input spellings for old rows, a row-wide known bit, checked conversion and fractional derived readings. Use its domain and strict conversion on import. Move storage and presence to the geometry column. Keep a bitmap only for a partial survey or failed evidence. Coordinate the changes to `rows`, map, made lines, example drawing, Python columns and rule bindings before merging. The experiment widens new geometries only.

## Hard limits of this proof

It is intentionally a whole-map path. It refuses named-layout reach and checked cuts. Full incremental reports, transitive dependency enforcement, arbitrary third-party modules, every selector and unsupported column encodings are outside this experiment. An invalid secondary plan currently omits the whole subject. Missing ids have source findings for the current input batch. Duplicate ids, some malformed rows, unknown keys and malformed binary storage can still stop the sketch. The broader recovery policy lives on the judge branch. Do not use this implementation as a safety gate. Its direct declared requirements protect the tested calls, and it rejects direct height imports under `needs = []`. It cannot prove that a nonempty hand-written list is complete. A dishonest declaration can still trap or stop a rule. See [the required guards](validation.md).

## Cold writing trials

Three fresh readers independently got only the draft author page and park tasks. The first draft left case conversion, polygon winding, hole depth, the default for a multipart finding and the height reference open to guesses. The flower-bed author guessed `FlowerBed` → `flower_bed`. Two authors chose opposite windings, both valid. A notice prompted clarification that a thing can consist solely of its id. The updated page spells out these decisions and separates a display anchor from a start of travel.

After the requirement changed, the authors added explicit required plans. Two independently asked whether a single custom name is automatically primary. One asked how to spell a dependency on a handle. Both are now explicit. The two revised schemas, including a two-hole lawn and a bed around a pond, opened with no validation findings. Both readers later swapped axes and declared the frame after reading the coordinates revision. That led to the unequal-coordinate migration example and a clearer named datum.

The survey reader wrote [mixed lines](mixed.toml) and [data](mixed.json) and interpreted a real profile report. They correctly separated the usable length from the withheld drop and spotted that zero of one did not say absent versus malformed, or show the original severity. The report now carries `detail` and `original_severity`. I migrated this last example's axes and datum to the final notation. The reader test verifies that only the required survey on `otter` fails.

## What a simple map pays

[The native probe](../../engine/examples/geometry_cost.rs) constructs the same 50,000 two-point park rails before timing. Measure the JSON edit, then 20 complete sweeps of length, one million calls including the named-property lookup. No rules, host crossings, index or reporting in those timings. Ten fresh maps per invocation, discard the first, take medians. Two invocations each, same release toolchain and Xeon Platinum 8573C host.

| Layout and engine | Open, ms | One million length reads, ms |
| --- | ---: | ---: |
| Old on main 5e103c5 | 32.8–34.9 | 3.57–4.03 |
| Old on this branch | 37.8–38.1 | 4.78–5.25 |
| Named on this branch | 67.7–77.8 | 16.36–21.04 |

All six sums agree at 1,113,194,907,951.80 µm. Ranges are two batch medians, not confidence intervals. Individual loads varied widely on the shared CPU. Even old reads show overhead here. Do not claim parity on the strength of a fast path alone.

Reproduce from the checkout. For the baseline copy the same example to a separate checkout of 5e103c5 and run the old case there.

```bash
cargo build -q --locked --release -p loxodrome-engine --example geometry_cost
for name in old new
do
  cargo run -q --locked -p loxodrome-schema -- layout docs/geometry/cost/$name.toml > target/$name.json
  target/release/examples/geometry_cost target/$name.json
done
```

Named input currently builds a JSON tree, creates several vectors and an Arc per value and takes another indirection for every length. Partial Z uses an Option per vertex. This is the wrong storage to freeze. Stream into flat arrays like today's fast reader. Keep point and simple-line offsets only, allocate ring and part offsets for shapes that use them, omit Z for XY and use packed validity only where needed. Move layout dispatch out of inner loops, and keep clean rows free of diagnostic objects. Measure peak memory, edits, checked delivery, real rule time and both hosts before deciding on release.

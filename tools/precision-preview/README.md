# Precision preview

See which unmarked quantities could change, then compare **selected keys**.
An inventory alone says nothing about verdicts. No rule source imports, builds,
file edits, default changes or new verdict logic. Run from this directory
with Python 3.11+ for standard-library TOML support.

```sh
python3 -B -m unittest -v
python3 -B preview.py fixtures/section.json fixtures/gate.toml
python3 -B preview.py fixtures/section.json fixtures/gate.toml \
  --profile fixtures/short.toml \
  --pair fixtures/rounded.json fixtures/exact.json
```

The files are invented, reduced examples of engine data, hand-labelled
using the [edge table](../../docs/exact-limits.md). They are neither
compiled modules nor captured runs. The profile moves the upper edge
from 2000 to 1800 mm. The input span has no comparison. The bar count
stays whole. Only the band and the strict secondary limit are candidates.

| Occurrence of `gate.clear/A@B#0:4:0` | Band reading (mm) | Below 1500 reading (mm) | Current | Preview |
| --- | ---: | ---: | --- | --- |
| 1 | 1500.3 | 1400 | pass | finding |
| 2 | 1500 | 1499.97 | finding | pass |
| 3 | 1800 | 1400 | pass | pass |
| 4 | 1799.6 | 1400 | pass | finding |

Three changes among four comparisons. Counting unique keys or just
subtracting totals loses evidence. Results include unchanged occurrences
so the denominator and ordering can be reviewed. Exit 0 gives JSON.
Exit 2 refuses the request on stderr with no partial report.

## Supply evidence

* Give one format 3 section JSON (the `rule` object inside the envelope
  carries the declaration) and its original complete TOML. A pre-fill
  declaration uses `of` for quantity and null for count. A filled primary
  uses `value.of` or an integer. Use the actual declaration, never guess
  a quantity from a suffix. The optional single-rule profile is a separate
  TOML file. Run once per profile, including a run without one.
* Without evidence, `changed` is null. Inspect `inventory` for the source of
  each mode, both band edges, defaults, profiled values and exceptions.
  The effective value is the default after profile changes, before selectors.
  A band takes its lower name. Inputs have no reading slot. A saved
  comparison survives an unmarked file. A file choice can replace a saved
  choice but must agree with code. A count remains a count.
* Repeat `--pair CURRENT PREVIEW` once per distinct key using trusted
  `lox explain --json` results. Keep **all** occurrences in engine order.
  Use the same deterministic build, map, profile, settings and keys on both
  sides. Only unmarked quantities may switch to exact. Keep the supplied
  profile consistent with the evidence. The tool checks labels, active
  limits, selectors, modes, units, stable subjects and occurrence counts.
  It rejects drift exceeding half a named unit and changes to fixed readings.
  It compares the supplied statuses. It cannot authenticate offline files,
  detect every reorder, or reconstruct raw readings from rounded values.
* With the native Python extension from the pinned revision already
  available, a trusted compiled module can replace the section JSON.
  Omit the map, schema and keys for inventory alone. For a live comparison
  use a compiled schema and repeat `--key` once per distinct key, for example

  ```sh
  python3 -B preview.py gate.wasm gate.toml --schema schema.json \
    --map demo.json --key 'gate.clear/A@B#0:4:0' --profile short.toml
  ```

  These names illustrate existing local inputs. The fixtures above are
  sufficient for the offline demo. The adapter calls the existing
  `core.explain` twice per key on identical module and map bytes, with
  settings held in memory. It checks the proposed TOML parses to exactly
  the intended change. This can rerun the whole rule for each key.
  Live coverage in the offline tests uses a mock at the native boundary.

## Scope and refusals

Use already validated inputs. This tool does not validate the schema or
solve selector combinations. It inventories literal numeric `where` and
`any` exceptions and accepts engine-resolved cases with one known choice
per end. It refuses unresolved cases, disabled checks, gaps, bounds,
stops, trials, shared values, horizons, profile input changes, unknown
comparison names, upper-end choices and conflicting modes. Live mode
requires ordinary block syntax for an existing `[comparison]` table,
a standard budget and no custom measurement modules. A primary count
called `comparison` prevents adding a settings table.

The output covers only the supplied evidence. A missing key is never a
pass. An all-rounded table may disappear during compilation. Without
the original settings, unmarked and deliberately rounded limits can be
indistinguishable. Do not infer author intent, new rule versus rebuild,
or safe replay from this tool. It does not open saved runs. Before any
default change, compare complete runs including missing data and
exceptions, and test saved modules with and without adjacent settings.

## Audit

Base `e19f452ed18a0b3726c626b00f8fecb96a03558e` on `rules/exact-limits`.
The [contract](../../contract.md), [numbers guide](../../docs/numbers.md)
and [exact limits](../../docs/exact-limits.md) keep rounding as the
default for unmarked quantities. Exact comparison is opt-in. Exact compares in base units. Rounded ties go away from zero.

* No `lox upgrade` at this pin. The fetched tip
  [8695bad](https://github.com/eddieland/loxodrome-rs/tree/8695badeabb2cfa8e21e3a65680d16350f462a72)
  includes `loxodrome/src/loxodrome/rules/upgrade.py`, `docs/rule-changes.md`
  and `tests/test_upgrade_rules.py`. It previews literal missing-target
  expectation repairs across Python, Rust and TypeScript. Writing requires
  `--write`. Tests cover unchanged previews, repeated application, bad
  sources and symlinks. This pilot leaves that work separate.
* [Trying](../../host/src/trying.rs) limits `nearly_fail` to three passes.
  Its rounded probe and coarse-unit advice focus on the primary limit.
  Exact runs sort passes by the first reading and then show each slot.
  [Try tests](../../host/tests/try.rs) cover exceptions and gaps.
  [Watch](../../loxodrome/src/loxodrome/rules/watch.py) compares edits.
  [Keep](../../host/src/keep/compare.rs) compares saved answers.
  Neither supplies two precision scenarios for an unmarked declaration.
* [Engine tests](../../engine/src/judge_tests.rs) exercise strictness,
  bounds, adjacent floating-point values and secondary bands.
  [Exact tests](../../tests/test_exact_limits.py) cover mixed modes,
  overrides, repeated links, counts, kept runs and explanation digits.
  [Band](../../tests/test_band.py), [numbers](../../tests/test_numbers.py)
  and [replay](../../tests/test_replay.py) cover joint cases, profiles
  and reuse. [Cross-host tests](../../tests/numbers.mjs) compare recorded
  passes and settings changes. A rounded-only pass can have just a key.
  [Explanation occurrences](../../engine/src/judge/explain.rs) preserve
  measured slots and individual verdicts, which the preview needs.

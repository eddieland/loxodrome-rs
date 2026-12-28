# Precision preview · offline prototype

**Illustration only. Do not use this kit to approve a migration.** The kit
inventories declarations. Only the bundled, hand-labelled example compares
verdicts. No engine runs here. Every output has `migration_verified: false`.

From this directory, use Python 3.11+ with the standard library.

```sh
python3 -B preview.py --demo
python3 -B -m unittest -v
```

## What changes in the example

Three of four invented crossings change status. They share the key
`gate.clear/A@B#0:4:0`. The profile lowers the upper edge of the forbidden
band from 2000 to 1800 mm. The secondary reading must stay below 1500 mm.
The search span is an input. The bar count stays whole.

| Crossing ID | Band reading (mm) | Stop reading (mm) | Rounded | Exact |
| --- | ---: | ---: | --- | --- |
| hazel | 1500.3 | 1400 | pass | finding on low_mm |
| ash | 1500 | 1499.97 | finding on stop_mm | pass |
| elm | 1800 | 1400 | pass | pass |
| oak | 1799.6 | 1400 | pass | finding on low_mm |

The example uses the [documented boundaries](../../docs/exact-limits.md).
The reports, build label, code locations and map objects are synthetic.
The files have extra illustration fields and cannot serve as native reports.

* `status_changes` counts pass/finding transitions. `changed` counts each
  crossing once if the status, winning limit or a per-limit result changes.
  The output preserves both findings and every individual result. A test
  covers a finding that moves from `stop_mm` to `low_mm` while the overall
  status stays the same.
* [demo.json](fixtures/demo.json) supplies a separate ordered roster of
  crossing IDs, known decimal readings and expected source locations.
  Both sides must match this roster, including the map objects and the
  file, layer and line for each edge. Removing a crossing from both
  reports, reordering one or reusing an ID fails. Checksums bind the
  demonstration to the included section, settings and profile bytes.
  They detect accidental changes. The kit cannot authenticate itself.
* The tool checks that literal mm readings agree with the known values,
  including half ties away from zero. It requires a result per limit and
  checks consistency with the supplied status and winning finding.
  It never derives verdicts from thresholds. Only one known judged end,
  no selectors and at most one breach are supported in the illustration.

## Inventory your own declarations

```sh
python3 -B preview.py fixtures/section.json fixtures/gate.toml
python3 -B preview.py fixtures/section.json fixtures/gate.toml --profile fixtures/short.toml
```

Give a format 3 section JSON with a `rule` object, its complete original
settings TOML and optionally one rule's profile. This mode always gives
`changed: null` and no verdicts. An all-rounded table may disappear during
compilation. Retain the original settings to distinguish explicit rounding
from an unmarked quantity.

Use `of` for a quantity and null for a count in an unfilled declaration.
A filled primary carries `value.of` or an integer. A filled band needs
its matching upper declaration in `rule.ends`. Use unfilled declarations
for additional quantity bands without resolved units and for rules with
exceptions. Only unmarked quantities become candidates. Explicit code,
saved and settings choices retain their precedence. Each band has one
comparison and two edges.

The inventory lists literal numeric `where` and `any` overrides, without
choosing selectors. It checks the widest possible conflicts between
lower and upper values separately at defaults and under the profile.
A possible empty band is refused even if a schema could prove those
selectors never overlap. Shared settings, trials, horizons, changed
inputs in profiles and unsupported declarations require engine review.
The inventory assumes otherwise valid inputs and cannot validate a schema.

## Why live use is blocked

The previous `--pair` interface and the untested native adapter have been
removed. The CLI refuses external reports, compiled modules, live flags
and additional inputs to `--demo`. Exit 2 gives a diagnostic on stderr
without partial JSON. Exit 0 means the requested offline operation ran.

Before considering a live tool, require genuine engine-produced pairs,
independent occurrence identities and a complete expected roster, plus
verified build, schema, map, settings and profile provenance. Exercise the
actual budgets and measurement modules, linked ends, competing findings,
selectors, gaps and saved runs with and without adjacent settings.
The illustration establishes no verdict coverage for a real run.

## Audit of the original pilot base

Base `e19f452ed18a0b3726c626b00f8fecb96a03558e` on `rules/exact-limits`.
The [contract](../../contract.md), [numbers guide](../../docs/numbers.md)
and [exact limits](../../docs/exact-limits.md) keep rounding as the
default for unmarked quantities. Exact comparison is opt-in. Exact compares in base units. Rounded ties go away from zero.

* No `lox upgrade` at this pin. The later revision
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
  measured slots and individual verdicts. A repeated public key alone
  cannot prove identity or completeness across runs.

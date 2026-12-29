# 0.2.0 proposal · What must change now?

**Upgrade a hundred rules with at most one rebuild and see which verdicts change on your examples
and maps before you switch.**

Filed fixes and work already under way for 0.1.1 come first. Patches require no rebuild. If no
break is ready, stay on 0.1.x.

## 1. Rounding is the owner’s first decision

I reran
[study/rounding](https://github.com/eddieland/loxodrome-rs/blob/7e3c7c2d3b9260009d59a1914b85b93c15ae6f9e/docs/study-rounding.md)
on its saved returns. Today’s rounding and full readings work. The others are prototypes. The
choice is open. Each row tests a 1500 mm maximum at **1500.03, 1500.3 and 1500.5 mm**, in order.
Costs refer to the hundred rules below.

| Policy | Answers | Format and migration |
| --- | --- | --- |
| Nearest named unit | Pass, pass, fail | Keep 3. Zero edits. A switch from mm to cm can move the cutoff. |
| Full by default | Fail, fail, fail | Use 4 if unmarked modules change meaning. Writers can specify full explicitly on 3. Review 63 limits or pin them to rounded. |
| Written slack | Pass, pass, pass with 0.5 mm | Review 57 implicit length limits. Write each allowance. Move band edges inward. Opt-in fits 3. Reinterpreting unmarked modules needs 4. |
| Gap across the edge | Gap, fail, fail with ±0.16 mm | Justify bounds on 63 limits. Give a gap if either verdict is possible. Opt-in fits 3. Reinterpreting unmarked modules needs 4. |
| Require full or a fixed step | Pass, pass, fail at 1 mm | Pin steps in 60 files. Keep 3 if writers specify choices and old readers refuse new fields. Reject misaligned overrides. |

Slack changes the requirement. Example `.within` cannot grant it. The ±0.16 mm is illustrative. The
grid gives no general error bound. Under a full 2 m maximum, two of four 2 m drawings failed.
Changing units alone flipped 508 of 4,638 quantity comparisons under today’s default.

**Before changing the default**, preview and pin each primary and additional limit automatically in
all languages, decorators and TOML. Preserve explicit choices and counts.
[Settings](../engine/src/settings.rs) can discard explicit `rounded` choices. Keep them through
compilation, profiles, reuse and replay. Test both sides and equality, strict limits, bands,
exceptions and bounds across hosts. Show the return and decision in `explain`. Audit internal
rounding like `chute.run`. Without agreement and a tested repair, freeze today’s default for the
series.

## 2. What else warrants a break?

**Format 4 only if needed.** Old readers reject unknown rule fields but can ignore new layout
fields. With matching digests, format 3 ignored a simulated 0–5 range and passed six seats in all
nine probes (three languages × rows, tables and packed maps). If moving to 4, reject unknown
property fields now. A strict Rust reader in scratch accepted 13 schemas and refused all 13 with a
new `range` field and fresh digest. Require this across hosts. Keep core 3 unless a word changes
meaning.

Cut `schema/ranges` (tests only). Allow it later in 0.2.x only if every earlier 0.2 reader refuses
unsupported bounds. Require nine gaps for six seats. At `seats = -1` flag the row once. Only seat
readers lose a verdict. The beam rule runs.

**Owner choice on pins.** Take `rules/no-place` now if ready or keep stops throughout 0.2.x. An
unsigned permit becomes a finding (exit 1 can become 4). This breaks the
[coordinate promise](rule-stability.md) even on format 3. Guard each plotter once. Keep the key and
reading for `at: null` with `no_place: true`. Only allow that default when every kind in the key
lacks geometry. The branch tests mixed links, emissions, rechecking a pass and replay.

**Merge order.** Prepare migration, reader and pins in parallel. Land format and comparison
together. Rebase pins last. In scratch on `954d37f` the study, lint and range tests merged after
the available patch work. Permits hit six conflicts after `rules/line-through`, including judge,
explain, Make and schema. I kept current hunks to continue. The combination remains untested. Drop
pins if a permit linked to a post needs no explicit pin or a missing drawing earns the flag.

## Evidence before release

**No known silent pass.** A rule forbidding benches within a metre of a post passed four ways on
0.1.0 with an unlocated bench (`near` and `near_if_covered` from post and place). Verify the
reported `rules/optional-drawing` fix in 0.1.1. Its public head was unavailable.
`mend/optional-drawing` handles input. Require four gaps for the undrawn bench, four findings at
the post and four passes for an empty table. I found no independent false pass in 40 tests of
damaged rows, links, windows and nightly reports. A missing starting table, skip or
[successful piece job](../engine/src/judge/pieces/replies.rs) can still yield zero comparisons.

Compare 0.1.1 and the candidate on the three frozen maps and edge cases above. Check builds,
repeated keys, trials, readings, pins, gaps, absent columns and tables. Require a recorded pass for
each claimed fix. Block unexplained changes, lost coverage and unexpected stops. Block every known
false pass until fixed and covered by a regression test.

**After release**, time the ports and older check from load through report on one complete map with
identical settings. Explain every difference.

**Rehearsal.** In both trusted checkouts pin `tests/park` to `6b05c12`. Run `uv sync --locked` then
`make measures types`. Copy schema, budgets, fresh measures and the 32 Python rules with matching
TOML into `park/`. Preserve paths and import `park.kinds`.

```sh
L=.venv/bin/lox
$L upgrade park
$L check park
time $L compile park
$L judge park --map tests/park/results.json --record-passes --json \
  --keep run.lox > run.json
```

Cycle the 32 alphabetically to 100 unique filenames and IDs. On 0.1.0, setting 63 implicit limits
to `rounded` under `[comparison]` in 60 TOMLs preserved the report apart from builds. With `exact`
all 100 compiled but examples stopped 36 regular rules and three trials. A separate format-only
rebuild matched the original reports (exit 4, no stops). Frozen tests passed on 3 and 4. Compiling
100 Python rules from scratch took **2.08 s** in one Linux run with four CPUs and warm tools.

On 4 regenerate kinds, layouts, measures and rules together. Repack maps and recut jobs. Keep old
hosts with archives for replay and rollback. Bump changed rule versions and review profiles.

**Gates.** Reject mixed formats both ways. [Freeze and document repairs](rule-changes.md). Require
`make lint test test-native test-page test-package test-frozen` and
[`ci-passed` on main](publishing.md).

**Outside.** Offer `lox lint` from `lint/first` as optional 0.1.x advice. Share checks across
Python and TypeScript trees and Rust `syn`. Optimised Wasm loses Rust expressions. Eight tests
passed. Moving `post.rope` to a decorator lost the L003 warning about whole metres. Lint readiness,
warnings, coverage and optional `--fail` must never delay a release.

Leave ports, live tools, schema polish and inline Rust and TypeScript settings to 0.2.x. Preserve
WebAssembly, calls, TOML, repeated keys, trials and exit order. Prefer aliases over mass edits.
Keep `part_of`’s zero fallback. Align Python, npm and distance crate at 0.2.0. Bump
`loxodrome-rules` separately from 0.0.1 to 0.1.0 only for incompatible output.

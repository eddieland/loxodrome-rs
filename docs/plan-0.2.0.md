# 0.2.0 proposal · One rebuild

**After one rebuild, see how each finding was decided, keep unrelated checks running on bad data
and trace the first changed decision on save.**

Ship directly after 0.1.1 and the filed fixes. **0.1.1 includes findings without a pin**
([`rules/no-place`](https://github.com/eddieland/loxodrome-rs/blob/fd14c84ace3ed56b371ecf9dc112aad1fea64c89/docs/results.md)).
When no kind in the key declares geometry, list the unsigned permit with `at: null` and
`no_place: true`. Still show any named places. An omitted optional drawing can never earn that
flag.

## Rounding is decided

Every new limit on length, weight or another quantity must say **compare the full reading** or
**round to a stated step**. The guide should suggest nearest 1 mm for lengths. There is no default.
Never infer a choice from the name’s suffix. Counts and yes/no rules need no rounding choice.

1. **Validate before judging.** Require a choice for each primary and additional quantity limit.
   Check that each step is positive and has the right dimension. Convert to base units. Refuse the
   step unless the limit, both ends of any band and every value allowed by ranges, shared settings,
   profiles and exceptions are multiples of it. A 10 mm step fits 1500 mm but fails if 1501 is
   allowed. Reject bands with no possible failure.
2. **Compare once.** Keep the raw return in the [judge](../engine/src/judge.rs). Show the
   comparison on every finding and in `explain`. For a strict “below 2000 mm”,
   `1999.957 -> 2000 mm, nearest 1 mm` fails. The full reading passes. Test both sides, equality,
   halves away from zero, unit renames, bounds and replay across hosts. Audit internal rounding in
   `chute.run`. Example tolerances never change verdicts.
3. **Upgrade before enforcing.** Extend `lox upgrade` to preview and write the step each 0.1.x
   limit used, including implicit choices, in Python, TypeScript, Rust and TOML. Preserve full
   readings. Stop [settings](../engine/src/settings.rs) from discarding explicit `rounded`. Require
   an empty second preview and unchanged verdicts across profiles.
   [The study on `study/rounding`](https://github.com/eddieland/loxodrome-rs/blob/7e3c7c2d3b9260009d59a1914b85b93c15ae6f9e/docs/study-rounding.md)
   preserved 9,389 saved comparisons by pinning. Repeat the comparison after rewriting source.

## Two questions for the owner

**How should a return show the comparison and its limit?** `Measured(...)` hides both the
comparison and the limit. The signature check needs `Measured(1)` or `Measured(0)` and a made-up
limit. Compare two or three spellings on `study/verdicts`. I recommend naming the comparison and
limit at return, putting the rounding choice on the limit and returning yes/no directly. Keep old
forms working. Settle the return and limit syntax together. If readers still have to hunt for the
limit, revise the spelling before shipping either change.

Test a computed case too. A measured turn selects the straight or bend clearance.
[`limits_by`](numbers.md) uses stored properties and `also` expects every reading. Let the rule
return a case and a reading. Compare only against the selected named limit. Record both for replay.
Test both branches, a profile override and an unknown turn that leaves a gap.

**Include layout format 4 for ranges in the rebuild?** I recommend yes. Format 3 silently passed
six seats against simulated bounds of 0–5 with matching digests in nine probes (three languages ×
rows, tables and packed maps). Switch all layouts, rules and measurements together. Require strict
readers across hosts. A scratch reader accepted 13 layouts and rejected all 13 with an unknown
bound. If declined, defer ranges. Explicit comparisons can use new rule fields that older readers
reject on 3. Never reinterpret an omission.

**Keep** WebAssembly, host calls, TOML, repeated keys, trials and exit order. Drop only stale
builds. Avoid mass edits. Later alias `Band` as `FailBetween`, `near_if_covered` as `try_near` and
`part_of` as `part_or_zero`. Add checked division and TypeScript `fails` options. Keep old calls
and public `Drawn`.

## Merge as each part passes

Work on comparisons, schema and watch in parallel. Land independent fixes when ready. Merge returns
and rounding together with the upgrade, readers, writers and reports. Then enable ranges and verify
settings, lint and replay.

**Schema.** `schema/messages` located three errors together. All 52 outputs matched (13 schemas ×
four printers). `schema/typescript` passed four Node tests. Use one writer and replace `kinds.ts`
only on success. Skip `schema/editor`’s second grammar (15 of 40 mistakes).

[`schema/review`](https://github.com/eddieland/loxodrome-rs/blob/a666ad4ae59268045cabbb92e414f7359d5ced7a/docs/schema-review.md#property-ranges-after-010)
proposes inclusive bounds. `schema/ranges` has tests only. Include both ends in the digest and
check base units once on load. At `seats = -1` flag the row once. Keep links and run the beam rule.
Only seat readers get a `schema` gap with that cause. Promote four expected failures to CI. Require
nine gaps for six seats. Test equality, omission, null, repair, pieces and replay.

**Inline settings.** Match Python’s `rules/settings-decorator` in 0.1.1. Extend the
[TypeScript options and Rust builder](https://github.com/eddieland/loxodrome-rs/blob/b50930a9efe4946fa80b7007d12d5feac1b41931/docs/settings-decorator.md).
Reject duplicates. Match TOML on examples, shared limits, exceptions, trials and profiles.

**Watch.** Reuse builds from `compiler/instant-save`. Rejudge in full. Test settings-only edits and
missing side files. Require fresh-run agreement and terminal p95 below 300 ms for 101 warm Python
`post.clear` saves on 32 rows
([202 ms measured](https://github.com/eddieland/loxodrome-rs/blob/d1c8098fbd1281b4ac190902cb0cbf79737a90dd/bench/isolated-save.md)).
Show progress on slower paths. Suppress stale answers.

**First difference.** Rebase `compiler/first-difference`. Run `lox difference` on recordings of one
key with matching engine and layout. Verify both lines and readings or say “cannot tell”. Repeat
[380/380 scripted pairs](https://github.com/eddieland/loxodrome-rs/blob/c309005bf54c9df4060a97e3a6fa34048deff3ae/bench/decision-pairs.md)
plus ambiguous controls. Then port the page from `compiler/live`. Restore source hashes before
highlighting.
[Painted verdict p95](https://github.com/eddieland/loxodrome-rs/blob/27035331cf34afb51cd88393de363da3e025e9b1/bench/live.md)
on 32 rows was 161 ms Python (101 saves), 575 ms TypeScript and 11.56 s Rust (21 each).

**Lint.** Merge
[`lint/first` · 5bc8646](https://github.com/eddieland/loxodrome-rs/blob/5bc86466f6443ddaf0cb99b84ff8ee8637eb0c53/docs/lint.md)
as early as 0.1.x. `lox lint park` shares five source checks across Python, TypeScript and Rust
(`syn`). Optimised Wasm loses expressions. Eight tests passed. Restore L003 lost moving `post.rope`
to its decorator. Cover inline settings in each language.

## Five requests from porting

- **0.1.x today.** [`turn_deg`](../schema/src/engine.toml) gives +20° from 350° to 10°, −20° back,
  +180° opposite. Its magnitude gives the smaller angle. Coincident points give no direction.
- **0.1.x links.** Use `link` or `links` with `at_least = 1` for checks on read. Extend
`required = true` to validate forward links at load. A format 3 reader rejected both new
declarations.
  Update generators. Test omitted, null, empty and broken links.
- **0.1.x reuse.** `rules/measure-once` caches paired and height profiles on one snapshot. Eviction
  or another worker can repeat work. To measure once per run, precompute before splitting. Test
  edits, gaps and equal charges.
- **0.2.0 new words, text first.** Rules see [text IDs](../engine/src/session.rs). Add “contains
  word” and “starts with word” plus Rust accessors. Resolve literals absent from the map
  dictionary. Define case and boundaries. Test “bench”, “benched” and missing text.
- **Then outlines.** Add words to unite outlines and list holes for one judgement. Four rectangles
  enclosing a courtyard leave one hole. Open a side and none remain. Test contact, overlap, order
  and missing shapes. Storing holes would need format 4.

Require a blocked park rule, checked `reads` and matching verdicts and gaps across hosts and
languages within budget. Both families can keep the layout and
[`words_of_core`](../contract.md#package-and-engine-versions) unchanged.

## Integration and upgrade

**Scratch merges on `954d37f`.** I kept the current side of conflicts to expose later ones. The
combination is untested. `rules/line-through`, `docs/find-measurements`, study, review, range tests
and reuse merged cleanly. Reconcile drawing input, schema tools and lint in the README. Optional
drawings conflicted in five files, `mend/whole-heights` in judge tests and permits in ten files.
Resolve pin selection in judge and explain. Test mixed keys, emissions and replay. Reconcile
decorator imports, `mend/check-compiles` benchmarks and `rules/exact-edge` equality tests. Watch,
difference and live hit three, five and ten files including Rust probes. Skip
`rules/settings-inside`’s trailing TOML and `rules/exact-preview`’s blanket switch.

**Protect 0.1.1.**
[`rules/optional-drawing`](https://github.com/eddieland/loxodrome-rs/blob/6df4ff3b8967ec8638627032623dfdfd70ec54c3/engine/src/rule.rs#L31)
requires core revision 4 and refuses old modules even on layout 3. Its partial-search and split-map
tests passed. Backport the search fix with tests on old modules. Save changed word meanings and
core 4 for the 0.2.0 rebuild.

**Rehearse in trusted 0.1.1 and candidate checkouts.** Pin `tests/park` to `6b05c12`. Run
`uv sync --locked` and `make measures types`. Copy schema, budgets, fresh measures and 32 Python
rules with matching TOML into `park/`. Preserve paths and import `park.kinds`.

```sh
L=.venv/bin/lox
$L upgrade park
$L upgrade park --write  # Candidate copy only, after review
$L upgrade park          # Expect no further edits
$L check park
time $L compile park --out fresh
$L judge park --map tests/park/results.json --record-passes --json \
  --keep run.lox > run.json
make test-frozen
```

Cycle rules alphabetically to 100 distinct filenames and IDs. On 0.1.0 a fresh compile took **2.08
s** (one Linux run, four CPUs, warm tools). Marking 63 implicit limits `rounded` in 60 TOMLs
preserved verdicts. Forcing `exact` stopped 36 rules and three trials on examples. A format-only
rebuild took 4.22 s and matched reports except builds. Frozen tests passed on both layouts (12
rules × three languages × three maps).

Run `lox schema-change park new.toml` before tightening bounds. Rebuild kinds, layouts, measures
and rules together. Repack maps and recut jobs. Keep original hosts for replay and rollback. Align
Python, npm and distance crate at 0.2.0. Pin `loxodrome-rules` separately, 0.0.1 to 0.1.0 for
incompatible output.

## Before release

**Block known silent passes.** An unlocated bench escaped four searches on 0.1.0 (`near` and
`near_if_covered` from post and place). Require four gaps for omitted or null drawings. Keep
findings for known breaches. Require four recorded passes for an empty table. A skip, missing table
or successful piece can mean zero comparisons.

**One whole map.** Agree on a nonempty set of ports and pin the older check. Time both from load
through report with identical settings and coverage. Require evidence for each port. Compare
repeated keys, readings, passes, gaps, trials and pins. Block unexplained differences, lost
coverage and stops. Reject mixed layouts and core revisions both ways.
[Freeze and document repairs](rule-changes.md). Require
`make lint test test-native test-page test-package test-frozen` and
[`ci-passed` on main](publishing.md).

**Wait for rounding and returns, migration, schema fixes, fast Python watch, first difference in
the terminal and the map comparison.** Other ports, the page, speed parity, caching, unfinished
settings and new words can follow. Lint readiness, coverage, warnings and `--fail` never delay
release.

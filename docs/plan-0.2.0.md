# 0.2.0 proposal · One rebuild

**Rebuild once so a bad seat count only blocks rules that read it, then see the verdict on save and
the first decision that changed it.**

Ship directly after 0.1.1. Finish filed fixes and work in progress first. Keep old bundles working
through 0.1.x. The owner decides these three questions.

## 1. Must each new quantity limit say what counts?

[study/rounding · 7e3c7c2](https://github.com/eddieland/loxodrome-rs/blob/7e3c7c2d3b9260009d59a1914b85b93c15ae6f9e/docs/study-rounding.md)
recommends **yes**. The choice is open. At a 1500 mm maximum, try **1500.03, 1500.3 and 1500.5 mm**
in order. Costs use the hundred rules below.

| Choice | Answers | Effect on existing work |
| --- | --- | --- |
| Yes, require full or a written step | Three failures at full. Pass, pass, fail at 1 mm | Reject omissions in a new source edition. Pin 63 implicit steps in 60 files on conversion. |
| No, keep the named unit | Pass, pass, fail | Zero edits. Keep full opt-in. Changing mm to cm can change a verdict. |
| Full by default instead | Three failures | Review 63 limits or pin them. Two of four nominal 2 m drawings exceeded 2 m. |
| Allow 0.5 mm slack | Three passes | Review 57 implicit lengths. This changes the requirement. |
| Withhold if ±0.16 mm straddles the edge | Gap, fail, fail | Justify bounds for 63 limits. The grid supplies no universal bound. |

All options fit format 3 if writers encode choices and old readers reject unknown fields. Changing
the meaning of omission needs 4. Preserve existing choices and whole counts either way. Defer slack
and uncertainty. Example tolerances never change verdicts.

In the study, changing units flipped 508 of 4,638 quantity comparisons. Pinning preserved all 9,389
saved comparisons. Build a preview and automatic repair for primary and additional limits in all
languages and TOML. Preserve explicit choices through profiles, reuse and replay.
[Settings](../engine/src/settings.rs) can discard explicit `rounded`. Reject misaligned steps and
bands with no possible failure. Show return, step and effective edge in `explain`. Test ties,
strict limits, exceptions and bounds across hosts. Audit internal rounding in `chute.run`. Without
agreement and a tested repair, keep today’s default throughout 0.2.x.

## 2. Spend one rebuild on property ranges?

**Recommend yes.** Format 3 silently passed six seats against a simulated 0–5 range with matching
digests in nine probes (three languages × rows, tables and packed maps). Use one format 4 for all
schemas, rules and measurements. Refuse unknown property fields. A scratch Rust reader accepted 13
layouts and refused all 13 with an unfamiliar bound. If declined or readers disagree, stay on 3 and
defer ranges until another breaking release.

## 3. Can a finding lack coordinates?

**Recommend yes now.** Move `rules/no-place` from 0.1.1. An unsigned permit becomes a finding (exit
1 can become 4). Update each plotter once for `at: null` with `no_place: true`, a
[report break](rule-stability.md). Require every kind in the key to lack geometry by definition.
Test mixed links, emissions and replay. Keep stops through 0.2.x if declined or if a missing
drawing can earn the flag.

**Keep** WebAssembly, host calls, TOML, repeated keys, trials and exit order. Drop only stale
builds. Avoid mass edits. Later alias `Band` as `FailBetween`, `near_if_covered` as `try_near` and
`part_of` as `part_or_zero`. Add checked division and TypeScript `fails` options. Keep old calls
and public `Drawn`.

## Merge as each part passes

Run schema, settings and compiler work in parallel. Land independent fixes first. Agree on
comparison fields, update readers and writers together, then merge ranges and permits.

**Schema.** `schema/messages` pointed to three bad declarations at once. All 52 outputs matched (13
schemas × four printers). `schema/typescript` passed four Node tests. Keep one writer and replace
`kinds.ts` only on success. Review edits if the generation record is lost. Skip `schema/editor`’s
second grammar (15 of 40 mistakes).

[`schema/review`](https://github.com/eddieland/loxodrome-rs/blob/a666ad4ae59268045cabbb92e414f7359d5ced7a/docs/schema-review.md#property-ranges-after-010)
proposes inclusive bounds. `schema/ranges` has tests only. Include both ends in the digest and
check base units once on load. At `seats = -1` flag the row once. Keep links and run the beam rule.
Only seat readers get a `schema` gap with that cause. Promote four expected failures to CI. Require
nine gaps for six seats. Test equality, omission, null, repair, pieces and replay.

**Inline settings.** Follow Python’s 0.1.1 default on `rules/settings-decorator`. `lox upgrade`
leaves files in place. Extend the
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
  `required = true` to validate forward links at load. A format 3 reader refused both probes.
  Update generators. Test omitted, null, empty and broken links.
- **0.1.x reuse.** Like line lengths, cache pure readings inside the engine by map revision, thing,
  operation version and arguments. Count calls across two rules and an edit. Preserve dependencies,
  gaps and charges. Precompute before splitting to share across workers.
- **0.2.0 new words, text first.** Rules see [text IDs](../engine/src/session.rs). Add “contains
  word” and “starts with word” plus Rust accessors. Resolve literals absent from the map
  dictionary. Define case and boundaries. Test “bench”, “benched” and missing text.
- **Then outlines.** `rules/line-through` joins lines. Add words to unite outlines and list holes
  for one judgement. Four rectangles enclosing a courtyard leave one hole. Open a side and none
  remain. Test contact, overlap, reordering and missing shapes. Keep one stored shell. Storing
  holes would need 4.

Budget two families of words. Require a blocked park rule, checked imports and `reads`, and
identical verdicts and gaps across hosts and languages within default budgets. Neither needs 4.
Keep [core 3](../contract.md#package-and-engine-versions) unless existing words change meaning.

## Integration and upgrade

**Scratch merges on `954d37f`.** I kept the current side of conflicts to expose later ones. The
combination is untested. `docs/readme` already matches main. Walks, `docs/find-measurements`,
study, review, lint and range tests merged cleanly. Reconcile README edits for
`mend/optional-drawing` and schema tools, guides for decorators, benchmarks and guidance for
`mend/check-compiles`, the stability guide for `rules/exact-edge`. Permits hit six files including
judge and explain. Restore both walks and permits in Make. Watch, difference and live hit two, four
and nine files including Rust probes. Skip `rules/settings-inside`’s trailing TOML and
`rules/exact-preview`’s blanket switch (17 and 14 conflicting files).

Keep stricter `check` opt-in if it rejects working rules. Test `at_limit` for equality only.
Require old hosts to refuse new imports. Fourteen focused Python settings tests passed on
`82c98b8`.

**Rehearse on trusted 0.1.1 and candidate checkouts.** Pin `tests/park` to `6b05c12`. Run
`uv sync --locked` and `make measures types`. Copy schema, budgets, fresh measures and 32 Python
rules with matching TOML into `park/`. Preserve paths and import `park.kinds`.

```sh
L=.venv/bin/lox
$L upgrade park
$L check park
time $L compile park --out fresh
$L judge park --map tests/park/results.json --record-passes --json \
  --keep run.lox > run.json
make test-frozen
```

Repeat in a clean copy, cycling rules alphabetically to 100 unique filenames and IDs. On 0.1.0
fresh compilation took **2.08 s** (one Linux run, four CPUs, warm tools). Pinning `rounded` under
`[comparison]` preserved verdicts. Forcing `exact` stopped 36 rules and three trials on examples. A
separate format-only rebuild took 4.22 s and matched reports except builds (exit 4, no stops).
Frozen tests passed on 3 and 4 (12 rules × three languages × three maps).

Run `lox schema-change park new.toml` before tightening bounds. On 4 regenerate kinds, layout,
measures and rules together. Repack maps and recut jobs. Keep original hosts for replay and
rollback. Review profiles and bump changed rules. Align Python, npm and distance crate at 0.2.0.
Pin `loxodrome-rules` separately, 0.0.1 to 0.1.0 for incompatible output.

## Before release

**Block every known silent pass.** On 0.1.0 an undrawn bench escaped four searches forbidding
benches within a metre (`near` and `near_if_covered` from post and place). Verify
`rules/optional-drawing` in 0.1.1. That head and `mend/whole-heights` were unavailable. Require
four gaps, four findings with the bench at the post and four passes with an empty table. Forty
controls exposed no other false pass. A skip, absent table or successful piece can mean zero
comparisons. Demand recorded passes and regressions for every fix.

**One whole map.** Agree on a nonempty set of ports and pin the older check. Time both from load
through report with identical settings and coverage. Require comparisons for every port. Compare
repeated keys, passes, readings, gaps, trials and pins. Block unexplained differences, lost
coverage and unexpected stops. Reject mixed formats both ways.
[Freeze and document repairs](rule-changes.md). Require
`make lint test test-native test-page test-package test-frozen` and
[`ci-passed` on main](publishing.md).

**Wait for the agreed breaks, schema fixes, fast Python watch, first difference in the terminal and
map comparison.** Ship without waiting for every port, the page, speed parity, caching or
unfinished settings and engine words. Lint readiness, warnings, coverage and `--fail` never delay a
release.

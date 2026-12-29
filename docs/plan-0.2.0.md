# 0.2.0 proposal · One rebuild

**After one rebuild, a bad seat count blocks only rules that read it, and an unsigned permit
appears in the findings even without a map pin.**

## What earns a place, in order

1. **Unblock one family of rules.** Leave this slot empty unless the porter’s list arrives before
   layout freeze. Require a failing park drawing, old answer and missing-input case. Try
   `lox find`, helpers and custom measurements first. Rank by distinct rules still blocked (minimum
   two), then fewest imports. Budget one general operation on `rules/<need>`. Require matching
   answers and gaps in Python, TypeScript and Rust across hosts within default budgets.
2. **Catch impossible values.** Seats cannot be negative. A safety maximum belongs in a rule. For
   `seats = -1`, report `schema.out_of_range/S@seats` once at the source row. Keep links and beam
   measurements. In `number_of` use `check_promise` to give readers the stable `schema` gap with
   that cause. Revise the gap reason in
   [the proposal](https://github.com/eddieland/loxodrome-rs/blob/a666ad4ae59268045cabbb92e414f7359d5ced7a/docs/schema-review.md#property-ranges-after-010).
   `schema/ranges` has tests only. Parse and digest inclusive bounds on counts and quantities.
   Validate converted base counts once in shared map storage. Run four expected failures as
   ordinary CI tests with table dependencies. Cover equality, omission versus null, repair, replay
   and pieces. Defer format 4 on any false pass or blocked beam.
3. **List the unsigned permit.** Move `rules/no-place` out of 0.1.1. A stop becomes a finding (exit
   1 can become 4). This changes reports even on format 3. `at: null` with `no_place: true` breaks
   the [coordinate promise](rule-stability.md). Update each plotter once. Allow this default only
   if every kind in the key lacks geometry. Test a saved pass turning into a finding. Drop if a
   permit linked to a post works without an explicit pin or an absent optional drawing earns the
   flag.

## Merge order and early warnings

I merged the available heads in scratch on `954d37f`, which includes `docs/readme`. I kept current
hunks to expose later conflicts. The combined tree remains untested. Move displaced README edits to
guides. Conflict counts exclude READMEs.

- **0.1.1 first.** Require old bundles to work, stronger than today’s
  [stability promise](rule-stability.md#expect-change). `rules/line-through` uses existing words.
  Restore both walks in Make’s conflicting list. Hold Rust `through` changes if rebuilding
  unchanged sources alters collapsed lines or exceeds budgets. `mend/optional-drawing` and
  `docs/find-measurements` need only README reconciliation. Test null versus malformed drawings and
  declared versus called measurements.
- Reconcile guides for `rules/settings-decorator` (28 Python settings tests passed). Default new
  Python rules to decorators. Keep TOML and reject duplicate settings. `mend/check-compiles`
  conflicts in `build.py`, benchmarks and guidance. Preserve staged writes and selection. Make
  strict checks opt-in. They add compilation, can edit files and can reject passing examples.
- No public heads for `rules/optional-drawing`, `rules/exact-edge` or `mend/whole-heights`. Test
  merges and compare old and rebuilt rules on absent drawings, fractional edges and height
  conversion before inclusion.
- **In parallel**, ship `schema/messages` and `schema/typescript` as fixes. All five schema heads
  merged cleanly on `6b05c12`. Three errors got three locations. All 52 outputs matched (13 schemas
  × four printers). Four Node tests passed. Keep one writer for `kinds.ts`. A failed printer must
  leave it intact. Compare by hand after losing the generation record. Skip `schema/editor`’s
  second grammar (15 of 40 mistakes in `schema/review`).
- **Then** settle ports, land bounds and rebase permits. Six conflicts after walks include the
  schema and pin logic. Keep both fixtures in Make and test routes and permits in judge, replay and
  explain.

## What stays put

**Keep rounding.** 1500.3 mm passes a 1500 mm maximum. Full readings stay opt-in to avoid auditing
100 rules. Preserve repeated keys, trials, exit precedence, WebAssembly, coverage and 20 km reach.
Upgrade private hosts and bundles together. Drop only stale builds.

**Names later.** Add checked division. Alias `part_of` as `part_or_zero` to expose silent zeroes.
Alias `Band` as `FailBetween` and `near_if_covered` as `try_near`. Add TypeScript `fails` options.
Prefer public `Drawn`. Keep old calls to avoid rewrites. Defer inline TypeScript and Rust settings
until exceptions work. `rules/settings-inside` adds syntax and collides in migration.

**Defer live answers.** `compiler/instant-save` merged alone but conflicts with decorator watch,
assumes TOML and selectively rechecks calls.
[Warm terminal p95](https://github.com/eddieland/loxodrome-rs/blob/d1c8098fbd1281b4ac190902cb0cbf79737a90dd/bench/isolated-save.md)
on 32 rows reached 202 ms Python, 1.29 s TypeScript and 3.67 s Rust across trials. Require full
rechecks. `compiler/first-difference` needs Rust probe and Make repairs. It located
[380 scripted differences](https://github.com/eddieland/loxodrome-rs/blob/c309005bf54c9df4060a97e3a6fa34048deff3ae/bench/decision-pairs.md)
but needs a chosen key and matching layouts. `compiler/live` combines older tips with eight
conflicts. Its evidence reader expects `sources` the watcher no longer supplies.

## From 0.1.x to format 4

[Format 3](../contract.md#what-it-says-about-itself) rejects unknown rule fields yet ignored
simulated layout bounds. Six seats passed a 0–5 range nine times (three languages × rows, tables
and packed maps). Pin the old probe to 3. Require nine gaps on 4. Rebuild all layouts, kinds, rules
and measures to avoid dual readers. Keep core 3 unless word meanings change. Align Python, npm and
distance crate at 0.2.0. Bump `loxodrome-rules` from 0.0.1 to 0.1.0 for incompatible output. Pin
the checkout and update the lockfile.

Pin `tests/park` to `6b05c12` in both trusted checkouts. Run `uv sync --locked` then
`make measures types`. Copy schema, budgets, fresh measures and 32 Python rules with matching TOML
into `park/`. Preserve paths. Import `park.kinds`.

```sh
L=.venv/bin/lox
$L upgrade park
time $L check park
time $L compile park
time $L judge park --map tests/park/results.json --record-passes --json \
  --keep run.lox > run.json
make test-frozen
```

Changing only four format stamps on `6b05c12` reproduced 0.1.0 reports except build metadata. Judge
exited 4 with every rule built and both stop lists empty. Frozen passed on both formats (12 rules ×
three languages × three maps). For 100 Python rules (cycle 32 alphabetically, suffix filenames and
IDs), check took 1.94 s, fresh compile **2.08 s**, cached judge 3.64 s on 12 rows without pits. One
Linux run, four CPUs, tools warm after 32 rules. Repack maps, recut jobs and keep each host for
replay. Run `lox schema-change park new.toml` before tightening or widening bounds. Review restored
verdicts.

**Gates.** [Freeze the permit and record the repair](rule-changes.md). Reject mixed builds both
ways. Require `make lint test test-native test-page test-package test-frozen` and
[`ci-passed` on main](publishing.md). Time the agreed ports and older check from load through
report on one complete map with identical settings.
[Compare](../skills/lox-port/references/compare.md) repeats, passes (`lox explain`), readings,
pins, trials and gaps. Block release for stops, lost coverage or any difference without a reviewed
explanation.

**Owner decisions** (recommended first)

1. Rebuild once for bounds or stay on 3 and defer both breaks?
2. Accept nullable pins or keep geometry-free failures stopped?
3. Reserve one operation or drop permits to fit a second?

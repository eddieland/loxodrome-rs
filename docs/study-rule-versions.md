# Can two versions of a park rule live together?

Keep one lasting rule name and let each park pin the exact build and settings that count.
Run the proposed replacement separately on the same survey and put both answers on one page.
Keep the previous bundle ready so a park can switch back without compiling.
Match findings by the same key across versions, but ask again before carrying over an acceptance.
Use the format 4 rebuild to preserve the rule name and author version, leaving the choice of version to the host.

## What happened on main at `d157134f`

| Test and command | Exit | What happened | Could it silently mislead? |
| --- | ---: | --- | --- |
| Both Python files in `rules/`, `lox judge . --map map.json --json --record-passes` | 1 | Both stopped for the same id. Neither built. | No. Read `stopped` before counting. |
| Compiled, `J schema.json map.json v1.wasm v2.wasm` and reversed | 1 both | First ran, second stopped. Reversing the order changed the answer and which version appeared in `builds`. | Only if someone publishes a partial report despite the stop. |
| Second marked trial, `J schema.json c.json v1.wasm trial.wasm` | 0 | C passed v1. The duplicate v2 never ran. Only `tried.stopped` said so. | **Yes** if exit zero or an empty trial list is taken as agreement. |
| Give v2 another id, `J schema.json map.json v1.wasm alias.wasm` | 4 | Both counted. B/P appeared twice under each id. | **Yes** if these are alternatives. No duplicate warning. |
| Released `chute.steep` beside current `post.near`, `J old.json pair.json old.wasm fresh.wasm` | 4 | Both found something on the matching old layout. `fresh.wasm` was compiled today. | No. Package age alone did not decide compatibility. |
| Same layout and same id, `J old.json pair.json old.wasm steep.wasm` | 1 | New `chute.steep` v2 stopped as a duplicate. | No. |
| Expanded layout, `J schema.json pair.json old.wasm v2.wasm` | 1 | Old module stopped for schema mismatch. | No. |
| Numeric v1 profile, `J --profile pin.toml schema.json map.json v2.wasm` | 1 | Refused explicitly. Substituting `v1.wasm` gave 4. | No. A version check cannot fetch the requested version. |
| Severity only, `J --profile loose.toml schema.json map.json v2.wasm` | 4 | Unversioned `info` applied to v2. | Yes if the reviewer meant v1 only. |
| `J --record-passes schema.json c.json v2.wasm` then `beside.wasm` with the same bytes and v1 TOML alongside | 4 → 0 | At 332 mm C failed the 200 mm toddler limit, then **passed**. Same `builds`, no note. | **Yes.** The file replaced the settings, losing the exception. A module digest alone cannot pin policy. |
| Accept one B/P, `P` → `_known`. Also `lox explain post.near/B/P v2.lox --json` | 0 each | Two occurrences in each run. Both changed from 1493 to 995 mm. A key-only filter hid both. Exact counted acceptance hid one in v1 and none in v2. | **Yes** in that simulated consumer. No built-in waiver store found. [Nightly compare](../example/nightly/run.py) said changed. |
| `lox judge . --map map.json --json --record-passes --keep v1.lox` then `lox replay v1.lox --text` with only v2 source left | 4 → 0 | Same answer, including both B/P findings. Replay used the archived module. | No. Zero means agreement, even on failures. |
| `lox replay tests/chute-height-0.1.0.lox --text` then `chute-gap-0.1.0.lox` | 0, 1 | Height replay agreed. The decimal summit example now stops because a whole decimal height became valid. | No. Replay named the difference. |
| `P` → `_pieces` on one map | 0 | A matched cut/work/join succeeded. A cut with both ids equal, a v2 worker on v1’s east manifest and a v2 east receipt beside v1 west all raised `ValueError`. | No. The probe succeeds only on all three refusals. |

`P` means `uv run --locked python -m bench.versions.today` at the checkout root.
[The probe](../bench/versions/today.py) stages temporary park projects, prints commands and checks exits.
`J` is the wheel's native `core.command("judge", args)`, the `lox-judge` argument list in `target/versions/`.
`c.json` keeps just slide C. `pair.json` adds the steep chute. The [released bytes](../tests/test_keep.py) come from the archived park at `9811564`.
The [map](../bench/versions/map.json) adapts [park results](../tests/park/results.json). We invented the editions for this study. The repository’s `post.near` has its own history.

## What should coexist?

Eddie’s request was “I'd like a study on multiple versions of a rule coexisting together.”
The coordinator proposed the use cases. I would separate **trying a replacement** from **two policies that still apply in different places**.
The latter may need a choice for each thing on one map.
Start outside the engine. That covers shadow runs, separate customers and rollback without renaming keys or making every host understand a new selector.
If the park needs different measurements by installation year on a shared map, I would choose design B instead.

| Need | Park decision | What already works and where it ends |
| --- | --- | --- |
| Shadow | Before changing how to measure a support, check the [difference page](../bench/versions/shadow.md). Both runs found three problems. Different slides failed. | A distinct trial id keeps findings out of the exit. Same-id trials collide. [Comparing runs](python/compare.md) already provides pass evidence. Keep gaps separate and compare repetitions as groups. |
| Area, year or map | The old corner keeps the first-point check. The new corner uses the nearest point. A renovation inside either could change the applicable year. | Pin a whole map where possible. For a changed number use [exceptions](limits.md) or a profile. Python `When` and TOML `except` adjust settings. `when` schedules work. Different bodies on one survey need a selector or an explicit branch in the rule. |
| Separate users | West park keeps v1 while east signs off v2. Fix and test each supported line. | Separate release folders already suffice. Pin each build, including backports with the same author version. A profile alone selects no code. |
| Staggered hosts | Browser has v1 and overnight inspection v2. Include both in the morning report. | Keep each report under its host, map digest, engine, build and role. Compare the rules only when the survey and layout match. Never merge `builds` by id or add the totals. |
| Undo | C's new finding prompts a review. Switch the active pin back and rerun. | Retain the last working bundle, schema and compatible host. Rehearse the swap before rollout. A changed layout can still prevent rollback. |
| Replay and acceptance | Reopen B’s two links and the reason for accepting one. | [Kept runs](keep.md) save the evidence. Keep a separate ledger by park, policy, key, evidence and count. Require explicit reviewed migration to v2. If occurrences are indistinguishable, accept a count, never guess which physical link. |
| Both count (another reading) | The inspector must sign both the original permit and today’s safety check. | Give independent obligations separate ids and count both. An active/shadow switch would lose an obligation. |
| Repair after release | A fix to measuring a frame ships without changing the standard. | Separate policy edition, exact bytes and engine behaviour. [Frozen cases](rule-changes.md) test promises. [Schema change](schema-change.md) flags incompatible reads. Neither certifies equal verdicts nor selects a build. |

## Three designs for the same support

[Our v1](../bench/versions/rules/v1.py) measures to the first point. V2 is [the park rule](../tests/park/rules/post_near.py) relabelled for the experiment.
It measures to the whole frame and restores [the toddler exception](../tests/park/rules/post_near.toml).
The runnable probes use today's compiler. These **0.2.0 sketches** share the signature below. Selection syntax is illustrative.

```python
@rule("post.near", version=2, each=Frame.posts)
def near(frame: Frame, post: Post,
         max_gap_mm: AtMost[Length] = at_most(
             mm(500), round_to=mm(1), range=(mm(100), mm(2000)), why="Nobody walks into it")):
    gap = distance(post, frame)
    return check(gap <= max_gap_mm, at=post)
```

The TypeScript and Rust entries below refer to the same check. Rust could put the default in a declaration macro.

```ts
function near(frame: Frame, post: Post, maxGapMm: AtMost<Length> = atMost(mm(500),
    {roundTo: mm(1), range: [mm(100), mm(2000)], why: "Nobody walks into it"})) {
  return check(distance(post, frame) <= maxGapMm, {at: post})
}
```

```rust
judge! {
  fn near(frame: Frame, post: Post, max_gap_mm: AtMost<Length> = at_most(mm(500),
      round_to = mm(1), range = (mm(100), mm(2000)), why = "Nobody walks into it")) {
    check(distance(post, frame) <= max_gap_mm, at = post)
  }
}
```

V1 substitutes `distance(post, frame.start())`. Both pin the post. V2 lowers the limit to 200 mm for toddlers at either end.
Unknown evidence can yield `Gap(...)`. Keep `Pass()`, `Fail("survey missing")` and `Skip("short ride")` distinct in a comparison.

| Choice | A · Version in the id | B · One id with a chooser | C · External lock (recommended) |
| --- | --- | --- | --- |
| Python | `@rule("post.near@2", version=2, each=Frame.posts)` with the same function. Use `@1` for v1. | Register the function above and v1 under `post.near`. Attach `applies_when(edition="new")` to v2, `"old"` to v1. | Put the ordinary definition above in `v2/rules/near.py`, v1 in its own project. The lock gives `active = "v1"` and `shadow = "v2"` with exact pins. |
| TypeScript | `rule({id:"post.near@2", version:2, each:Frame.posts, judge:near})` | `choose("post.near", {old:near1, new:near2})` | Export `rule({id:"post.near", version:2, each:Frame.posts, judge:near})` in the v2 folder. |
| Rust | `Rule::new("post.near@2", 2, near).each(Frame::POSTS)` | `choose("post.near", [(Old, near1), (New, near2)])` | Export `Rule::new("post.near", 2, near).each(Frame::POSTS)` from the v2 crate. |
| Counting | Declare the family explicitly. Reject two active alternatives or conflicting suffix and version. Mark the other trial. Never infer family from arbitrary ids containing `@`. | Choose once per first subject before traversing links. Reject overlapping selectors. Missing or unknown edition gives a visible gap. No latest fallback. | Require exactly one active pin per rule and scope. Run a shadow in isolation. Only the active result controls the exit. Block promotion on incomplete evidence. |
| Findings, keys, report | Ordinary reports. V2 uses `post.near%402/B/P` since `@` separates targets. Cross-version comparison needs an explicit family mapping. | Keep `post.near/B/P`. Put a build reference on each result, including gaps, passes and stops. Report both builds and the selection reason. | Keep `post.near/B/P` and ordinary findings. Nest complete reports under active and shadow, each with its own `builds`. Keep counts, compare evidence and ignore version-only changes in the diff. |
| Settings and profiles | Scope files, budgets, profile tables and exceptions to the full id. Duplicate maintenance. | Resolve the edition first. Use separate profile tables per (id, version). Apply only the matching settings and exceptions. Bind the selector to the plan. | Lock each schema, module, measurements, settings, profile, budgets and host together. Refuse stray overrides. Share exceptions only by explicit reference. |
| Replay | Save both modules, family membership and trial roles. | Save both bodies, input edition, selector and choice per job. Recheck choices on replay. | Keep both ordinary archives and the lock recording their roles at the time. Replay each and compare the bundle. |
| `lox find` and explain | Index both full ids. Explain the escaped key. | Group hits by family and list scopes. Explain the matched clause, selected version and evidence. | Search the pinned project by default. Offer all pins with labels. Explain from the selected archive and show every occurrence. |
| Retirement | Rule owner retires an alias only after profile and consumer references migrate. | Policy owner retires a body only when no supported survey can select it. | Release owner drops unpinned bundles after consumers release them and rollback expires. Keep retired archives readable under their retention policy. |

For B, prefer an explicit edition on the judged frame. If the park instead uses installation dates, resolve the date against non-overlapping effective intervals.
The current park has corners but no installation date or edition field. Adding one needs a schema change. A whole-map policy can use the survey’s declared edition.
Never use the worker’s clock or silently fall back to the map when a required frame date is absent.
A link across the boundary still needs both ends. A spatial cut is a work assignment, never proof of jurisdiction.
Keep the full map for reads. Put the chosen build in the piece manifest and reject mismatched replies.

### Try the switch

Run `P` first, then run these from the root. The [probe](../bench/versions/shadow.py) reads the map once and checks both locked modules in one process with separate native judgements.
Its only settings are embedded in the modules. Profiles, external settings and budgets are empty. The switch checks each module against its pin without compiling. The probe writes the comparison only. Keep both archives for a real rollout.

```sh
uv run --locked python -m bench.versions.shadow
uv run --locked python -m bench.versions.shadow --map target/versions/c.json
uv run --locked python -m bench.versions.shadow --map target/versions/c.json --swap
```

The first prints [one page](../bench/versions/shadow.md) and exits 4. Each writes `target/versions/comparison.json`.
C alone exits 0 despite the shadow finding. Exchanging roles exits 4. Switch back by omitting `--swap`.
A/P has a recorded pass here. An empty result, a missing table, a stopped rule or a gap cannot prove a repair.

### What it cost

`uv run --locked python -m bench.versions.cost` runs [32 different park rules](../bench/versions/cost.py) with two versions each.
Only `post.near` changes its body. For the rest we varied the declaration, keeping the work fixed.
The table gives [medians of nine runs](../bench/versions/timings.txt) after one warmup per row. I reversed the order each round on a Xeon Platinum 8573C with CPython 3.12.14 and the release extension.
Each call loads in-memory Wasm, checks examples, judges the same 1950-byte survey, records passes and writes JSON in memory.
Sizes are uncompressed bytes. The table excludes source compilation, disk I/O, selection, lock metadata and rendering the diff.

| Native workload | Wasm stored | Wasm loaded | Report bytes | Median ms |
| --- | ---: | ---: | ---: | ---: |
| V1 alone | 134846 | 134846 | 23958 | 317.8 |
| A, qualified ids together with v2 on trial | 272135 | 272135 | 51335 | 577.6 |
| B, map selects only v2 | 272011 | 137165 | 24156 | 274.9 |
| C, active plus isolated shadow | 272011 | 272011 | 48114 | 592.2 |

Running both editions took roughly twice as long as running one. A and C had overlapping times. B measures the load after whole-map selection only.
The chooser per subject remains unbuilt and untimed. It may need both sets in memory even when only one body runs per subject.

### Prior art and pitfalls

- Database migrations (Flyway) freeze an applied change and append repairs. Editing history invalidates checksums.
- Kubernetes serves several API versions over a storage version. Removing a reader too early strands old objects.
- Envoy can mirror requests. Discarding the shadow response loses the comparison, and duplicated writes still have effects.
- Ruff can select a Python target by file. An implicit project default can check old files under the wrong edition.
- OPA bundles carry revisions. A policy name alone cannot identify which bundle produced a decision.

## What must survive the format 4 rebuild?

- **Module now.** Keep `rule.id` as the logical name, `rule.version` as the author's independent integer and each body separately loadable. Keep subject/link, layout, core and measurement requirements, settings and examples. **No new required coexistence field.** A format 4 module without a selector must remain usable in a future host. Hosts can pair it by id and version and compute a digest from its bytes.
- **Report now.** No new mandatory portable field. Preserve `rule`, finding `version`, `builds[id].version` and `module`, pass keys, gaps, stops and repeats. Today a gap lacks a version and a pass can be just a string. A single build per id per nested report is sufficient. Put exact settings and profile digests plus engine identity in the host's lock before relying on a decision for acceptance. A kept run already stores the inputs. A future mixed report needs a versioned envelope or build references on every occurrence. Refuse an ambiguous flat export.
- **Key now.** Keep escaping, order, targets, stations and multiplicity unchanged. A key locates the question. The build and settings identify the decision. No version suffix or occurrence number is required in the portable key.
- **Reader proof.** `P` runs `J schema.json map.json FILE`. Changing only the format marker (`format4.wasm`) gave 1, unsupported format. Adding `rule.family` to format 3 (`required.wasm`) gave 1, unknown field. Putting the same advice in a separate `lox.lineage` custom section (`hint.wasm`) gave 4, identical answers except the module digest. Never hide required routing in ignorable advice.
- **Later without rebuilding.** An external manifest can bind the original bytes to a family, applicability and role. A new host must enforce that manifest before loading. Keep a format 3 reader for archived modules and an old runtime for exact historical behaviour. Rebuilding source for format 4 cannot reproduce the old bytes.

## Decisions for Eddie

1. **Does the older playground retain an entitlement after a renovation?** Start with map pins. If mixed editions are required, make the surveyed frame's explicit edition authoritative and report unknowns.
2. **Should an acceptance ever follow a new edition automatically?** Default to review. Offer a counted, auditable transfer for unchanged evidence under a named policy.
3. **Who can end support?** Let the release owner retire a build only after the last consumer signs off and the rollback window closes. Keep replay independent of that decision.

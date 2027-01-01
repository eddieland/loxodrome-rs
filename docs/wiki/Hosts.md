# Hosts

A host runs a rule and collects its answers. Use the native host for a command or Rust program, the page for interactive edits, or plain Python to step through a rule. In the **checked pieces** API all three use compiled rules.

[[Three hosts]] explains what must agree. The [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-host-does) lists the calls. The engine owns limits and severity. Keep those decisions in [[Rules]].

Python can open one table per kind. Supply coordinates, Shapely objects or Arrow data. On a line with optional heights, NaN in the third slot means the height is unknown. The reader checks the source columns and passes typed batches to the engine, which owns its data once the map opens. In strict mode it converts at most 8,192 Arrow drawings at a time. The strict table adapter raises `SchemaError` if any row would be lost, including a source with a dangling link. Use `open_map(..., recover=True)` for partial recovery through the JSON reader. Both paths accept `covers`. On sound maps rules see the same kinds, places and values. See the [table guide](https://github.com/eddieland/loxodrome-rs/blob/main/docs/tables.md).

| | Native host | Page | Python |
| --- | --- | --- | --- |
| Runs | modules | modules | the rule as a function |
| Limits steps | yes | no, only what the module does itself | no, it has a clock |
| Limits memory | yes | no | no |
| Judges again only what an edit touched | no | no | yes |
| Runs a rule at its `when` | no, all of them | yes | no, all of them |

## In all three

**A rule starts anew for each map**, and for each example. The numbers of things and texts are those of one map. The native host and the page start the module again, and Python starts the modules with measurements again.

**One rule that stops takes no other with it.** If a module arrives twice, the first accepted rule runs once. The duplicate goes in `stopped` with the same rule id and explanation in every host. It stands in `stopped` with the reason, and the rest goes on. What it had said until then is thrown away, because half an answer looks like a whole one.

**The examples come before a map, and the caller sees to it.** `lox-judge`, `example/judge.py` and the page do. Whoever uses a library calls `check` first.

**A loaded trial reports under `tried`.** That part never makes a command fail. If the source fails to build, the file counts as an active stop even when its settings request a trial. See `a_rule_on_trial_is_seen_and_blocks_nobody` in [aside.rs](https://github.com/eddieland/loxodrome-rs/blob/main/host/tests/aside.rs).

Read `builds` once per rule id for the version, loaded module digest and any source digest. For both findings and gaps, use `key` and `subjects`. The same fields reach the Arrow table for both statuses. The engine records each link target in the piece plan so even a missing reply can name the links. Rebuild plans before exchanging work with updated workers.

## Comparing rule folders

[`lox shadow`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/results.md#try-a-candidate-folder)
takes one map snapshot and runs two source judges in separate processes.
The two builds can have the same rule id. Each report retains its own
builds, passes, skips and trial results. Only the active judgement sets
the exit after setup. A gap or a missing key cannot establish a pass.

## Checked pieces

Read [[Judging in pieces]] first for ownership, missing rows and the native fuel limit. The [engine](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge/pieces.rs) plans one JSON snapshot, including its [coverage claim](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#map-coverage). Use matching checked-host versions and open the same layout, modules in report order (measurements included), profile, newer files and budget multipliers at source, worker and merger. Use a separate instance per thread. Opening runs the examples in both orders. The rule source stays the same.

| Host | Open | See the requirements |
| --- | --- | --- |
| Rust | `loxodrome_host::pieces::Pieces::new(layout, &modules, profile, &files, &times)?` | `host.inputs()` |
| Python | `from loxodrome.rules.pieces import Pieces` then `Pieces(layout, modules, profile, files=files, times=times)` | `host.inputs` |
| TypeScript | `import { Pieces } from "./page/pieces.mjs"` then `new Pieces(core, layout, modules, {profile, files, times})` | `host.inputs` |

Use layout and profile **text**, module **bytes**, and files and multipliers keyed by rule id. For the page build `make page/pieces.wasm` and use `loadCore` from `page/core.mjs` with those engine bytes. Call `host.close()` afterwards.

1. Call `cut(snapshot, cuts, max_rows)` with map JSON **text** and two increasing lists of cuts, longitude then latitude in units of 10⁻⁹ degrees. Rust takes `&cuts`. The row budget applies separately to each job. Python and TypeScript default to 4096. To assign selected first ids, use `host.cut(snapshot, cuts, 4096, {"G": [1, 0]})` in Python or TypeScript. In Rust call `host.cut_with_owners(snapshot, &cuts, 4096, &owners)?` with `owners` a `BTreeMap<String, [usize; 2]>`. Indices are zero-based, longitude then latitude. The high cell on each axis has the index of the number of cuts. An out-of-range index or an id without a job is refused.
2. Keep `plan`. Send `plan.pieces[i]` and `rows[i]` together to one worker. Preserve all fields and keep each row as the original string. A worker needs neither the whole map nor another piece.
3. Call `work(piece, rows)` and return the receipt intact. Rust borrows both arguments. Deliver receipts in any order.
4. Call `join(plan, receipts)` at the source. Rust borrows the plan. Read `jobs` for individual verdicts and `report` for the ordinary report. The host sets deadlines and chooses when to retry. Submit one receipt per owner. Leave the receipt out when a worker dies. Cut again after an edit, even if a search used to find nothing.

The TypeScript host uses the WebAssembly engine and WebAssembly modules. A host that embeds WebAssembly directly needs to run the examples, wrap both link words and drive each job and its receipt. The ordinary page engine omits the piece calls.

Native workers have their own aggregate fuel allowance. Run whole if the host needs the same decision about when a rule runs out of fuel. Use whole for cheap rules unless timings on the host's maps show a gain.

See [Rust](https://github.com/eddieland/loxodrome-rs/blob/main/host/examples/pieces.rs), [TypeScript](https://github.com/eddieland/loxodrome-rs/blob/main/tests/pieces.ts) and [Python](https://github.com/eddieland/loxodrome-rs/blob/main/tests/pieces.py) for calls. The [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#checked-pieces) says what is checked. The [measurements](https://github.com/eddieland/loxodrome-rs/blob/main/bench/pieces/README.md) include the source and workers together.

## Native host

[`running.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/running.rs) runs modules with wasmtime. Its limits stand in the [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-module-has). Each instruction draws on a budget. Each engine word costs many steps. Otherwise a small rule could keep the engine busy while spending very little. The whole-map allowance is available from the start. The order can affect which call runs out first. See `the_order_of_the_map_does_not_matter` in [aside.rs](https://github.com/eddieland/loxodrome-rs/blob/main/host/tests/aside.rs) for a case that fits overall.

When starting a module, the host links only the words it imports. A rule that never asks for a profile pays no cost to link those words.

A call on a profile can walk both banks. The native host and profiler give it their remaining fuel before the call and debit the work afterwards. The [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#profiles-along-lines) gives the cost. A module from Python or TypeScript has its own budget as well, including in a page.

**Fuel cannot bound compilation time or the duration of a single engine call.** A search for crossings between two long lines can take time. Run unfamiliar modules in a process you can stop yourself.

The [command guide](https://github.com/eddieland/loxodrome-rs/blob/main/docs/command.md) covers shell completion and agent output. A paged result has `cli.page`. Save full JSON before comparing reports. The native host counts calls and empty returns for `unmeasured` even across workers and disk batches.

**Exit codes for `lox-judge` and `lox judge`**, first match wins.

| Code | What happened |
| --- | --- |
| 2 | Usage or setup error. Read stderr. |
| 3 | Map refused. Read the fatal problem in the JSON report on stdout, even with `--text`. |
| 1 | A regular rule was set aside. Check `stopped`. Other rules can still have findings. |
| 4 | At least one regular finding. |
| 0 | No regular findings. Check `problems`, `gaps`, `not_in_data` and `missing_tables` before claiming a pass. |

Trial results in `tried` never set the status. For scripts use `lox-judge` or `lox judge --json` directly.
The `make judge` recipe treats 4 as a successful build.

For a [kept run](https://github.com/eddieland/loxodrome-rs/blob/main/docs/keep.md), build `cargo build -p loxodrome-host --features replay --bin lox-judge` and run `target/debug/lox-judge --replay run.lox`. The optional feature adds a Rust zlib reader. The wheel uses Python’s zlib. Both feed the same checked bytes to the [host](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/keep.rs) and compare whole reports. Replay exits 0 for agreement, 1 for a difference and 2 for an unreadable run or setup error.

The engine adds each broken promise once to `findings` with a `schema.` rule,
`key`, `subjects`, `property`, `found`, `expected`, `severity` and `detail`.
A rejected row includes its one-based source `row`. A gap caused by the finding
names its key in `cause`. A usable plan can still be measured after a bad survey.
A refused map has one problem with `fatal: true`. It keeps the code and key, with nulls for unavailable fields. All verdict lists are empty.

See [[Engine]] for rejection and [[Missing values]] for affected judgements.

`lox-rs` in `cli/` puts the options, formats and exit codes of `lox` in front of the same library, for compiled rules on a machine without Python. The [page of the command](https://github.com/eddieland/loxodrome-rs/blob/main/docs/rust-command.md) has what differs. `Host::cached` keeps the native code of each module for the next process, in a folder that only the user can write. [What an entry has to prove, and what a bad one could do](https://github.com/eddieland/loxodrome-rs/blob/main/docs/rust-command.md#the-cache-of-compiled-modules). `lox-judge` is a thin command around the library ([`main.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/main.rs)). A Rust program fills a `judging::Request` and calls `judging::outcome`, which gives the report and the exit code. `--budgets` gives single rules more, and `--grants` says how much more this run is willing to give. With that, a quick run and a complete one use the same files. What was left out stands in `stopped` and is not passed over.

A program that wants to look on while a rule runs, such as the profiler, gives the host four functions ([`watch.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/watch.rs)). Without them nothing of it is in the way of a rule.

## Page

To judge a whole map in Node or a browser, install [`@eddieland/loxodrome`](https://github.com/eddieland/loxodrome-rs/blob/main/page/README.md)
from npm. The matching Python package `loxodrome` supplies `lox compile` for building a layout and rule.
The pieces API and the interactive viewer live in the checkout.

[`core.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/page/core.mjs) loads the engine, and [`rules.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/page/rules.mjs) runs modules. Neither has a dependency. The words of the engine are handed to a module as they are, one function of WebAssembly to another, so no JavaScript runs between a rule and the engine.

The table of public words belongs to the engine. A page reuses that table across maps and rules. An engine wrapped to count calls has its own table.

The schema, rows and report cross the boundary as text through one function, `call`.

**A page cannot stop a rule that runs.** The modules from Python and TypeScript stop themselves. One from Rust does not.

### Rounds

[`when.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/page/when.mjs) runs each rule at its time while somebody drags a swing. For the timing targets and API see the [guide](https://github.com/eddieland/loxodrome-rs/blob/main/docs/packages.md#when-a-rule-runs).

- **Measure in the page.** Map size and hardware affect the cost. The rule's `when` is the earliest time it can run.
- **The middle of five rounds counts.** One slow round is mostly something else that the browser did.
- **Move only the slowest rule** to the next group. Start measuring both groups again. The remaining rules may now fit their shared budget.
- **Keep that change** until `opened()` so the rule cannot bounce between groups.
- **Show the state of each answer.** It can be `up to date`, `out of date`, `not judged yet` or `not judged here`. An empty list tells you little if the swing has moved since the last check.

[`tests/when.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/when.mjs) gives it a clock of its own, so nothing there depends on how fast a computer is.

## Python

[`run.py`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome/src/loxodrome/rules/run.py) goes through the same steps and calls the rule as a function. It is there to try a rule and to look at values with the tools of Python, and as the one with which the others are compared.

**`Judge.some` starts on the rows you choose.** Give map ids by table, as in `judge.some({"post": ["A"]})`. The rule still sees the rest of the map. `run.py` turns the ids into thing numbers before the judgement, so the engine and the other hosts know nothing of a choice by id. The [table of cases](https://github.com/eddieland/loxodrome-rs/blob/main/docs/results.md#judge-only-some-rows) says what is refused and what leaves a notice.

**`Live` judges again after an edit.** Pass `record_passes=True` when constructing it to keep the current comparison keys in `live.outcome().passed`. For each judgement the engine writes down which things were read. After an edit, `Live` reruns three groups.

1. each judgement that read a thing that changed,
2. each that looked with `near` to where something is now, which it could not have read before,
3. each new thing.

The second one is easy to forget. A post that is put beside a frame was read by nobody. So the engine is asked with `judge_near`, and that works only because a rule says its `reach`. The test `test_any_edit_is_judged_like_a_new_map` makes edits at random and compares with a new map.

Give an edit a new `covers` object to replace the survey window. Use `null` to restore global scope. Leaving it out preserves the existing claim. Reconsider all subjects on a coverage change, even if no row changed.

If either side of an edit has rejected rows, reconsider all subjects. A repair can change an empty search or a count at a post that never saw the rejected row. Refusing a whole edit leaves the previous map intact.

**Plain Python uses a clock.** The default is 10 seconds for the examples of a rule ([`check.py`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome/src/loxodrome/rules/check.py)) and 60 seconds per rule in the example for a whole map ([`judge.py`](https://github.com/eddieland/loxodrome-rs/blob/main/example/judge.py)). It uses an alarm of the system ([`limit.py`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome/src/loxodrome/rules/limit.py)). This works only on the main thread on systems with alarms. On Windows or another thread it cannot interrupt an endless loop.

## Threads

A rule, its guest and its temporary drawings stay on their opening thread.
For `lox-judge --jobs N`, the main thread checks examples and settings once.
A worker opens its own handles for the same compiled modules. The engine
lends all workers one set of map columns and one spatial tree. While
the map is lent out, edits are unavailable. Whole rules keep their own
subject order, guest fuel and evidence for profile notes. The host merges
their answers in module order.

`--rule-steps ID=N` can lower the whole-rule allowance. On exhaustion
the report marks the rule stopped and gives a single open budget gap.
`--timings` shows the calls, charged steps and time for each rule by id.
On Linux x86-64 it also shows CPU time and process peak RSS to date.

For JSON output, `--spill DIR` writes sorted scratch files every 4,096
first subjects and at rule end. Only a successful rule commits its files.
A stable merge reads up to 32 runs at once per list, including any recorded
passes. One first subject can still produce a large batch. The engine also
holds validation findings in memory. See the
[measurements](https://github.com/eddieland/loxodrome-rs/blob/main/bench/full-size.md).

# Hosts

A host opens a map in the engine, runs rules on it, and puts together a report. There are three: a command and library in Rust (`host/`), a page (`page/`), and plain Python (`loxodrome/src/loxodrome/rules/`). The steps are in the [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-host-does). They give the same report for the same map, and `make test-native` and `make test-page` compare them with Python.

A host decides nothing about a rule. If you are about to write a condition on a limit or a severity in one of them, it belongs into the engine: see [[Rules]].

Python can open one Arrow or Shapely table per kind. The reader checks the source columns and passes typed batches to the engine, which owns its data once the map opens. Rules see the same kinds, places, and values as they do from JSON rows. See the [table guide](https://github.com/eddieland/loxodrome-rs/blob/main/docs/tables.md).

| | Native host | Page | Python |
| --- | --- | --- | --- |
| Runs | modules | modules | the rule as a function |
| Limits steps | yes | no, only what the module does itself | no, it has a clock |
| Limits memory | yes | no | no |
| Judges again only what an edit touched | no | no | yes |
| Runs a rule at its `when` | no, all of them | yes | no, all of them |

## In all three

**A rule starts anew for each map**, and for each example. The numbers of things and texts are those of one map. The native host and the page start the module again, and Python starts the modules with measurements again.

**One rule that stops takes no other with it.** It stands in `stopped` with the reason, and the rest goes on. What it had said until then is thrown away, because half an answer looks like a whole one.

**The examples come before a map, and the caller sees to it.** `lox-judge`, `example/judge.py` and the page do. Whoever uses a library calls `check` first.

**A rule on trial counts for nothing.** What it says stands in `tried`. That part never makes a command fail.

For both findings and gaps, use `key` and `subjects`. A gap on a link keeps its first end in `subject` for one release. The same fields reach the Arrow table for both statuses. The engine records each link target in the piece plan so even a missing reply can name the links. Rebuild plans before exchanging work with updated workers.

## Checked pieces

The [engine](https://github.com/eddieland/loxodrome-rs/tree/main/engine/src/judge/pieces.rs) can plan one JSON snapshot for several workers. Every host here runs the **compiled** modules, including Python. Use matching checked-host versions and open the same layout, modules in report order (measurements included), profile, newer files and budget multipliers at source, worker and merger. Use a separate instance per thread. Opening runs the examples in both orders. No new rule syntax.

| Host | Open | See the requirements |
| --- | --- | --- |
| Rust | `loxodrome_host::pieces::Pieces::new(layout, &modules, profile, &files, &times)?` | `host.inputs()` |
| Python | `from loxodrome.rules.pieces import Pieces` then `Pieces(layout, modules, profile, files=files, times=times)` | `host.inputs` |
| TypeScript | `import { Pieces } from "./page/pieces.mjs"` then `new Pieces(core, layout, modules, {profile, files, times})` | `host.inputs` |

Use layout and profile **text**, module **bytes**, and files and multipliers keyed by rule id. For the page build `make page/pieces.wasm` and use `loadCore` from `page/core.mjs` with those engine bytes. Call `host.close()` afterwards.

1. Call `cut(snapshot, cuts, max_rows)` with map JSON **text** and two increasing lists of cuts, latitude then longitude in units of 10⁻⁹ degrees. Rust takes `&cuts`. The row budget applies separately to each job. Python and TypeScript default to 4096.
2. Keep `plan`. Send `plan.pieces[i]` and `rows[i]` together to one worker. Preserve all fields and keep each row as the original string. A worker needs neither the whole map nor another piece.
3. Call `work(piece, rows)` and return the receipt intact. Rust borrows both arguments. Deliver receipts in any order.
4. Call `join(plan, receipts)` at the source. Rust borrows the plan. Read `jobs` for individual verdicts and `report` for the ordinary report. The host sets deadlines and chooses when to retry. Submit one receipt per owner. Leave the receipt out when a worker dies. Cut again after an edit, even if a search used to find nothing.

The TypeScript host uses the WebAssembly engine and WebAssembly modules. A host that embeds WebAssembly directly needs to run the examples, wrap both link words and drive each job and its receipt. The ordinary page engine omits the piece calls.

Native workers have their own aggregate fuel allowance. Run whole if the host needs the same decision about when a rule runs out of fuel. Use whole for cheap rules unless timings on the host's maps show a gain.

See [Rust](https://github.com/eddieland/loxodrome-rs/blob/main/host/examples/pieces.rs), [TypeScript](https://github.com/eddieland/loxodrome-rs/blob/main/tests/pieces.ts) and [Python](https://github.com/eddieland/loxodrome-rs/blob/main/tests/pieces.py) for calls. The [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#checked-pieces) says what is checked. The [measurements](https://github.com/eddieland/loxodrome-rs/blob/main/bench/pieces/README.md) include the source and workers together.

## Native host

[`running.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/running.rs) runs modules with wasmtime. Its limits stand in the [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-host-does). Each instruction takes from a budget, and each word of the engine takes many steps at once, or a rule could keep the engine busy for long with hardly any steps of its own. The budget for a whole map is there from the beginning, so the order of the things does not matter.

When starting a module, the host links only the words it imports. A rule that never asks for a profile pays no cost to link those words.

A call on a profile can walk both banks. The native host and profiler give it their remaining fuel before the call and debit the work afterwards. The [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#profiles-along-lines) gives the cost. A module from Python or TypeScript has its own budget as well, including in a page.

**Two things have no limit**: how long a module takes to compile, and how long one word takes, such as the search for crossings of two lines with very many positions. So whoever runs modules of strangers does that in a process that can be stopped. The host cannot do it for you.

`lox-judge` is a thin command around the library ([`main.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/main.rs)). `--budgets` gives single rules more, and `--grants` says how much more this run is willing to give. With that, a quick run and a complete one use the same files. What was left out stands in `stopped` and is not passed over.

A program that wants to look on while a rule runs, such as the profiler, gives the host four functions ([`watch.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/watch.rs)). Without them nothing of it is in the way of a rule.

## Page

[`core.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/page/core.mjs) loads the engine, and [`rules.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/page/rules.mjs) runs modules. Neither has a dependency. The words of the engine are handed to a module as they are, one function of WebAssembly to another, so no JavaScript runs between a rule and the engine.

The table of public words belongs to the engine. A page reuses that table across maps and rules. An engine wrapped to count calls has its own table.

Only texts need a way through memory: the schema, the rows, a report. They all go through one function, `call`.

**A page cannot stop a rule that runs.** The modules from Python and TypeScript stop themselves. One from Rust does not.

### Rounds

[`when.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/page/when.mjs) runs each rule at its time while somebody drags a swing. How to use it, and how long the rules of a time may take, is in the [README](https://github.com/eddieland/loxodrome-rs/blob/main/README.md#when-a-rule-runs). Why it does what it does:

- **It measures in the page itself.** An author cannot know how large your map is, or how fast your computer. So `when` is the first time that makes sense, and not a promise.
- **The middle of five rounds counts.** One slow round is mostly something else that the browser did.
- **Only one rule moves**, the dearest, and then both times are measured from the beginning. All rules of a time share its budget, so without that one the others may well fit.
- **A rule that moved stays there** until `opened()`. If it came back by itself, it would go back and forth.
- **Each rule says whether its answer is of this map**: up to date, out of date, not judged yet, or not judged here. The page has to show that. A swing without a finding is not clean if no rule has looked at it since it was moved.

[`tests/when.mjs`](https://github.com/eddieland/loxodrome-rs/blob/main/tests/when.mjs) gives it a clock of its own, so nothing there depends on how fast a computer is.

## Python

[`run.py`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome/src/loxodrome/rules/run.py) goes through the same steps and calls the rule as a function. It is there to try a rule and to look at values with the tools of Python, and as the one with which the others are compared.

**`Live` judges again after an edit.** For each judgement the engine writes down which things were read. After an edit, `Live` asks again:

1. each judgement that read a thing that changed,
2. each that looked with `near` to where something is now, which it could not have read before,
3. each new thing.

The second one is easy to forget. A post that is put beside a frame was read by nobody. So the engine is asked with `judge_near`, and that works only because a rule says its `reach`. The test `test_any_edit_is_judged_like_a_new_map` makes edits at random and compares with a new map.

**A clock takes the place of a budget**, since nobody counts steps in Python: 10 seconds for the examples of a rule ([`check.py`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome/src/loxodrome/rules/check.py)), and 60 in the example for a whole map ([`judge.py`](https://github.com/eddieland/loxodrome-rs/blob/main/example/judge.py)). It uses an alarm of the system ([`limit.py`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome/src/loxodrome/rules/limit.py)). Only the main thread has that, and Windows has none. Elsewhere a loop that does not end goes on.

## Threads

What the engine hands out lies on the shelves of one thread. So a rule in the native host belongs to the thread that opened it, and its type does not let it go to another one. To judge on several threads, open the map and the rules on each.

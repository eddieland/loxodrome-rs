# Watch one rule

```sh
lox watch tests/park/rules/post_clear.py --map tests/park/results.json
lox explain 'post.clear/P' tests/park --map tests/park/results.json
```

Run `lox watch RULE [FOLDER]` on trusted code. Give a file under `rules/` or its
filename and folder. Rust and TypeScript need a checkout. Map selection and
`--profile FILE` work as in `judge`. Use the same files for [explain](explain.md).

The first answer lists the examples and keys. Save to see changes. A moved
finding keeps its key. Gone needn't mean fixed. Check gaps and stopped rules.
Failing examples set the rule aside. A build error or refused map keeps the last
comparison. Ctrl-C removes the private build.

Watch builds from source with line information. In `builds` the module
digest can differ from that of `judge` even with the same source digest.
To compare two maps, judge both with the same build.
Keep the report from that build for [explain](explain.md).

`--once --json` compares with the last successful run for this rule, map and profile
in `target/watch/`. Read `build`, `examples` (empty lists pass), `judge` and `diff`.
A `missing_table` change names a table in `key` and lists the affected rule ids in `before` or `after`.
`calls` counts rule calls on the map. Without `--once`, JSON is one line per answer.

The watcher polls the rule, settings, schema, profile and map every 8 ms
and checks the rest of the project every five polls. It waits one quiet
interval, then checks the files again before printing. A save during a
build supersedes that build. Save history and the private build directory
belong to this process. Separate `--once` processes share just the previous
comparison on disk.

On Linux a Python compiler keeps the library imports warm. Each rule
import runs in a fresh child on a private copy, including on same-size edits.
In a checkout with the locked Node dependencies, TypeScript keeps its
checker open and takes a new snapshot for every edited rule. Declarations
still run in a separate process with a time limit. For a map of at least
1 MiB the checker closes before the first load to bound peak memory.
The next source edit restarts it. With inherited settings
or custom import paths the checker and module are rebuilt on each save.

## Rust previews

A live Rust preview says **Rust preview** in the terminal and
`"preview": true` in the outer JSON `build`. The module digest in
`judge.builds` identifies the bytes actually run. Watch checks the whole
crate, runs the native declaration and builds just the Wasm library in
a private Cargo target. On Linux it also keeps the compiler worker warm.
After an interrupted build or an edit that preserves an old file time,
watch discards that target. The next build can take as long as the first.

Overflow still stops a rule. The same step and memory limits apply, but
different Wasm instructions can cost different numbers of steps. Watch
checks failed examples, traps and stops again with the usual optimized
build before printing an answer. It also checks a successful preview
again if any call spends at least the per-subject allocation (100 million
steps times the budget multiplier), or the run spends half its total
allowance. These checks leave the actual limits unchanged.
They cannot prove a bound on the cost of arbitrary Rust. For a rule
near a limit, run `lox watch RULE --once --map MAP` to check the usual
build even if the preview finished. Use `lox profile` for step counts.
Watch uses the usual build if environment variables override the
`watch` or `rule` profile, change inherited debug assertions or set
`CARGO_ENCODED_RUSTFLAGS`. Cargo configuration files with custom profiles
or includes also select the usual build. On Python 3.10, without a
standard TOML reader, watch does so for any Cargo configuration file.
Only the live watcher uses the preview. It cannot be saved in a kept run
or shipped by the regular build.

See the [Rust timings and checks](../bench/rust-save.md).

## Reusing work

The watcher remembers up to four successful Wasm builds by input contents.
A change to the installed engine requires restarting the watcher.
A limit edit can reuse the open map and saved readings. The new settings
must give the same declaration as a fresh build, including the choice
between rounded and exact comparisons.

## When a map changes

Save the complete JSON map as before. Watch can apply a small set of row
replacements to the open map. It compares both snapshots, rebuilds links
and the spatial index, and checks only the calls that may have changed.
Those include readers of the old row and searches that a new neighbour
could enter. A miss is a dependency too.

An addition, removal, reordered id, coverage change or uncertain input can
require a full load. Watch also reloads periodically to release old geometry.
A changed rule body still runs on every subject. Rust and custom measurement
modules can carry state between calls, so watch reuses the map but asks
those modules again.

For at least 8,192 subjects, a full run of an independent rule with its
original settings can use up to four Wasm instances on one shared map.
The host joins consecutive batches in subject order and checks their
combined fuel. Memory growth, a stop or a doubtful fuel total requires
a fresh serial judgement. `--once` runs a full check.

See [save timings](../bench/instant.md) and the
[second-night experiment](../bench/full-size.md#second-night).

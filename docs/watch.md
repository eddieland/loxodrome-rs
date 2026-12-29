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
in `target/watch/`. Automatic map selection keeps its own history even if
a different file becomes first in `data/`. Read `build`, `examples` (empty
lists pass), `judge` and `diff`.
A `missing_table` change names a table in `key` and lists the affected rule ids in `before` or `after`.
`calls` counts rule calls on the map. Without `--once`, JSON is one line per answer.

Every save starts a new build, including a change to just the map or
profile. The watcher resolves the rule path and chooses the default map
again. It uses a new private source tree, Python interpreter and bytecode
directory, a new TypeScript checker or an empty Cargo target. A Rust
save can take as long as the first build. Without installed Node packages
the private build runs `npm ci` each time. In both cases TypeScript reads
the checkout's configuration. As in `--once`, supplied measurement Wasm
is an input. Rebuild it after editing the measurement sources.

On Linux the watcher listens for writes and renames in the checkout and
Python search paths, including new packages and link targets. The Python
worker reports file reads and path checks, TypeScript reports its lookups
and Cargo lists local dependencies. A newly discovered external input can
require another build. The watcher waits for a quiet interval and drops
a reply superseded by an observed save. If filesystem notifications are
unavailable it compares file contents, which can be much slower and
cannot detect a rewrite of identical bytes.

Keep inputs in the project where possible. Unrelated edits in the same
tree can also trigger builds. Keep logs elsewhere. Arbitrary build scripts,
native imports, external processes and network filesystems can have effects
the watcher cannot observe. Save the rule again after changes outside the
observed tree. Restart after changing the installed engine or environment.
File times never select a previous build.

The watcher compares the new Wasm, schema, measurement modules and budget
before reusing a guest. It rereads the map before reusing its index.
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

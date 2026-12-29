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

Rust keeps a private Cargo target with the usual optimization and overflow
checks. After an interrupted build or an edit that preserves an old file
time, watch discards that target. The next Rust build can take as long as
the first.

The watcher remembers up to four successful Wasm builds by input contents.
A change to the installed engine requires restarting the watcher.
A limit edit can reuse the open map and saved readings. The new settings
must give the same declaration as a fresh build, including the choice
between rounded and exact comparisons.

## Beside the editor

Run `lox watch RULE --page` for a [two-minute example](live.md). Map selection
works as above, with `map.json` beside the schema as a last resort for the
page. Only a continuing watch can open a page. The terminal stays available.
The address grants access to private data while the command runs. The server
chooses a loopback port and a fresh secret. It has no write or build routes.
All scripts and styles are local. Stop the process to close the listener.

The first good run is the baseline. Each following list counts individual
changes to findings and gaps, including repeated keys, trial changes and
moves. A gap turning into a finding removes one entry and adds another.
A missing table is shown separately. **Gone** alone says nothing about a pass.
Use ↑ and ↓ to select a change, ← and → to walk its reads, tests, exits
and limits. **First difference** returns to the deciding step. The list
arrives first. While a decision is checked, its old detail disappears.

A build failure, failing example, stopped rule or refused map leaves the
last good answer marked old. An interrupted connection also marks it old.
A saved edit that fails never becomes the next baseline. If the watch
asks for a restart, restart it before trusting a new build.

A decision must reproduce the report on both sides of the save and agree
with an uninstrumented run. The page uses the [same comparison](first-difference.md)
as a recording and skips compiler bookkeeping. **Cannot tell** means the
evidence does not support a unique pairing or a reliable source line.
For example, a moved finding can keep the same outcome. A separate settings
override in `target/try` prevents attribution. Rust's ordinary line tables
can locate reads but lack some return sites. No line is inferred from the
text of an edit. The drawing shows up to five projected things from the
observed calls, with the subject first. It can show fewer than two when
a rule reads only one. Use `lox difference` for a reduced, replayable map.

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

See [terminal timings](../bench/instant.md), [page timings](../bench/live.md) and the
[second-night experiment](../bench/full-size.md#second-night).

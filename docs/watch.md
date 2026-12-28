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
The watcher remembers up to four successful Wasm builds by input contents.
A change to the installed engine requires restarting the watcher.
A limit edit can reuse the open map and saved readings. The new settings
must give the same declaration as a fresh build, including the choice
between rounded and exact comparisons.

Changing the map bytes reopens the map and invalidates the saved readings
for the entire rule. See [save timings](../bench/instant.md) and the
[second-night experiment](../bench/full-size.md#second-night).

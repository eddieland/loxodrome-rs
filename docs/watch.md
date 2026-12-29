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

Watch polls file metadata every 40 ms (200 ms for helpers and measures) and
waits one quiet interval. A limit edit reuses the open map and saved readings.

The same applies to a final [settings block](settings-inside.md) when
all preceding bytes and other build inputs match. A saved comparison
table forces a rebuild on a source save so removing a choice takes
effect. A changed source digest can accompany the same live module.

Changing the map bytes reopens the map and invalidates the saved readings
for the entire rule. Separate `--once` processes keep the previous comparison
on disk. They do not share a live map. See the [second-night experiment](../bench/full-size.md#second-night)
for the measured costs of both kinds of reuse.

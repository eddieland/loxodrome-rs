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

Watch leaves the project alone, so it runs neither mypy nor Ruff. It can show
findings of a rule that `judge` sets aside. Run `lox check` before you commit.

Watch polls file metadata every 40 ms (200 ms for helpers and measures) and
waits one quiet interval. If the settings file is empty, watch waits
200 ms before reading it in case a save is still in progress.

If inputs change while watch judges or prepares the output, it discards
that answer. The next comparison uses the last successful answer shown.
Watch checks only between attempts whether it is two seconds behind,
so a long judgement can delay the message on stderr. If saves continue
without a pause, watch shows the latest answer once they stop.

Changing a limit in a separate settings file can reuse the module,
open map and saved readings. When you edit a Python
rule, watch rebuilds it and compares the written settings with the values
passed to `@rule`, even if you changed only one digit in `value=`.

Changing the map bytes reopens the map and invalidates the saved readings
for the entire rule. Separate `--once` processes keep the previous comparison
on disk. They do not share a live map. See the [second-night experiment](../bench/full-size.md#second-night)
for the measured costs of both kinds of reuse.

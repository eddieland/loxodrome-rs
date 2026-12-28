# Judge a map

Use the [tree folder](tutorial.md). Remove `trial = true` from
`rules/tree_load.toml` when you want the finding to count. Leave it out for the comparison that follows.
Keep the map and the settings with your result.

```bash
uv run lox judge . --map data/rows.json --json --record-passes > active.json
```

Exit **4** is expected here. B broke the limit. Look for `tree.load/B`
in `findings`, `tree.load/A` in `passed` and `tree.load/C` in `gaps`.
Without `--record-passes` you lose the evidence of which checks passed.

| Exit | Meaning, in priority order |
| --- | --- |
| 2 | Fix setup or usage. |
| 3 | The map was refused. Read `problems`. |
| 1 | A rule was set aside. Read `stopped`. |
| 4 | There are findings. |
| 0 | Check for gaps, absent tables and trials. |

[Read the report](read.md) · [Compare runs](compare.md)

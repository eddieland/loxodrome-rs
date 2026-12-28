# Test a rule

In the [tree folder](tutorial.md), open `rules/tree_load.py`.
For each edge, write a pass and a failure one unit apart.
At three apples the example needs no expected failure.
At four use `fails("B", 4, at=(0, 0))`.
Leave out the count to test `no_verdict("C", "missing_value")`.
Keep all three in uppercase `EXAMPLES`.

```bash
uv run lox check .
uv run lox try rules/tree_load.py --map data/rows.json
```

`check` runs the Python examples. `try` also builds the rule and tries
the map. Check each `wrong` against the original requirement. Review
each `look` even if the command succeeds. Work on trusted files only.
A build may reformat the source.

[Judge a map](judge.md)

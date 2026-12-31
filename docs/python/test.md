# Test a rule

In the [tree folder](tutorial.md), open `rules/tree_load.py`.
For this count, write a pass and a failure one apple apart.
At three apples the example needs no expected failure.
At four use `fails("B", 4, at=(0, 0))`.
Leave out the count to test `no_verdict("C", "missing_value")`.
Keep all three in uppercase `EXAMPLES`.

For a permit with no geometry, return `Measured(int(not permit.signed))`.
With a maximum of zero, use `fails("P", 1)` for an unsigned permit.
Omitting `at` requires no pin. This works only when every kind in the key
lacks geometry. A link to a post needs a pin. Optional drawings still count.

For an [exact limit](rounding.md#exact-comparison), test a pass and a
finding within one named unit of the edge. For example, a maximum of
1500 mm can have an expected finding of `fails("B", mm(1500.3), at=(0, 0))`.
Append `.within(mm(0.2))` to allow for a small change in the measured
value when the drawing moves. The finding must still occur.

```bash
uv run lox check .
uv run lox try rules/tree_load.py --map data/rows.json
```

`check` runs the Python examples and builds the rule as `judge` does, without changing it.
`try` also runs the examples in the built module and tries the map. Check each `wrong` against the original requirement. Review
each `look` even if the command succeeds. Work on trusted files only.
`try` and `judge` may reformat the source.

[Judge a map](judge.md)

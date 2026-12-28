# Load from tables

Use the [wheel with the Arrow and Shapely extras](install.md).
Start in a fresh project with a `rules` directory.
Run the Python blocks after the five files in one session.

```{include} ../tables.md
:start-after: "## Set up the example"
:end-before: "To [judge again without the original tables]"
```

```python
assert len(report.to_pylist()) == 2
print(report.to_pylist()[0]["key"])
```

Both posts fail. They stand about 11 cm apart. Use `recover=True`
to keep usable rows after a bad one. Read schema findings on `on.findings`
before closing the map.

[Table reference](extras.rst)

## Unknown or unassigned?

A column containing nulls needs a policy, even if every value is null.

```{include} ../tables.md
:start-after: "## What the owner says"
:end-before: "A present column of nulls"
```

One policy covers a whole column. For both meanings in one table, use
JSON rows with an omitted field for unknown and `null` for known absence.
The clearance rule never reads the age group. Both policies give the
same two findings.

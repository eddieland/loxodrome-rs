# Load from tables

Use the [wheel with the Arrow and Shapely extras](install.md).
Follow the [first three commands](tutorial.md#install-the-wheel) in a fresh
folder. Add the extras. Save these three files.

```{include} ../tables.md
:start-after: "Use `lox check .` to check the rules against their examples."
:end-before: "`rules/chute_steep.py`"
```

Check the rule from the same folder.

```bash
uv run lox check .
```

## Two posts

Start Python with `uv run python`. Keep the session open for all the
Python blocks below.

```{include} ../tables.md
:start-after: "## Two posts"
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

## Check the distinction

To see the difference, add a rule that reads the age group. Here the park
requires an assignment. A known absence breaks that rule. An unknown
assignment leaves the question open.

`rules/post_assigned.py`

```python
from kinds import Post
from loxodrome.rules import (
    AtMost,
    Example,
    Measured,
    draw,
    fails,
    no_verdict,
    rule,
)


@rule("post.assigned", version=1, limit=AtMost("max_unassigned"))
def assigned(post: Post) -> Measured:
    """Every post needs an age group."""
    if post.age_group is None:
        return Measured(1)
    return Measured(0)


EXAMPLES = [
    Example("Assigned", [draw(Post, "A", [(0, 0)], age_group="all")]),
    Example("None", [draw(Post, "B", [(0, 0)], age_group=None)], fails("B", 1, at=(0, 0))),
    Example("Unknown", [draw(Post, "C", [(0, 0)])], no_verdict("C", "missing_value")),
]
```

`rules/post_assigned.toml`

```toml
severity = "warning"
max_unassigned = 0
why = "Show which visitors can use the equipment."
```

Run the next block with the same `posts` and imports as above.

```python
park = Use(Path("."))


def check_age(policy):
    points = Table(posts, crs="OGC:CRS84", nulls={"age_group": policy})
    with closing(open_map(park.schema, post=points)) as on:
        check = Judge(on.schema, park.rule("post.assigned"))
        with closing(check):
            return check.all()


unassigned = check_age("none")
unknown = check_age("unknown")
assert unassigned.findings[0]["key"] == "post.assigned/10"
assert unknown.gaps[0]["reason"] == "missing_value"

for result in (unassigned, unknown):
    row = to_arrow(result).to_pylist()[0]
    print(row["status"], row["key"])
```

The first row shows a finding on post 10. The second shows a gap
on that same post. Post 20 has an age group in both runs.

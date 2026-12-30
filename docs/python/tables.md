# Load from tables

Use the [wheel with the Arrow and Shapely extras](install.md).
Follow the [first three commands](tutorial.md#install-the-wheel) in a fresh
folder. Add the extras. Save these three files.

The example shows how to move rows into a report. Its rule flags pairs
within 300 mm. For a clearance check, search at least as far as the
required clearance and return the measured distance.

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

```{include} ../tables.md
:start-after: "needs only the base package."
:end-before: "To use Shapely alone,"
```

```python
rows = report.to_pylist()
assert len(rows) == 2
for row in rows:
    assert row["measured"] == 0
    assert row["limit_value"] == 1500
    print(row["key"])
```

Move the second post about a metre east of the first. Record passes
to check whether either post cleared the limit.

```python
from shapely import Point

positions = [Point(120, 4), Point(120.000009, 4)]
apart = Table(
    {"id": [10, 20], "geometry": positions},
    crs="OGC:CRS84",
)
with closing(open_map(park.schema, post=apart)) as on:
    with closing(Judge(on.schema, park.rule("post.clear"))) as judge:
        answer = judge.all(record_passes=True)

assert not answer.findings and not answer.gaps
assert answer.passed == []
```

## Map your columns

- Give each row a unique id across all tables. Integer `2` and text
  `"2"` collide. If two tables start at 1, give each a distinct
  `prefix` on its `Table`. Leave the ids in links alone.
- Declare units with a column suffix such as `depth_mm`, Arrow metadata
  or `units={"depth": "mm"}`. They must agree. A schema display unit
  does not supply the input unit.
- Give table positions in WGS84 degrees, longitude first. Transform
  projected data before declaring `crs="OGC:CRS84"`. A CRS label
  cannot transform coordinates. JSON map rows use integer nanodegrees.

The [worked conversion](https://github.com/eddieland/loxodrome-rs/blob/main/docs/in-and-out.md#bring-in-the-rest)
shows how to prefix linked rows and preserve missing values.
Use `recover=True` to keep usable rows after a bad one. Read schema
findings on `on.findings` before closing the map.

[Table reference](extras.rst)

## Unknown or unassigned?

A column containing nulls needs a policy, even if every value is null.

```{include} ../tables.md
:start-after: "## What the owner says"
:end-before: "Except for geometry, a present column of nulls"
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

## Keep the original two posts

A table can change before someone investigates a finding. Save a run
while the original inputs are available. The archive contains the full
map and compiled rules. Keep it private.

```{include} ../keep.md
:start-after: "## From an open map"
:end-before: "## What travels"
```

Exit Python and replay the saved judgement from the shell.

```bash
uv run lox replay run.lox
```

Exit 0 means both findings were reproduced.
See [replay exit codes and archive contents](read.md#keep-a-run-for-replay).

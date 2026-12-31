# loxodrome

Loxodrome checks map data against rules you write in Python, TypeScript or Rust.

If you maintain a park map, you need to know which posts are too close together and where the survey leaves that question open.
Describe the features and their properties in a schema, then write each rule once.
Run the same compiled rule in a script, across the whole map overnight
or in a browser as someone edits it.

## Start an empty project

The Python package includes the Python rule compiler and the `lox` command.
With [uv](https://docs.astral.sh/uv/) in an empty folder on
[Linux or Apple silicon Macs](https://github.com/eddieland/loxodrome-rs/blob/main/docs/packages.md#wheels), run

```bash
uv init --bare --name park --python 3.12
uv add loxodrome
mkdir rules data
```

To install **loxodrome 0.2.0** alongside the matching npm package, use `uv add loxodrome==0.2.0` for the install step.

## Rules on a map of your own

The park allows three apples per young tree. A has three, B has four and
the surveyor left C's count blank. Test all three cases alongside the rule.
The examples use metres east and north. Map positions are longitude then
latitude in integer billionths of a degree.

Save these four files. Only build Python files you trust. The commands
import your code. Ruff can format it and apply fixes, including removing unused imports.

`schema.toml`

```toml
name = "park"
version = 2
crs = "OGC:CRS84"

[kind.Tree]
about = "One apple tree in the park."

[kind.Tree.geometry]
holds = "point"
required = true
about = "The base of the trunk."

[kind.Tree.apples]
holds = "whole number"
about = "Apples on this tree."
```

`rules/tree_load.py`

```python
from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule

from kinds import Tree


@rule("tree.load", version=1, limit=AtMost("max_apples"))
def tree_load(tree: Tree) -> Measured:
    """A young tree should carry at most three apples."""
    return Measured(tree.apples)


EXAMPLES = [
    Example("Enough", [draw(Tree, "A", [(0, 0)], apples=3)]),
    Example("Too many", [draw(Tree, "B", [(0, 0)], apples=4)], fails("B", 4, at=(0, 0))),
    Example("Unknown", [draw(Tree, "C", [(0, 0)])], no_verdict("C", "missing_value")),
]
```

`rules/tree_load.toml`

```toml
severity = "warning"
trial = true
max_apples = 3
why = "Protect young branches."
```

`data/rows.json`

```json
{"crs":"OGC:CRS84","tree":[{"id":"A","geometry":[0,0],"apples":3},{"id":"B","geometry":[10000,0],"apples":4},{"id":"C","geometry":[20000,0]}]}
```

Run from this directory. The first build generates `kinds.py` from the schema.

```bash
uv run lox try rules/tree_load.py
uv run lox judge . --map data/rows.json --json --record-passes
uv run lox explain tree.load/B --map data/rows.json
```

The three examples should pass. In the map report look under `tried` because
the rule is on trial. A appears in `passed`. B has a finding at `[10000, 0]`
with a count of 4 against 3. C has a `missing_value` gap for `apples`.
Remove `trial = true` to count the finding. The judge then exits with 4.

## Next steps

- Rules written for 0.1.1 still work. [Rewrite them as plain checks](https://github.com/eddieland/loxodrome-rs/blob/main/docs/rewrite-0.2.md) with old and new side by side.
- <a name="change-the-example"></a>[Change the example](https://github.com/eddieland/loxodrome-rs/blob/main/docs/many-rules.md#change-the-example) or [check a folder of rules](https://github.com/eddieland/loxodrome-rs/blob/main/docs/many-rules.md).
- <a name="read-and-write-results"></a>[Read and write results](https://github.com/eddieland/loxodrome-rs/blob/main/docs/results.md) or [bring data from tables](https://github.com/eddieland/loxodrome-rs/blob/main/docs/tables.md).
- [Compile for Node or a browser](https://github.com/eddieland/loxodrome-rs/blob/main/page/README.md). Building rules in Rust or TypeScript requires the [checkout](https://github.com/eddieland/loxodrome-rs/blob/main/RULES.md).
- <a name="measure-a-distance"></a><a name="what-it-measures"></a><a name="many-at-once"></a><a name="with-shapely"></a>[Distances, bearings, areas and Hausdorff distance](https://github.com/eddieland/loxodrome-rs/blob/main/docs/distances.md) need no rules.
- <a name="choose-a-wheel"></a><a name="build-from-source"></a><a name="state"></a>[Wheel tags and source builds](https://github.com/eddieland/loxodrome-rs/blob/main/docs/packages.md#wheels) · [What can change](https://github.com/eddieland/loxodrome-rs/blob/main/docs/rule-stability.md)

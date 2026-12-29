Write these three files. The rule counts apples and allows three per tree.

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


@rule(
    "tree.load",
    version=1,
    severity="warning",
    trial=True,
    limit=AtMost("max_apples", value=3, why="Protect young branches."),
)
def tree_load(tree: Tree) -> Measured:
    """How many apples does the young tree carry?"""
    return Measured(tree.apples)


EXAMPLES = [
    Example("Enough", [draw(Tree, "A", [(0, 0)], apples=3)]),
    Example("Too many", [draw(Tree, "B", [(0, 0)], apples=4)], fails("B", 4, at=(0, 0))),
    Example("Unknown", [draw(Tree, "C", [(0, 0)])], no_verdict("C", "missing_value")),
]
```

`data/rows.json`

```json
{"crs":"OGC:CRS84","tree":[{"id":"A","geometry":[0,0],"apples":3},{"id":"B","geometry":[10000,0],"apples":4},{"id":"C","geometry":[20000,0]}]}
```

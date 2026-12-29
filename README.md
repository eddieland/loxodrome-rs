# loxodrome

<p align="center"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/brand/logo-dark.svg">
  <img src="docs/brand/logo.svg" width="144" alt="A linocut salmon leaping over waves shaped like contour lines, above the word loxodrome">
</picture></p>

Loxodrome checks map data against rules you write in Python, TypeScript or Rust.

If you maintain a park map, you need to know which posts are too close together and where the survey leaves that question open.
Describe the features and their properties in a schema, then write each rule once.
Run the same compiled rule in a script, across the whole map overnight or in a browser as someone edits it.

## Three trees in a park

The rule reads each tree’s apple count. The park sets `max_apples = 3` in a file beside it.

```python
@rule("tree.load", version=1, limit=AtMost("max_apples"))
def tree_load(tree: Tree) -> Measured:
    """A young tree should carry at most three apples."""
    return Measured(tree.apples)
```

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/brand/trees-dark.svg">
  <img src="docs/brand/trees.svg" width="600" alt="A passes with 3 apples. B has 4, one over the limit. C has no count, so the rule gives no verdict.">
</picture>

B has one apple too many. C has no recorded count, so the rule gives no verdict.

## Run it

In an empty folder with [uv](https://docs.astral.sh/uv/) on [Linux or Apple silicon Macs](docs/packages.md#wheels), expand and run the setup first. Only build trusted rules. Python imports them and Ruff can edit them.

<details>
<summary>Install from PyPI and create the four park files (shell)</summary>

```sh
uv init --bare --name park --python 3.12
uv add loxodrome==0.1.0
mkdir rules data
cat > schema.toml <<'EOF'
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
EOF
cat > rules/tree_load.py <<'EOF'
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
EOF
cat > rules/tree_load.toml <<'EOF'
severity = "warning"
trial = true
max_apples = 3
why = "Protect young branches."
EOF
cat > data/rows.json <<'EOF'
{"crs":"OGC:CRS84","tree":[{"id":"A","geometry":[0,0],"apples":3},{"id":"B","geometry":[10000,0],"apples":4},{"id":"C","geometry":[20000,0]}]}
EOF
```
</details>

```sh
uv run lox try rules/tree_load.py
uv run lox judge . --map data/rows.json --json --record-passes > run.json
```

`try` tests three drawn examples, then checks the map. The rule is on trial, so look in `run.json` under `tried` for A in `passed`, B in `findings` and C in `gaps`.
Remove `trial = true` to make B count towards the exit status (4 for findings).

## How it works

- [Draw examples](loxodrome/README.md#rules-on-a-map-of-your-own) in metres beside a rule. Test the exact limit, the first failure and an unknown count.
- [Change a limit](docs/limits.md) without editing the function. Different age groups can have different limits.
- [Check nearby posts](tests/park/rules/post_pair.py). Posts 80 cm apart break a 1 m minimum. If both 2 m searches cross the [declared survey edge](docs/coverage.md#what-if-one-search-runs-out-of-map), this rule gives two gaps and no finding.
- [Inspect the evidence](docs/explain.md) for one finding by key, such as `tree.load/B`. A missing reading gives a gap, never a pass.
- [Compile once to WebAssembly](page/README.md). The same map, settings and module give the same verdicts across [hosts](docs/wiki/Three-hosts.md).

## Is it a fit?

Loxodrome cannot verify conditions on the ground. Skip the rule engine if you need projected coordinates or unsplit long lines. Maps can span a country, but [each feature](docs/geometry.md#a-map) must stay within 20 km of its first point and searches reach at most 20 km.

**[Distances, bearings, areas and Hausdorff distance](docs/distances.md)** · Python and Rust support global measurements without a schema or the 20 km limit.

**Status** · [PyPI](https://pypi.org/project/loxodrome/) and npm (`@eddieland/loxodrome@0.1.0`) carry the same release.
We know of no users outside the project. Keep rule sources, settings, examples and schemas. [Generated files, host interfaces and some answers at rounding limits can change](docs/rule-stability.md).

## Where next?

- **Write a rule** · [Python example](loxodrome/README.md) · [All three languages in the checkout](RULES.md) · [Skills](AGENTS.md)
- **Run checks** · [Bring your data](docs/tables.md) · [Nightly run](docs/in-and-out.md) · [Read results](docs/results.md) · [Inspection report](docs/report-file.md)
- **Build on the engine** · [Node and browser](page/README.md) · [Packages and platforms](docs/packages.md) · [Contract](contract.md) · [Source tour](CONTRIBUTING.md)

<a name="what-there-is-on-a-map"></a><a name="a-map"></a><a name="judge-a-window"></a><a name="judge-a-map-in-pieces"></a>
[Schema](docs/geometry.md#what-there-is-on-a-map) · [Map rows](docs/geometry.md#a-map) · [Survey windows](docs/coverage.md) · [Pieces](docs/large-maps.md#judge-a-map-in-pieces)<br>
<a name="rules"></a><a name="several-numbers-in-one-rule"></a><a name="limits-for-others-and-rules-on-trial"></a><a name="when-a-rule-runs"></a>
[Find and test rules](docs/many-rules.md#rules) · [Several limits](docs/limits.md#several-numbers-in-one-rule) · [Profiles and trials](docs/limits.md#limits-for-others-and-rules-on-trial) · [Browser timing](docs/packages.md#when-a-rule-runs)<br>
<a name="what-the-engine-measures"></a><a name="a-value-all-along-a-line"></a><a name="measurements-for-all-three"></a>
[Measurements](docs/geometry.md#what-the-engine-measures) · [Along a line](docs/geometry.md#a-value-all-along-a-line) · [Custom measurements](docs/geometry.md#measurements-for-all-three)

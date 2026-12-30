# loxodrome

<p align="center"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/brand/logo-dark.svg">
  <img src="docs/brand/logo.svg" width="92" alt="A linocut salmon leaping over waves shaped like contour lines, above the word loxodrome">
</picture></p>

Loxodrome checks map data against rules you write in Python, TypeScript or Rust.

When you rewrite a map check in different languages for a browser editor, a nightly job and a script, the results can disagree. A check can even pass silently when a fact it needs is missing.

Describe the map in a schema and write each rule once. The same compiled rule runs in all three places. If it can’t decide, Loxodrome reports a gap.

**Are the posts at least a metre apart?** This [Python rule](docs/plain-checks.md#judge-a-pair)
checks each pair once, smaller id first. The search includes posts exactly one metre apart.

```python
@rule("post.pair", version=1, each=pairs(Post, within=m(1)))
def post_pair(
    post: Post,
    other: Post,
    min_apart_mm: AtLeast[Length] = limit(round_to=mm(1)),
) -> Result:
    """Leave room between posts. Report a close pair once."""
    return check(distance(post, other) >= min_apart_mm, other=other)
```

`within` sets the search radius, while `min_apart_mm = 1000` in the settings file sets the smallest allowed distance.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/brand/posts-dark.svg">
  <img src="docs/brand/posts.svg" width="620" alt="A and B are 80 cm apart, short of the 1 m minimum. C’s search crosses the survey edge, so there’s no verdict for C.">
</picture>

A and B are **80 cm apart**. C gets **no verdict** because its search crosses the survey edge you set in [`covers`](docs/coverage.md). Without `covers`, Loxodrome assumes a complete map and can miss a violation at the edge.

For worldwide **[distances, bearings, areas and Hausdorff distance](docs/distances.md)** without a schema, use Python or Rust.

## Run it

The pair example uses the 0.2.0 sources. Start at the root of this checkout
with [uv](https://docs.astral.sh/uv/) and [rustup](https://rustup.rs/).
For the published package, try the [tree example](loxodrome/README.md#rules-on-a-map-of-your-own).
Only build trusted rules. Python imports them and Ruff can edit them.

<details>
<summary>Build the package and create the four survey files (shell)</summary>

```sh
uv sync --locked
mkdir park && cd park
mkdir rules data
cat > schema.toml <<'EOF'
name = "park"
version = 1
crs = "OGC:CRS84"
[kind.Post]
about = "A post on the survey."
[kind.Post.geometry]
holds = "point"
required = true
about = "The centre of the post."
EOF
cat > rules/post_pair.py <<'EOF'
from loxodrome.rules import AtLeast, Example, Length, Result, check, distance, draw, fails, limit, m, mm, pairs, rule
from kinds import Post

@rule("post.pair", version=1, each=pairs(Post, within=m(1)))
def post_pair(
    post: Post,
    other: Post,
    min_apart_mm: AtLeast[Length] = limit(round_to=mm(1)),
) -> Result:
    """Leave room between posts. Report a close pair once."""
    return check(distance(post, other) >= min_apart_mm, other=other)

A = draw(Post, "A", [(0, 0)])
EXAMPLES = [
    Example("Just enough", [A, draw(Post, "B", [(1, 0)])]),
    Example("Too close", [A, draw(Post, "B", [(0.999, 0)])], fails("A@B", mm(999), at=(0, 0), other=(0.999, 0))),
]
EOF
cat > rules/post_pair.toml <<'EOF'
severity = "warning"
trial = true
min_apart_mm = 1000
why = "Leave a passage between posts."
EOF
cat > data/rows.json <<'EOF'
{"crs":"OGC:CRS84","covers":{"shell":[[-15000,-15000],[34000,-15000],[34000,15000],[-15000,15000]]},
 "post":[{"id":"A","geometry":[0,0]},{"id":"B","geometry":[7187,0]},{"id":"C","geometry":[30000,0]}]}
EOF
```
</details>

```sh
uv run lox try rules/post_pair.py
uv run lox judge . --map data/rows.json --json --record-passes > run.json
```

`try` tests two drawings, then checks the survey. The rule is on trial, so look in `run.json` under `tried` for `post.pair/A@B` in `findings` and `post.pair/C` in `gaps` (`outside_coverage`). Remove `trial = true` to make the finding count towards the exit status (4 for findings).

From the same folder, try `uv run lox init mill` and `uv run lox help judge`.
See [the command guide](docs/command.md) for shell completion and exit codes.

## How it works

- [Measure bends](docs/geometry.md#turns-at-corners) with `turns(line)` or compare two bearings with `angle_between(a, b)`. Set a limit in degrees or millidegrees.
- [Require a link](RULES.md#links-and-searches) when every walk must name a kerb. The schema flags broken rows before rules run.
- [Count links or distinct sources](docs/geometry.md#what-a-reverse-list-holds) when porting a rule.
- [Draw examples](docs/geometry.md) in metres beside a rule. Test a pair exactly a metre apart and one a millimetre short. See how to [pin a finding at equal distances](docs/nearest.md).
- [Check a partly surveyed map](docs/geometry.md#optional-drawings). An unlocated post could be the closest one. A missing optional drawing gives a gap if the rule needs it for a pin. See how to [import drawings from tables](docs/tables.md#when-a-drawing-is-missing).
- An [unsigned permit](tests/park/rules/permit_signed.py) gives a finding without a map pin. Use `fails("P", 1)` when no kind in the key declares geometry.
- [Change a limit](docs/limits.md) without editing the function. Keep the search wide enough for every allowed limit.
- [Compare a port](docs/fuzz.md) with the old check on generated maps. The default search includes extra maps for later exceptions. Check schema refusals and any unreached exceptions.
- [Inspect the evidence](docs/explain.md) for one finding by key, such as `post.pair/A@B`.
- [Compile once to WebAssembly](page/README.md). The same map, settings and module give the same verdicts across [hosts](docs/wiki/Three-hosts.md).

## Is it a fit?

- If your data has no geometry or links, ordinary table checks may be enough.
- For planar coordinates, use a tool that works in your projection. Loxodrome takes longitude and latitude.
- For a one-off question, a spatial query may be quicker than writing a schema and a rule.

Loxodrome checks the data you supply. It cannot verify conditions on the ground. A map can span a country. In the rule engine, each [feature](docs/geometry.md#a-map) must stay within 20 km of its first point, and searches reach at most 20 km.

**Status** · [PyPI](https://pypi.org/project/loxodrome/) (`loxodrome==0.1.1`) and npm (`@eddieland/loxodrome@0.1.1`) carry the same release.
We know of no users outside the project. Keep rule sources, settings, examples and schemas. [Generated files, host interfaces and some answers at rounding limits can change](docs/rule-stability.md).

## Where next?

| Task | Start here | Reference |
| --- | --- | --- |
| Describe your data | <a name="what-there-is-on-a-map"></a>[Schema](docs/geometry.md#what-there-is-on-a-map) · <a name="a-map"></a>[Map rows](docs/geometry.md#a-map) · [Whole numbers](contract.md#whole-numbers-on-input) | [Tables](docs/tables.md) · <a name="judge-a-window"></a>[Survey windows](docs/coverage.md) |
| Write a rule | <a name="three-trees-in-a-park"></a>[Python exercise](loxodrome/README.md) · [Choose a language](docs/languages.md) · [Rule examples](RULES.md) · [Text tests in this checkout](RULES.md#text-on-notices) | <a name="rules"></a>[Find and test rules](docs/many-rules.md#rules) · [Skills](AGENTS.md) |
| Set limits | <a name="several-numbers-in-one-rule"></a>[Several limits](docs/limits.md#several-numbers-in-one-rule) | <a name="limits-for-others-and-rules-on-trial"></a>[Profiles and trials](docs/limits.md#limits-for-others-and-rules-on-trial) |
| Run checks | [Nightly run](docs/in-and-out.md) · <a name="judge-a-map-in-pieces"></a>[Split a map](docs/large-maps.md#judge-a-map-in-pieces) | [Results](docs/results.md) · [Inspection report](docs/report-file.md) |
| Measure features | <a name="what-the-engine-measures"></a>[Geometry](docs/geometry.md#what-the-engine-measures) · <a name="a-value-all-along-a-line"></a>[Along a line](docs/geometry.md#a-value-all-along-a-line) | [Join places with `line_through`](docs/python/write.md#join-places) · <a name="measurements-for-all-three"></a>[Custom measurements](docs/geometry.md#measurements-for-all-three) |
| Build on the engine | [Node and browser](page/README.md) · <a name="when-a-rule-runs"></a>[Browser timing](docs/packages.md#when-a-rule-runs) | [Contract](contract.md) · [Source tour](CONTRIBUTING.md) |

Take the [first by id](RULES.md#first-by-id) with `in_order(walk.beside)`. A reading can come first, with id breaking ties.
Follow [connected walks](RULES.md#connected-walks) with `reachable(walk, lambda w: w.beside)`, excluding the start.

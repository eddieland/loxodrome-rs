# Write a rule

Decide what to measure before choosing the limit. A rule checks one
kind of thing at a time. The schema gives that thing its fields.
The Python function measures it. A TOML file beside the function sets
the limit and explains why it matters.

## Choose the comparison

| Allowed answers | Limit |
| --- | --- |
| Three or fewer | `AtMost("max_apples")` |
| Three or more | `AtLeast("min_apples")` |
| Fewer than three | `Below("max_apples")` |
| More than three | `Above("min_apples")` |

For a count, return `Measured(tree.apples)` as in the
[tree rule](tutorial.md#write-four-files). For a length, choose a unit
in the limit name. The engine [rounds](rounding.md) by default.
Use `AtMost("max_gap_mm", Length, exact=True)` to compare the full
reading and keep the setting in millimetres.

## Give a landing a depth

Here a landing needs at least 300 mm of sand. A rubber mat needs no sand.
Follow the [installation steps](tutorial.md#install-the-wheel) in a new
folder named `landing`. Save these three files.

`schema.toml`

```{literalinclude} ../../example/nightly/schema.toml
:language: toml
:end-before: [kind.Chute]
```

## Measure the sand

Put one decorated function in a file under `rules/`. Give it a unique
id. Its first parameter names the generated kind. Here an explicit
`None` means a mat. Return `Measured.nothing()` to skip the comparison.
An omitted depth is unknown. Reading it gives a [gap](gaps.md).

`rules/pit_depth.py`

```{include} ../in-and-out.md
:start-after: "A lowercase list gave our second park **zero examples**."
:end-before: "Put the number and its reason"
```

## Set the limit

Give the settings the same file name ending in `.toml`.
For a new rule on a real run, add `trial = true` until you trust it.

`rules/pit_depth.toml`

```{include} ../in-and-out.md
:start-after: "Put the number and its reason in `rules/pit_depth.toml`."
:end-before: "Run this beside your schema."
```

Run the examples from the folder with `schema.toml`.

```bash
uv run lox check .
```

Expect two examples for `pit.depth`. The first passes at 300 mm.
The second fails at 299 mm.

## Join places

A walk has links to two kerbs. Import `line_through` from
`loxodrome.rules` and `own_crossings` and `place_along` from your
generated kinds. The wheel has everything you need.

```python
left, right = walk.left, walk.right
ring = line_through(left.places() + right.places()[::-1] + [left.start()])
hits = own_crossings(ring)
```

The joins can cross even when neither kerb touches the other.
`line_through` checks the whole path for two distinct places on the
plan grid. A collapsed kerb and a good one can still form a simple
triangle. The [park rule](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/walk_outline.py)
checks each kerb separately for that reason.

For a pin between the kerbs, take half the length three times.
The first two places are on the kerbs. The third is on the join.

```python
def half(line: Line) -> Place:
    spot = place_along(line, line.length() * 0.5)
    if spot is None:
        raise NoVerdict("too_short", line)
    return spot


across = line_through([half(left), half(right)])
return Measured((left.length() + right.length()) * 0.5).at(half(across))
```

Import `Line`, `Place`, `NoVerdict` and `Measured` from
`loxodrome.rules`. Put the helper outside the rule. The finding names
the walk. Use `left.name_in_finding()` to include the left kerb too.

Give at least two places from this judgement, in order. Use
`kerb.start()` for a place, since `kerb.geometry.start()` gives a
survey vertex. Repeats are kept. A line that shrinks to one point on
the plan grid or has a place over 20 km from the first gives
`too_short`. You can measure the plan even if both kerbs lack heights.
A height at a vertex needs only that sample. Between vertices it needs
both. A `missing_height` gap names the source kerb in `about`. The walk
remains the subject. Use the line for measurements, never as
the centre of a nearby search, even through a place on it.

[Test a rule](test.md) · [Rule reference](rules.rst)

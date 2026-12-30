# Write a rule

Decide what to measure before choosing the limit. A rule checks one
kind of thing at a time. The schema gives that thing its fields.
The Python function measures it. The decorator sets the limit and explains
why it matters.

## Choose the comparison

Add `why` to each of these limits to explain the number to a reviewer.

| Allowed answers | Limit |
| --- | --- |
| Three or fewer | `AtMost("max_apples", value=3)` |
| Three or more | `AtLeast("min_apples", value=3)` |
| Fewer than three | `Below("max_apples", value=3)` |
| More than three | `Above("min_apples", value=3)` |

For a count, return `Measured(tree.apples)` as in the
[tree rule](tutorial.md#write-three-files). For a length, choose a unit
in the limit name. The engine [rounds](rounding.md) by default.
Use `AtMost("max_gap_mm", Length, value=300, exact=True)` to compare the full
reading and keep the setting in millimetres.

## Give a landing a depth

Here a landing needs at least 300 mm of sand. A rubber mat needs no sand.
Follow the [installation steps](tutorial.md#install-the-wheel) in a new
folder named `landing`. Save these two files.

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
:end-before: "Run this beside your schema."
```

## Set the limit

Give the number once on the limit with a reason in `why`. Its name tells the engine the unit
and lets profiles override it. Set `severity` on `@rule`. Add `trial=True`
to collect evidence while you review a new rule. Write literal settings,
including inside ranges and exceptions. A `Length` limit ending in `_mm` can take
`value=mm(300)` or `value=300`.
Use a [separate settings file](https://github.com/eddieland/loxodrome-rs/blob/main/docs/settings-decorator.md)
for shared schema numbers, rules in several languages or independent review.

Run the examples from the folder with `schema.toml`.

```bash
uv run lox check .
```

Expect two examples for `pit.depth`. The first passes at 300 mm.
The second fails at 299 mm.

[Test a rule](test.md) · [Rule reference](rules.rst)

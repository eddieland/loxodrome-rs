# Write a rule

Decide what to measure before choosing the limit. A rule checks one
kind of thing at a time. The schema gives that thing its fields.
The Python function measures it. A TOML file beside the function sets
the limit and explains why it matters.

## Find a measurement

Run `lox find . --words crosses itself` beside `schema.toml`. With a line
or an area, you can find crossings even before any rule uses them.
Import generated functions from `kinds.py`, for example
`from kinds import own_crossings`. A kerb crosses or touches itself if
`len(own_crossings(kerb)) > 0`. A closed line alone does not count.

| What do you want to know? | Which word? |
| --- | --- |
| Where a line or border crosses itself | `own_crossings` |
| Where two lines or borders touch or overlap | `crossings` |
| How far apart two drawings are | `distance_to` |
| Width along two sides, nearest or paired | `nearest_gap`, `paired_gap` |
| Which neighbours are closest | `near` |
| Direction at a bend and the change in direction | `line_direction_deg`, `turn_deg` |
| Steepest slope along a surveyed line | `heights`, `max_rate` |
| A stretch between two offsets | `between` |

Call `distance_to` on a drawing or place. Import `near`, `nearest_gap`,
`paired_gap` and `heights` from `loxodrome.rules`. On a profile, try
`heights(line).between(start, end).max_rate()` for the greatest absolute slope.

Write a custom measurement in Rust when the available words fall short and
you need one implementation shared across rule languages.
Building it needs a checkout, as shown in
[Measurements for all three](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md#measurements-for-all-three).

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

[Test a rule](test.md) · [Rule reference](rules.rst)

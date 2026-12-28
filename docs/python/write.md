# Write a rule

Start with the [tree files](tutorial.md#write-four-files). Choose a stable
rule id such as `tree.load`. Put one decorated function in each file under
`rules/`. Give its settings the same file name ending in `.toml`.

## Choose the comparison

| Allowed answers | Limit |
| --- | --- |
| Three or fewer | `AtMost("max_apples")` |
| Three or more | `AtLeast("min_apples")` |
| Fewer than three | `Below("max_apples")` |
| More than three | `Above("min_apples")` |

Put the number, severity and reason in the settings file. Keep
`trial = true` until you trust the results.

## Return the measurement

For a count, return `Measured(tree.apples)`. For a length, choose a unit
in the limit name, for example `AtMost("max_length_mm", Length)`.
The engine [rounds](rounding.md) before it compares.

Use `Measured.nothing()` when the check does not apply.
If the rule applies but you lack the count, let the read give a [gap](gaps.md).

[Check the boundary](test.md) · [Rule reference](rules.rst)

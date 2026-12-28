# What is a gap?

A gap means a check could not reach a verdict. It counts as neither a
pass nor a finding.

```{include} ../wiki/Missing-values.md
:start-after: "# Unknown, none and zero"
:end-before: "**Zero is a reading.**"
```

## Zero can skip a comparison

The [swing rule](https://github.com/eddieland/loxodrome-rs/blob/main/example/playground/rules/swing_room.py)
knows that a swing with zero seats needs no division. It returns
`Measured.nothing()`. The example test succeeds because it expects no
comparison. There is no finding, gap or passing key. Omit the seat count
and the rule gets a `missing_value` gap.

## Which part is missing?

```{include} ../wiki/Missing-values.md
:start-after: "## Which part is missing?"
:end-before: "```mermaid"
```

[Read a report](read.md)

# What is a gap?

A gap means a check could not reach a verdict. It counts as neither a
pass nor a finding.

```{include} ../wiki/Missing-values.md
:start-after: "# Unknown, none and zero"
:end-before: "**Zero is a reading.**"
```

## A required link is missing

An omitted or empty [required link](write.md#require-a-link) gives
`schema.required_link` when the map loads. Each rule on that row gets a
`schema` gap with the finding’s key in `cause`, even for a kind without
geometry. A valid [finding without a pin](test.md) has `no_place` set
to true. The schema finding has no such flag.

For a reverse list or `incoming`, an omitted list can hide a source and
block the read with the same cause. A known empty list contributes zero
entries. The schema rejects the source row in both cases.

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

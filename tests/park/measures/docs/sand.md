Follow the destination link once. Explicitly absent sand is
`Ok(None)`. No test is made that the chute actually ends inside
that pit.

# Errors
An unknown link, an unavailable pit or an omitted depth gives a gap.

# Panics
Reading the link natively calls an engine stub.

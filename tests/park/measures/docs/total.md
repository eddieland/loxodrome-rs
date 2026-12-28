Sum the lengths in input order. Multiply by the repeat count
(doubled if requested), then add `share` times the plan length.
Even with no lengths, the share still counts. It is a factor,
with no clamp to 0 through 1. Arithmetic uses `f64` without snapping
to whole micrometres. Above 2⁵³ adjacent counts can round together.

# Errors
No gap is returned here. A non-finite result stops the module
when it passes the answer back.

# Panics
Negative count, doubling above `i64::MAX / 2` with overflow checks,
or a native read of the line.

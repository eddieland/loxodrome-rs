To a position, return a [`Length`] directly. Use the local plane up
to 20 km chord distance and the straight Earth chord beyond that.
Equal positions give zero. Heights play no part. To a drawing,
measure before rounding the nearest pin. The two calls below
can therefore disagree.

```no_run
# use loxodrome_rules::{Known, Length, Line, Place};
// Reading a map requires the WebAssembly imports.
fn gaps(gate: Place, rail: impl Line) -> Known<(Length, Length)> {
  Ok((
    gate.distance_to(rail)?,
    gate.distance_to(rail.nearest(gate)?),
  ))
}
```

# Errors
Only for a drawing. Missing geometry or a separation outside the
local plane gives a gap.

# Panics
Reading a position natively invokes a stub.

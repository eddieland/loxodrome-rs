Pair equal fractions of the two chord lengths. Turn the right side
to reduce the sum of end distances. See [tie rules](https://github.com/eddieland/loxodrome-rs/blob/main/docs/wiki/Along-a-line.md).
The merge takes linear time and space.

```no_run
# use loxodrome_rules::{Known, Line, Reading, paired_gap, meters};
// The host supplies surveyed lines and profile storage.
fn narrowest(rail: impl Line, path: impl Line) -> Known<Reading> {
  paired_gap(rail, path)?.up_to(meters(5.0))?.min()
}
```

# Errors
Either side is empty, disconnected, upright or too far away.
# Panics
A native call, stale handle or exhausted [`Profile`] storage.

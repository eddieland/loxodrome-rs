The true value is at least this large. If both outcomes remain
possible, record `reason` on `about`. A horizon needs a declaration.

```
use loxodrome_rules::{Measured, Reason, Thing, measured};
fn tally(seen: i64, last: impl Thing) -> Measured<i64> {
  measured(seen).lower_bound(Reason::MissingLink, last)
}
```

# Panics
An empty or already bounded answer.

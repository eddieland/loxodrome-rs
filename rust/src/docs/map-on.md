Blame a specific row when a measurement cannot decide.

```
use loxodrome_rules::{Judged, NoVerdict, Reason, Thing, measured};
fn count(post: impl Thing, tally: Option<i64>) -> Judged<i64> {
  let n = tally.ok_or_else(|| NoVerdict::on(Reason::CannotMeasure, post))?;
  Ok(measured(n))
}
```

Plan once at the source and send each manifest with its rows.
Exhausting `budget` can block a job without failing the cut.

```
# fn main() -> Result<(), String> {
use loxodrome_engine::pieces::{Cuts, cut};
use serde_json::json;
# let mut layout = json!({"format":3, "crs":"OGC:CRS84", "name":"park",
#     "version":1, "limits_by":[], "quantities":{}, "kinds":[]});
# layout["digest"] = json!(loxodrome_digest::of_layout(&layout));
let cuts: Cuts = [vec![0], vec![]];
let park = cut(
  &layout.to_string(),
  r#"{"crs":"OGC:CRS84"}"#,
  &[],
  &cuts,
  100,
)?;
assert!(park.plan.pieces.is_empty());
# Ok(())
# }
```
Cut a JSON snapshot, keeping the first position of a row on the high
side of a tie. Expansion has a row budget per job.

# Errors
Refuses invalid rows, cuts, duplicate rule ids or a different schema.

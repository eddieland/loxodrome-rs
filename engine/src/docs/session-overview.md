only for this judgement. A geometry ticket is negative by design.

Check each word's failure value. A missing measurement often gives
NaN or −1. [`why`] consumes the reason. After a geometry read,
[`read_status`] distinguishes a blocked judgement from a bad ticket.
For the full sequence see [`crate::judge`] and the
[module contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md).

```
use loxodrome_engine::session::{list_add, list_at, list_count, list_new};
let steps = list_new();
assert!(list_at(steps, 0).is_nan());
assert_eq!(list_add(steps, 3.), 1);
assert_eq!(list_count(steps), 1);
assert_eq!(list_at(steps, 0), 3.);
```

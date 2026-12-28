Offset an origin (latitude then longitude in degrees) by [east, north]
metres after rotating the offsets left by `turned_deg`. Use finite angles.
Returns `None` outside ±89° latitude, ±180° longitude or 20 km radius.
Rounds the origin and up to 30 corrections to whole nanodegrees.
Longitude wraps during correction. No convergence error is returned.

```
use loxodrome_engine::measure::{Home, drawn_at};
let gate = drawn_at(0., 0., 0., [0., 0.]).unwrap();
let seat = drawn_at(0., 0., 90., [1., 0.]).unwrap();
assert!(seat.position.lat_ndeg > 0);
let um = Home::at(&gate).distance_um(&gate, &seat);
assert!((um - 1_000_000.).abs() < 100.);
assert!(drawn_at(90., 0., 0., [0., 0.]).is_none());
```

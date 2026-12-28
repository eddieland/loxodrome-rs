Check the coordinate order on both sides of the binding. A map row uses
longitude then latitude in nanodegrees. A distance point takes latitude
first in degrees.

```
use loxodrome_rs::{Point, geodesic_distance};
let [lon, lat] = [1_000_000_000_i64, 51_000_000_000];
let gate = Point::new(lat as f64 / 1e9, lon as f64 / 1e9).unwrap();
let same = Point::new(51., 1.).unwrap();
assert_eq!(geodesic_distance(gate, same).unwrap().meters(), 0.);
```

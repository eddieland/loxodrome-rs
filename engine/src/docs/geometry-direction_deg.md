Clockwise degrees in [0, 360) relative to local north at the first
place. Equal projected micrometre coordinates give `Ok(None)`.

```
use loxodrome_engine::geometry::direction_deg;
use loxodrome_engine::measure::drawn_at;
let gate = drawn_at(51., 1., 0., [0., 0.]).unwrap();
let pond = drawn_at(51., 1., 0., [8., 0.]).unwrap();
assert_eq!(direction_deg(&gate, &gate), Ok(None));
assert!((direction_deg(&gate, &pond).unwrap().unwrap() - 90.).abs() < 0.01);
```

# Errors
If the chord exceeds 20 km.

Use the first two grid points. Return distance in micrometres and
the clamped fraction as an exact numerator and denominator. Equal ends
give `0/1`. Use local coordinates so integer products fit in `i128`.

```
use loxodrome_engine::frame::nearest_on_segment;
let path = [[0, 0], [8_000_000, 0]];
let (gap, n, d) = nearest_on_segment([4_000_000, 30], &path);
assert_eq!(gap, 30.);
assert_eq!(2 * n, d);
```

# Panics
Fewer than two points, or integer overflow with checks enabled.

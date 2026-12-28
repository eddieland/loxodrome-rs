How far two shapes are apart, in micrometers: 0 if they meet or one lies in
the other. `None` if that is more than `within`, or one has no positions.
Use a nonnegative limit in micrometres. Includes equality. Edge pairs
can take quadratic work.

```
use loxodrome_engine::nearby::apart_um;
let gate = (vec![[0, 0]], false);
let path = (vec![[3, -1], [3, 1]], false);
assert_eq!(apart_um(&gate, &path, 3.), Some(3.));
assert_eq!(apart_um(&gate, &path, 2.), None);
```

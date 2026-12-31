Signed micrometres in `f64`. Units are `um`, `mm`, `cm`, `m`, `km`,
`in` and `ft`. Constructors and arithmetic keep fractions. Only send finite results
to the engine.

```
use loxodrome_rules::{Length, Value, meters, mm};
let beam = Length::new(3.0, "ft");
assert_eq!(beam.count("in"), 36.0);
assert_eq!(meters(1.5), mm(1500.0));
assert_eq!((mm(0.001) / 2_i64).base(), 0.5);
assert_eq!(Length::new(-0.5, "um").base(), -0.5);
```

# Panics
Division by zero, including a negative floating-point zero.

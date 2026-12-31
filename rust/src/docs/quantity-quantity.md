Define a distinct arithmetic type for a schema quantity. Include
one unit with factor 1. Give each other factor in that unit.
`new` and the operators keep fractional base units. Division by zero panics.

```
use loxodrome_rules::{Value, quantity};
quantity!(Time, &[("ms", 1.0), ("s", 1000.0)]);
assert_eq!(Time::new(1.5, "s").base(), 1500.0);
```

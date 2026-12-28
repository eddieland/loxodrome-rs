Floating division without rounding to a count. Non-finite operands
can produce `Ok(NaN)` or infinity. Use [`checked_round`] for counts.

```
use loxodrome_rules::{AnyThing, NoVerdict, Reason, Thing, checked_round, divide};
let post = AnyThing::at(0);
assert_eq!(
  divide(5.0, 2.0, post).and_then(|v| checked_round(v, post)),
  Ok(3)
);
assert_eq!(
  divide(1.0, -0.0, post),
  Err(NoVerdict::on(Reason::Arithmetic, post))
);
```

# Errors
Either sign of zero in the denominator gives an arithmetic gap.

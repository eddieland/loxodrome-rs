Only the open interval fails. Both endpoints use the same unit and
must leave at least one whole value inside. Give one measurement.
Test a pass at each end and a failure one unit in from each end.

```
use loxodrome_rules::{Band, Length, Rule};
const GAP: Rule<Length> = Rule::new("rail.gap", 1, Band("level_mm", "clear_mm"));
```

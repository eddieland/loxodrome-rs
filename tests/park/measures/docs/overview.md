Implement the park's custom measurements once for rules in all three
languages. These fixtures include deliberate traps. Keep map reads
inside the host. Use [`kinds::Chute`], [`kinds::Post`] and
[`kinds::Slide`] with [`loxodrome_rules::Known`] to distinguish
a known absence from a gap.

```
use park_measures::{how_many, for_toddlers};
assert!(matches!(how_many(vec![]), Ok(0)));
assert!(matches!(for_toddlers(vec![]), Ok(true)));
```

`make measures` builds the module. See the
[declarations](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/schema.toml) for the units and
[geometry](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md) for surveys. Lengths use
floating-point micrometres. A position-to-position distance ignores
height. It uses the local plane up to 20 km by chord and the Earth
chord beyond. See [`loxodrome_rules::Place::distance_to`].

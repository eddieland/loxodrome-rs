The name points to a whole number in the adjacent TOML file.
For [`Length`] the suffix names the comparison unit, as in `min_gate_mm`.
The engine divides by the unit factor and rounds to the nearest integer, binary halves away from zero. See [the comparison](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/rule.rs) and [whole](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/rows.rs). For counts use `i64`.
These constructors only record names. The build checks settings.

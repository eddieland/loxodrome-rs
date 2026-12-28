The name points to a whole number in the adjacent TOML file.
For [`Length`] the suffix names the comparison unit, as in `min_gate_mm`.
The engine divides the reading by the unit factor, then rounds to the
nearest whole count. Halfway values round away from zero. For a maximum
of 1 mm, 1,499 µm passes and 1,500 µm fails. See
[the comparison](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge.rs)
and [the tie rule](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/rows.rs).
For counts use `i64`.
These constructors only record names. The build checks settings.

The name points to a whole number in the adjacent TOML file.
For [`Length`] the suffix names the comparison unit, as in `min_gate_mm`.
By default the engine divides the reading by the unit factor, then rounds to the
nearest whole count. Halfway values round away from zero. For a maximum
of 1 mm, 1,499 µm passes and 1,500 µm fails. See
[the comparison](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge.rs)
and [the tie rule](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/rows.rs).

Use `AtMost::<Length>("max_gap_mm").exact()` to compare the full reading.
At the same maximum, 1,000 µm passes and 1,499 µm fails as 1.499 mm.
There is no allowance for the drawing grid. You can also set
`max_gap_mm = "exact"` under `[comparison]` in the adjacent file.
An explicit [`Limit::exact`] or [`Limit::rounded`] must agree with that file.
For counts use `i64`. The choice makes no difference to counts.
These constructors only record names. The build checks settings.

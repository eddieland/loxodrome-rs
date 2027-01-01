Walk consecutive plan chords from the start in micrometres. Use a
finite offset. More than 1 µm outside the line gives `Ok(None)`. Up to
there the last vertex is the end, also where the rounded sum of many edges
([`length_um`](crate::measure::length_um)) falls short of the line.
An exact station wins, then a vertex within 1 µm. Interior fractions
round to multiples of 2⁻⁴⁰ before [`crate::frame::along_segment`].
The scan stops at the requested edge. See the short-edge tests in
[geometry_tests](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/geometry_tests.rs).

# Errors
[`TooShort`] if there are no vertices.

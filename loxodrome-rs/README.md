# loxodrome-rs

Measure the shorter arc between two points or compare two surveys.
Give latitude first and longitude second, both in degrees. Read metres.

The default is a sphere of radius 6,371,008.8 m. Choose
`geodesic_distance_on_ellipsoid(Ellipsoid::wgs84(), a, b)` for WGS84.
With heights, `geodesic_distance_3d` measures a straight chord.
Path comparisons use samples. Check the spacing before interpreting a result.

[Examples and accuracy](https://docs.rs/loxodrome-rs/)
· [Models and search](https://github.com/eddieland/loxodrome-rs/blob/main/docs/wiki/Distances.md)
· [MIT licence](LICENSE)

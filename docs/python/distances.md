# Measure distances

Use the [base wheel](install.md). No map or rule is needed. The first
example compares two points on the equator. Expect about 111,195 metres
and a forward bearing of 90 degrees at both ends.

```{include} ../../loxodrome/README.md
:start-after: "## Measure a distance"
:end-before: "## Many at once"
```

[Distances and shapes](geometry.rst)

## When the surface matters

```{include} ../wiki/Distances.md
:start-after: "When the sphere is not exact enough |"
:end-before: "## Hausdorff distance"
```

```python
from loxodrome import Point, geodesic_distance_on_ellipsoid

a = Point(lat=0, lon=0)
b = Point(lat=0, lon=1)
assert round(geodesic_distance_on_ellipsoid(a, b)) == 111319
```

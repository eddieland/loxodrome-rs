# Findings from the Python manual

These checks used invented inputs and the wheel built from this checkout.
The documentation changes leave the calculations and checks alone.

## Installing the package

The first check needed a local wheel. The PyPI package has included
`lox` since 0.1.0. The [tutorial](python/tutorial.md#install-the-wheel)
uses 0.1.1 or later for settings on `@rule`. The
[package README](../loxodrome/README.md#start-an-empty-project) shows
the same rule with a separate settings file.

## Comparing runs

The old `Measured.nothing()` docstring said the rule passes.
In the [two-post example](tables.md#two-posts), keep just one post.
The clearance rule now returns nothing. With pass recording on, findings,
gaps **and passes** are empty. This cannot confirm a fix.
The example in [Judge.all](../loxodrome/src/loxodrome/rules/run.py) checks it.

## Checking geometry

- [Polygon](../loxodrome-rs/src/polygon.rs) used to check only the first vertex
  of each hole. A shell through `(0,0), (0,2),
  (2,2), (2,0), (0,0)` now rejects a hole through `(1,1), (3,1), (1,1.5), (1,1)`.
  The second latitude lies outside the shell.
- A [Shapely conversion](../loxodrome/src/loxodrome/ext/shapely.py) of
  `BoundingBox(-1, 1, 175, -175)` and back gives longitudes −175 to 175.
  The narrow box across the date line becomes the wide box through Greenwich.
- On a line from `(0,0)` to `(0,1)`, `densify(0, None)` and
  `densify(-1, None)` used to return just the endpoints. Both now raise
  `InvalidGeometryError`. Use a finite positive step in at least one unit.

## Using arrays

- The [array validator](../loxodrome/src/loxodrome/vectorized.py) asks for a
  last dimension of two. `points_from_coords([[1, 2, 3]])` accepts the row
  and discards the third value.
- The old batch distance text described a great circle even with an
  ellipsoid. For a degree east along the equator the default gives about
  111,195 m. An explicit WGS84 ellipsoid gives about 111,319 m.

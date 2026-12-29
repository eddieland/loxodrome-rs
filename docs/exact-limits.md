# Which side of 1500 mm?

**Which reading does the requirement use?** At a maximum of 1500 mm,
1500.3 mm rounds to 1500 and passes by default. If the requirement
compares the full reading, use `AtMost("max_gap_mm", Length, exact=True)`
to catch it. This option is experimental.

When porting, check fractional readings on either side of the limit.
A strict inequality and rounding are separate decisions. With
`Above("min_gap_mm", Length)`, 1500.3 mm rounds to 1500 and fails
a minimum of strictly more than 1500 mm. Keep the agreed comparison
when [inspecting a pass](results.md#when-a-finding-disappears).

These are **measurements** in mm. P passes and F fails. Each band
fails only inside it. For the lower edge use 1500 to 2000. For the
upper edge use 1000 to 1500.

| Comparison | Pass condition | 1499.6 | 1499.97 | 1500 | 1500.03 | 1500.3 | 1500.5 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Full | At most / lower edge | P | P | P | F | F | F |
| Full | At least / upper edge | F | F | P | P | P | P |
| Full | Below | P | P | F | F | F | F |
| Full | Above | F | F | F | P | P | P |
| Grid | At most / lower edge | P | P | P | P | F | F |
| Grid | At least / upper edge | F | P | P | P | P | P |
| Grid | Below | P | F | F | F | F | F |
| Grid | Above | F | F | F | F | P | P |
| Rounded | At most / lower edge | P | P | P | P | P | F |
| Rounded | At least / upper edge | P | P | P | P | P | P |
| Rounded | Below | F | F | F | F | F | F |
| Rounded | Above | F | F | F | F | F | P |

* **A. Opt in.** `AtMost("max_gap_mm", Length, exact=True)` or the
  same choice in the rule's settings uses Full. Otherwise use Rounded,
  nearest mm with ties away from zero. Nothing needs migration. Forget
  one option and even a known 1500.4 passes a maximum of 1500.
* **B. Full with a visible allowance.** For a short drawn gap, treat
  readings within 0.2 mm of an edge as equal. Print that allowance
  beside the limit. Use Grid there and Full with zero allowance
  elsewhere. Review existing edges and examples. An author can give
  away real clearance or apply a two-point allowance to a long walk.
* **C. Warn in `lox check` or `lox try`.** Use Rounded throughout.
  No rule has to change. A warning about coarse units is easy to miss.
  It cannot tell a deliberate nearest mm from a strict maximum.

Moving or turning a line changes where its ends land on the roughly
0.1 mm map grid. Each end can move about 0.08 mm. A short straight
1500 mm gap then counts as equal under Grid or Rounded in mm. Full
uses the number the rule actually returns, including fractions of a
micrometre. It can land on either side. Only measured equality always
passes both inclusive tests and both band edges. There is no guarantee
for every drawing, place and angle. Projection and many segments can
add error. A height supplied in whole micrometres need not move at all.

**Before changing the default**, distinguish a new rule from a rebuild.
Keep the comparison for every old limit. Preview every verdict that
would change, including bands, additional limits, exceptions and
profiles. Test saved runs with and without adjacent settings.
The warnings and short list of near passes in `lox try` cannot do
this. Until then an unmarked limit rounds. Counts stay whole.

## Drawing an edge

For two linked kerbs, set `min_apart_mm = 2000` and use
`AtLeast("min_apart_mm", Length, exact=True)`. Return the value of
`nearest_gap(edging, other).min()`. With `each=Edging.others`, test the link.

```python
Example(
    "Exactly 2 m",
    [
        draw(Edging, "A", [(0, 0), (10, 0)], others=["B"]),
        draw(Edging, "B", [(0, 2), (10, 5)], others=[]),
    ],
    at_limit=("A/B", "min_apart_mm"),
)
```

The four ordinary readings are 1999.957, 2000.029, 2000.0082 and
1999.9532 mm to four decimal places. With `at_limit` all four measure
2,000,000 µm. The engine still judges a real map. It checks that the
named comparison happened once and the full reading equalled the
active limit everywhere. For `Above`, also expect
`fails("A/B", mm(2000), at=(0, 0))`. Keep ordinary drawings on either
side to test other orientations and places.

The [four sites](../engine/src/example.rs) put the positive y axis along
each compass direction. At latitude ±43.942073578° a millimetre north
takes nine nanodegrees, and at ±26.138528729° a millimetre east takes
ten, to the precision of the local plane near the origin. These are the
WGS84 meridian and parallel scales. The plane rounds each axis to whole
micrometres. Curvature, a different origin or a sloping line can still
move the reading. Try a known value if the drawing misses. No guarantee
extends to arbitrary lengths, shapes or units.

### How far did the drawings move?

Run `cargo test --locked -p loxodrome-engine drawing_errors -- --ignored --nocapture`.
The [sweep](../engine/src/example/sweep.rs) turns the same kerbs by every
whole degree at each ordinary site, after shifting the drawing along x.
These are maximum absolute errors over 1,440 drawings per column.
They describe this sample only.

| Reading | At origin | 100 m away | 15 km away |
| --- | ---: | ---: | ---: |
| 2 m between starts in drawing plane (mm) | 0.07046 | 0.10523 | 0.12820 |
| 2 m between starts in A's plane (mm) | 0.07046 | 0.10577 | 0.12812 |
| 10 m chord along A (mm) | 0.06808 | 0.11125 | 0.12490 |
| Height at the end of A (mm) | 0 | 0 | 0 |
| Height 5 m along A, rising 2 m in 10 m (mm) | 0.00681 | 0.01112 | 0.01249 |
| Minimum paired width (mm) | 0.07046 | 0.10577 | 0.12812 |
| Minimum nearest width (mm) | 0.07046 | 0.10577 | 0.12812 |
| 10 by 2 m rectangle (m²) | 0.000710 | 0.000974 | 0.001075 |
| Right angle between A and the gap (°) | 0.00220 | 0.00341 | 0.00376 |
| Bearing from A's start to B's (°) | 0.00186 | 0.00385 | 0.36997 |

A turn changes where each vertex lands on the nanodegree grid. At the
origin one end stays fixed. Away from it both move and local north can
change. Vertex heights stay fixed but interpolation uses the measured run.
A longer baseline shows what changing the plane can do. From 5 to 15 km
along x the largest error was 0.117 mm in the drawing plane and 9.447 mm
in the plane at the first point.

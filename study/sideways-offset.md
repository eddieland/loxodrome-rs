# How far does a line stray sideways?

**Keep this as a spot check for now.** Build a continuous profile only when
a park rule needs the worst sideways throw in millimetres over a stated
distance and the drawing is good enough to show it. A count of swings makes
a poor test of how wiggly a stream is. One jog in a straight chute gave
four swings. A steady bend drawn with six edges gave ten.

## What to measure

Walk 2.5 m each way from C along the slide to A behind and B ahead.
Measure from the **infinite straight line** through A and B to C, square
to that line. Looking from A to B, left is positive. A slide turning right
therefore gives a positive reading at the corner. The midpoint of AB works
as the origin if we take only the sideways part. Taking the whole distance
to the midpoint also counts how far ahead or behind C falls.

On a straight slide this gives zero. On a smooth left bend of radius 20 m
it gives −156 mm all the way. A wobble can give alternating signs.
`swings(at_least=mm(50))` would count rises and falls of at least 50 mm
in **the reading**. A move from −200 to −140 mm counts even though both
places are on the same side. A full wave can give two swings.

## What to do today

For a suspected jog at distance `s` from the start of one chute, use the
generated helpers used in `tests/park/rules/chute_enters.py`. With lengths
and a centre known to be in range, the measuring lines are

```python
half = mm(2500)
a = place_along(chute, s - half)
c = place_along(chute, s)
b = place_along(chute, s + half)
if a is None or b is None or c is None:
    return Measured.nothing()
offset = left_of(a, b, c)
if offset is None:
    return Measured.nothing()
return Measured(abs(offset)).at(c)
```

Keep the signed value for a one-sided check. Review near returns separately.
These pins are rounded and `left_of` uses a plane at A.
Even checking every drawn centre can miss the
worst place. Never use a clean sample to certify the whole line.

| If the question is about… | Use… | Watch for… |
| --- | --- | --- |
| The sharpest corner on a chute | Largest absolute `turns(chute)` angle | Tiny noisy legs can dominate |
| Total steering | Sum absolute turns | A smooth sweep and a zigzag can tie. Signed sums instead cancel a zigzag |
| Bending both ways | Total left and right separately, then inspect the order of meaningful turns | Totals lose order. One S and repeated reversals can tie |
| Where a slide points | `direction_deg(a, b)` over a window, compare with `turn_deg` | Smooths short corners. Parallel chords can hide a jog |
| Drift from a designed course | Offset to a supplied centreline, or a smoothed reference if the smoothing scale is agreed | A fitted line can follow the fault. `nearest_gap` loses side and can jump arms |
| Extra travel around a stream bend | Walk length less end chord, or their ratio for different lengths | Loses side and location. The ratio blows up on a return |

For a trial, pick a window near the wave length of concern and try a
second one such as 3 m beside 5 m. Look at both sets of pins separately.
Use 50 mm as a first warning threshold for a well traced, nearly straight
slide with bounded 10 mm sideways errors. Check the spacing and the pins
before counting anything. With sparse points on a bend, get a better trace.

## Appendix — evidence and a possible contract

Run `python study/sideways_offset.py` from the root with SymPy 1.14.
All examples are invented park plans in metres. The script freezes input
coordinates and each computed edge length as rationals, interpolates exactly
and isolates polynomial roots over the rationals. It uses interval midpoints
and floating point for the reported values. This is a continuous calculation
on that polygon, without a sampling interval or an Earth model.

### Which waves get through?

For a small sideways wave of amplitude H and period λ along the walk,
subtracting the average of the two shifted waves gives the factor
`1 − cos(π w / λ)` on H. To first order the walk advances straight ahead
and projecting onto the moving normal makes no further change.

| λ in m | 5 m window | 3 m window |
| ---: | ---: | ---: |
| 20 | 0.293 | 0.109 |
| 10 | 1 | 0.412 |
| 5 | 2 | 1.309 |
| 2.5 | 0 | 1.809 |
| 5/3 | 2 | 0.191 |
| 1.25 | 0 | 0.691 |
| 0.5 | 0 | 0 |

Even positive integers for w/λ disappear, odd ones double. Long waves
fade. At double gain a 20 mm peak either side of straight can give an
80 mm swing. Two windows still share holes and adding their counts would
count some bends twice. A coarse drawing can miss the wave before either test.

**Which distance?** A triangular stream advancing 1.25 m and rising or
falling 0.9375 m per leg repeats every 2.5 m on the map's east axis but
every 3.125 m walked. A 5 m window gives ±375 mm where a 5 m eastward
span would give zero. Conversely, scaling this pattern to a 2.5 m
*walked* period gives zero over 5 m and 1.6 times its amplitude over 3 m.
The table is for gentle sine waves. A chord shorter than the walk is
normal. Searching for ends exactly 5 m apart instead could give several
answers or none around a fold.

### What drawing error looks like

A straight 30 m chute has points equally spaced eastward, either alternating
10 mm north and south or with only the middle point moved 100 mm north.
The slide follows 1.5 radians of the same 20 m radius left bend with 300
or six equal edges. The window is always 5 m.

| Drawing | Spacing | Range in mm | Largest swing in mm | Counts at 10 / 30 / 50 mm |
| --- | ---: | ---: | ---: | ---: |
| Alternating error | 10 cm | −10.29 to 10.29 | 20.58 | 250 / 0 / 0 |
| Alternating error | 5 m | −10.00 to 10.00 | 20.00 | 4 / 0 / 0 |
| One jog | 10 cm | −50.41 to 100 | 150.41 | 4 / 4 / 4 |
| One jog | 5 m | −25.00 to 49.99 | 74.99 | 4 / 2 / 2 |
| Bend | ≈10 cm | −156.047 to −156.046 | <0.001 | 0 / 0 / 0 |
| Bend | ≈5 m | −311.69 to −1.61 | 310.08 | 10 / 10 / 10 |

The jog appears first at B, then C, then A. The two opposite echoes
explain the extra swings. On long edges the window sees only part of the
jog. Sparse edges replace smooth turning by corners with nearly straight
windows between them. The true bend gives `−20(1 − cos(2.5/20))` m.

On a straight reference with all lateral errors bounded by 10 mm, the
centre and the interpolated chord at its east coordinate each lie within
10 mm of straight if the drawing keeps advancing eastward. Perpendicular
distance is no greater than that vertical difference. Hence at most 20 mm
per reading and 40 mm per swing. Leave margin above 40 mm. This bound
doesn't cover folds, errors quoted as standard deviations or the missing
curve between distant points. Even the alternating error alone gives
corner angles of about 22.62° at 10 cm and 0.46° at 5 m.

### Finding every extreme

Put h = w/2. Merge vertex distances shifted by −h, 0 and +h, clipped to
[h, L−h]. Between successive cuts use fraction t from 0 to 1. Write

```text
D = B − A                 R = C − (A+B)/2
N = cross(D,R)            Q = dot(D,D)
f = N / √Q                f' = (2N'Q − NQ') / (2 Q^(3/2))
```

D and R are affine. Both N and Q are at most quadratic. The numerator
of the derivative is at most **cubic**, with leading coefficient twice
the product of the quadratic coefficients. This differs from the linear
numerator in the height ÷ gap row of `docs/windows-and-traces.md`.
A cubic has a closed form. Prefer isolating its real roots, including
repeated ones. Always test both ends, and only the ends for a constant.
Check the minimum of Q first, including its interior vertex.

One bounded approach uses square-free factorisation and Sturm counts
to bisect intervals containing roots, recording exact split roots once.
The script uses SymPy's real root intervals of width at most 10⁻¹⁶.
For a value bound let d be the least chord length and r the larger
endpoint norm of R on this piece. Differentiating the unit chord gives
`|f'| ≤ K = |R'| + r |D'|/d`. After k halvings of [0,1] the midpoint
error in value is at most K/2^(k+1). Choose k for the desired error,
refining further to separate roots for swings. For a 5 m planar window,
r ≤ 2.5 m, and both vector changes per piece are at most twice its
walked length. On a 1 m piece with d ≥ 1 m, K ≤ 7 m so 22 halvings
suffice for 1 µm. This bounds root location
error's effect on the value alone. It gives no stable winning pin near
a tie. A production solver needs reliable signs, rounding tests and a
work cap that stops on exhaustion.

**A missed high.** Walk a folded stream through (0,0), (3,0), (3,1),
(1,1), (1,−1), (5,−1). On the single piece from 4 to 5.5 m the ends
read −1.768 and −1.565 m. The high is −0.966 m at 4.644812 m.
Checking the breaks misses 599 mm on that section. Reverse the walk
to miss a low.

**Two shortcuts.** Freeze the normal at each piece's middle and the
answer is affine, but it can jump between pieces or change when an edge
is subdivided. The error is at most `2 |R| sin(θ/2)` for an unsigned
direction difference θ up to π. Alternatively take the norm of R with
the sign of N. Its magnitude has the familiar single possible interior
minimum, but it counts the forward component and can jump at a sign
change. For nonzero N the extra magnitude is `|R| − |f|`.

At the script's readings, using the incoming piece at joins, the largest
absolute errors for these two shortcuts respectively were 0.25 and
11.79 mm on the dense jog, 242 and 463 mm on the fold. These are
observations, not upper bounds over the pieces. Neither shortcut justifies
changing the meaning of sideways.

### If a rule needs it

Proposed `sideways_over(line, m(5))`, backed by `along_sideways(lines, over)`.

> Take one ordered chain as for the first side of a profile. Use plan
> positions in the plane at its start, rounded to micrometres, and distances
> accumulated from Earth chord lengths. Ignore heights and zero length
> edges. Use the usual 20 km extent and chain checks. Start as drawn if
> possible, otherwise reverse the first line. Orient later lines to meet
> exact endpoints. A disconnected or empty walk gives `too_short`.
>
> Require a finite positive window in µm. More than 1 µm too long gives
> `too_short`, otherwise cap at walk length. Return signed perpendicular
> length, positive left looking ahead, at every full window centre.
> Profile length is L−w. Local zero is h along the walk. Both pins show
> C and `after` keeps its original distance, including on sections.
> A whole-walk window gives one reading, no swings. Never wrap a closed
> line. Crossings keep each visit at its own distance.
>
> A projected chord of 1 µm or less gives `arithmetic` on the first line
> for any query needing that window. Test the entire requested interval
> for a walk or summary. Never bridge a gap. Return breaks and all interior
> stationary points in order. Compare unrounded values, first on exact
> ties for extremes. Keep both ends of flats for swings.

The cutoff is a proposed numerical floor. Near a hairpin, even a 2 cm
chord can lose its direction under 1 cm endpoint errors. Flag returns
within drawing uncertainty separately. Reversing the traversal mirrors
stations and negates readings in the same plane. Reopening at the other
end can change projection and rounding.

**Fit with the window design.** Coordinate by coordinate, R is minus
half two successive changes over h. Today's fields offer no such pair
of plan coordinates. The proposed `change_over` is for heights and
their changes. Share its merge and end rules, keep the centre pin and
reject a change of this new field. Initially expose only spots, sections,
extremes, readings and swings through a restricted interface. Today's
`Profile` computes mean and maximum rate together with extremes.
Its affine and convex shortcuts don't apply. A level crossing needs
`N² = limit² Q` with a sign check, potentially quartic. A full profile
would also need integration and interior rate tests.

**Hand checks for that interface**

- A 10 m straight chute with w = 5 gives zero from 2.5 to 7.5 m.
  Both extremes first occur at 2.5 m. Splitting at 4 m and drawing the
  second part backwards preserves the result.
- (0,0) → (3,0) → (3,3), w = 6. One centre at 3 m, cross product −9,
  chord √18, reading −3/√2 m. Reversed, +3/√2. Asking 1 µm extra
  gives the same window, 2 µm extra gives `too_short`.
- Out 4 m and straight back, w = 5. At 4 m A and B coincide, so the
  walk gives a gap even though both outer windows have a direction.
  A closed square with w equal to its perimeter also gives a gap.
- Readings 0, 0, 60, 60, 10 mm at successive metres give two swings
  at 50 mm, from 1 to 2 m and 3 to 4 m. The last fall qualifies exactly.

### Cost of a walk

For n places there are at most P = 3(n−2)+1 positive pieces and at
most 4P+1 readings including stationary points. A three-way merge is
linear with constant cursor space. Root work depends on precision.
The slow script sorts cuts and uses arbitrary precision. These are
counts for (i, 0.1 × (i mod 2)) in metres, w = 5, with no interior roots.

| Places | Pieces | Readings | Base steps | Model steps | Packed bytes |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 13 | 14 | 2,336 | 144,416 | 1,616 |
| 100 | 283 | 284 | 35,456 | 2,920,736 | 31,856 |
| 1,000 | 2,983 | 2,984 | 366,656 | 30,683,936 | 334,256 |

Base uses today's contract for one line, 16 + 128n + 80 per piece
walked. The illustrative model adds 160 per piece for construction
as in the window design and two 5,000-step words per reading for
`list_at` and value access. It omits fixed calls, rule instructions
and any further charge for solving cubics. Near 12,000 readings those
two words alone exceed the host's 100 million extra steps per thing.
Packed storage assumes three doubles per position, ten per piece
(two stations and endpoint D and R), and 24 bytes per reading.
Allow more for witnesses, lists, swings and allocation. These are design
estimates, not a benchmark of an engine implementation.

# Exact plane against 9692a79

Native Linux, pinned nightly, flat-maps enabled. All 1,911 JSON records
returned in order. These are 637 cases at three origins, including repeated
geometry under different settings. 1,044 fit their count grid and 867 use
the plan's finer example grid. All coordinates below are µm, resolution 1
unless stated. Angles are clockwise degrees. The examples use the fewest
vertices needed to expose each effect. Magnitudes are small witnesses
found in the sweep, without a claim of global coordinate minimality.

| Weight | Fields | Drawings | Plan |
| --- | ---: | ---: | --- |
| Changed place, station, prefix or turn category | 48 | 36 | No explicit allowance |
| Changed a tested inclusive upper limit | 68 | 59 | No slack for exact limits |
| Unclear convention | 24 | 24 | Two choices below |
| Allowed retrace, pin or snap | 618 | 618 | Consistent with E1 and endpoint rounding |
| Other numeric differences | 2,837 | 1,456 | No general numerical bound stated |

Drawings overlap across rows. The first two rows cover 89 distinct drawings.
There were no differences in crossing counts, order or rounded places,
side sign, shed membership, or the supplied retrace and pin cutoffs.
All 17 existing space::flat_tests passed separately. This compares
measurements. Limit checks are Python comparisons of the returned values,
without invoking a rule or applying unit rounding.

## Changes that can affect a rule

* **Nearest** (6 drawings, 18 fields). Put N = 67,108,864. From (0,0)
  ask about [(N,1),(N+1,1),(N,0)]. Both perpendicular projections clamp
  to tips. The distances squared are N²+1 and N². The second wins, at
  (N,0), station 2, prefix 1+√2. Both distances become N in binary64.
  Rust returns (N,1), station 0, prefix 0. The display pin can legitimately
  be there. The nearest measurement has no such tie band.
* **Turn category** (30). With N = 33,554,432, start at (0,0) and pass
  (N,1) to (2N−1,2). The turn is atan2(−1,N²−N+1), Rust 0 (12 cases).
  Go instead through (N,−1) to (1,0). The turn is atan2(−1,−N²+N−1),
  just above −180°, Rust +180° (12). Reflect in x and use N = 67,108,864.
  Exact atan2(1,−N²+N−1) is just below +180°, Rust +180° (6).
  The sign change near reversal is tiny around the circle. The geometry
  guide warns against relying on signs here.
* **Point distance and clearance** (12 and 6). N = 67,108,864. From
  (−1,N) to (0,0) or to [(0,0),(1,0)], √(N²+1) exceeds N. Rust gives N,
  passing ≤ N. The first tip in the nearest example gives the other six
  point distances. These are well inside 20 km.
* **Right-angle limit** (9). For N = 67,108,863 the walk from (0,0)
  through (N,1) to (N+1,−N) gives atan2(N²+N+1,−1) > 90°. Rust gives
  90°, passing ≤ 90°. The guide warns about exact comparisons at 90°.
* **Length and stretch** (11 and 30). From (2,0) to (3,0) the whole
  line and the stretch between its tips are both 1. Rust gives
  4503599627370497/4503599627370496 for each, failing ≤ 1. At the
  origin both are 1. This is the known chord subtraction effect. The
  other stretch probes use [(0,0),(4r,0),(4r,5r)] from (r,0) to (4r,3r)
  translated as in the generator. For r = 2 at the positive corner,
  12 becomes 12884915625/1073741824. Endpoint snapping does not grant
  a tolerance to the length comparison.

## Two open questions

* On [(0,0),(1,0),(0,0)] the independent walk marks only (1,0).
  Rust also marks (0,0), first in order (21 drawings). The two edges
  are adjacent both in sequence and across the seam. The wiki explains
  returns and ordinary bends but does not decide this double role.
* At 1 on [(2,0),(3,0)] the mathematical end is (3,0). Rust gives
  (2,0) (3 drawings including translations). Both vertices qualify
  within 1 µm because the computed length slightly exceeds 1. The wiki
  prioritizes an exact accumulated value. Does that mean the mathematical
  value or only the engine's own returned bits? The latter permits this.

## Differences within allowances

The factors come from the Rust flat tests, after the independent commits.
For resolution r, R = ceil(√2 × (r+1)). The retrace allowance is R,
the pin band 2R. The comparator rounds coordinates to nearest µm, half
towards positive infinity. The plan alone does not specify those details.

* 339 retraces. [(0,0),(5,0),(1,1)] has no exact reversal. Rust marks
  (5,0). Run 4 exceeds R = 3, offset 1 fits.
* 249 display pins. On [(0,0),(1,0),(1,1)] from (1,1), exact nearest
  (1,1), Rust pin (1,0). The earlier edge is within 6.
* 30 snaps. At 3 on [(0,0),(4,0),(4,5)], exact (3,0), Rust (4,0).
  The 1 µm drawn-vertex allowance covers it.

## Remaining numeric readings

These neither changed a tested limit nor changed a selected feature.
That says nothing about limits placed elsewhere. No epsilon is used to
discard readings. Station errors below 2⁻⁵⁰ of an edge are labelled numeric
for triage only. Run compare.py for every drawing, exact interval and
engine fraction, including all translations.

| Field (count) | Small witness | Exact | Rust |
| --- | --- | --- | --- |
| Distance (157) | (0,0) to (1,1) | √2 | 6369051672525773/4503599627370496 |
| Length (1,406) | (0,0) to (2,1) | √5 | 5035177455121575/2251799813685248 |
| Gap (78) and left offset (51) | Same edge from (0,1) | 2/√5 | 8056283928194521/9007199254740992 |
| Foot station (42) | Same | 1/5 | 3602879701896397/18014398509481984 |
| Prefix (437) | Same | 1/√5 | 8056283928194521/18014398509481984 |
| Crossing station (24) | [(0,0),(1,0)] against [(0,−1),(1,2)] | 1/3 | 6004799503160661/18014398509481984 |
| Turn (627) | Retrace witness above | atan2(−1,−4) | −2919665281542399/17592186044416 |
| Stretch (15) | walk-1:1:1, r = 1 at positive corner | 6 | 6442415625/1073741824 |

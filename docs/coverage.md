# How far does the map go?

P stands about 11 cm inside the east edge of a survey. A second post Q stands 1 m east of P. The full survey breaks a two-meter separation rule. A cut that drops Q and says nothing about its extent appears to pass. Here is the cut with its extent recorded.

```json
{
  "crs": "OGC:CRS84",
  "covers": {
    "shell": [[-200000,-200000],[100000,-200000],[100000,200000],[-200000,200000]],
    "incoming_m": {"frame.posts": 3}
  },
  "post": [
    {"id":"P","geometry":[99000,0]},
    {"id":"I","geometry":[0,0]}
  ],
  "net": [],
  "slide": []
}
```

The two-meter search from P now gives a gap about `post` with reason `outside_coverage`. At I the search fits and the answer is known. For a gate with no drawing that links to P, the search from P has the same gap whichever worker owns the gate. For a path, include every segment in the survey, even where the boundary bends inward between two surveyed vertices.

## Can anything outside link in?

A long slide can reach an interior post. The rule that counts frames needs no spatial search, so its declared search distance cannot answer this question. If the host can guarantee that every frame comes within 3 m of every post it names, `incoming_m` above suffices to count frames at I. P still needs more survey. The key names the forward property where it was declared, including any kinds that inherit it. Never estimate this bound from the rows that happened to arrive.

If no bound is known, leave it out. Every reverse read with a windowed source then gets a gap, including at I. Alternatively, supply the entire source tables and declare `"kinds":{"net":"world","slide":"world"}` inside `covers`. Each table can also give its own shell. Omit the table itself and it is still unknown. Supply every unlocated source, every shape touching the promised region and any rows needed by links. The host bears responsibility for the claim. [Full header and edit semantics](../contract.md#map-coverage).

If S1 names P and S2 omits `posts`, neither a window nor a bound can fill in the blank. `post.load` gets `unknown_incoming` about S2. An explicit `"posts":[]` settles it. Similarly, an inspection with a missing link could be the very record a rule requires.

## A town or a county

The 20 km drawing limit applies to each row. A corner of a survey can be **600 km from its first corner**, measured by the chord through space. The survey may cross 180° or surround either pole. For each edge, cut the WGS84 ellipsoid with the plane through its center and both endpoints. Take the shorter arc. If the survey follows a road, a parallel of latitude or another path, add corners where it bends away from that arc and include a fringe wide enough to cover the difference.

On a 315 km edge with endpoints at 45° N and longitudes 2° W and 2° E, the middle of the arc lies about 1.9 km north of the parallel. In a search plane near that middle, joining the projected endpoints with a ruler puts the border another 6 m north. That error alone can turn an uncertain two-meter search into a pass. [The regression tests](../engine/src/map/window/large.rs) approach the arc from both sides. They also exercise 60 × 40 km and 300 × 200 km windows across 180° and around both poles.

### How the check works

The engine prepares a [central projection](../engine/src/map/window/outline.rs) once per outline. Looking along rays from Earth's center makes the arcs straight. The engine checks that the outline is simple, then indexes the edges in horizontal bands. For 64 or more corners it also marks cells in a 128 × 128 grid. A cell qualifies only if it is inside and neither it nor any adjoining cell meets an edge box. A search that fits within one cell width of its starting point in such a cell is covered.

For the rest, a horizontal ray determines membership of the first point. A connected shape starting inside can escape only through the border. The engine checks nearby edges against the **entire** buffered shape in the actual search plane. This also works for a reverse list with a known link bound.

Two bounds keep the shortcuts safe.

* **Which edges can matter?** Add the search radius to the greatest sum of absolute east and north offsets from the first point. Multiply by 1.25, round down and add 5 micrometers for the two grids. This gives the half-width of a square in the chart. To see the margin, the chart uses a scale of 6,378,137 m divided by depth. All accepted starts have depth at least 6,300,000 m. Every border ray is within 0.10 radians of the chart normal. Subtracting the two projected positions bounds the stretch of their chord by `(6378137 / 6300000) × (1 + tan(0.10)) < 1.12`. The search plane retains at least 95% of that chord. The start ray is within 0.16 radians of the chart normal, the search origin is within 20 km of the start, and geodetic tilt is below 0.004 radians. So `1.12 / 0.95 < 1.25`.
* **How far can the arc bow?** Scale the ellipsoid to a unit sphere. An arc point is a point on its chord scaled outward. For chord length `L` in meters and WGS84 semi-minor axis `b`, the increase in scale is at most `1 / sqrt(1 - (L / (2b))²) - 1`. For chords up to 1,200 km the engine rounds this up to `L² / (8 × 6200000²)`. Multiply by the larger projected endpoint distance from the projected geocenter, bounded using the sum of absolute offsets and 22 km for geodetic tilt. This bounds the displacement in the search plane. An ambiguous chord is split at the ray through its midpoint. Once the bow bound is at most 1 mm, an unresolved comparison gives a gap. The test allows two extra micrometers for snapping. Below half a micrometer of bow the snapped chord itself defines contact.

### Cost of 100,000 searches

The [release benchmark](../engine/src/map/window/cost.rs) uses 100,000 point rows and 50 m `near_thing` searches at those positions. A 2,000-corner outline undulates around a roughly 60 × 40 km ellipse. One in ten positions lies close to the edge. Every disk fits, so every run does the full neighbour search. The test warms the same spatial tree, alternates the order with and without the window and reports medians over 21 rounds. The separate coverage timing reuses the projected footprints. It is already included in the covered search time.

| Pinned to one Intel Xeon Platinum 8573C core | Time | Relative to plain search |
| --- | ---: | ---: |
| Searches without a window | 97.62 ms | 100% |
| Searches with the window | 104.16 ms | 106.70% |
| Coverage check timed alone | 4.51 ms | 4.62% |

Preparing the outline took 1.01 ms once. **The measured increase was 6.70%.** Timing depends on the machine, the density of nearby rows and the footprint. Long paths along a winding edge can touch many bands and require repeated arc splits. The grid costs 2 KiB per detailed outline. Each edge also has one index entry per band that it spans, with at most 512 bands. The command below pins the test to CPU 2 on Linux. Omit the first three words to run it without pinning.

```sh
taskset -c 2 cargo test --release -p loxodrome-engine --lib survey_cost -- --ignored --nocapture
```

## Paired parks

[The test](../tests/windows.mjs) uses seed `0x5eed` to draw complete parks and compare them with cuts from the same parks. Every cut drops edge rows. Some cuts also omit a list, omit a whole table, or narrow the post window and remove an interior row. Jobs are keyed by rule and surviving first id. A false pass means the cut passed a job for which the complete park gave a different status. A missing first row contributes no job. Each run checks ordinary report bytes against a join in reverse delivery order.

| 1,000 pairs, 15,888 surviving jobs | 129ed49 without a window header | With the header |
| --- | ---: | ---: |
| False passes on `post.load` | 311 | 0 |
| False passes on `post.clear` | 668 | 0 |
| False passes on `post.room` | 668 | 0 |
| Total false passes | 1,647 | 0 |
| Jobs with no verdict | 7,035 | 9,096 |

The additional 2,061 gaps are the price of requiring sufficient evidence on these maps. All 6,792 remaining verdicts matched the complete job, including its findings. The complete reports in both builds had the same SHA-256 digest, `84b9336a9b4c5a41347225ef3aa3f130bbaed3ee9a0fdd9d7525cf6c9d9c3871`. These counts describe this sample, whose edge cases were chosen deliberately. Omitting the header on the new build reproduced all the base counts.

Run `make whole` to build all the park modules, then run the following in the checkout. For the original engine, build `129ed49` separately, copy only `tests/windows.mjs` to that checkout and run the first command there. The base already returned the right gaps for omitted forward lists in both modes. Its direct Rust map reader could still expose a partial list.

```sh
PARK_CASES=1000 node tests/windows.mjs --blind
PARK_CASES=1000 node tests/windows.mjs
```

A separate check, `PARK_CASES=256 node tests/coverage-pairs.mjs`, exercises the existing missing-row, list and table cases without survey windows. Across 11,644 surviving jobs it found zero false passes. The two samples have different rules and damage patterns.

## Independent check on another 1,000 parks

A second author wrote a [new generator and oracle](../host/tests/independent_windows.rs) without seeing the first generator. Each park starts a SplitMix64 stream at `0x5a7c430d12570000` plus the zero-based park number. The windows are 666 diamonds and 334 convex 24-sided outlines. Of these, 200 are wider than 20 km, including 50 drawn 300–560 km wide. Every seventh park centers on 180°.

The generator clips trees and seats with a 1 cm fringe. It keeps whole trails, including one that crosses with both ends out, and keeps linked kiosks and markers. Six rules search from a place, along a trail, through one and two links, count seats from the reverse list at a kiosk, and apply a limit chosen by the neighbouring kiosk's zone.

The oracle scans **all rows of the complete park** with its own unrounded WGS84 calculations. It predicts the comparison keys, counts, limits, locations and verdicts. For each complete park and its window, workers answer cuts in reverse delivery order. The joined and whole reports must match byte for byte. The counts below apply to each mode, with each job counted once.

| Result | Complete parks | Windows |
| --- | ---: | ---: |
| Jobs | 55,348 | 35,228 |
| Passes | 23,603 | 10,198 |
| Findings | 31,745 | 13,703 |
| Gaps | 0 | 11,327 |
| Wrong answers among definite verdicts | 0 / 55,348 | **0 / 23,901** |

Blindly using the cropped counts would have changed 4,175 findings into passes. The windows gave **0 unnecessary gaps in 20,861 certain jobs deep inside**. Deep means at least 10 m to spare beyond the 6 m search disk or tube, or beyond the 12 m guaranteed range of incoming links. The first point and any intermediate link point also need 10 m inside. These jobs included 4,253 place searches, 2,034 line searches, 4,176 one-link searches, 4,218 two-link searches, 2,004 reverse counts and 4,176 comparisons with a neighbour-dependent limit.

The oracle checks the convex windows by signed distances to their sides, with a 2 mm guard for the different projections and rounding. All 23,900 clearly covered jobs got a verdict and all 11,325 clearly unsupported jobs got a gap. Three more fell within the guard band. Two got a gap and one got a verdict, checked against the complete park like every other definite answer.

```sh
cargo test -p loxodrome-host --test independent_windows -- --ignored --nocapture
```

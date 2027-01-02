# How close can a pass be?

Read each row with the common rules below. **Open** marks
a missing promise or error bound. It is a finding in the specification.
A finite sample cannot certify a maximum.

* The names are the imports in [each_word](../engine/src/session.rs), including
  the [built-in measurements](../schema/src/engine.toml), plus the
  [park's measurements](../tests/park/schema.toml). Language spellings and
  [checked arithmetic](../docs/languages.md#when-porting) differ.
  [The contract](../contract.md) governs the result. An absent required drawing
  rejects its row. So does a required forward link without a written id.
  An optional drawing can be absent. A malformed survey blocks
  height reads with its schema cause and leaves the plan usable. An unanswered
  required read gives a gap or an absent-column count. A probe may instead
  answer false. An invalid call stops the rule. A result counts as a pass only if
  the comparison actually contributed a passing key.
* [Grid](../docs/wiki/Exact-positions.md) means WGS84, integer nanodegrees,
  longitude in [−180°,180°), latitude in [−90°,90°], longitude zero at either
  pole. Space coordinates cross the date line continuously. East steps can
  shrink below a micrometre. Drawings stay within 20 km chord of their first
  vertex. Metre examples start at latitude within ±89°. A map line needs two
  distinct plan positions. Duplicate vertices can remain. A polygon has one
  automatically closed shell. Retraced bridges can enclose holes by parity.
* [Plane](../docs/wiki/Engine.md) means east and north at the judged origin,
  falling back to the reference position beyond 20 km. With no anchor the
  first request can establish the plane. Exceptions below. Ignore heights.
  **Exact** means zero error on the stated discrete inputs, after projection.
  **P** means rounding contributes at most √2 µm to separation in that plane
  (½ µm per coordinate per operand, at fixed fractions, also for a minimum).
  **F** means binary64 with **open** total error unless bounded below. P
  excludes floating evaluation of WGS84, plane distortion and survey error.
  One ulp is the spacing between binary64 numbers at that magnitude.
  The unit roundoff u is 2⁻⁵³. No geodesic accuracy follows. A **pin** is a chord fraction returned to
  the ellipsoid and rounded to the map grid (≤½ nanodegree per coordinate
  for final rounding alone). At a midpoint between ends of equal
  absolute latitude the longitude bisects the shorter angle. Round a
  half nanodegree away from zero before wrapping +180° to −180°.
  Measure the value before making the pin.
* Compare the **rounded** reading in the limit's unit. Allow another half
  unit either way for that step alone. A 1 mm limit cannot distinguish
  0.6 mm from 1.4 mm. An exact integer comparison adds no tolerance. A
  change of plane, snapping after rotation, an added observation or a
  direction-sensitive rule can change the question. Recompute the reference
  on the actual rows before claiming invariance.
* For a direct plane distance between two drawings at fixed projected
  coordinates, 5u relative at 20 km is under 0.000012 µm. A 1 mm
  comparison adds up to 500 µm. A 501.5 µm margin thus covers the two
  plane snaps, grid-distance arithmetic and millimetre rounding at
  that range. It does not cover WGS84 evaluation, a changed plane,
  sensor error, moving to a displayed pin, or crossing a discontinuity.
  An open total means the docs give no certified real-world margin.
* On a segment up to 40 km, rounding a fraction to a multiple of
  2⁻⁴⁰ moves a station at most 0.0182 µm, and 2⁻⁴⁸ at most 0.000072 µm.
  These are separate from the prefix sum, the 1 µm endpoint convention
  and conversion to a map pin. Height error from a station fraction
  error δ is at most |δ| times the endpoint height difference on that
  edge. Crossing and nearest-foot heights use their rational fractions.

| Operation | Promise, including special inputs | Maximum error or open question near a limit |
| --- | --- | --- |
| `kind`, `name`, `place_thing` | Kind number (−1 off map), name another subject, identify the owner of a place. Made lines retain source identities. | Exact identities. Open for a pin between two owners. Current answer uses the preceding vertex. |
| `precedes` | Strict UTF-8 id order, false for equal. Earlier id owns a symmetric pair. A selected later end alone gives owner_not_selected. | Exact. Renaming can change the owner. |
| `number_of`, `text_of`, knows | Omitted gives NaN or −1, explicit none gives +∞ or −2. False and zero are values. A checked read of missing data blocks. | Exact text and flags. Row quantities scale in F then round halves away, ≤½ base unit from that product. Decimal tie can differ. |
| `text_contains`, `text_starts_with`, `text_ends_with` | [Substring, prefix or suffix](../contract.md#text-tests). Over 4096 UTF-8 bytes on either side gives `cannot_measure`. Within that limit the empty pattern always matches. | Exact UTF-8 bytes. No case folding or normalization. |
| `written`, knows(list) | Forward entries including repeated and unresolved ids, ignoring minimum. Empty is known zero, omitted unknown. | Exact. |
| `links_to` | Supplied list meeting minimum, membership by id without resolving other targets. Reverse needs all incoming evidence. | Exact. |
| `link_count`, `link_at`, each | Follow targets in written order including repeats, none is zero. Absent target needs every destination table, then global coverage, else missing_table or outside_coverage. Global absence or rejection gives schema gap. Each retains other occurrences. Reverse lists each source once in ascending map ID byte order. Unknown forward gives unknown_incoming. | Exact. Reverse needs global tables or proved incoming_m around the target, including its interior. Undrawn target needs global coverage. |
| `incoming` | One source per matching forward entry, including repeats, in concrete kind number, live row and forward list order. Needs the same evidence as a reverse count, even for an empty list. | Exact source IDs, order and multiplicity. |
| `list_new`, `list_add`, `list_count`, `list_at` | Empty, append, count, zero-based read. End gives NaN. Counting or reading past the known prefix blocks when a rejected row could be next. | Exact sequence of supplied F values. |
| `unknown`, `why` | Measurement records a reason, caller takes it once. Missing reason for an unknown answer stops the rule. | Exact. No stale reasons across calls. |
| `drawing_state` | Inspect the named property or the owner's drawing without requiring it. Unknown gives −1, explicit null 0, drawn 1 even with missing heights. | Exact. |
| `geometry_of`, `position_count`, `geometry_vertex`, `place_on`, start/end/places | Ticket bound to owner, column and survey type. Written order including repeats, negative place indices count from end. No ticket survives an edit or new judgement. | Exact. A search that needs an undrawn centre gives a gap on the consuming emission, even for a place obtained earlier. |
| `vertex_height`, `knows_height`, `geometry_height` | Same survey only. At a vertex need that sample alone. Between, interpolate both. Zero and equal heights count. Null sample gives missing_height on demand. Probe false for absent or damaged data. | Exact whole µm at vertices. At a given rational station integer weighting then F division and addition (≤0.00025 µm at the survey limit). Open for coincident vertices of unequal height in a nearest tie. |
| `line_new`, `line_add` | Start empty, append places including repeats. Beyond 20 km gives too_short. No search around a temporary drawing. Repeated start closes the walk. | Exact order, F chord test. Open for zero or one vertex in some consumers. |
| `line_extend` | Append 1 to 256 consecutive place handles in order. Check every vertex as for `line_add`. Discard the line on failure. Keep the route for pins. | Exact order and same crossing pins as single appends. Same F chord test. |
| `line_has_extent` | A temporary line must have two distinct projected positions. A repeated prefix may end in a distinct point. An expired handle or fewer than two vertices gives −1. | Exact on the plan grid, subject to P. Test a one-nanodegree step near both poles. |
| `place_distance` | Plane up to 20 km chord, then straight chord. Coincident places zero. | P plus ≤3u relative on the grid locally, F beyond. No surface-distance bound. |
| `distance_to_thing`, `thing_distance` | Minimum in search plane. Contact, overlap, containment, own drawing zero. Missing or out of plane gives too_short. No coverage or reach needed. | P plus ≤5u relative on the grid. Open at cutover for long lines whose first vertices are far apart. |
| `border_distance` | Same as distance to drawing on the closed outline alone, including from a hole or inside. | P and ≤5u relative on the grid. |
| `line_nearest`, `border_nearest` | Nearest pin, first drawn edge wins ties. Border includes closing edge. No positions or too far gives no pin. | P for the distance, pin for display. Tied witness can move the full length. |
| `nearest_pin` | Project onto the first drawn edge within about a third of a millimetre of the strict minimum. Count repeated edges and close a border last. Same range as `line_nearest`. | P and F before pin rounding. An edge within the [0.32 mm cutoff](../docs/nearest.md) always counts, and rounding can admit one just beyond it. All languages agree on both hosts. The pin itself can move the full length. |
| `line_length`, `geometry_length` | Sum successive space chords in drawing order. Repeats add zero. Empty has no length. | F. For n additions of given positive chords, relative summation error ≤ nu/(1−nu), u = 2⁻⁵³, nu < 1. Chord error extra. |
| `place_along` | Chord station, exact accumulated prefix first. Within 1 µm snap to a vertex. Outside gives none. | 1 µm plus the 2⁻⁴⁰ step, F and pin. Open tie between several near vertices. Current first exact prefix wins, else first in range. |
| `length_before` | Chord prefix to own station or nearest foot. Repeated visits on own drawing keep their station. | As length plus F for last fraction. Nearest tie as above. |
| `direction_deg` | Clockwise [0,360) from local north at first place. Same projected position gives none. | F. P can change bearing by up to asin(√2 µm / separation) for separation > √2 µm. Otherwise direction can disappear. |
| `line_direction_deg` | At station or nearest foot, outgoing at bend and incoming at end. Skip collapsed edges. No direction gives too_short. | As direction. A changed branch can differ by 180°. |
| `vertex_turn_deg` | Turn from incoming to outgoing at the first copy of a vertex. A distinct leg lost in projection gives too_short. | As direction on both rays. A missing bearing cannot hide a later reversal. |
| `turn_deg` | Right positive, left negative, shortest turn, half turn +180°. | F. A change across the wrap can jump 360° in signed value. |
| `left_of` | Signed perpendicular distance to infinite line, negative right. Coincident defining places give none. | F. P alone insufficient for extrapolation or a short baseline. Open total. |
| `area_holds`, `geometry_holds` | First area vertex plane. Border always inside, including doubled edges. Even-odd interior, holes outside. | Exact on plane grid. No positive clearance guaranteed. |
| `area_size`, `geometry_size` | Same fill in m², border zero. Count both lobes of a bow tie, a twice-drawn loop zero. Empty has no answer. | Simple ring exact twice-area in µm² then F conversion and division (≤3u relative). Crossing cuts exact, F positive sum as for length with additional conversion and product error. |
| `crossings` | First drawing order, including end touches, overlap vertices and area borders. Collapsed line can touch at first height. No contacts gives empty. | Exact predicate, pin output. One grid step can miss. Distinct stations survive a common pin. Keep both occurrences of a shared key. |
| `own_crossings` | First encounter once per place. Ignore empty edges and ordinary adjacent corners including seam. Exact reversals any length. Otherwise shared run >100 µm and drift ≤100 µm. | Exact grid test with stated return allowance. Once per map pin. |
| `near_place`, `near_thing` | Inclusive direct distance then id. Place includes its owner, thing excludes itself. Empty complete table answers empty. An undrawn neighbour leaves breaches intact and replaces a pass with a gap. Missing table blocks. Rejected candidates limit usable prefix. Invalid reach stops, excessive linked offset gives beyond_reach. | P and F. Negative radius gives empty. Reach rounds to whole µm (½ µm allowance). A pin may lie up to 200 µm beyond reach only with an in-reach station (2 nm proof margin). Never infer absence outside coverage. |
| `near_pair` | As for `near_thing`, including undrawn neighbours. For one kind the shorter of the two local projections decides both inclusion and the reading. The smaller id owns the pair. Two kinds keep declaration order and use the first plane. | P and F in each plane. Test the inclusive radius before rounding, including opposite sides of a cut and projections that straddle the radius. |
| `near_place_drawn`, `near_thing_drawn` | Same distance, order and coverage checks as near. Count only drawn rows. An undrawn centre still gives a gap. | As near. Exact subset by drawing state. |
| `near_place_if_covered`, `near_thing_if_covered`, `search_bound` | As near, with −2 for an uncovered disk and a pending gap. A covered disk can still have an undrawn neighbour. Only explicit lower bound on completed searches can settle it. | As near. No prefix at survey edge. |
| covers, incoming_m | Simple shell, no holes, explicit closing copy allowed. Corners ≤600 km from first. Central-section arcs, snapped central chart. Whole footprint plus radius inside each table window. Zero-radius boundary point covered, touching line or area gets gap. | Exact chart membership. Bow <½ µm uses snapped segment with positive tangency. Otherwise reserve 2 µm, refine ambiguity to ≤1 mm bow then gap. |
| `along_open` paired_gap, nearest_gap | [Chain](../docs/wiki/Along-a-line.md) order, flip to join. Pair smaller total end chords, then smaller (latitude, longitude) ends. Both closed retain directions. Closed first pairs greater second start, closed second reverses for smaller first start. Pair by chord fractions or measure to entire opposite side. | P and F in first bank start plane. Empty, disconnected, upright or beyond 20 km gives too_short. Ties can change the entire pairing. |
| `along_change` | Signed end minus start. Merge bends and bends shifted back one window. On one affine piece use slope times window for a tie. | F. A window needs only its ends. An excess up to 1 µm gives one window, more gives too_short. |
| `along_open` height, height difference | Signed linear height or left minus paired right. Equal heights flat. Vertical jumps undefined. Required missing sample gives missing_height. | F. At an exact vertex the one observation suffices, even next to a missing sample. |
| `along_slice` first, trim, between, up_to | Relative to current left start, trim both ends. First requires length, up_to clips. Empty or unavailable gives too_short. Right remains whole for nearest. | F plus at most 1 µm excess at end. |
| `along_read` min, max, at | First extreme including between vertices, or spot. Incoming witness at switch, earlier oriented feature on equal curves. | P and F for gaps, F heights. No bound on station movement under near ties. |
| `along_stat` mean, length | Chord-length weighted continuous mean, section length. | P for mean gap at fixed weights plus F. Length as line with F subtraction. |
| `along_stat` share_below | Strict fraction by length, all disjoint stretches. Constant equality and tangent contribute zero. | Up to 1 (entire share) at threshold. |
| `along_stat` max_rate, rate_at | Greatest absolute slope, signed slope looking forward except back at section end. | F. Open total, arbitrarily sensitive for very short edges. |
| `along_walk`, `reading_length`, `reading_place` | Ends, breaks, switches and interior minima in order. Value, original left station, left and right pins (both left for single height). | As read and pin with the 2⁻⁴⁸ step. Open count for coincident breaks. |
| `along_budget`, `along_steps` | Next operation uses smaller allowance. Charge per contract, report allowance + 1 on exhaustion. Stop on storage or fuel limit. | Exact counts, no partial verdict. |
| Quantities, `mm`, `meters`, `count`, `rounded` | Construct in whole base units. Divide by the factor to read. Rounding in a named unit takes halves away from zero, including negative heights. Unknown readings block before conversion. | ≤½ base unit from the binary product on input. Each conversion adds ≤½ ulp for normal finite results. Allow another ½ named unit for explicit rounding. |
| Quantity arithmetic, `part_of`, `abs`, `min`, `max` | Operate on base values. Like dimensions for addition and comparison. The part of a zero whole is defined to be zero. An empty list has no extreme. | Exact selection and absolute value. Each ordinary +, −, ×, ÷ adds ≤½ ulp for normal finite results. No general relative bound after cancellation. |
| `natural_log`, checked division and square root | Nonpositive log, zero divisor or negative radicand gives arithmetic gap via checked helpers. | F. Basic division and square root round to ≤½ ulp in normal range. Open log error. Integer rounding conventions vary by language. |
| `rule_input`, `rule_also`, limits and bands | Fixed inputs, one reading per additional limit. AtMost/AtLeast allow equality, Below/Above fail it. Band fails strictly inside. Evaluate all selector assignments together. Mixed answers give gap. | Exact rounded counts. Open for counts passed through F beyond 2⁵³. |
| `rule_bound` | Inclusive lower or upper. Only unanimous completions settle the verdict. Unfinished link preserves outside_coverage when open. | Exact on rounded endpoints. |
| `emit_begin`, `emit`, `emit_show`, `emit_gap` | One candidate per target and distinct explicit station. Callback confines gap. Outer gap cancels pending answers. No candidates means no passing key. | Exact key and multiplicity. Station inside edge uses pin. Replaying an occurrence stops. |
| `emit_decided` | One pass, failure or skip per target and station. A missing read still takes precedence. Invalid reasons stop the rule. | Exact key, multiplicity and reason from the rule text. See [park decisions](../tests/test_verdicts.py). |
| park `drops`, `steepest` | Successive signed drops, start of largest positive drop or none. Missing required survey blocks. | Exact vertex differences. Open tie. Currently first maximum. |
| park `sand`, `for_toddlers`, `how_many` | Linked depth or explicit none, all posts for toddlers, list count. Unknown dependent read blocks. | Exact stored values. Open empty all-test. Currently true. |
| park `total` | Length sum times count, doubled if requested, plus share of line length. | F, as length plus products. Open for overflow. Negative count stops this fixture. |
| park `leaning`, `closest` | Posts by distance from place, post nearest any given place. | As place_distance. Open ties and empty closest inputs. Currently first on ties. |
| park `rope` | Walk to nearest unused end. On ties prefer longer line then drawn bearings and distances in order from post. | As length, direction and distance. Open empty set and tied ends of same line. |
| park `strip_crossings` | Walk left, join ends, reverse right, join starts. Discard empty joins. No extent or too far gives too_short. Empty answer promises simple positive area. | As own_crossings, including seam. |

The two starting regressions are 8eed8a8 (rounded turn-backs) and 31987cc
(both strip joins). The hunt below uses invented drawings only.

## Which to check first

This order estimates exposure from the inputs each error needs. There
is no user telemetry. A missing emission can conceal a breach without
ever producing a pass key.

1. **Half-unit heights.** Whole millimetre observations often have an
   odd sum. A single ramp then averages to a half millimetre. A crossing
   at a rational fraction can give the same tie. Check both band edges.
2. **Symmetric or parallel designs.** Equal end costs can exchange the
   two height readings. A constant clearance at a strict threshold
   can put the entire walk on the wrong side. Neither needs a long line.
3. **Drawings intended to touch.** Look for an end on an edge after
   moving a drawing and for a neighbour exactly on an inclusive circle.
   One missed contact can remove a survey check.
4. **Searches at the declared reach.** A vertex or a station on a
   linked line used to buy an extra fraction of a millimetre. Here
   the right result is an open gap, even for an empty neighbourhood.
5. **Very close stations and very narrow returns.** A half-grid pin
   can change a second height read. Two crossings can occupy a single
   pin. A bridge across a bay shorter than 100 µm can escape reach
   between two supported endpoints. These need unusually fine detail.

The converse errors included a low reading at the upper band edge, a
low ramp mean, a low passage clearance, an extra crossing and a wrong
second-survey height. The polar key and missing endpoint observation
were identity and availability errors. The diagonal tie, survey tangent
and repeated emission checks also guard against regressions seen
during the repairs.

## Reproductions

* **Missed neighbour**. Judge a line from (0,0) to (742,996) with a post
  at (341,479), in nanodegrees. Search 1411 µm. The exact altitude is
  1411 µm. Subtracting a rounded foot gave 1411.0000000000014 and left
  the list empty. Use the integer twice-area before dividing. On the
  projected grid this bounds the interior distance calculation by 5u
  relative (integer conversions, square root and division, exact zero).
  See `a_post_on_the_search_circle_is_found_in_both_directions`.
* **Lost crossing**. Draw (0,0) to (10,0) and (4,−1), (5,3), (4,−2).
  Two crossings of the first edge have different fractions and potentially
  different heights. Both pins round to (4,0). Counting by pin let a
  maximum of one pass. Compare rational stations before making pins.
  With first heights 0 and 3450 mm and second heights all zero, one
  crossing is below 1500 mm, one above. The first version of this fix
  stopped a rule emitting both. Give each crossing its own occurrence
  in walking order before handing the pins to the rule. See
  `distinct_crossings_can_have_the_same_pin` and
  `a_shared_pin_keeps_both_emissions_but_cannot_be_replayed`.
* **Search beyond reach**. Put A at (0,0) and B at (1,0), grant A 1 m
  and search 1 m from B. The 200 µm allowance for moving an interpolated
  pin back to the grid covered the entire 111 µm offset of B. Charging
  the drawn offset gives beyond_reach. See `a_linked_vertex_is_not_a_rounded_pin`.
* **Unproved reach between endpoints**. In plane µm draw (0,0), (0,100),
  (80,100), (80,0). The line joining its ends needs 40 µm of reach at
  the middle. With 39 the old test accepted the whole line because it
  stopped checking under 100 µm. Subdivide until proved, charging for
  sideways rounding, or leave a gap. See `even_a_short_bridge_must_fit_the_reach`.

* **A passing height inside the forbidden band**. Give unstaffed chute A
  vertices (0,0,73) and (18,0,1743), and B (10,−1,0) and (10,1,0).
  At the crossing, 73 + 1670 × 1113/2004 = 1000.5 mm. The rounded
  fraction gave 1000499.9999999999 µm. `chute.band/A@B` passed at
  1000 instead of breaking at 1001. Weight the observations as integers
  before division. See `an_interpolated_half_millimetre_stays_on_the_tie`.
* **False survey gap during the hunt**. At the north pole test the
  horizontal edge (−9999998,−1000033) to (9999998,−1000033) in µm.
  Squaring a large area in the first distance repair put that edge a bit
  inside a disk of radius 1000033 µm. Divide with integer quotient and
  remainder on edges of integral length. See
  `a_closed_disk_can_be_tangent_near_the_pole`. The earlier diagonal
  tie at squared distance 50 remains covered by `shapes_are_so_far_apart`.

* **Unwarranted finding on the upper edge**. With A (0,0,217), (17,0,4947)
  and the same B, the height is 2999.5 mm. The old native judge reported
  2999. Integer weights restore the pass at 3000. See `bands` in
  [maps.py](../tests/hunt/maps.py) for both sides and unknowns.

* **Unnecessary gap**. The profile of (0,0,700), (0,1000,null) refused
  the height at zero. An endpoint reading now uses just its own sample
  on each side. A slope or average still needs both ends. See
  `one_observation_suffices_for_a_spot_but_not_a_rate`.

* **Missed end touch and extra crossing**. Let y = 60000020000. Draw
  (0,y+10000) to (−40000,y) against (−30000,y) to (−50000,y). In the
  first plane all three northings round to −1114122 µm. Subtracting
  rounded Earth coordinates took −1114122.499289… to the other cell.
  The old engine found no crossing and a gap of 0.49999955 µm. Moving
  the drawing west by 179° restored the touch. In the opposite direction
  the same error added a second crossing of (40000,y+10000),
  (20000,y−10000), (0,y+10000) against (40000,y−20000), (10000,y).
  Within 20 nm of a half-step compute the displacement from the original
  angular differences. This is a second evaluation, with the same grid
  and comparison. See
  `a_touch_survives_a_change_of_longitude_at_a_half_step`.

* **Reach at an interpolated place**. Draw parallel lines from y = 0
  to 2 with x = 0 and 1. Interpolating the second at its middle still
  let the whole radius through after the vertex fix. Its actual pin
  displacement is zero. Before using the grid allowance require proof
  that the unpinned station fits the budget. A genuine crossing still
  gets its reach. See `interpolating_a_link_cannot_create_reach`.

* **A strict share off by the entire walk**. Use (0,0) to (742,996)
  against (−2704286,−3614935) to (2691036,3627310). On the grid the
  banks are parallel in direction (3,4). The exact clearance is 1000.5
  mm throughout. The nearest profile subtracted two rounded products
  and reported a share of 1 strictly below that limit, sufficient for
  a minimum-share rule to pass. The correct share is 0. With the same
  first bank and (−1357330,−1806905) to (1343651,1818674), the park's
  `post.passage` also gave a wrong finding, 999 mm at a true 999.5.
  Form the signed area exactly before division, as for a single foot.
  See `parallel_banks_at_a_limit_have_nothing_below_it`.

* **Wrong polar station key**. Interpolate halfway between (0,89999999999)
  and (90000000000,89999999998). At horizontal radii in ratio 1 to 2
  the meridian is atan(2), or 63434948823 nanodegrees. The old pin
  gave 63434762835. Compute the small angle from the pole before
  converting to radians. The displacement is tiny but the longitude
  appears in emission keys. This was an identity error. No breach
  was established for this example. See
  `the_meridian_of_a_polar_pin_comes_from_the_colatitudes`.

* **A tie that changed the paired height by a metre**. Draw A from
  (10,0,2000) to (10,1,2000) and B from (9,0,1000) to (11,0,0).
  Reflection about longitude 10 fixes A and exchanges the ends of B.
  At distance zero the smaller ends pair and give 1000 mm. Subtracting
  rounded Cartesian coordinates chose the other end, passing a 1500 mm
  minimum at 2000. Compute end chords from the meridian radii, vertical
  coordinates and longitude difference. See
  `moving_a_symmetric_pair_cannot_exchange_the_heights`.

* **A ramp on a half-unit mean**. Draw (0,0,0) to (5,0,2001).
  The continuous mean is 1000.5 mm. Multiplying by the edge length
  and dividing by the same length gave 1000499.9999999999 µm,
  passing a maximum of 1000 mm. Conversely the ramp to (7,0,5999)
  fell short of a minimum of 3000 mm. Update the weighted mean by
  the difference from the previous mean. A single piece or pieces
  of equal mean keep their value. See
  `averaging_a_ramp_keeps_a_half_millimetre`.

* **Wrong half-grid pin on a second survey**. Give A (9,0,2000)
  to (10,0,2000) and B (9,−1,0) to (10,1,1000). A is wet. Both
  planes through the ends give a midpoint crossing. Rounding longitude
  9.5 down to 9 put the nearest point on B at 400 mm, passing
  `chute.crossings` at 1600. The correct pin at 10 gives 600 mm on B
  and a 1400 mm finding. At longitude −1000000000 instead of 9 the
  reverse error gave an unwarranted finding. Bisect the longitude
  angle exactly when the endpoint radii are equal. See
  `a_half_grid_crossing_uses_the_same_height_after_a_move_east`.

## Independent checks

[earth.py](../tests/hunt/earth.py) uses 52 decimal digits, Taylor series,
the support point of a stretched sphere, and a normal found by a Lagrange
multiplier. [plane.py](../tests/hunt/plane.py) uses rational line equations,
side lengths, winding and an oriented boundary integral after cancelling
double edges. [profiles.py](../tests/hunt/profiles.py) fits polynomials
through three samples, compares every pair of sites and integrates by
completing the square. These modules do not load the engine.

[check.py](../tests/hunt/check.py) calls the public words, including
coordinates less than 10 nm from a half µm. A separate sweep checks the
projection itself (0.718 µm absolute at the origin in this experiment).
Numeric test thresholds are diagnostic, never a waiver
for a different verdict. They are not guaranteed error bounds.

[park.py](../tests/hunt/park.py) computes verdicts independently on
the synthetic family in [maps.py](../tests/hunt/maps.py). Its formulae
are specific to those maps, including two-point height surveys and the
park's current limits. The boundary cases check all three states of a
link sheet, reverse multiplicity, a missing table, missing survey heights,
equal levels, selector alternatives and both open band ends. A partial
survey can lose answers but cannot add a pass. A checked partition with
all evidence must give every answer, including gaps and multiplicities.

[hosts.py](../tests/hunt/hosts.py) generates seven small rules, compiles
them alongside all park rules and runs the native judge, interpreted
Python and [WebAssembly](../tests/hunt/page.mjs). Native and page workers
also judge the cut map and join in reverse reply order. Run the Python
rule bodies on the delivered rows for each owner too, unless an
incomplete input or a planner block requires metadata that a bare
map cannot carry. The Python `Pieces` API and the page both run those
cases with their manifests. Compare decisions
by key, outcome, count, value, unit, bound and gap cause. For compiled
hosts compare full findings, gaps, passes and trials too. Host agreement
alone cannot catch a common engine error. The reference checks exercise
specific branches of every rule. The rotating family also requires the
full multiset of expected keys, including station coordinates.

[The pair checks](../tests/hunt/pairs.py) put benches on opposite sides
of the cut. One nanodegree either way from the 1009 mm radius changes
a pass to a breach or removes the pair. Swap the ids where the two
projections straddle the radius. A bench and an edging keep their kind
order even when the edging has the smaller id. Omit a bench drawing and
give an edging a null drawing. Both passes become gaps and a known breach
remains.

[windows.py](../tests/hunt/windows.py) checks ordinary and optional
searches against a central chart, local edges and an independent angular
subdivision for long arcs with more than 1 m of clearance either way.
It checks whether the incoming link disk for two inherited tables
fits with one grid step to spare. Supplying a proven zero range and
omitting the range give different results. An unfinished count of
five bare marks gives a gap and six prove a breach. The reference
does not certify long-arc tangencies.

[The park checks](../tests/hunt/maps.py) pair an unsigned permit with
a walk whose required kerb list is omitted or empty. Neither kind has
geometry. Only the permit gets a rule finding. The walk gets a schema
finding and a gap for each rule, including those reading other links.

[data.py](../tests/hunt/data.py) checks substring, prefix and suffix tests
against Python byte strings. It tries each pair of notice texts both as
map values and with a byte list for the pattern. It checks that a pass
cannot replace a gap above 4096 bytes, even with an empty pattern.

It also checks all seven length units, including
values on each side of a half base unit. It checks the ten park
measurements, including equal drops and equidistant posts. It checks
the four searches, height probes, empty lists and missing fields.
On 256 seeded random parks it builds a list per post from net and slide
rows and compares it with `incoming`. It checks `post.carries` against
the sorted distinct IDs from the same list. It counts steps from the
contract on a one-piece profile, tests the cache, checks exhaustion
one step short and tries expired tickets. The strict share rule checks
both sides of an exactly parallel walk. The
math rule compares a square root followed by a logarithm with half the
decimal logarithm. It exercises arithmetic gaps too. The mean and
paired height rules test the two profile rounding examples above.
The park crossing rule also checks the pin itself by reading the other
survey at the foot from that pin, in both hemispheres and across the
date line. The long run also tries 144 reflected pairs and all eight
directions of a three-line chain beside a closed walk.

### Which side of a millimetre?

[The exact limit checks](../tests/hunt/exact.py) start with a whole
survey height. Take a hundredth of it to get 101 known readings from
1499.50 through 1500.50 mm. Compare the original integers to predict
all 606 verdicts for the four inequalities and both ends of a band.

Then draw the [tether](../tests/park/rules/post_tether.py) from a fixed
point. Turn 1500 mm through all 360 whole degrees at each of four
locations. Decide from the submitted positions by comparing squared
distances before taking a square root. At longitude and latitude zero,
172 of the 360 passed and 188 failed. That split describes these
drawings alone. A move changes which way a point snaps.

The ordinary hunt also tries five nearby lengths at eight angles.
The long hunt turns all six lengths through every whole degree.
The native host, page and Python compare findings and recorded passes,
including the reading on a passing link.

## Repeating the hunt

* `make hunt-grid` checks 100 drawings with a fixed seed, including
  retraced bridges and a doubled shell. It took 16.4 seconds on this
  checkout with an empty build directory and downloaded tools and
  sources already available. The CI job has a two-minute timeout,
  including setup. The local measurement excludes downloading the
  toolchain and crates.
* `make hunt` adds the hosts, direct words, 38 park maps, five limit maps,
  nine pair maps and checked pieces.
  Before the pair checks it took 57 seconds here after `make test-native`.
  The GitHub runner has its own two-minute limit for this step.
* `make hunt long=1` extends the grid to 4948 surveys, the rotation to
  all 360 whole degrees and the line to 4096 positions. It checks 415
  park maps, five limit maps and nine pair maps with a release build of
  the native judge. A failing whole map stays in `target/hunt/last.json`.
  All cases are invented.

Before the tether checks the local long run took 3 min 16 s with the hosts built. All
38 rules agreed across hosts. All 413 checked cuts matched their
whole maps, including 334 with multiple pieces. The Python bodies
also replayed 407 deliveries grouped by map. The other six cuts needed
planner metadata and ran through the two checked workers. The separate
`make test-native` survey-window test recorded 3450 surviving jobs on
96 pairs, 1321 gaps and no false passes.

### Limits of this evidence

The independent model covers mathematical operations and decisions.
Checks of `name`, `rule_input`, `rule_also`, `rule_bound`, `search_bound`
and the `emit` family use the expected answers for the generated and
park rules. They do not implement a second module interpreter or
validate every invalid call. The step reference excludes the general
nearest-profile indexing and merge costs. The ticket checks cover
a new judgement, with no proof of lifetime across arbitrary edits.
The tests sample malformed inputs, cut assignments and resource
limits. The integer grid itself is part of the question. An
extra sample can move a straight edge on projection. A split can also
add a height, a measured station or a candidate to a vertex loop.
For those rules compare with the revised reference on the new drawing.

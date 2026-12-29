# Where a gap reaches zero

Proposal for plan profiles. The [park drawings](../tests/test_contact_cases.py)
show the open cases and nearby answers to preserve.

## Keep the place on the walk

Store the original directed edge and the fraction along it on each bank.
For an overlap keep both ends. Order contacts by edge and fraction on
the first walk. Count a shared vertex once and a second visit separately.
Keep the incoming target for the pins at a nearest switch.

The drawing uses projected vertices in whole micrometres in one frame.
Progress uses Earth chord lengths. Displaying a pin moves it back to the
ellipsoid and rounds it to the map grid. Different places can share a pin.
Derive both pins from the winning contact and never measure back from them.

## Decide zero before rounding a distance

Use an exact predicate on the original projected endpoints. For a nearest
gap test segment intersection, including tips, collapsed projections and
overlap. For paired banks also require equal fractions of the complete
oriented walks. Within an overlap this can hold once, everywhere or nowhere.

On two single edges both components of the displacement must vanish at
the same fraction. A determinant of one square micrometre rules out
contact even when the floating products tie. Preserve the positive gap.
Ordinary rule rounding stays the default.

On longer walks, translating a drawing can give equal outer chords
different low bits. Compute chord lengths from relative angular steps.
Reuse identical terms, cancel common terms and compare bounds on the
remaining sums. Refine uncertain comparisons from the input coordinates.
The open question is how to prove equality within a bounded amount of
work when the bounds never separate. Uncertainty cannot establish a pass.

## Give one contact one public distance

Multiply progress by the first walk's public length and round once to
binary64. A midpoint then lives at `length()/2`. If contacts round to the
same distance, keep their order internally and show the first.

* `min()`, `readings()` and `at()` consult the same ordered contacts.
  Both closed cuts at a minimum include it. The adjacent representable
  distance outside an isolated contact excludes it. An overlap starts
  at its first retained point.
* A section keeps the original frame and pairing. Read a minimum back
  with `whole.at(r.after)`. For local spots and cuts, subtract the section
  start once from each public distance. Use those offsets directly.
* `rate_at()` looks ahead, except at the stretch end where it looks back.
  At zero use the outgoing speed of separation, the negative incoming
  speed at the end, or zero on the coincident side of an overlap.

Keep the ordered paired merge and nearest box search. Test reversals,
translations and adjacent cuts. Compare release timings for a straight
walk against a zigzag at 4,096 and 65,536 edges.

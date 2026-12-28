Choose the first post with the smallest plan distance in metres
to **any** supplied place. With no places all distances are infinite,
so the first post wins. Cost grows with posts times places.

# Errors
This comparison returns no gap. Distances beyond the local plane
use chords.

# Panics
An empty post list leaves no candidate. A native call panics
if it needs to compare positions.

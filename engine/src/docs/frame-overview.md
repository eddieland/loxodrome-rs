Project WGS84 positions onto a local grid for a park drawing.

Use [`ecef`] to cross the date line without a jump in longitude.
Use [`LocalFrame::project`] for integer east and north coordinates
in micrometres. Latitude comes first in [`ecef`]. Map rows use
longitude first. At a pole use longitude zero.

The pinned trigonometric functions keep the projections reproducible.
Chords and distances use floating point. Intersection tests use
integer coordinates. Projection and snapping both affect the result.
The 0.5 µm rounding limit per axis applies only to snapping.

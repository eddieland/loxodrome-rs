//! A small change across an axis can change the chord by much less than a grid
//! step.

use crate::frame::chord_m;
use crate::grid::GridPosition;
use crate::space::Space;

pub(super) fn diagonal(space: Space, start: GridPosition, end: GridPosition, meters: f64) -> GridPosition {
  let [lon, lat] = space.degrees(start);
  let origin = space.place(start);
  let length = |p| chord_m(origin, space.place(p));
  let offset = |along, across| {
    let xy = if start.lat_ndeg == end.lat_ndeg {
      [along, across]
    } else {
      [across, along]
    };
    space.offset(lat, lon, 0., xy)
  };
  let mut best = end;
  let mut error = (length(end) - meters).abs();
  // Shorten one leg and solve for the other after snapping the first to the
  // grid.
  for back in 0..64 {
    let along = meters - f64::from(back) * space.grid_um() / 2e6;
    if along <= 0. || error < 0.1e-6 {
      break;
    }
    let Some(base) = offset(along, 0.).map(length) else {
      continue;
    };
    if base < meters
      && let Some(point) = offset(along, (meters * meters - base * base).sqrt())
    {
      let difference = (length(point) - meters).abs();
      if difference < error {
        best = point;
        error = difference;
      }
    }
  }
  best
}

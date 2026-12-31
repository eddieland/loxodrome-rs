//! A single grid step along an axis is about 110 µm. A small change
//! across the axis can change the chord by much less.

use crate::frame::{chord_m, ecef};
use crate::grid::{GridPosition, NDEG};

/// Keep the closest of a bounded set of short diagonals. This is only
/// used for fine length probes on straight lines and point pairs.
pub(super) fn diagonal(start: GridPosition, end: GridPosition, meters: f64) -> GridPosition {
  let origin = ecef(start.lat_ndeg, start.lon_ndeg);
  let length = |p: GridPosition| chord_m(origin, ecef(p.lat_ndeg, p.lon_ndeg));
  let mut best = end;
  let mut error = (length(end) - meters).abs();
  let east = end.lat_ndeg == start.lat_ndeg;
  let wrap = |x: i64| (x + 180 * NDEG).rem_euclid(360 * NDEG) - 180 * NDEG;
  let step = length(GridPosition {
    lat_ndeg: start.lat_ndeg + i64::from(east),
    lon_ndeg: wrap(start.lon_ndeg + i64::from(!east)),
  });
  for back in 0..64 {
    if error < 0.1e-6 {
      break;
    }
    let mut point = end;
    if east {
      point.lon_ndeg = wrap(end.lon_ndeg - back);
    } else {
      point.lat_ndeg -= back;
    }
    let base = length(point);
    if base >= meters {
      continue;
    }
    let across = ((meters * meters - base * base).sqrt() / step).round() as i64;
    if east {
      point.lat_ndeg += across;
    } else {
      point.lon_ndeg = wrap(point.lon_ndeg + across);
    }
    let difference = (length(point) - meters).abs();
    if difference < error {
      best = point;
      error = difference;
    }
  }
  best
}

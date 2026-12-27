//! Test one point in a fixed chart, then clearance in the search plane.
//! A connected footprint cannot escape without meeting the border, even
//! where a bay runs between two of its vertices.

use std::sync::Arc;

use crate::frame::{Ecef, Gnomonic, LocalFrame, PlanePoint, arc_middle, chord_m, ecef, nearest_on_segment};
use crate::grid::GridPosition;
use crate::map::{Shape, check_shape_with_limit};
use crate::measure::crosses_ray;
use crate::meet::meet_itself;
use crate::nearby::{self, apart_um};

// At 600 km even the lowest corner has depth > 6,300 km in the chart
// and lies within 0.10 radians of its axis, including geodetic tilt.
const MAX_CORNER_M: f64 = 600_000.0;

#[derive(Debug)]
pub(super) struct Outline {
  chart: Gnomonic,
  ring: Vec<PlanePoint>,
  positions: Vec<Ecef>,
  bottom: i64,
  height: i64,
  bands: Vec<Vec<usize>>,
  interior: Option<Box<Interior>>,
}

impl Outline {
  pub(super) fn read(mut shell: Vec<[i64; 2]>) -> Result<Arc<Self>, String> {
    if shell.first() == shell.last() {
      shell.pop();
    }
    let (lon, lat): (Vec<_>, Vec<_>) = shell.iter().map(|&[x, y]| (x, y)).unzip();
    let positions: Vec<_> = shell.iter().map(|&[x, y]| ecef(y, x)).collect();
    check_shape_with_limit(Shape::Area, (&lat, &lon), &positions, MAX_CORNER_M)?;
    let chart = Gnomonic::at(GridPosition {
      lat_ndeg: lat[0],
      lon_ndeg: lon[0],
    });
    let ring: Vec<_> = positions.iter().map(|&p| chart.project(p).unwrap()).collect();
    if ring.iter().zip(ring.iter().cycle().skip(1)).any(|(a, b)| a == b) || !meet_itself(&ring, true).is_empty() {
      return Err("give one simple outline without crossings or repeated corners".into());
    }
    // Both ray crossings and clearance need only edges in the relevant
    // horizontal bands. Cap replication even for very long verticals.
    let bottom = ring.iter().map(|p| p[1]).min().unwrap();
    let top = ring.iter().map(|p| p[1]).max().unwrap();
    let count = (ring.len() / 4).clamp(1, 512);
    let height = (top - bottom) / count as i64 + 1;
    let mut bands = vec![Vec::new(); count];
    for (i, a) in ring.iter().enumerate() {
      let b = ring[(i + 1) % ring.len()];
      let band = |y| ((y - bottom) / height) as usize;
      for list in &mut bands[band(a[1].min(b[1]))..=band(a[1].max(b[1]))] {
        list.push(i);
      }
    }
    let interior = (ring.len() >= 64).then(|| Box::new(Interior::new(&ring)));
    Ok(Arc::new(Self {
      interior,
      chart,
      ring,
      positions,
      bottom,
      height,
      bands,
    }))
  }

  pub(super) fn contains(&self, start: Ecef, frame: &LocalFrame, footprint: &nearby::Shape, radius_um: f64) -> bool {
    let Some([x, y]) = self.chart.project(start) else {
      return false;
    };
    let [u, v] = footprint.0[0];
    let span = footprint.0[1..]
      .iter()
      .map(|[a, b]| (a - u).abs() + (b - v).abs())
      .max()
      .unwrap_or(0);
    // In this cap central projection stretches a chord by at most 1.12.
    // The search plane keeps at least 95% of it. Round out for both grids.
    let pad = ((span as f64 + radius_um) * 1.25) as i64 + 5;
    if self.interior.as_ref().is_some_and(|grid| grid.holds([x, y], pad)) {
      return true;
    }
    // Clamp before narrowing to the host's index size. On wasm32 a
    // wide search over a very thin outline can span more than 2^32 bands.
    let band = |h: i64| ((h - self.bottom) / self.height).clamp(0, self.bands.len() as i64 - 1) as usize;
    let first = band(y - pad);
    let last = band(y + pad);
    let point = radius_um == 0.0 && footprint.0.len() == 1;
    let mut inside = false;
    for row in first..=last {
      let floor = self.bottom + row as i64 * self.height;
      for &i in &self.bands[row] {
        let j = (i + 1) % self.ring.len();
        let (a, b) = (self.ring[i], self.ring[j]);
        let low = a[1].min(b[1]);
        if row != first && low < floor {
          continue; // Already visited in the preceding band.
        }
        let high = a[1].max(b[1]);
        if low > y + pad || high < y - pad || a[0].max(b[0]) < x - pad {
          continue;
        }
        if low <= y && y <= high {
          let Some(crosses) = crosses_ray(a, b, [x, y]) else {
            return point;
          };
          inside ^= crosses;
        }
        if !point
          && a[0].min(b[0]) <= x + pad
          && !clear(frame, footprint, radius_um, self.positions[i], self.positions[j])
        {
          return false;
        }
      }
    }
    inside
  }
}

// The arc is the chord scaled outward from Earth's center. In the
// search plane that motion is small, even for quite long chords.
fn clear(frame: &LocalFrame, footprint: &nearby::Shape, radius_um: f64, a: Ecef, b: Ecef) -> bool {
  let ends = [frame.project(a), frame.project(b)];
  // The projection of Earth's center lies at most 22 km from the origin
  // of a WGS84 tangent plane. Bound the radial scale increase on the
  // scaled unit sphere, 1/sqrt(1 - (length / (2*b))^2) - 1, rounding up
  // for chords up to 1,200 km. b is the semi-minor axis.
  let offset = ends.map(|[x, y]| x.abs() + y.abs());
  let length = chord_m(a, b);
  let bow = (offset[0].max(offset[1]) as f64 + 22e9) * length * length / (8.0 * 6.2e6 * 6.2e6);
  let limit = radius_um + bow + 2.0;
  let distance = if footprint.0.len() == 1 {
    nearest_on_segment(footprint.0[0], &ends).0
  } else {
    let Some(d) = apart_um(footprint, &(ends.to_vec(), false), limit) else {
      return true;
    };
    d
  };
  if distance > limit {
    return true;
  }
  // Below half a grid step use the snapped segment. A closed disk
  // may touch it. A zero-width path could cross at that very point.
  if bow < 0.5 {
    return distance > radius_um || distance == radius_um && radius_um > 0.0;
  }
  // Stop at a millimeter of uncertainty. Never award a doubtful pass.
  if distance + bow + 2.0 < radius_um || bow <= 1_000.0 {
    return false;
  }
  let middle = arc_middle(a, b);
  clear(frame, footprint, radius_um, a, middle) && clear(frame, footprint, radius_um, middle, b)
}

// One bit per cell for the common case of a small search well inside
// a detailed outline. A false bit sends us to the bands for a full check.
#[derive(Debug)]
struct Interior {
  origin: PlanePoint,
  shift: u32,
  rows: [u128; 128],
}

impl Interior {
  fn new(ring: &[PlanePoint]) -> Self {
    let origin = [0, 1].map(|i| ring.iter().map(|p| p[i]).min().unwrap());
    let span = ring
      .iter()
      .map(|p| (p[0] - origin[0]).max(p[1] - origin[1]))
      .max()
      .unwrap();
    // Round the cell width up to a power of two for cheap lookup.
    let shift = (span as u64 / 128 + 1).next_power_of_two().trailing_zeros();
    let mut rows = [0u128; 128];
    let mut border = [0u128; 128];
    let cell = |p: PlanePoint| [0, 1].map(|i| ((p[i] - origin[i]) >> shift) as usize);
    for (&a, &b) in ring.iter().zip(ring.iter().cycle().skip(1)) {
      let ([x, y], [u, v]) = (cell(a), cell(b));
      let (left, right) = (x.min(u), x.max(u));
      let (bottom, top) = (y.min(v), y.max(v));
      // A ray just below each row's top crosses this edge from all
      // columns to its left. Discard the edge box and its neighbours
      // separately, so we need no crossing coordinate inside the box.
      for row in &mut rows[bottom..top] {
        *row ^= (1u128 << left) - 1;
      }
      let first = left.saturating_sub(1);
      let last = (right + 1).min(127);
      let mask = (u128::MAX << first) & (u128::MAX >> (127 - last));
      for row in &mut border[bottom.saturating_sub(1)..=(top + 1).min(127)] {
        *row |= mask;
      }
    }
    for (row, near) in rows.iter_mut().zip(border) {
      *row &= !near;
    }
    Self { origin, shift, rows }
  }

  fn holds(&self, [x, y]: PlanePoint, pad: i64) -> bool {
    let [u, v] = self.origin;
    if pad > (1 << self.shift) || x < u || y < v {
      return false;
    }
    let (column, row) = ((x - u) >> self.shift, (y - v) >> self.shift);
    row < 128 && column < 128 && self.rows[row as usize] & (1u128 << column) != 0
  }
}

#[cfg(test)]
mod tests {
  use super::*;
  use crate::measure::in_ring;

  #[test]
  fn grid_and_bands_agree_with_every_edge() {
    // Heavily indented, with long edges spanning many bands.
    let ring = (0..192)
      .map(|i| {
        let angle = f64::from(i) * std::f64::consts::TAU / 192.;
        let radius = 800e6 * (1. + 0.32 * (angle * 9.).cos());
        [(radius * angle.cos()) as i64, (radius * angle.sin()) as i64]
      })
      .collect();
    let outline = Outline::read(ring).unwrap();
    let mut fast = 0;
    let mut state = 1905_u32;
    let mut coordinate = || {
      state = state.wrapping_mul(1664525).wrapping_add(1013904223);
      i64::from(state as i32) / 2
    };
    for i in 0..4096 {
      let pos = GridPosition {
        lat_ndeg: coordinate(),
        lon_ndeg: coordinate(),
      };
      let origin = ecef(pos.lat_ndeg, pos.lon_ndeg);
      let frame = LocalFrame::at(pos);
      let q = outline.chart.project(origin).unwrap();
      let mut points = vec![[0, 0]];
      if i % 64 == 0 {
        points.push([7_000_000_000, 4_000_000_000]);
      }
      let footprint = (points, false);
      let r = [0., 20e6, 3e9, 20e9][i % 4];
      let inside = in_ring(&outline.ring, q);
      let positions = &outline.positions;
      let expected = inside
        && positions
          .iter()
          .zip(positions.iter().cycle().skip(1))
          .all(|(&a, &b)| clear(&frame, &footprint, r, a, b));
      assert_eq!(outline.contains(origin, &frame, &footprint, r), expected, "probe {i}");
      if outline.interior.as_ref().unwrap().holds(q, 25_000_005) {
        fast += 1;
      }
    }
    assert!(fast > 500);
  }
}

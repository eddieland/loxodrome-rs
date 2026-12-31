#![doc = include_str!("docs/frame-overview.md")]

use crate::grid::{GridPosition, NDEG};

const SEMI_MAJOR_M: f64 = 6_378_137.0;
const FLATTENING: f64 = 1.0 / 298.257_223_563;

/// Earth-centered Cartesian coordinates in meters, on the WGS84 ellipsoid.
pub type Ecef = [f64; 3];

/// A point of a local plane in micrometers: east, north.
pub type PlanePoint = [i64; 2];

fn sin_cos(ndeg: i64) -> (f64, f64) {
  sin_cos_deg(ndeg as f64 / NDEG as f64)
}

// Near a pole the horizontal radius depends on a very small angle.
// Subtract in nanodegrees before converting to radians, so a pin made
// between different meridians keeps the ratio of their radii.
fn latitude(ndeg: i64) -> (f64, f64) {
  if ndeg.abs() <= 45 * NDEG {
    return sin_cos(ndeg);
  }
  let (sin, cos) = sin_cos(90 * NDEG - ndeg.abs());
  (cos.copysign(ndeg as f64), sin)
}

/// Return sine first, then cosine. Uses the pinned libm on radians.
/// No angle reduction by the caller is needed. Nonfinite inputs give NaNs.
pub fn sin_cos_deg(degrees: f64) -> (f64, f64) {
  let radians = degrees.to_radians();
  (libm::sin(radians), libm::cos(radians))
}

/// Place a grid position on the ellipsoid. Height is ignored on purpose:
#[doc = include_str!("docs/frame-ecef.md")]
pub fn ecef(lat_ndeg: i64, lon_ndeg: i64) -> Ecef {
  let (sin_lat, cos_lat) = latitude(lat_ndeg);
  let (sin_lon, cos_lon) = sin_cos(lon_ndeg);
  let e2 = FLATTENING * (2.0 - FLATTENING);
  let normal = SEMI_MAJOR_M / (1.0 - e2 * sin_lat * sin_lat).sqrt();
  [
    normal * cos_lat * cos_lon,
    normal * cos_lat * sin_lon,
    normal * (1.0 - e2) * sin_lat,
  ]
}

/// Straight Euclidean distance in metres. Equal finite points give zero.
/// Long chords pass below the surface.
pub fn chord_m(a: Ecef, b: Ecef) -> f64 {
  let [dx, dy, dz] = [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  (dx * dx + dy * dy + dz * dz).sqrt()
}

/// End chords for deciding which way to pair two walks. A rotation
/// about the polar axis or a reflection in a meridian must keep ties.
/// In cylindrical coordinates the squared chord adds the squared
/// meridian distance and 4 r₁ r₂ sin²(Δlongitude / 2).
pub(crate) fn end_chord_m(a: GridPosition, b: GridPosition) -> f64 {
  let [ra, _, za] = ecef(a.lat_ndeg, 0);
  let [rb, _, zb] = ecef(b.lat_ndeg, 0);
  let delta = (a.lon_ndeg - b.lon_ndeg).abs();
  let degrees = delta.min(360 * NDEG - delta) as f64 / NDEG as f64;
  let sin = libm::sin(degrees.to_radians() / 2.);
  let (dr, dz) = (ra - rb, za - zb);
  (dr * dr + dz * dz + 4. * ra * rb * sin * sin).sqrt()
}

/// Plane that touches the ellipsoid at one position.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct LocalFrame {
  position: GridPosition,
  origin: Ecef,
  east: [f64; 3],
  north: [f64; 3],
}

impl LocalFrame {
  /// Use the grid position as the origin. Longitude sets the east axis,
  /// including at a pole. Use zero there for a consistent frame.
  pub fn at(position: GridPosition) -> Self {
    let (sin_lat, cos_lat) = latitude(position.lat_ndeg);
    let (sin_lon, cos_lon) = sin_cos(position.lon_ndeg);
    Self {
      position,
      origin: ecef(position.lat_ndeg, position.lon_ndeg),
      east: [-sin_lon, cos_lon, 0.0],
      north: [-sin_lat * cos_lon, -sin_lat * sin_lon, cos_lat],
    }
  }

  /// Return [east, north] in whole micrometres. Round halves away from
  /// zero, at most 0.5 µm per axis in this last step. Near a tie, map
  /// points use angular differences to avoid subtracting Earth-sized radii.
  /// The plane distorts long distances. Seven roughly 200 m examples differ
  /// from WGS84 geodesics by less than 0.01 mm in
  /// [the comparison test](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/frame.rs).
  /// This test gives no bound at 20 km.
  pub fn project(&self, point: Ecef) -> PlanePoint {
    self.project_from(point, || {
      let at = to_grid(point);
      (ecef(at.lat_ndeg, at.lon_ndeg) == point).then_some(at)
    })
  }

  /// The same for a position of the map. It knows where it is on the grid,
  /// so near a tie nobody has to find that again. At 180 degrees and at a
  /// pole one place has several names: there it asks as before.
  pub(crate) fn project_drawn(&self, point: Ecef, at: impl FnOnce() -> GridPosition) -> PlanePoint {
    self.project_from(point, || {
      let at = at();
      if at.lon_ndeg.abs() < 180 * NDEG && at.lat_ndeg.abs() < 90 * NDEG {
        return Some(at);
      }
      let at = to_grid(point);
      (ecef(at.lat_ndeg, at.lon_ndeg) == point).then_some(at)
    })
  }

  fn project_from(&self, point: Ecef, grid: impl FnOnce() -> Option<GridPosition>) -> PlanePoint {
    let d = [
      point[0] - self.origin[0],
      point[1] - self.origin[1],
      point[2] - self.origin[2],
    ];
    let along = |axis: [f64; 3]| axis[0] * d[0] + axis[1] * d[1] + axis[2] * d[2];
    let um = [self.east, self.north].map(|axis| along(axis) * 1e6);
    // Subtraction of two Earth-sized coordinates can lose nanometres.
    // At a rounding boundary recompute from the original angular steps.
    // Keep synthetic points (e.g. a split survey arc) off the map grid.
    if um.iter().any(|x| (x - x.round()).abs() >= 0.48)
      && let Some(at) = grid()
    {
      return self.displacement(at).map(|m| (m * 1e6).round() as i64);
    }
    um.map(|v| v.round() as i64)
  }

  /// The same dot products without subtracting two rounded radii.
  fn displacement(&self, at: GridPosition) -> [f64; 2] {
    let a = self.position.lat_ndeg;
    let b = at.lat_ndeg;
    let radians = |n: i64| (n as f64 / NDEG as f64).to_radians();
    let lat = radians(b - a);
    let lon = radians((at.lon_ndeg - self.position.lon_ndeg + 180 * NDEG).rem_euclid(360 * NDEG) - 180 * NDEG);
    let e2 = FLATTENING * (2. - FLATTENING);
    // Evaluate cos near a pole from the small angle to the axis.
    let cos = |ndeg: i64| libm::sin(radians(90 * NDEG - ndeg.abs()));
    let (sa, sb) = (libm::sin(radians(a)), libm::sin(radians(b)));
    let root = |s: f64| (1. - e2 * s * s).sqrt();
    let (ra, rb) = (root(sa), root(sb));
    let normal = SEMI_MAJOR_M / rb;
    // Write sin(b) - sin(a) as a product. Rationalising ra - rb
    // gives the difference of N sin(latitude), N the normal radius.
    let ds = 2. * libm::cos(radians(a + b) / 2.) * libm::sin(lat / 2.);
    let change = normal * ds * (1. + e2 * sa * (sa + sb) / (ra * (ra + rb)));
    let half = libm::sin(lon / 2.);
    let east = normal * cos(b) * libm::sin(lon);
    let north = normal * (libm::sin(lat) + 2. * sa * cos(b) * half * half) - e2 * cos(a) * change;
    [east, north]
  }

  /// Apply [`Self::project`] in order. One allocation for a nonempty slice,
  /// linear work. Empty input stays empty.
  pub fn project_all(&self, points: &[Ecef]) -> Vec<PlanePoint> {
    points.iter().map(|&point| self.project(point)).collect()
  }
}

/// Central projection. A plane through the center of Earth cuts the
/// ellipsoid in an ellipse and this chart in a straight line.
#[derive(Debug)]
pub(crate) struct Gnomonic {
  normal: Ecef,
  east: Ecef,
  north: Ecef,
}

impl Gnomonic {
  pub(crate) fn at(position: GridPosition) -> Self {
    let LocalFrame { east, north, .. } = LocalFrame::at(position);
    let normal = [0, 1, 2].map(|i| {
      let (j, k) = ((i + 1) % 3, (i + 2) % 3);
      east[j] * north[k] - east[k] * north[j]
    });
    Self { normal, east, north }
  }

  /// Only the near cap. The far side can project to the same coordinates.
  pub(crate) fn project(&self, point: Ecef) -> Option<PlanePoint> {
    let dot = |v: Ecef| v[0] * point[0] + v[1] * point[1] + v[2] * point[2];
    let depth = dot(self.normal);
    if depth < 6_300_000.0 {
      return None;
    }
    let scale = SEMI_MAJOR_M * 1e6 / depth;
    Some([self.east, self.north].map(|axis| (dot(axis) * scale).round() as i64))
  }
}

/// Split the shorter central section at the ray through its chord midpoint.
pub(crate) fn arc_middle(a: Ecef, b: Ecef) -> Ecef {
  let [x, y, z] = [0, 1, 2].map(|i| a[i] + b[i]);
  let polar = z / (1.0 - FLATTENING);
  let scale = SEMI_MAJOR_M / (x * x + y * y + polar * polar).sqrt();
  [x * scale, y * scale, z * scale]
}

#[doc = include_str!("docs/frame-nearest_on_segment.md")]
pub fn nearest_on_segment(point: PlanePoint, edge: &[PlanePoint]) -> (f64, i128, i128) {
  let product = |x: i64, y: i64| i128::from(x) * i128::from(y);
  let (dx, dy) = (edge[1][0] - edge[0][0], edge[1][1] - edge[0][1]);
  let (px, py) = (point[0] - edge[0][0], point[1] - edge[0][1]);
  let length2 = product(dx, dx) + product(dy, dy);
  if length2 == 0 {
    return (plane_distance_um(point, edge[0]), 0, 1);
  }
  let along = (product(px, dx) + product(py, dy)).clamp(0, length2);
  // Form the altitude from the exact twice-area. Subtracting a
  // rounded foot can miss a tangent or favour a line drawn backwards.
  let distance = if along == 0 || along == length2 {
    plane_distance_um(point, edge[usize::from(along != 0)])
  } else {
    altitude((product(px, dy) - product(py, dx)).abs(), length2)
  };
  (distance, along, length2)
}

/// Unsigned perpendicular distance for a nonempty edge, in grid units.
pub(crate) fn altitude(twice_area: i128, length2: i128) -> f64 {
  debug_assert!(twice_area >= 0 && length2 > 0);
  let length = (length2 as f64).sqrt() as i128;
  if length * length == length2 {
    // Exact rational altitude. Even the square of an ordinary
    // horizontal edge's area can lose a tangent at a whole µm.
    (twice_area / length) as f64 + (twice_area % length) as f64 / length as f64
  } else {
    // Take the root last so that e.g. a corner 5 µm away on both
    // axes ties a diagonal at squared distance 50.
    (twice_area as f64 * twice_area as f64 / length2 as f64).sqrt()
  }
}

/// Distance between two plane points in micrometers.
/// Equal inputs give zero. The square root keeps fractional units.
/// Subtract before converting to floating point so neighbours stay
/// distinct, even at opposite ends of the coordinate range.
pub fn plane_distance_um(a: PlanePoint, b: PlanePoint) -> f64 {
  // Projected coordinates fit the signed subtraction. Keep the wider
  // conversion out of the nearest-edge loop.
  #[cold]
  fn wide(a: i64, b: i64) -> f64 {
    a.abs_diff(b) as f64
  }
  let delta = |x: i64, y: i64| x.checked_sub(y).map_or_else(|| wide(x, y), |d| d as f64);
  let (dx, dy) = (delta(a[0], b[0]), delta(a[1], b[1]));
  (dx * dx + dy * dy).sqrt()
}

/// Smallest distance from a point to a polyline in micrometers.
/// Positive infinity for no points. A singleton counts as a point.
/// Scans consecutive segments without closing the path.
///
/// # Panics
/// As for [`nearest_on_segment`] if segment calculations overflow.
pub fn distance_to_line_um(point: PlanePoint, line: &[PlanePoint]) -> f64 {
  let mut best = line
    .first()
    .map_or(f64::INFINITY, |&first| plane_distance_um(point, first));
  for pair in line.windows(2) {
    let (ax, ay) = (pair[0][0] as f64, pair[0][1] as f64);
    let (dx, dy) = (pair[1][0] as f64 - ax, pair[1][1] as f64 - ay);
    let (px, py) = (point[0] as f64 - ax, point[1] as f64 - ay);
    let length2 = dx * dx + dy * dy;
    let t = if length2 > 0.0 {
      ((px * dx + py * dy) / length2).clamp(0.0, 1.0)
    } else {
      0.0
    };
    let (ex, ey) = (px - t * dx, py - t * dy);
    best = best.min((ex * ex + ey * ey).sqrt());
  }
  best
}

/// Point of a straight segment at the fraction `numerator / denominator`, on
/// the grid.
///
/// The point lies on the chord, then moves straight down or up to the
/// ellipsoid. Interpolating latitude and longitude instead would leave the
/// segment: by meters on a long one, and by much more near a pole.
/// Use `0 ≤ numerator ≤ denominator` with positive denominator and
/// a local chord. Endpoints are exact. Interior pins round to nanodegrees.
/// A symmetric midpoint rounds longitude ties away from zero and maps
/// +180° to −180°. A pole has longitude zero for an interior pin.
///
/// # Panics
/// Debug builds check the fraction. Use valid [`GridPosition`] inputs to
/// avoid integer overflow.
pub fn along_segment(a: GridPosition, b: GridPosition, numerator: i128, denominator: i128) -> GridPosition {
  debug_assert!(0 <= numerator && numerator <= denominator && denominator > 0);
  if numerator == 0 {
    return a;
  }
  if numerator == denominator {
    return b;
  }
  let t = numerator as f64 / denominator as f64;
  let (from, to) = (ecef(a.lat_ndeg, a.lon_ndeg), ecef(b.lat_ndeg, b.lon_ndeg));
  let mut pin = to_grid([0, 1, 2].map(|axis| from[axis] + (to[axis] - from[axis]) * t));
  // At equal distance from the polar axis the chord midpoint bisects
  // the longitude angle exactly. Going through atan2 can put a half
  // nanodegree on either side of the tie, changing a subsequent read.
  if numerator == denominator - numerator && a.lat_ndeg.abs() == b.lat_ndeg.abs() && pin.lat_ndeg.abs() < 90 * NDEG {
    const TURN: i64 = 360 * NDEG;
    let half = TURN / 2;
    let delta = (b.lon_ndeg - a.lon_ndeg + half).rem_euclid(TURN) - half;
    let twice = (2 * a.lon_ndeg + delta + TURN).rem_euclid(2 * TURN) - TURN;
    let lon = (twice + twice.signum()) / 2;
    pin.lon_ndeg = if lon == half { -half } else { lon };
  }
  pin
}

/// Grid position under or over a point near the ellipsoid, by Bowring's
/// formula. Its error is far below the grid for points within meters of it.
fn to_grid([x, y, z]: Ecef) -> GridPosition {
  let e2 = FLATTENING * (2.0 - FLATTENING);
  let semi_minor = SEMI_MAJOR_M * (1.0 - FLATTENING);
  let axis_distance = (x * x + y * y).sqrt();
  // Sine and cosine of the reduced latitude, without another function call.
  let (up, out) = (z * SEMI_MAJOR_M, axis_distance * semi_minor);
  let length = (up * up + out * out).sqrt();
  let (sin, cos) = (up / length, out / length);
  let lat = arctan2(
    z + e2 / (1.0 - e2) * semi_minor * sin * sin * sin,
    axis_distance - e2 * SEMI_MAJOR_M * cos * cos * cos,
  );
  let to_ndeg = |radians: f64| (radians.to_degrees() * NDEG as f64).round() as i64;
  let lat_ndeg = to_ndeg(lat);
  let lon_ndeg = match to_ndeg(arctan2(y, x)) {
    _ if lat_ndeg.abs() == 90 * NDEG => 0,
    lon if lon >= 180 * NDEG => lon - 360 * NDEG,
    lon => lon,
  };
  GridPosition { lat_ndeg, lon_ndeg }
}

fn arctan2(y: f64, x: f64) -> f64 {
  libm::atan2(y, x)
}

#[cfg(test)]
mod tests {
  use loxodrome_rs::{Ellipsoid, GeodesicAlgorithm, Geographiclib, Point};

  use super::*;

  fn at(lat: f64, lon: f64) -> GridPosition {
    GridPosition {
      lat_ndeg: (lat * 1e9) as i64,
      lon_ndeg: (lon * 1e9) as i64,
    }
  }

  #[test]
  fn plane_distance_keeps_fractions_and_the_full_coordinate_difference() {
    assert_eq!(plane_distance_um([0, 0], [1, 1]), 2.0_f64.sqrt());
    assert_eq!(plane_distance_um([i64::MIN, 0], [i64::MAX, 0]), u64::MAX as f64);
    assert_eq!(plane_distance_um([0, i64::MAX], [0, i64::MAX - 1]), 1.0);
  }

  /// The geodesic kernel of this repository is the independent reference.
  #[test]
  fn agrees_with_the_geodesic_kernel_at_every_latitude() {
    let kernel = Geographiclib::from_ellipsoid(Ellipsoid::wgs84()).unwrap();
    for lat in [-89.99, -60.0, 0.0, 35.0, 60.0, 78.0, 89.9] {
      // About 200 m away, at any latitude.
      let step_lon = 0.0013 / f64::to_radians(lat).cos();
      let (a, b) = (at(lat, 10.0), at(lat + 0.0013, 10.0 + step_lon));
      let point = |p: GridPosition| Point::new(p.lat_ndeg as f64 / 1e9, p.lon_ndeg as f64 / 1e9).unwrap();
      let expected_mm = kernel.geodesic_distance(point(a), point(b)).unwrap().meters() * 1e3;
      let frame = LocalFrame::at(a);
      let plane = frame.project(ecef(b.lat_ndeg, b.lon_ndeg));
      let got_mm = plane_distance_um([0, 0], plane) / 1e3;
      assert!(
        (got_mm - expected_mm).abs() < 0.01,
        "lat {lat}: {got_mm} vs {expected_mm}"
      );
    }
  }

  #[test]
  fn interpolates_across_the_antimeridian() {
    let (a, b) = (at(0.0, 179.95), at(0.0, -179.95));
    assert_eq!(along_segment(a, b, 1, 2), at(0.0, -180.0));
    assert_eq!(along_segment(a, b, 0, 2), a);
    assert_eq!(along_segment(a, b, 2, 2), b);
  }

  /// A point between two ends lies on their chord, seen from straight above.
  #[test]
  fn stays_on_the_chord_everywhere() {
    for (a, b) in [
      (at(0.0, 10.0), at(0.05, 10.05)),
      (at(60.0, 10.0), at(60.0, 10.17)),
      (at(-89.9995, 10.0), at(-89.9995, 130.0)),
      (at(89.999, 45.0), at(90.0, 0.0)),
    ] {
      for part in 1..8 {
        let found = along_segment(a, b, part, 8);
        let frame = LocalFrame::at(found);
        let line = [a, b].map(|end| frame.project(ecef(end.lat_ndeg, end.lon_ndeg)));
        let off_um = distance_to_line_um([0, 0], &line);
        assert!(off_um < 200.0, "{a:?} to {b:?}, {part}/8: {off_um} um");
      }
    }
  }
}

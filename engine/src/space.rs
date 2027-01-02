//! What the positions of a map lie on. Whoever checks a coordinate, places
//! it, lays down a plane, divides a segment or allows for the grid asks
//! here, so that nobody else has to know the shape of the Earth.
//!
//! The arithmetic of the ellipsoid and of the plane stands in [`frame`].
//!
//! ```
//! use loxodrome_engine::grid::GridPosition;
//! use loxodrome_engine::space::Space;
//!
//! let mower = GridPosition {
//!   lat_ndeg: 0,
//!   lon_ndeg: 0,
//! };
//! let shed = GridPosition {
//!   lat_ndeg: 9_000,
//!   lon_ndeg: 0,
//! };
//! let space = Space::WGS84;
//! space.check(shed)?;
//! let [east, north] = space.plane(mower).project(space.place(shed));
//! assert_eq!(east, 0);
//! assert!((990_000..1_000_000).contains(&north));
//! # Ok::<(), String>(())
//! ```
//!
//! On a flat plane the same fields hold micrometres, y and x.
//!
//! ```
//! use loxodrome_engine::grid::GridPosition;
//! use loxodrome_engine::space::Space;
//!
//! let space = Space::Flat {
//!   resolution_um: 1_000,
//! };
//! let shed = GridPosition {
//!   lat_ndeg: 4_000_000,
//!   lon_ndeg: 3_000_000,
//! };
//! space.check(shed)?;
//! assert_eq!(space.place(shed), [3.0, 4.0, 0.0]);
//! # Ok::<(), String>(())
//! ```

use crate::frame::{self, Ecef, Gnomonic, LocalFrame, chord_m, sin_cos_deg};
use crate::grid::{GridPosition, NDEG};

/// Beyond this latitude nothing is drawn in meters.
const NEAR_POLE_DEG: f64 = 89.0;

/// How far x and y may lie from the origin of a flat plane, in micrometers.
/// The five bytes in which a map keeps each of them hold 549.755 km. Every
/// difference fits in 2⁴⁰ and every place in metres keeps 0.0001 µm.
const FLAT_EDGE_UM: i64 = 500_000_000_000;

// Not part of the loops over the positions of a map, so that longitude and
// latitude do not pay for it.
#[inline(never)]
fn check_flat(at: [i64; 2], resolution_um: u64) -> Result<(), String> {
  for (axis, um) in ["x", "y"].into_iter().zip(at) {
    if !(-FLAT_EDGE_UM..=FLAT_EDGE_UM).contains(&um) {
      return Err(format!(
        "{axis} from -500 km to 500 km, in counts of {resolution_um} um"
      ));
    }
  }
  Ok(())
}

// The plain distance depends in its last bits on how far the origin is.
// Differences of whole micrometres do not, and their squares fit easily.
#[inline(never)]
fn is_beyond_flat(a: Ecef, b: Ecef, limit_m: f64) -> bool {
  let [dx, dy] = [0, 1].map(|i| ((a[i] - b[i]) * 1e6).round() as i128);
  let limit = (limit_m * 1e6).round() as i128;
  dx * dx + dy * dy > limit * limit
}

/// The surface that a map was measured on. A map has one, see
/// [`Map::space`](crate::map::Map::space).
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub enum Space {
  /// Longitude and latitude on the WGS84 ellipsoid, in whole nanodegrees.
  #[default]
  WGS84,
  /// A plane that no place on Earth is known for. A [`GridPosition`] holds
  /// whole micrometres here, x in `lon_ndeg` and y in `lat_ndeg`. Drawn
  /// positions are multiples of the resolution. A new place, such as a
  /// crossing, rounds to 1 µm.
  Flat {
    /// Whole micrometres of one count, as in
    /// [`Crs::Flat`](crate::schema::Crs::Flat) from 1 up to 20 km.
    resolution_um: u64,
  },
}

/// These do not depend on the grid of the positions.
impl Space {
  /// How far a position may lie from the first one of its thing, and how far
  /// a search may reach, in meters. At this distance a plane shortens a
  /// length by a few parts in 1,000,000.
  pub const MAX_EXTENT_M: f64 = 20_000.0;
  /// The same for a corner of a coverage shell. At 600 km even the lowest
  /// corner has depth > 6,300 km in the [chart](Self::chart) and lies within
  /// 0.10 radians of its axis, including geodetic tilt.
  pub(crate) const MAX_CORNER_M: f64 = 600_000.0;
  /// So near to a drawn position, in micrometers, a length ends there.
  pub(crate) const ROUNDING_UM: f64 = 1.0;
  /// So far may a place be from where an example says, in micrometers.
  pub(crate) const NEAR_UM: f64 = 2_000.0;
  /// Curvature of the Earth in 1/m, a little more than there is anywhere. It
  /// only widens a box of candidates, so it can never lose a neighbour.
  pub(crate) const CURVATURE: f64 = 1.0 / 6.3e6;

  /// So far apart in a straight line may two places be that lie this near in
  /// a plane, in meters. A plane shortens a length by a few parts in
  /// 1,000,000. This also only adds candidates.
  pub(crate) fn reach_m(within_m: f64) -> f64 {
    within_m * 1.001 + 0.01
  }
}

impl Space {
  /// Whether a position is on the grid of a map.
  ///
  /// # Errors
  /// Says what was expected: latitude in [−90°, 90°], longitude in
  /// [−180°, 180°), and longitude 0 at a pole. On a flat plane x and y within
  /// 500 km of the origin. Whether they are whole counts is not asked, because
  /// a new place need not be.
  pub fn check(self, GridPosition { lat_ndeg, lon_ndeg }: GridPosition) -> Result<(), String> {
    match self {
      Self::WGS84 => {
        if !(-90 * NDEG..=90 * NDEG).contains(&lat_ndeg) {
          return Err("latitude from -90 to 90 degrees in billionths of a degree".into());
        }
        if !(-180 * NDEG..180 * NDEG).contains(&lon_ndeg) {
          return Err("longitude from -180 degrees up to 180 degrees (excluded), in billionths of a degree".into());
        }
        if lat_ndeg.abs() == 90 * NDEG && lon_ndeg != 0 {
          return Err("longitude 0 at a pole".into());
        }
        Ok(())
      }
      Self::Flat { resolution_um } => check_flat([lon_ndeg, lat_ndeg], resolution_um),
    }
  }

  /// Cartesian metres of a [checked](Self::check) position. Straight
  /// distances and the search tree need no more than this. On a flat plane
  /// it is [x, y, 0].
  pub fn place(self, at: GridPosition) -> Ecef {
    match self {
      Self::WGS84 => frame::ecef(at.lat_ndeg, at.lon_ndeg),
      Self::Flat { .. } => frame::flat(at),
    }
  }

  /// Whether two [places](Self::place) lie farther apart than this in a
  /// straight line. On a flat plane this compares whole micrometres, so a
  /// limit such as [`Self::MAX_EXTENT_M`] holds wherever the origin is.
  pub(crate) fn is_beyond(self, a: Ecef, b: Ecef, limit_m: f64) -> bool {
    match self {
      Self::WGS84 => chord_m(a, b) > limit_m,
      Self::Flat { .. } => is_beyond_flat(a, b, limit_m),
    }
  }

  /// The plane to measure in around a position, east and north. On a flat
  /// plane x and y, and every distance in it is exact before its root.
  pub fn plane(self, at: GridPosition) -> LocalFrame {
    match self {
      Self::WGS84 => LocalFrame::at(at),
      Self::Flat { .. } => LocalFrame::flat(at),
    }
  }

  /// The position at a fraction of the way along a straight segment. See
  /// [`along_segment`](frame::along_segment) for the ends and rounding. On a
  /// flat plane it is the exact place rounded to 1 µm, a half upwards. There
  /// the denominator has to stay below 2⁸⁵. Every caller divides an edge by
  /// 2⁴⁰, a squared length or twice an area, which are all below 2⁸².
  ///
  /// # Panics
  /// Debug builds check that the fraction lies from 0 to 1, and that bound.
  pub(crate) fn along(self, from: GridPosition, to: GridPosition, numerator: i128, denominator: i128) -> GridPosition {
    match self {
      Self::WGS84 => frame::along_segment(from, to, numerator, denominator),
      Self::Flat { .. } => frame::along_flat(from, to, numerator, denominator),
    }
  }

  /// The position some metres east and north of an origin in degrees, with
  /// the offset turned to the left. `None` outside ±89° latitude, ±180°
  /// longitude or [`Self::MAX_EXTENT_M`]. See
  /// [`drawn_at`](crate::measure::drawn_at) for rounding.
  ///
  /// On a flat plane the origin is y, then x, in metres. It and the turned
  /// offset each round to 1 µm. `None` if the origin or the result lies
  /// outside ±500 km, or the offset beyond [`Self::MAX_EXTENT_M`].
  pub fn offset(self, lat_deg: f64, lon_deg: f64, turned_deg: f64, [x, y]: [f64; 2]) -> Option<GridPosition> {
    match self {
      Self::WGS84 => {
        let near = x.hypot(y) <= Self::MAX_EXTENT_M;
        if !(near && lat_deg.abs() <= NEAR_POLE_DEG && lon_deg.abs() <= 180.0) {
          return None;
        }
        let home = GridPosition {
          lat_ndeg: (lat_deg * 1e9).round() as i64,
          lon_ndeg: (lon_deg * 1e9).round() as i64,
        };
        let (sin, cos) = sin_cos_deg(turned_deg);
        let wanted = [x * cos - y * sin, x * sin + y * cos].map(|m| m * 1e6);
        let plane = self.plane(home);
        let (_, cos_lat) = sin_cos_deg(lat_deg);
        // One degree is about 111 km. Each step takes away nearly all that is
        // left.
        let mut position = home;
        for _ in 0..30 {
          let at = plane.project(self.place(position));
          let left = [wanted[0] - at[0] as f64, wanted[1] - at[1] as f64];
          let step = [left[1] / 111.3, left[0] / (111.3 * cos_lat)].map(|ndeg| ndeg.round() as i64);
          if step == [0, 0] {
            break;
          }
          position.lat_ndeg += step[0];
          position.lon_ndeg += step[1];
          position.lon_ndeg = (position.lon_ndeg + 180 * NDEG).rem_euclid(360 * NDEG) - 180 * NDEG;
        }
        Some(position)
      }
      Self::Flat { .. } => {
        // Without a root the limit is the same number in every host.
        let near = x * x + y * y <= Self::MAX_EXTENT_M * Self::MAX_EXTENT_M;
        let edge_m = FLAT_EDGE_UM as f64 / 1e6;
        if !(near && lat_deg.abs() <= edge_m && lon_deg.abs() <= edge_m) {
          return None;
        }
        let (sin, cos) = sin_cos_deg(turned_deg);
        let um = |m: f64| (m * 1e6).round() as i64;
        let position = GridPosition {
          lat_ndeg: um(lat_deg) + um(x * sin + y * cos),
          lon_ndeg: um(lon_deg) + um(x * cos - y * sin),
        };
        self.check(position).is_ok().then_some(position)
      }
    }
  }

  /// Longitude, then latitude, in degrees to show to a person. On a flat
  /// plane x, then y, in metres.
  pub fn degrees(self, at: GridPosition) -> [f64; 2] {
    match self {
      Self::WGS84 => [at.lon_ndeg as f64 / 1e9, at.lat_ndeg as f64 / 1e9],
      Self::Flat { .. } => [at.lon_ndeg as f64 / 1e6, at.lat_ndeg as f64 / 1e6],
    }
  }

  // Keep the original metre sum on Earth. On a flat map even a single
  // whole micrometre can change if converted to metres and back.
  pub(crate) fn edge_unit_um(self) -> f64 {
    match self {
      Self::WGS84 => 1e6,
      Self::Flat { .. } => 1.0,
    }
  }

  /// Consecutive chords in units of [Self::edge_unit_um].
  pub(crate) fn edge_lengths(
    self,
    points: &[Ecef],
    position: impl Fn(usize) -> GridPosition,
  ) -> impl DoubleEndedIterator<Item = f64> {
    points.windows(2).enumerate().map(move |(i, edge)| match self {
      Self::WGS84 => chord_m(edge[0], edge[1]),
      Self::Flat { .. } => flat_distance_um(position(i), position(i + 1)),
    })
  }

  /// Straight distance in metres that keeps ties between the ends of two
  /// walks, also after a rotation about the polar axis. On a flat plane equal
  /// offsets tie wherever they lie, also turned by a quarter or mirrored.
  pub(crate) fn end_chord_m(self, a: GridPosition, b: GridPosition) -> f64 {
    match self {
      Self::WGS84 => frame::end_chord_m(a, b),
      // Subtract whole micrometres, so that the origin does not matter.
      Self::Flat { .. } => flat_distance_um(a, b) / 1e6,
    }
  }
}

/// The root of a whole square is exact: converting the sum rounds it once and
/// the root halves that error. Rounding each square on its own can miss it.
pub(crate) fn flat_distance_um(a: GridPosition, b: GridPosition) -> f64 {
  let square = |a: i64, b: i64| (i128::from(a) - i128::from(b)).pow(2);
  ((square(a.lon_ndeg, b.lon_ndeg) + square(a.lat_ndeg, b.lat_ndeg)) as f64).sqrt()
}

/// Twice as far as rounding moves a vertex of a flat map, in micrometers and
/// rounded up.
///
/// A drawn vertex moves by half a count at most on each axis, so by
/// resolution × √½. A line can also be made of places on a drawing. Such a
/// place lies between two drawn vertices, so it moves no farther than they do,
/// and then rounds to 1 µm. Together that is (resolution + 1) × √½.
fn twice_moved_um(resolution_um: u64) -> i128 {
  let side = i128::from(resolution_um) + 1;
  // Twice a square is no square, so this rounds up and no farther.
  (2 * side * side).isqrt() + 1
}

/// How far rounding to the grid can move things, in micrometers.
impl Space {
  /// Allow 0.1 mm of sideways drift where a line runs back on itself.
  ///
  /// On a flat plane the vertex that turns back and the line beside it can
  /// move apart, each by as much as rounding moves a vertex. Between two
  /// vertices a line moves no farther than they do. So twice that is enough,
  /// and half of it is not.
  ///
  /// This covers two roundings of each vertex: to counts when it was drawn, and
  /// to 1 µm as a place on a drawing. A rule can round a third time. It joins
  /// places into a line, takes a crossing or the nearest place on that line,
  /// and joins these into another one. Each such round can add √2 µm that
  /// nothing here allows for. With counts of 1 µm the line (−115, −117), (43,
  /// 42), (−19, −16) needs 4 and gets 3, so its return is not found.
  pub(crate) fn retrace_um(self) -> i128 {
    match self {
      Self::WGS84 => 100,
      Self::Flat { resolution_um } => twice_moved_um(resolution_um),
    }
  }

  /// Allow for four vertex displacements of 80 µm when comparing two
  /// distances for display. This is never an allowance on a measurement.
  ///
  /// On a flat plane these are the same four: each distance has two ends, and
  /// one can grow while the other shrinks.
  pub(crate) fn pin_tie_um(self) -> f64 {
    match self {
      Self::WGS84 => 320.0,
      Self::Flat { resolution_um } => 2.0 * twice_moved_um(resolution_um) as f64,
    }
  }

  /// A place on a thing lies on the grid of the map, so it can be so far
  /// beside the thing, and another one that touches it there too.
  ///
  /// On a flat plane the resolution plays no part. A new place rounds to 1 µm
  /// and moves by √½ µm at most, on an edge of any length, because there is no
  /// curve between an edge and its chord. Two of them move by √2 µm, and 2
  /// leaves room for the last bits of a distance.
  pub(crate) fn grid_um(self) -> f64 {
    match self {
      Self::WGS84 => 200.0,
      Self::Flat { .. } => 2.0,
    }
  }
}

/// What only the outline of a coverage shell needs. Its edges are too long
/// for a local plane.
impl Space {
  /// A plane in which a long straight edge stays straight.
  pub(crate) fn chart(self, at: GridPosition) -> Gnomonic {
    match self {
      Self::WGS84 => Gnomonic::at(at),
      Self::Flat { .. } => Gnomonic::Flat(self.plane(at)),
    }
  }

  /// So far apart in a [chart](Self::chart) can two places of a shell be that
  /// lie this near in a [plane](Self::plane), both in micrometers.
  pub(crate) fn chart_um(self, plane_um: f64) -> i64 {
    match self {
      // In this cap central projection stretches a chord by at most 1.12.
      // The search plane keeps at least 95% of it. Round out for both grids.
      Self::WGS84 => (plane_um * 1.25) as i64 + 5,
      // Both hold the same whole numbers from another origin.
      Self::Flat { .. } => plane_um.ceil() as i64,
    }
  }

  /// The middle of a long edge, on the surface.
  pub(crate) fn middle(self, a: Ecef, b: Ecef) -> Ecef {
    match self {
      Self::WGS84 => frame::arc_middle(a, b),
      Self::Flat { .. } => [0, 1, 2].map(|i| (a[i] + b[i]) / 2.0),
    }
  }

  /// How far an edge of this length can bend away from its chord in a plane,
  /// in micrometers. `offset_um` is the farther end from the origin of the
  /// plane, as the sum of both axes.
  pub(crate) fn bow_um(self, offset_um: i64, length_m: f64) -> f64 {
    match self {
      // The projection of Earth's center lies at most 22 km from the origin
      // of a WGS84 tangent plane. Bound the radial scale increase on the
      // scaled unit sphere, 1/sqrt(1 - (length / (2*b))^2) - 1, rounding up
      // for chords up to 1,200 km. b is the semi-minor axis.
      Self::WGS84 => (offset_um as f64 + 22e9) * length_m * length_m / (8.0 * 6.2e6 * 6.2e6),
      Self::Flat { .. } => 0.0,
    }
  }
}

#[cfg(test)]
mod flat_tests;

#[cfg(test)]
mod tests {
  use super::*;
  use crate::frame::{chord_m, distance_to_line_um, plane_distance_um};

  const SPACE: Space = Space::WGS84;
  const POLE: i64 = 90 * NDEG;
  const HALF: i64 = 180 * NDEG;

  fn at(lat_ndeg: i64, lon_ndeg: i64) -> GridPosition {
    GridPosition { lat_ndeg, lon_ndeg }
  }

  #[test]
  fn a_map_without_another_word_lies_on_wgs84() {
    assert_eq!(Space::default(), SPACE);
  }

  #[test]
  fn the_last_coordinate_fits_and_the_next_one_is_refused() {
    for (lat, lon) in [
      (0, 0),
      (POLE, 0),
      (-POLE, 0),
      (POLE - 1, HALF - 1),
      (1 - POLE, -HALF),
      (0, HALF - 1),
      (0, -HALF),
    ] {
      assert_eq!(SPACE.check(at(lat, lon)), Ok(()), "{lat} {lon}");
    }
    let says = |lat, lon| SPACE.check(at(lat, lon)).unwrap_err();
    for lat in [POLE + 1, -POLE - 1, i64::MIN, i64::MAX] {
      // A latitude is named first, whatever else is wrong.
      for lon in [0, HALF] {
        assert_eq!(
          says(lat, lon),
          "latitude from -90 to 90 degrees in billionths of a degree"
        );
      }
    }
    for lon in [HALF, -HALF - 1, i64::MIN, i64::MAX] {
      for lat in [0, POLE] {
        assert_eq!(
          says(lat, lon),
          "longitude from -180 degrees up to 180 degrees (excluded), in billionths of a degree"
        );
      }
    }
    for (lat, lon) in [(POLE, 1), (POLE, -1), (-POLE, -HALF), (-POLE, HALF - 1)] {
      assert_eq!(says(lat, lon), "longitude 0 at a pole");
    }
  }

  #[test]
  fn places_stand_on_the_axes_and_meet_across_the_date_line() {
    assert_eq!(SPACE.place(at(0, 0)), [6_378_137.0, 0.0, 0.0]);
    let [x, y, z] = SPACE.place(at(POLE, 0));
    assert_eq!([x, y], [0.0, 0.0]);
    assert!((z - 6_356_752.314_245).abs() < 1e-6);
    assert_eq!(SPACE.place(at(-POLE, 0)), [0.0, 0.0, -z]);
    let across = chord_m(SPACE.place(at(0, HALF - 1)), SPACE.place(at(0, -HALF)));
    assert!((across - 111.3e-6).abs() < 1e-6, "{across}");
  }

  #[test]
  fn a_plane_has_east_first_everywhere() {
    for lat in [-89 * NDEG, -45 * NDEG, 0, 60 * NDEG, 89 * NDEG] {
      for lon in [-HALF, 0, HALF - 1] {
        let home = at(lat, lon);
        let plane = SPACE.plane(home);
        assert_eq!(plane.project(SPACE.place(home)), [0, 0]);
        let [east, north] = plane.project(SPACE.place(at(lat + 9_000, lon)));
        assert!(east.abs() <= 1 && (990_000..1_010_000).contains(&north), "{lat} {lon}");
        // One step farther east passes the date line for the last longitude.
        let next = if lon == HALF - 1 { -HALF } else { lon + 1 };
        let [east, north] = plane.project(SPACE.place(at(lat, next)));
        assert!((1..=112).contains(&east) && north == 0, "{lat} {lon}");
      }
    }
  }

  #[test]
  fn a_segment_keeps_its_ends_and_is_halved_across_the_date_line() {
    let (mower, shed) = (at(0, HALF - 50_000), at(0, -HALF + 50_000));
    assert_eq!(SPACE.along(mower, shed, 0, 7), mower);
    assert_eq!(SPACE.along(mower, shed, 7, 7), shed);
    assert_eq!(SPACE.along(mower, shed, 1, 2), at(0, -HALF));
    // Halfway between two sides of a pole is the pole, without a longitude.
    let [one, other] = [0, -HALF].map(|lon| at(POLE - 1_000, lon));
    assert_eq!(SPACE.along(one, other, 1, 2), at(POLE, 0));
  }

  #[test]
  fn an_offset_stops_at_89_degrees_180_degrees_and_20_km() {
    let is_drawn = |lat, lon, xy| SPACE.offset(lat, lon, 0.0, xy).is_some();
    for sign in [-1.0, 1.0] {
      assert!(is_drawn(sign * 89.0, 0.0, [0.0, 0.0]));
      assert!(!is_drawn(sign * 89.0_f64.next_up(), 0.0, [0.0, 0.0]));
      assert!(is_drawn(0.0, sign * 180.0, [0.0, 0.0]));
      assert!(!is_drawn(0.0, sign * 180.0_f64.next_up(), [0.0, 0.0]));
      assert!(is_drawn(0.0, 0.0, [sign * 20_000.0, 0.0]));
      assert!(!is_drawn(0.0, 0.0, [0.0, sign * 20_000.0_f64.next_up()]));
    }
    assert!(!is_drawn(f64::NAN, 0.0, [0.0, 0.0]) && !is_drawn(0.0, 0.0, [f64::NAN, 0.0]));
    // Along both axes at once it is the straight distance that counts.
    assert!(is_drawn(0.0, 0.0, [12_000.0, 16_000.0]));
    assert!(!is_drawn(0.0, 0.0, [12_000.0, 16_000.1]));
  }

  #[test]
  fn an_offset_lands_within_a_step_of_the_grid() {
    for (lat, lon) in [(0.0, 0.0), (45.0, 100.0), (-17.0, 179.999_9), (88.9, -40.0)] {
      let home = SPACE.offset(lat, lon, 0.0, [0.0, 0.0]).unwrap();
      let shed = SPACE.offset(lat, lon, 90.0, [30.0, 40.0]).unwrap();
      assert_eq!(SPACE.check(shed), Ok(()));
      let found = SPACE.plane(home).project(SPACE.place(shed));
      let off = plane_distance_um(found, [-40_000_000, 30_000_000]);
      assert!(off < 80.0, "{lat} {lon}: {off} um");
    }
  }

  #[test]
  fn degrees_give_longitude_first() {
    assert_eq!(SPACE.degrees(at(-17 * NDEG, 179_999_900_000)), [179.9999, -17.0]);
  }

  #[test]
  fn ends_across_the_date_line_or_a_pole_keep_their_ties() {
    let (a, b) = (at(10, -HALF + 5), at(-20, HALF - 9));
    let apart = SPACE.end_chord_m(a, b);
    assert_eq!(apart, SPACE.end_chord_m(b, a));
    assert_eq!(apart, SPACE.end_chord_m(at(10, 14), at(-20, 0)));
    assert!((apart - chord_m(SPACE.place(a), SPACE.place(b))).abs() < 1e-8);
    assert_eq!(SPACE.end_chord_m(a, a), 0.0);
  }

  /// The other files ask for these. A new number here changes answers.
  #[test]
  fn the_limits_and_tolerances_are_what_rules_were_judged_with() {
    assert_eq!(Space::MAX_EXTENT_M, 20_000.0);
    assert_eq!(crate::grid::MAX_EXTENT_M, Space::MAX_EXTENT_M);
    assert_eq!(Space::MAX_CORNER_M, 600_000.0);
    assert_eq!((Space::ROUNDING_UM, Space::NEAR_UM), (1.0, 2_000.0));
    assert_eq!(
      (SPACE.retrace_um(), SPACE.pin_tie_um(), SPACE.grid_um()),
      (100, 320.0, 200.0)
    );
    assert_eq!(Space::CURVATURE, 1.0 / 6.3e6);
  }

  #[test]
  fn the_tolerances_leave_room_for_the_grid() {
    let mut most: f64 = 0.0;
    for degrees in 0..90 {
      let home = at(degrees * NDEG, 0);
      let plane = SPACE.plane(home);
      let [east, _] = plane.project(SPACE.place(at(home.lat_ndeg, 1_000)));
      let [_, north] = plane.project(SPACE.place(at(home.lat_ndeg + 1_000, 0)));
      // Rounding moves a vertex by at most half a step on each axis.
      most = most.max((east as f64).hypot(north as f64) / 2_000.0);
    }
    assert!((78.0..80.0).contains(&most), "{most} um");
    assert!(SPACE.retrace_um() as f64 > most);
    assert!(SPACE.grid_um() > 2.0 * most);
    assert!(SPACE.pin_tie_um() > 4.0 * most);
  }

  #[test]
  fn a_box_has_room_for_the_bulge_of_its_longest_chord() {
    for lat in [0, 30, 60, 89] {
      for [north, east] in [[1, 0], [0, 1], [1, 1]] {
        let step = NDEG / 12;
        let [a, b] = [0, 1].map(|i| SPACE.place(at(lat * NDEG + i * north * step, i * east * step)));
        let middle = [0, 1, 2].map(|i| (a[i] + b[i]) / 2.0);
        let length = chord_m(a, b);
        let room = length * length * Space::CURVATURE / 8.0;
        let bulge = chord_m(middle, SPACE.middle(a, b));
        assert!(bulge > 0.0 && bulge < room, "{lat}: {bulge} of {room} m");
      }
    }
  }

  #[test]
  fn a_search_reaches_what_a_plane_draws_nearer_than_it_is() {
    assert_eq!(Space::reach_m(0.0), 0.01);
    assert!((Space::reach_m(1_000.0) - 1_001.01).abs() < 1e-9);
    for lat in [0, 45 * NDEG, 89 * NDEG] {
      let mower = at(lat, 0);
      let plane = SPACE.plane(mower);
      for step in [1_000, NDEG / 1_000, 179 * NDEG / 1_000] {
        let shed = SPACE.place(at(lat - step, 0));
        let seen = plane_distance_um([0, 0], plane.project(shed)) / 1e6;
        let apart = chord_m(SPACE.place(mower), shed);
        assert!(
          apart <= Space::MAX_EXTENT_M && apart <= Space::reach_m(seen),
          "{lat} {step}"
        );
      }
    }
  }

  #[test]
  fn a_chart_has_room_for_a_search_at_its_far_corner() {
    assert_eq!((SPACE.chart_um(0.0), SPACE.chart_um(1_000.0)), (5, 1_255));
    for lat in [0, 45 * NDEG, 84 * NDEG] {
      let chart = SPACE.chart(at(lat, 0));
      let mower = at(lat - 5_370_000_000, 0);
      let plane = SPACE.plane(mower);
      let from = chart.project(SPACE.place(mower)).unwrap();
      for [north, east] in [[1, 0], [-1, 0], [0, 1], [1, 1]] {
        for step in [100, NDEG / 100, NDEG / 9] {
          let shed = SPACE.place(at(mower.lat_ndeg + north * step, east * step));
          let seen = plane_distance_um([0, 0], plane.project(shed));
          let drawn = plane_distance_um(from, chart.project(shed).unwrap());
          assert!(drawn <= SPACE.chart_um(seen) as f64, "{lat} {step}: {drawn} of {seen}");
        }
      }
    }
  }

  #[test]
  fn a_shell_of_600_km_fits_in_its_chart_and_a_long_edge_in_its_bow() {
    let steps = 5_370_000_000;
    for lat in [0, 45 * NDEG, -84 * NDEG] {
      for sign in [-1, 1] {
        let (home, corner) = (at(lat, 7), at(lat + sign * steps, 7));
        let [a, b] = [home, corner].map(|one| SPACE.place(one));
        let length = chord_m(a, b);
        assert!((590_000.0..=Space::MAX_CORNER_M).contains(&length), "{length}");
        let chart = SPACE.chart(home);
        // There a long edge is straight.
        let [from, to, middle] = [a, b, SPACE.middle(a, b)].map(|one| chart.project(one).unwrap());
        assert!(distance_to_line_um(middle, &[from, to]) <= 1.0);
        // The far side of the Earth does not show up on the near one.
        assert_eq!(chart.project(a.map(|x| -x)), None);
        let plane = SPACE.plane(home);
        let ends = [a, b].map(|one| plane.project(one));
        let offset = ends.map(|[x, y]| x.abs() + y.abs()).into_iter().max().unwrap();
        let off = distance_to_line_um(plane.project(SPACE.middle(a, b)), &ends);
        assert!(off <= SPACE.bow_um(offset, length), "{off}");
      }
    }
    assert_eq!(SPACE.bow_um(1_000_000, 0.0), 0.0);
  }
}

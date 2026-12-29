//! Great-circle distance on a spherical Earth (WGS84 mean radius).
//!
//! Inputs are degrees; output is meters.

use crate::algorithms::{GeodesicAlgorithm, Geographiclib, Spherical};
use crate::{Distance, EARTH_RADIUS_METERS, Ellipsoid, GeodistError, Point, Point3D};

/// Earth-Centered, Earth-Fixed (ECEF) Cartesian coordinate in meters.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct EcefPoint {
  pub(crate) x: f64,
  pub(crate) y: f64,
  pub(crate) z: f64,
}

impl EcefPoint {
  /// Construct an ECEF coordinate with meter components.
  pub(crate) const fn new(x: f64, y: f64, z: f64) -> Self {
    Self { x, y, z }
  }

  /// Return the squared Euclidean distance between two ECEF points in meters.
  pub(crate) fn squared_distance_to(self, other: Self) -> f64 {
    let dx = self.x - other.x;
    let dy = self.y - other.y;
    let dz = self.z - other.z;
    dx * dx + dy * dy + dz * dz
  }

  /// Return the straight-line Euclidean distance between two ECEF points.
  pub(crate) fn distance_to(self, other: Self) -> f64 {
    self.squared_distance_to(other).sqrt()
  }
}

/// Surface distance and two **forward** headings clockwise from north.
/// Headings lie in `[0, 360)` degrees. North rounds to 0° even if
/// adding a turn gives 360°. On the sphere and Earth-like ellipsoids,
/// coincident points give three zeroes.
/// At a pole the reference meridian matters. At antipodes more than
/// one shortest route can exist.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct GeodesicSolution {
  distance: Distance,
  initial_bearing_deg: f64,
  final_bearing_deg: f64,
}

impl GeodesicSolution {
  /// Unrounded metres along the chosen surface.
  pub const fn distance(&self) -> Distance {
    self.distance
  }

  /// Departure heading in degrees. East is 90°. Zero also denotes coincidence.
  pub const fn initial_bearing_deg(&self) -> f64 {
    self.initial_bearing_deg
  }

  /// Forward heading on arrival in degrees. Add 180° modulo 360 for
  /// the return direction on the same path, except at coincidence.
  pub const fn final_bearing_deg(&self) -> f64 {
    self.final_bearing_deg
  }
}

/// Shorter great-circle arc on the [default sphere](crate::EARTH_RADIUS_METERS).
/// Constant work and space. Equal positions give zero even with different
/// longitudes at a pole or ±180° at the same latitude. The range is zero
/// through π times the radius in metres. See [accuracy](crate#what-accuracy-can-i-quote).
///
/// ```
/// use loxodrome_rs::{EARTH_RADIUS_METERS, Point, geodesic_distance};
/// let gate = Point::new(0.0, 0.0)?;
/// let pond = Point::new(0.0, 0.001)?;
/// let expected = EARTH_RADIUS_METERS * 0.001_f64.to_radians();
/// assert!((geodesic_distance(gate, pond)?.meters() - expected).abs() < 1e-6);
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
///
/// # Errors
/// Invalid latitude or longitude, as for [`Point::new`], or an invalid metre
/// result.
pub fn geodesic_distance(p1: Point, p2: Point) -> Result<Distance, GeodistError> {
  geodesic_distance_with(&Spherical::default(), p1, p2)
}

/// Compute geodesic distance using a custom algorithm strategy.
///
/// Inputs are degrees. Validation and error semantics are defined by the
/// provided [`GeodesicAlgorithm`].
///
/// # Errors
///
/// Propagates the first [`GeodistError`] returned by `algorithm`.
pub fn geodesic_distance_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  p1: Point,
  p2: Point,
) -> Result<Distance, GeodistError> {
  algorithm.geodesic_distance(p1, p2)
}

/// Scale the shorter spherical angle by a finite positive radius in
/// metres. A unit radius gives the numerical angle in radians.
/// Coincidence and the date line work as in [`geodesic_distance`].
///
/// # Errors
/// A nonpositive or non-finite radius, invalid coordinates or an
/// overflowing product.
pub fn geodesic_distance_on_radius(radius_meters: f64, p1: Point, p2: Point) -> Result<Distance, GeodistError> {
  let strategy = Spherical::with_radius(radius_meters)?;
  geodesic_distance_with(&strategy, p1, p2)
}

/// Metres on the supplied ellipsoid. To amortise setup across pairs
/// keep a [`Geographiclib`] solver. On Earth-like ellipsoids, equal
/// positions give zero with either date-line spelling. Extreme
/// flattening can cause a solver error even at a single pole.
/// See the [WGS84 checks](crate#what-accuracy-can-i-quote).
///
/// ```
/// use loxodrome_rs::{Ellipsoid, Point, geodesic_distance_on_ellipsoid};
/// let a = Point::new(0.0, 0.0)?;
/// let b = Point::new(0.0, 1.0)?;
/// let metres = geodesic_distance_on_ellipsoid(Ellipsoid::wgs84(), a, b)?.meters();
/// assert!((metres - 111_319.490_793_273_57).abs() < 1e-6);
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
///
/// # Errors
/// Invalid axes, invalid coordinates or an invalid distance from the solver.
pub fn geodesic_distance_on_ellipsoid(ellipsoid: Ellipsoid, p1: Point, p2: Point) -> Result<Distance, GeodistError> {
  let strategy = Geographiclib::from_ellipsoid(ellipsoid)?;
  geodesic_distance_with(&strategy, p1, p2)
}

/// Straight chord in metres between WGS84 positions, possibly through
/// the Earth. Provide both signed ellipsoidal heights. With a missing height
/// use a surface calculation only if height can be ignored.
/// At either pole, equal heights and different longitudes can give a
/// tiny positive chord through rounding in the Cartesian coordinates.
///
/// ```
/// use loxodrome_rs::{Point3D, geodesic_distance_3d};
/// let ground = Point3D::new(0.0, 0.0, -1.0)?;
/// let tower = Point3D::new(0.0, 0.0, 12.0)?;
/// assert_eq!(geodesic_distance_3d(ground, tower)?.meters(), 13.0);
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
///
/// # Errors
/// As for [`geodesic_distance_3d_on_ellipsoid`].
pub fn geodesic_distance_3d(p1: Point3D, p2: Point3D) -> Result<Distance, GeodistError> {
  geodesic_distance_3d_on_ellipsoid(Ellipsoid::wgs84(), p1, p2)
}

/// Convert both positions to Earth-centred Cartesian metres and take
/// their Euclidean distance. Identical coordinates give zero at ordinary
/// scales. Trigonometric rounding can leave a tiny positive chord at
/// a pole or between ±180°.
///
/// # Errors
/// Invalid axes, invalid coordinates, non-finite height or invalid
/// distance, including overflow while squaring a difference.
pub fn geodesic_distance_3d_on_ellipsoid(
  ellipsoid: Ellipsoid,
  p1: Point3D,
  p2: Point3D,
) -> Result<Distance, GeodistError> {
  ellipsoid.validate()?;
  let ecef1 = geodetic_to_ecef(p1, &ellipsoid)?;
  let ecef2 = geodetic_to_ecef(p2, &ellipsoid)?;

  let meters = ecef1.distance_to(ecef2);
  Distance::from_meters(meters)
}

/// Apply [`geodesic_distance`] in order. Linear time and output space.
/// An empty slice succeeds with no distances.
///
/// ```
/// use loxodrome_rs::{Point, geodesic_distances};
/// let a = Point::new(90.0, 3.0)?;
/// let b = Point::new(90.0, -7.0)?;
/// assert_eq!(geodesic_distances(&[(a, b), (b, b)])?, [0.0, 0.0]);
/// assert!(geodesic_distances(&[])?.is_empty());
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
///
/// # Errors
/// The first invalid pair aborts the batch and discards earlier distances.
pub fn geodesic_distances(pairs: &[(Point, Point)]) -> Result<Vec<f64>, GeodistError> {
  geodesic_distances_with(&Spherical::default(), pairs)
}

/// Compute batch geodesic distances with a custom algorithm strategy.
///
/// Inputs are degrees; results are meter distances in the same order.
///
/// # Errors
///
/// Propagates the first [`GeodistError`] returned by `algorithm`.
pub fn geodesic_distances_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  pairs: &[(Point, Point)],
) -> Result<Vec<f64>, GeodistError> {
  algorithm.geodesic_distances(pairs)
}

/// As [`geodesic_distance`], with forward headings in degrees.
/// A vanishing tangent at opposite points selects north at departure.
/// See [`GeodesicSolution`] before comparing angles across north.
///
/// ```
/// use loxodrome_rs::{Point, geodesic_with_bearings};
/// let trip = geodesic_with_bearings(Point::new(0.0, 179.9)?, Point::new(0.0, -179.9)?)?;
/// assert_eq!(trip.initial_bearing_deg(), 90.0);
/// assert_eq!(trip.final_bearing_deg(), 90.0);
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
///
/// # Errors
/// As for [`geodesic_distance`].
pub fn geodesic_with_bearings(p1: Point, p2: Point) -> Result<GeodesicSolution, GeodistError> {
  geodesic_with_bearings_on_radius(Spherical::default().radius_meters(), p1, p2)
}

/// Changing the positive radius scales the arc in metres. The
/// headings follow [`geodesic_with_bearings`]. A product that
/// underflows to zero also sets both headings to zero.
///
/// # Errors
/// As for [`geodesic_distance_on_radius`].
pub fn geodesic_with_bearings_on_radius(
  radius_meters: f64,
  p1: Point,
  p2: Point,
) -> Result<GeodesicSolution, GeodistError> {
  let strategy = Spherical::with_radius(radius_meters)?;
  geodesic_with_bearings_inner(strategy.radius_meters(), p1, p2)
}

/// Forward headings and metres along one shortest path. See
/// [`GeodesicSolution`] for coincidence and [the four reference
/// checks](crate#what-accuracy-can-i-quote) for numerical accuracy.
///
/// # Errors
/// As for [`geodesic_distance_on_ellipsoid`].
pub fn geodesic_with_bearings_on_ellipsoid(
  ellipsoid: Ellipsoid,
  p1: Point,
  p2: Point,
) -> Result<GeodesicSolution, GeodistError> {
  let solver = Geographiclib::from_ellipsoid(ellipsoid)?;
  let (distance, initial_bearing_deg, final_bearing_deg) = solver.geodesic_with_bearings(p1, p2)?;

  Ok(GeodesicSolution {
    distance,
    initial_bearing_deg,
    final_bearing_deg,
  })
}

/// Validate inputs and compute distance and bearings on a spherical model.
///
/// The radius has already been validated by the caller. Bearings are
/// normalized to `[0, 360)`, and the distance is returned as a checked
/// [`Distance`].
fn geodesic_with_bearings_inner(radius_meters: f64, p1: Point, p2: Point) -> Result<GeodesicSolution, GeodistError> {
  p1.validate()?;
  p2.validate()?;

  let (meters, initial_bearing_deg, final_bearing_deg) =
    spherical_distance_and_bearings_with_radius(radius_meters, p1.lat, p1.lon, p2.lat, p2.lon);
  let distance = Distance::from_meters(meters)?;

  if meters == 0.0 {
    return Ok(GeodesicSolution {
      distance,
      initial_bearing_deg: 0.0,
      final_bearing_deg: 0.0,
    });
  }

  Ok(GeodesicSolution {
    distance,
    initial_bearing_deg,
    final_bearing_deg,
  })
}

/// Angle in radians between two validated positions on the sphere.
/// For a long arc, measure the small angle to the antipode separately.
/// Subtracting the haversine from one can lose that angle altogether.
pub fn great_circle_angle_rad(start: Point, end: Point) -> f64 {
  // Compare the coordinates themselves. A tiny separation can be real,
  // and a difference rounded to 360° need not be a whole turn.
  if start.lat == end.lat && (start.lat.abs() == 90.0 || (start.lon.abs() == 180.0 && end.lon.abs() == 180.0)) {
    return 0.0;
  }
  let cos_product = start.lat.to_radians().cos() * end.lat.to_radians().cos();
  let haversine = |lat_deg: f64, lon_deg: f64| {
    let lat = (lat_deg.to_radians() / 2.0).sin();
    let lon = (lon_deg.to_radians() / 2.0).sin();
    lat * lat + cos_product * lon * lon
  };
  let a = haversine(end.lat - start.lat, longitude_gap_deg(start, end));
  let b = if a > 0.5 {
    haversine(start.lat + end.lat, opposite_meridian_gap_deg(start, end))
  } else {
    1.0 - a
  };
  2.0 * a.sqrt().atan2(b.sqrt())
}

fn longitude_gap_deg(start: Point, end: Point) -> f64 {
  let gap = end.lon - start.lon;
  if gap.abs() <= 180.0 {
    return gap;
  }
  // Measure each side of the seam separately so the subtraction cannot
  // round two distinct positions to a full turn.
  let seam = 180_f64.copysign(gap);
  (end.lon - seam) - (start.lon + seam)
}

// Subtract 180° from the larger longitude first so even a tiny
// displacement from the opposite meridian keeps its sign.
fn opposite_meridian_gap_deg(start: Point, end: Point) -> f64 {
  let half_turn = 180_f64.copysign(end.lon - start.lon);
  if start.lon.abs() > end.lon.abs() {
    (half_turn + start.lon) - end.lon
  } else {
    (half_turn - end.lon) + start.lon
  }
}

/// East and north components of the direction to the end of a spherical
/// arc, before normalization. The two points must be valid.
pub fn initial_direction(start: Point, end: Point, angle_rad: f64) -> (f64, f64) {
  let lat1 = start.lat.to_radians();
  if angle_rad > std::f64::consts::FRAC_PI_2 {
    // Resolve the tangent in the local east and north directions, using
    // sin(lat1 + lat2) to avoid cancellation near the antipode.
    let gap = opposite_meridian_gap_deg(start, end).to_radians();
    let cos_lat2 = (90.0 - end.lat.abs()).to_radians().sin();
    let east = if gap.abs() == std::f64::consts::PI {
      0.0
    } else {
      gap.sin() * cos_lat2
    };
    let north = (start.lat + end.lat).to_radians().sin() - lat1.sin() * cos_lat2 * 2.0 * (gap / 2.0).sin().powi(2);
    // Exact antipodes admit any bearing. Start due north.
    if east == 0.0 && north == 0.0 {
      return (0.0, 1.0);
    }
    return (east, north);
  }

  let lat2 = end.lat.to_radians();
  let delta_lon = longitude_gap_deg(start, end).to_radians();
  let east = delta_lon.sin() * lat2.cos();
  let north = lat1.cos() * lat2.sin() - lat1.sin() * lat2.cos() * delta_lon.cos();
  // Distinct latitudes can round to the same value in radians.
  if east == 0.0 && north == 0.0 {
    return (0.0, (end.lat - start.lat).signum());
  }
  (east, north)
}

/// Normalize a bearing in degrees to the `[0, 360)` range.
pub fn normalize_bearing(mut degrees: f64) -> f64 {
  degrees %= 360.0;
  if degrees < 0.0 {
    degrees += 360.0;
  }
  if degrees == 360.0 { 0.0 } else { degrees }
}

/// Compute spherical distance and bearings in degrees using the provided
/// radius.
///
/// Inputs are degrees with no validation; callers should ensure ranges are
/// appropriate before invoking.
pub fn spherical_distance_and_bearings_with_radius(
  radius_meters: f64,
  lat1_deg: f64,
  lon1_deg: f64,
  lat2_deg: f64,
  lon2_deg: f64,
) -> (f64, f64, f64) {
  let start = Point::new_unchecked(lat1_deg, lon1_deg);
  let end = Point::new_unchecked(lat2_deg, lon2_deg);
  let angle = great_circle_angle_rad(start, end);
  let meters = radius_meters * angle;

  if meters == 0.0 {
    return (0.0, 0.0, 0.0);
  }

  let bearing = |from, to| {
    let (east, north) = initial_direction(from, to, angle);
    normalize_bearing(east.atan2(north).to_degrees())
  };
  let initial = bearing(start, end);
  let reverse = bearing(end, start);
  let final_bearing = normalize_bearing(reverse + 180.0);

  (meters, initial, final_bearing)
}

/// Compute spherical distance and bearings using the WGS84 mean radius.
#[cfg_attr(not(feature = "python"), allow(dead_code))]
pub fn spherical_distance_and_bearings(lat1_deg: f64, lon1_deg: f64, lat2_deg: f64, lon2_deg: f64) -> (f64, f64, f64) {
  spherical_distance_and_bearings_with_radius(EARTH_RADIUS_METERS, lat1_deg, lon1_deg, lat2_deg, lon2_deg)
}

/// Convert a geodetic point to its ECEF Cartesian representation.
///
/// Inputs are degrees for latitude/longitude and meters for altitude. The
/// provided ellipsoid defines the reference axes used for the conversion and
/// is assumed to be pre-validated by the caller.
///
/// # Errors
///
/// Returns the first [`GeodistError`] encountered validating the input point.
pub fn geodetic_to_ecef(point: Point3D, ellipsoid: &Ellipsoid) -> Result<EcefPoint, GeodistError> {
  point.validate()?;

  let a = ellipsoid.semi_major_axis_m;
  let b = ellipsoid.semi_minor_axis_m;
  let eccentricity_squared = 1.0 - (b * b) / (a * a);

  let lat = point.lat.to_radians();
  let lon = point.lon.to_radians();
  let sin_lat = lat.sin();
  let cos_lat = lat.cos();
  let sin_lon = lon.sin();
  let cos_lon = lon.cos();

  let surface_normal_radius = a / (1.0 - eccentricity_squared * sin_lat * sin_lat).sqrt();
  let altitude = point.altitude_m;

  let x = (surface_normal_radius + altitude) * cos_lat * cos_lon;
  let y = (surface_normal_radius + altitude) * cos_lat * sin_lon;
  let z = ((1.0 - eccentricity_squared) * surface_normal_radius + altitude) * sin_lat;

  Ok(EcefPoint::new(x, y, z))
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn north_rounded_to_a_full_turn_is_zero() {
    let a = Point::new(0.0, 0.0).unwrap();
    let b = Point::new(1.0, -1e-16).unwrap();
    for result in [
      geodesic_with_bearings(a, b).unwrap(),
      geodesic_with_bearings_on_ellipsoid(Ellipsoid::wgs84(), a, b).unwrap(),
    ] {
      assert_eq!(result.initial_bearing_deg(), 0.0);
      assert_eq!(result.final_bearing_deg(), 0.0);
    }
    assert!(normalize_bearing(-1e-10) > 359.0);
  }

  #[test]
  fn resolves_a_small_angle_from_the_antipode() {
    let start = Point::new(0.0, 0.0).unwrap();
    let end = Point::new(0.0, 179.999_999).unwrap();
    let expected = EARTH_RADIUS_METERS * end.lon.to_radians();
    let distance = geodesic_distance(start, end).unwrap();
    assert!((distance.meters() - expected).abs() < 1e-6, "{distance:?}");
    assert_eq!(geodesic_with_bearings(start, end).unwrap().distance(), distance);
  }

  #[test]
  fn computes_equatorial_degree() {
    let origin = Point::new(0.0, 0.0).unwrap();
    let east = Point::new(0.0, 1.0).unwrap();

    let meters = geodesic_distance(origin, east).unwrap().meters();
    let expected = 111_195.080_233_532_9;
    assert!((meters - expected).abs() < 1e-6);
  }

  #[test]
  fn handles_polar_antipodal_case() {
    let north_pole = Point::new(90.0, 0.0).unwrap();
    let south_pole = Point::new(-90.0, 0.0).unwrap();

    let meters = geodesic_distance(north_pole, south_pole).unwrap().meters();
    let expected = 20_015_114.442_035_925;
    assert!((meters - expected).abs() < 1e-6);
  }

  #[test]
  fn computes_long_range_path() {
    let new_york = Point::new(40.7128, -74.0060).unwrap();
    let london = Point::new(51.5074, -0.1278).unwrap();

    let meters = geodesic_distance(new_york, london).unwrap().meters();
    let expected = 5_570_229.873_656_523;
    assert!((meters - expected).abs() < 1e-6);
  }

  #[test]
  fn different_coordinates_of_one_point_are_zero() {
    for (lat, lon1, lon2) in [(90.0, 0.0, 90.0), (-90.0, 125.0, -70.0), (0.0, 180.0, -180.0)] {
      let start = Point::new(lat, lon1).unwrap();
      let end = Point::new(lat, lon2).unwrap();
      assert_eq!(geodesic_distance(start, end).unwrap().meters(), 0.0);
      let solution = geodesic_with_bearings(start, end).unwrap();
      assert_eq!(solution.distance().meters(), 0.0);
      assert_eq!(solution.initial_bearing_deg(), 0.0);
      assert_eq!(solution.final_bearing_deg(), 0.0);
    }
    // A small distance alone does not make two points equal.
    let start = Point::new(0.0, 0.0).unwrap();
    let end = Point::new(0.0, 1e-15).unwrap();
    let solution = geodesic_with_bearings(start, end).unwrap();
    assert!(solution.distance().meters() > 0.0);
    assert_eq!(solution.initial_bearing_deg(), 90.0);
  }

  #[test]
  fn a_separation_next_to_the_date_line_keeps_its_size_and_direction() {
    let seam = Point::new(0.0, 180.0).unwrap();
    let lon = (-180.0_f64).next_up();
    let east = Point::new(0.0, lon).unwrap();
    let want = EARTH_RADIUS_METERS * (lon + 180.0).to_radians();
    assert_eq!(geodesic_distances(&[(seam, east), (east, seam)]).unwrap(), [want; 2]);
    for (from, to, heading) in [(seam, east, 90.0), (east, seam, 270.0)] {
      let measured = geodesic_with_bearings(from, to).unwrap();
      assert_eq!(measured.distance().meters(), want);
      assert_eq!(measured.initial_bearing_deg(), heading);
      assert_eq!(measured.final_bearing_deg(), heading);
    }
  }

  #[test]
  fn identical_points_are_zero() {
    let point = Point::new(10.0, 20.0).unwrap();
    let meters = geodesic_distance(point, point).unwrap().meters();
    assert_eq!(meters, 0.0);
  }

  #[test]
  fn computes_batch_distances_in_order() {
    let pairs = [
      (Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 1.0).unwrap()),
      (Point::new(0.0, 0.0).unwrap(), Point::new(1.0, 0.0).unwrap()),
    ];

    let results = geodesic_distances(&pairs).unwrap();
    assert_eq!(results.len(), 2);

    let expected_first = geodesic_distance(pairs[0].0, pairs[0].1).unwrap().meters();
    let expected_second = geodesic_distance(pairs[1].0, pairs[1].1).unwrap().meters();

    assert!((results[0] - expected_first).abs() < 1e-9);
    assert!((results[1] - expected_second).abs() < 1e-9);
  }

  #[test]
  fn propagates_validation_error() {
    let valid = Point::new(0.0, 0.0).unwrap();
    let invalid = Point { lat: 95.0, lon: 0.0 };
    let pairs = [(valid, valid), (invalid, valid)];

    let result = geodesic_distances(&pairs);
    assert!(matches!(result, Err(GeodistError::InvalidLatitude(95.0))));
  }

  #[test]
  fn supports_custom_algorithm_for_single_distance() {
    struct FakeAlgorithm;

    impl GeodesicAlgorithm for FakeAlgorithm {
      fn geodesic_distance(&self, _p1: Point, _p2: Point) -> Result<Distance, GeodistError> {
        Distance::from_meters(42.0)
      }
    }

    let origin = Point::new(0.0, 0.0).unwrap();
    let destination = Point::new(1.0, 1.0).unwrap();

    let meters = geodesic_distance_with(&FakeAlgorithm, origin, destination)
      .unwrap()
      .meters();
    assert_eq!(meters, 42.0);
  }

  #[test]
  fn supports_custom_algorithm_for_batch() {
    struct ConstantAlgorithm;

    impl GeodesicAlgorithm for ConstantAlgorithm {
      fn geodesic_distance(&self, _p1: Point, _p2: Point) -> Result<Distance, GeodistError> {
        Distance::from_meters(1.5)
      }
    }

    let points = [
      (Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 1.0).unwrap()),
      (Point::new(10.0, 10.0).unwrap(), Point::new(10.0, 11.0).unwrap()),
    ];

    let results = geodesic_distances_with(&ConstantAlgorithm, &points).unwrap();
    assert_eq!(results, vec![1.5, 1.5]);
  }

  #[test]
  fn computes_distance_on_custom_radius() {
    let origin = Point::new(0.0, 0.0).unwrap();
    let east = Point::new(0.0, 1.0).unwrap();

    let baseline = geodesic_distance(origin, east).unwrap().meters();
    let doubled = geodesic_distance_on_radius(10_000_000.0, origin, east)
      .unwrap()
      .meters();

    assert!(doubled > baseline);
  }

  #[test]
  fn computes_distance_on_ellipsoid() {
    let origin = Point::new(0.0, 0.0).unwrap();
    let east = Point::new(0.0, 1.0).unwrap();

    let ellipsoid = Ellipsoid::wgs84();
    let distance = geodesic_distance_on_ellipsoid(ellipsoid, origin, east).unwrap();

    let expected = 111_319.490_793_273_57;
    assert!((distance.meters() - expected).abs() < 1e-6);
  }

  #[test]
  fn computes_bearings() {
    let origin = Point::new(0.0, 0.0).unwrap();
    let east = Point::new(0.0, 1.0).unwrap();

    let result = geodesic_with_bearings(origin, east).unwrap();
    assert!((result.initial_bearing_deg() - 90.0).abs() < 1e-6);
    assert!((result.final_bearing_deg() - 90.0).abs() < 1e-6);
  }

  #[test]
  fn computes_ellipsoidal_bearings() {
    let origin = Point::new(0.0, 0.0).unwrap();
    let east = Point::new(0.0, 1.0).unwrap();

    let result = geodesic_with_bearings_on_ellipsoid(Ellipsoid::wgs84(), origin, east).unwrap();
    assert!((result.distance().meters() - 111_319.490_793_273_57).abs() < 1e-6);
    let initial = result.initial_bearing_deg();
    let final_bearing = result.final_bearing_deg();
    assert!((initial - 90.0).abs() < 1e-12, "initial {initial}");
    assert!((final_bearing - 90.0).abs() < 1e-12, "final {final_bearing}");
  }

  #[test]
  fn ellipsoidal_geodesic_matches_geographiclib_references() {
    struct ReferenceCase {
      name: &'static str,
      p1: (f64, f64),
      p2: (f64, f64),
      distance_m: f64,
      initial_bearing_deg: f64,
      final_bearing_deg: f64,
    }

    // Reference values produced by GeographicLib 2.0 (Karney) on the WGS84
    // ellipsoid via Geodesic.WGS84.Inverse.
    let cases = [
      ReferenceCase {
        name: "nyc_london",
        p1: (40.7128, -74.0060),
        p2: (51.5074, -0.1278),
        distance_m: 5_585_233.578_931_3,
        initial_bearing_deg: 51.241_229_119_512_35,
        final_bearing_deg: 108.368_998_113_182_64,
      },
      ReferenceCase {
        name: "almost_antipodal",
        p1: (0.0, 0.0),
        p2: (-0.5, 179.5),
        distance_m: 19_936_288.578_965_314,
        initial_bearing_deg: 154.328_127_131_708_13,
        final_bearing_deg: 25.672_914_530_058_396,
      },
      ReferenceCase {
        name: "polar_cross",
        p1: (89.0, 0.0),
        p2: (85.0, 90.0),
        distance_m: 569_487.910_026_280_4,
        initial_bearing_deg: 78.718_341_086_595_79,
        final_bearing_deg: 168.674_679_425_412_28,
      },
      ReferenceCase {
        name: "short_haul_san_francisco",
        p1: (37.7749, -122.4194),
        p2: (37.7750, -122.4185),
        distance_m: 80.063_255_017_781_93,
        initial_bearing_deg: 82.031_107_905_538_65,
        final_bearing_deg: 82.031_659_210_920_5,
      },
    ];

    for case in cases {
      let origin = Point::new(case.p1.0, case.p1.1).unwrap();
      let destination = Point::new(case.p2.0, case.p2.1).unwrap();

      let result = geodesic_with_bearings_on_ellipsoid(Ellipsoid::wgs84(), origin, destination).unwrap();
      let distance = result.distance().meters();
      let initial = result.initial_bearing_deg();
      let final_bearing = result.final_bearing_deg();

      assert!(
        (distance - case.distance_m).abs() < 1e-6,
        "distance mismatch for {}",
        case.name
      );
      assert!(
        (initial - case.initial_bearing_deg).abs() < 5e-8,
        "initial bearing mismatch for {}",
        case.name
      );
      assert!(
        (final_bearing - case.final_bearing_deg).abs() < 5e-8,
        "final bearing mismatch for {}",
        case.name
      );
    }
  }

  #[test]
  fn computes_chord_distance_on_equator() {
    let origin = Point3D::new(0.0, 0.0, 0.0).unwrap();
    let east = Point3D::new(0.0, 1.0, 0.0).unwrap();

    let meters = geodesic_distance_3d(origin, east).unwrap().meters();
    let expected = 2.0 * Ellipsoid::wgs84().semi_major_axis_m * (0.5_f64.to_radians().sin());
    assert!((meters - expected).abs() < 1e-6);
  }

  #[test]
  fn altitude_only_distance_matches_vertical_delta() {
    let ground = Point3D::new(0.0, 0.0, 0.0).unwrap();
    let elevated = Point3D::new(0.0, 0.0, 1_000.0).unwrap();

    let meters = geodesic_distance_3d(ground, elevated).unwrap().meters();
    assert!((meters - 1_000.0).abs() < 1e-9);
  }

  #[test]
  fn geodesic_distance_3d_rejects_invalid_altitude() {
    let nan_point = Point3D {
      lat: 0.0,
      lon: 0.0,
      altitude_m: f64::NAN,
    };
    let valid = Point3D::new(0.0, 0.0, 0.0).unwrap();

    let result = geodesic_distance_3d(nan_point, valid);
    assert!(matches!(result, Err(GeodistError::InvalidAltitude(v)) if v.is_nan()));
  }
}

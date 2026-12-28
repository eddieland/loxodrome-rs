//! Spherical great-circle implementation using the WGS84 mean radius.
//!
//! Inputs are degrees; output is meters.

use super::GeodesicAlgorithm;
use crate::{Distance, EARTH_RADIUS_METERS, Ellipsoid, GeodistError, Point};

/// Use a great circle. The default radius is [`EARTH_RADIUS_METERS`].
/// The haversine calculation also measures from the antipode for arcs
/// over 90° to retain small differences near half a turn.
#[derive(Debug, Clone, Copy)]
pub struct Spherical {
  radius_meters: f64,
}

impl Default for Spherical {
  fn default() -> Self {
    Self {
      radius_meters: EARTH_RADIUS_METERS,
    }
  }
}

impl Spherical {
  /// Construct a spherical strategy with a custom radius.
  ///
  /// # Errors
  ///
  /// Returns [`GeodistError::InvalidRadius`] if the provided radius is NaN,
  /// infinite, or non-positive.
  pub fn with_radius(radius_meters: f64) -> Result<Self, GeodistError> {
    if !radius_meters.is_finite() || radius_meters <= 0.0 {
      return Err(GeodistError::InvalidRadius(radius_meters));
    }
    Ok(Self { radius_meters })
  }

  /// Use a sphere of radius `(2a + b) / 3` metres. For an ellipsoidal
  /// geodesic use [`crate::Geographiclib`].
  ///
  /// # Errors
  /// Bad axes or a mean that overflows or rounds to zero.
  pub fn from_ellipsoid(ellipsoid: Ellipsoid) -> Result<Self, GeodistError> {
    let radius_meters = ellipsoid.mean_radius()?;
    Self::with_radius(radius_meters)
  }

  /// The multiplier from radians of arc to metres. Always finite and positive.
  pub const fn radius_meters(&self) -> f64 {
    self.radius_meters
  }
}

impl GeodesicAlgorithm for Spherical {
  fn minimum_radius_m(&self) -> f64 {
    self.radius_meters
  }

  fn geodesic_distance(&self, p1: Point, p2: Point) -> Result<Distance, GeodistError> {
    spherical_distance(self.radius_meters, p1, p2)
  }
}

/// Compute spherical great-circle distance for a single pair.
///
/// Inputs are degrees and validated before calculating the haversine arc
/// length. Returns a [`Distance`] in meters based on the provided radius.
///
/// # Errors
///
/// Returns [`GeodistError`] if either point is invalid or if the meter value
/// cannot be expressed as a valid [`Distance`].
pub fn spherical_distance(radius_meters: f64, p1: Point, p2: Point) -> Result<Distance, GeodistError> {
  p1.validate()?;
  p2.validate()?;

  let meters = radius_meters * crate::distance::great_circle_angle_rad(p1, p2);
  Distance::from_meters(meters)
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn computes_expected_distance() {
    let origin = Point::new(0.0, 0.0).unwrap();
    let east = Point::new(0.0, 1.0).unwrap();

    let meters = Spherical::default().geodesic_distance(origin, east).unwrap().meters();
    let expected = 111_195.080_233_532_9;
    assert!((meters - expected).abs() < 1e-6);
  }

  #[test]
  fn propagates_validation_errors() {
    let invalid = Point { lat: 200.0, lon: 0.0 };
    let valid = Point::new(0.0, 0.0).unwrap();
    let result = Spherical::default().geodesic_distance(invalid, valid);
    assert!(matches!(result, Err(GeodistError::InvalidLatitude(200.0))));
  }

  #[test]
  fn accepts_custom_radius() {
    let origin = Point::new(0.0, 0.0).unwrap();
    let east = Point::new(0.0, 1.0).unwrap();
    let strategy = Spherical::with_radius(EARTH_RADIUS_METERS * 2.0).unwrap();

    let doubled = strategy.geodesic_distance(origin, east).unwrap().meters();
    let baseline = Spherical::default().geodesic_distance(origin, east).unwrap().meters();

    assert!((doubled - baseline * 2.0).abs() < 1e-6);
  }

  #[test]
  fn constructs_from_ellipsoid() {
    let ellipsoid = Ellipsoid::wgs84();
    let strategy = Spherical::from_ellipsoid(ellipsoid).unwrap();
    assert!(strategy.radius_meters() > 6_300_000.0);
  }
}

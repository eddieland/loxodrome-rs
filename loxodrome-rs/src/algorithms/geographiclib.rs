use std::fmt;

use geographiclib_rs::{Geodesic as GeographicGeodesic, InverseGeodesic};

use super::GeodesicAlgorithm;
use crate::{Distance, Ellipsoid, GeodistError, Point};

/// Reuse Karney's inverse solver across pairs on one ellipsoid.
/// [`GeodesicAlgorithm`] supplies the distance methods. The [crate
/// page](crate) gives the WGS84 test tolerances.
pub struct Geographiclib {
  geodesic: GeographicGeodesic,
  minimum_radius_m: f64,
}

impl Geographiclib {
  /// Construct a solver from an ellipsoid description.
  ///
  /// # Errors
  ///
  /// Returns [`GeodistError::InvalidEllipsoid`] when the axes are not finite,
  /// positive, and ordered (semi-major >= semi-minor).
  pub fn from_ellipsoid(ellipsoid: Ellipsoid) -> Result<Self, GeodistError> {
    ellipsoid.validate()?;
    let flattening = 1.0 - (ellipsoid.semi_minor_axis_m / ellipsoid.semi_major_axis_m);
    let geodesic = GeographicGeodesic::new(ellipsoid.semi_major_axis_m, flattening);

    // Both radii of curvature are at least the equatorial meridional radius
    // b²/a.
    let minimum_radius_m = ellipsoid.semi_minor_axis_m * (ellipsoid.semi_minor_axis_m / ellipsoid.semi_major_axis_m);
    Ok(Self {
      geodesic,
      minimum_radius_m,
    })
  }

  fn distance_m(&self, p1: Point, p2: Point) -> Result<f64, GeodistError> {
    p1.validate()?;
    p2.validate()?;

    let meters = self.geodesic.inverse(p1.lat, p1.lon, p2.lat, p2.lon);
    Ok(meters)
  }

  /// Metres and the forward headings at departure and arrival,
  /// clockwise from north in degrees. Coincidence gives three zeroes.
  /// See [`crate::GeodesicSolution`] for wraparound and ambiguous headings.
  ///
  /// # Errors
  /// Invalid points or a negative or non-finite computed distance.
  pub fn geodesic_with_bearings(&self, p1: Point, p2: Point) -> Result<(Distance, f64, f64), GeodistError> {
    p1.validate()?;
    p2.validate()?;

    let (meters, azi1, azi2, _arc_degrees) = self.geodesic.inverse(p1.lat, p1.lon, p2.lat, p2.lon);
    let distance = Distance::from_meters(meters)?;

    if meters == 0.0 {
      return Ok((distance, 0.0, 0.0));
    }

    let initial = normalize_bearing(azi1);
    let final_bearing = normalize_bearing(azi2);

    Ok((distance, initial, final_bearing))
  }
}

impl GeodesicAlgorithm for Geographiclib {
  fn minimum_radius_m(&self) -> f64 {
    self.minimum_radius_m
  }

  fn geodesic_distance(&self, p1: Point, p2: Point) -> Result<Distance, GeodistError> {
    let meters = self.distance_m(p1, p2)?;
    Distance::from_meters(meters)
  }
}

impl fmt::Debug for Geographiclib {
  fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
    f.debug_struct("Geographiclib")
      .field("semi_major_axis_m", &self.geodesic.a)
      .field("flattening", &self.geodesic.f)
      .finish()
  }
}

fn normalize_bearing(mut degrees: f64) -> f64 {
  degrees %= 360.0;
  if degrees < 0.0 {
    degrees += 360.0;
  }
  degrees
}

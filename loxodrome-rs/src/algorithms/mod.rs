//! Pluggable algorithm abstractions for geodesic kernels.
//!
//! The default strategy uses a spherical great-circle model, but consumers can
//! supply their own implementations while reusing the higher-level APIs.

use crate::{Distance, GeodistError, Point};

mod geographiclib;
mod spherical;

pub use geographiclib::Geographiclib;
pub use spherical::Spherical;

/// Choose the surface used to compare points. A custom implementation
/// must validate inputs and return finite nonnegative metres. Sampling
/// still follows a sphere.
///
/// ```
/// use loxodrome_rs::{Ellipsoid, GeodesicAlgorithm, Geographiclib, Point};
/// let earth = Geographiclib::from_ellipsoid(Ellipsoid::wgs84())?;
/// let gate = Point::new(12.0, 30.0)?;
/// assert_eq!(earth.geodesic_distances(&[(gate, gate)])?, [0.0]);
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
pub trait GeodesicAlgorithm {
  /// Compute geodesic distance between two points in degrees.
  ///
  /// Returns a [`Distance`] in meters using the strategy's chosen model.
  ///
  /// # Errors
  ///
  /// Implementations should return [`GeodistError`] when validation fails or
  /// when the calculation cannot be completed.
  fn geodesic_distance(&self, p1: Point, p2: Point) -> Result<Distance, GeodistError>;

  /// Lower bound in metres per radian of geodetic central angle.
  /// Return zero when unsure. Too high a bound can drop the nearest
  /// point from an indexed search. For axes a ≥ b, use b²/a.
  /// See [the pruning argument](https://github.com/eddieland/loxodrome-rs/blob/main/docs/wiki/Distances.md).
  fn minimum_radius_m(&self) -> f64 {
    0.0
  }

  /// Metres in input order. The default visits each pair once and
  /// allocates the result. Empty input gives an empty vector.
  ///
  /// # Errors
  /// The first failing pair aborts the batch. No partial vector is returned.
  fn geodesic_distances(&self, pairs: &[(Point, Point)]) -> Result<Vec<f64>, GeodistError> {
    pairs
      .iter()
      .map(|(a, b)| self.geodesic_distance(*a, *b).map(|d| d.meters()))
      .collect()
  }
}

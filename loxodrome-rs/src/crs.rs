//! Projected coordinate reference systems. How the parts fit together and
//! what comes next stands in `docs/projections.md`.

use std::fmt;

use crate::projection::web_mercator;
use crate::{GeodistError, Point};

/// A place on a projected map in metres, x east and y north.
/// Every [`ProjectedCrs`] uses this order and unit, whatever its EPSG entry
/// says. The point does not know its CRS, so keep the two together.
/// Maps stretch the ground. For a distance, take the degrees to
/// [`geodesic_distance_on_ellipsoid`](crate::geodesic_distance_on_ellipsoid).
#[derive(Debug, Clone, Copy, PartialEq)]
#[repr(C)]
pub struct ProjectedPoint {
  /// Metres to the east on the map.
  pub x_m: f64,
  /// Metres to the north on the map.
  pub y_m: f64,
}

#[derive(Debug, Clone, Copy, PartialEq)]
enum Method {
  WebMercator,
}

/// A map projection with all its numbers, and the datum of its degrees.
///
/// ```
/// use loxodrome_rs::{Point, ProjectedCrs};
/// let web = ProjectedCrs::from_epsg(3857)?;
/// let gate = web.project(Point::new(45.0, 90.0)?)?;
/// assert!((gate.x_m - 10_018_754.171_395).abs() < 1e-6);
/// assert!((gate.y_m - 5_621_521.486_192).abs() < 1e-6);
/// assert!((web.unproject(gate)?.lat - 45.0).abs() < 1e-12);
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct ProjectedCrs {
  method: Method,
}

impl ProjectedCrs {
  /// The square map of the web, EPSG:3857, from degrees on WGS84. It ends at
  /// about 85.05° north and south. Lengths grow by about 1 / cos(latitude).
  pub const fn web_mercator() -> Self {
    Self {
      method: Method::WebMercator,
    }
  }

  /// Look up a code of the EPSG registry. Only 3857 is built so far.
  ///
  /// # Errors
  /// [`GeodistError::UnsupportedEpsg`] for any other code.
  pub const fn from_epsg(code: u32) -> Result<Self, GeodistError> {
    match code {
      3857 => Ok(Self::web_mercator()),
      _ => Err(GeodistError::UnsupportedEpsg(code)),
    }
  }

  /// The EPSG code, or `None` for a CRS that has none.
  pub const fn epsg(&self) -> Option<u32> {
    match self.method {
      Method::WebMercator => Some(3857),
    }
  }

  /// Turn degrees on the datum of this CRS into metres. Constant work.
  ///
  /// # Errors
  /// Invalid degrees, as for [`Point::new`], or
  /// [`GeodistError::PointOutsideCrs`]. Nothing is moved to the edge.
  pub fn project(&self, point: Point) -> Result<ProjectedPoint, GeodistError> {
    point.validate()?;
    match self.method {
      Method::WebMercator => web_mercator::project(point),
    }
    .ok_or(GeodistError::PointOutsideCrs { crs: *self, point })
  }

  /// Turn metres back into degrees on the datum of this CRS. Constant work.
  ///
  /// # Errors
  /// [`GeodistError::PositionOutsideCrs`] if a coordinate is not finite or
  /// lies off the map.
  pub fn unproject(&self, position: ProjectedPoint) -> Result<Point, GeodistError> {
    match self.method {
      Method::WebMercator => web_mercator::unproject(position),
    }
    .ok_or(GeodistError::PositionOutsideCrs { crs: *self, position })
  }

  /// Where the map ends, for an error message.
  pub(crate) const fn area(&self) -> &'static str {
    match self.method {
      Method::WebMercator => web_mercator::AREA,
    }
  }
}

impl fmt::Display for ProjectedCrs {
  fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
    match self.method {
      Method::WebMercator => write!(f, "EPSG:3857 (Web Mercator)"),
    }
  }
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn finds_a_crs_by_its_code() {
    let web = ProjectedCrs::from_epsg(3857).unwrap();
    assert_eq!(web, ProjectedCrs::web_mercator());
    assert_eq!(web.epsg(), Some(3857));
    // 4326 is degrees and no projected CRS. 27700 needs a shift of its datum.
    for code in [0, 4326, 27700] {
      assert_eq!(ProjectedCrs::from_epsg(code), Err(GeodistError::UnsupportedEpsg(code)));
    }
  }

  #[test]
  fn refuses_invalid_degrees_before_the_edge() {
    let web = ProjectedCrs::web_mercator();
    assert_eq!(
      web.project(Point::new_unchecked(95.0, 0.0)),
      Err(GeodistError::InvalidLatitude(95.0))
    );
    assert_eq!(
      web.project(Point::new_unchecked(0.0, 181.0)),
      Err(GeodistError::InvalidLongitude(181.0))
    );
    assert!(web.project(Point::new_unchecked(f64::NAN, 0.0)).is_err());
  }

  #[test]
  fn errors_name_the_crs() {
    let web = ProjectedCrs::web_mercator();
    let pole = web.project(Point::new(90.0, 0.0).unwrap()).unwrap_err();
    assert!(matches!(pole, GeodistError::PointOutsideCrs { .. }));
    assert!(pole.to_string().contains("EPSG:3857 (Web Mercator)"), "{pole}");

    let position = ProjectedPoint { x_m: 3e7, y_m: 0.0 };
    let off = web.unproject(position).unwrap_err();
    assert_eq!(off, GeodistError::PositionOutsideCrs { crs: web, position });
    assert!(off.to_string().contains("EPSG:3857 (Web Mercator)"), "{off}");
  }
}

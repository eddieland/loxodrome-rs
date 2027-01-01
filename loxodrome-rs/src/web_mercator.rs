//! Web Mercator (EPSG:3857) from degrees to projected metres and back.
//!
//! The projection treats geodetic latitude as if it lay on a sphere with the
//! equatorial radius of WGS84.

use std::f64::consts::PI;

use crate::constants::WGS84_SEMI_MAJOR_METERS;
use crate::{GeodistError, Point};

/// Northern and southern limit of the square Web Mercator map in degrees,
/// atan(sinh(π)). Here y is as large as x at 180°. A pole would lie
/// at infinity.
pub const WEB_MERCATOR_MAX_LATITUDE_DEGREES: f64 = 85.051_128_779_806_59;

/// Largest x and y of the square map in metres.
const HALF_WIDTH_METERS: f64 = PI * WGS84_SEMI_MAJOR_METERS;

/// Projected metres in EPSG:3857, x east and y north of 0°, 0°.
/// They are stretched by about 1 / cos(latitude), so a difference of two
/// positions is no distance on the ground. Measure that with
/// [`geodesic_distance_on_ellipsoid`](crate::geodesic_distance_on_ellipsoid).
#[derive(Debug, Clone, Copy, PartialEq)]
#[repr(C)]
pub struct WebMercatorPoint {
  /// Projected metres east of the prime meridian.
  pub x_m: f64,
  /// Projected metres north of the equator.
  pub y_m: f64,
}

/// Project degrees on WGS84 to metres in EPSG:3857. Constant work.
/// The sign of the longitude decides the side of the map, so 180° and −180°
/// give opposite edges.
///
/// ```
/// use loxodrome_rs::{Point, web_mercator_project};
/// let gate = web_mercator_project(Point::new(45.0, 90.0)?)?;
/// assert!((gate.x_m - 10_018_754.171_395).abs() < 1e-6);
/// assert!((gate.y_m - 5_621_521.486_192).abs() < 1e-6);
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
///
/// # Errors
/// Invalid coordinates, as for [`Point::new`], or a latitude beyond
/// [`WEB_MERCATOR_MAX_LATITUDE_DEGREES`]. Nothing is moved to the edge.
pub fn web_mercator_project(point: Point) -> Result<WebMercatorPoint, GeodistError> {
  point.validate()?;
  if point.lat.abs() > WEB_MERCATOR_MAX_LATITUDE_DEGREES {
    return Err(GeodistError::LatitudeOutsideWebMercator(point.lat));
  }

  // asinh(tan) keeps small latitudes that ln(tan(π/4 + lat/2)) rounds away.
  let y_m = WGS84_SEMI_MAJOR_METERS * point.lat.to_radians().tan().asinh();
  Ok(WebMercatorPoint {
    x_m: WGS84_SEMI_MAJOR_METERS * point.lon.to_radians(),
    // Rounding at the limit must not leave the square that the inverse takes.
    y_m: y_m.clamp(-HALF_WIDTH_METERS, HALF_WIDTH_METERS),
  })
}

/// Turn metres in EPSG:3857 back into degrees on WGS84. Constant work.
///
/// ```
/// use loxodrome_rs::{Point, web_mercator_project, web_mercator_unproject};
/// let pond = Point::new(-33.8688, 151.2093)?;
/// let back = web_mercator_unproject(web_mercator_project(pond)?)?;
/// assert!((back.lat - pond.lat).abs() < 1e-12);
/// assert!((back.lon - pond.lon).abs() < 1e-12);
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
///
/// # Errors
/// A coordinate that is not finite or lies outside the square map, more than
/// 20,037,508.342789244 m from its centre along either axis.
pub fn web_mercator_unproject(position: WebMercatorPoint) -> Result<Point, GeodistError> {
  let WebMercatorPoint { x_m, y_m } = position;
  let on_map = -HALF_WIDTH_METERS..=HALF_WIDTH_METERS;
  if !on_map.contains(&x_m) || !on_map.contains(&y_m) {
    return Err(GeodistError::OutsideWebMercator { x_m, y_m });
  }

  let lat = (y_m / WGS84_SEMI_MAJOR_METERS).sinh().atan().to_degrees();
  let lon = (x_m / WGS84_SEMI_MAJOR_METERS).to_degrees();
  // Only rounding at the edge can pass the limits here.
  Point::new(
    lat.clamp(-WEB_MERCATOR_MAX_LATITUDE_DEGREES, WEB_MERCATOR_MAX_LATITUDE_DEGREES),
    lon.clamp(-180.0, 180.0),
  )
}

#[cfg(test)]
mod tests {
  use super::*;

  fn project(lat: f64, lon: f64) -> WebMercatorPoint {
    web_mercator_project(Point::new(lat, lon).unwrap()).unwrap()
  }

  #[test]
  fn matches_reference_positions() {
    // From R·λ and R·ln((1 + sin φ) / (1 − sin φ)) / 2 with 50 decimal digits.
    let cases = [
      (0.0, 1.0, 111_319.490_793_273_57, 0.0),
      (45.0, 90.0, 10_018_754.171_394_622, 5_621_521.486_192_067),
      (-33.8688, 151.2093, 16_832_542.279_207_34, -4_011_198.647_307_572_3),
      (60.0, -120.0, -13_358_338.895_192_828, 8_399_737.889_818_36),
      (85.0, 180.0, 20_037_508.342_789_244, 19_971_868.880_408_563),
    ];
    for (lat, lon, x_m, y_m) in cases {
      let got = project(lat, lon);
      assert!((got.x_m - x_m).abs() < 1e-7, "{lat}, {lon}: {got:?}");
      assert!((got.y_m - y_m).abs() < 1e-7, "{lat}, {lon}: {got:?}");
    }
  }

  #[test]
  fn keeps_digits_next_to_the_equator() {
    let got = project(1e-6, 1e-6);
    assert!((got.x_m - 0.111_319_490_793_273_57).abs() < 1e-16);
    assert!((got.y_m - 0.111_319_490_793_273_58).abs() < 1e-16);
  }

  #[test]
  fn comes_back_from_the_whole_map() {
    for lat in -85..=85 {
      for lon in (-180..=180).step_by(5) {
        let (lat, lon) = (f64::from(lat), f64::from(lon));
        let back = web_mercator_unproject(project(lat, lon)).unwrap();
        assert!((back.lat - lat).abs() < 1e-12, "{lat}, {lon}: {back:?}");
        assert!((back.lon - lon).abs() < 1e-12, "{lat}, {lon}: {back:?}");
      }
    }
  }

  #[test]
  fn corners_are_square_and_come_back() {
    for lat in [-WEB_MERCATOR_MAX_LATITUDE_DEGREES, WEB_MERCATOR_MAX_LATITUDE_DEGREES] {
      for lon in [-180.0, 180.0] {
        let corner = project(lat, lon);
        assert_eq!(corner.x_m.abs(), HALF_WIDTH_METERS);
        assert!((corner.y_m.abs() - HALF_WIDTH_METERS).abs() < 1e-7);
        let back = web_mercator_unproject(corner).unwrap();
        assert!((back.lat - lat).abs() < 1e-12);
        assert_eq!(back.lon, lon);
      }
    }
    let corner = WebMercatorPoint {
      x_m: HALF_WIDTH_METERS,
      y_m: HALF_WIDTH_METERS,
    };
    web_mercator_project(web_mercator_unproject(corner).unwrap()).unwrap();
  }

  #[test]
  fn refuses_latitudes_off_the_map() {
    let beyond = WEB_MERCATOR_MAX_LATITUDE_DEGREES.next_up();
    for lat in [beyond, -beyond, 90.0, -90.0] {
      assert_eq!(
        web_mercator_project(Point::new(lat, 0.0).unwrap()),
        Err(GeodistError::LatitudeOutsideWebMercator(lat))
      );
    }
  }

  #[test]
  fn refuses_invalid_degrees() {
    assert_eq!(
      web_mercator_project(Point::new_unchecked(95.0, 0.0)),
      Err(GeodistError::InvalidLatitude(95.0))
    );
    assert_eq!(
      web_mercator_project(Point::new_unchecked(0.0, 181.0)),
      Err(GeodistError::InvalidLongitude(181.0))
    );
    assert!(web_mercator_project(Point::new_unchecked(f64::NAN, 0.0)).is_err());
  }

  #[test]
  fn refuses_metres_off_the_map() {
    for bad in [HALF_WIDTH_METERS.next_up(), f64::INFINITY, f64::NEG_INFINITY, f64::NAN] {
      for (x_m, y_m) in [(bad, 0.0), (0.0, bad)] {
        assert!(matches!(
          web_mercator_unproject(WebMercatorPoint { x_m, y_m }),
          Err(GeodistError::OutsideWebMercator { .. })
        ));
      }
    }
  }
}

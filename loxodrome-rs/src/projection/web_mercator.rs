//! Web Mercator. It treats geodetic latitude as if it lay on a sphere with
//! the equatorial radius of WGS84.

use std::f64::consts::PI;

use crate::Point;
use crate::constants::WGS84_SEMI_MAJOR_METERS;

/// Edge of the square map in degrees, atan(sinh(π)). Here y is as large as
/// x at 180°. A pole would lie at infinity.
const MAX_LATITUDE_DEGREES: f64 = 85.051_128_779_806_59;

/// Largest x and y of the square map in metres.
const HALF_WIDTH_METERS: f64 = PI * WGS84_SEMI_MAJOR_METERS;

/// Where the map ends, for an error message.
pub const AREA: &str = "latitudes within 85.05112877980659 degrees and metres within 20037508.342789244 of zero";

/// Metres east and north for valid degrees, or `None` beyond the edge.
pub fn project(point: Point) -> Option<(f64, f64)> {
  if point.lat.abs() > MAX_LATITUDE_DEGREES {
    return None;
  }

  // asinh(tan) keeps small latitudes that ln(tan(π/4 + lat/2)) rounds away.
  let y_m = WGS84_SEMI_MAJOR_METERS * point.lat.to_radians().tan().asinh();
  Some((
    WGS84_SEMI_MAJOR_METERS * point.lon.to_radians(),
    // Rounding at the limit must not leave the square that the inverse takes.
    y_m.clamp(-HALF_WIDTH_METERS, HALF_WIDTH_METERS),
  ))
}

/// Degrees for metres east and north on the square map, or `None` off it and
/// for NaN.
pub fn unproject(x_m: f64, y_m: f64) -> Option<Point> {
  let on_map = -HALF_WIDTH_METERS..=HALF_WIDTH_METERS;
  if !on_map.contains(&x_m) || !on_map.contains(&y_m) {
    return None;
  }

  let lat = (y_m / WGS84_SEMI_MAJOR_METERS).sinh().atan().to_degrees();
  let lon = (x_m / WGS84_SEMI_MAJOR_METERS).to_degrees();
  // Only rounding at the edge can pass the limits here.
  Some(Point::new_unchecked(
    lat.clamp(-MAX_LATITUDE_DEGREES, MAX_LATITUDE_DEGREES),
    lon.clamp(-180.0, 180.0),
  ))
}

#[cfg(test)]
mod tests {
  use super::*;

  fn metres(lat: f64, lon: f64) -> (f64, f64) {
    project(Point::new(lat, lon).unwrap()).unwrap()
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
      let got = metres(lat, lon);
      assert!((got.0 - x_m).abs() < 1e-7, "{lat}, {lon}: {got:?}");
      assert!((got.1 - y_m).abs() < 1e-7, "{lat}, {lon}: {got:?}");
    }
  }

  #[test]
  fn keeps_digits_next_to_the_equator() {
    let (x_m, y_m) = metres(1e-6, 1e-6);
    assert!((x_m - 0.111_319_490_793_273_57).abs() < 1e-16);
    assert!((y_m - 0.111_319_490_793_273_58).abs() < 1e-16);
  }

  #[test]
  fn comes_back_from_the_whole_map() {
    for lat in -85..=85 {
      for lon in (-180..=180).step_by(5) {
        let (lat, lon) = (f64::from(lat), f64::from(lon));
        let (x_m, y_m) = metres(lat, lon);
        let back = unproject(x_m, y_m).unwrap();
        assert!((back.lat - lat).abs() < 1e-12, "{lat}, {lon}: {back:?}");
        assert!((back.lon - lon).abs() < 1e-12, "{lat}, {lon}: {back:?}");
      }
    }
  }

  #[test]
  fn corners_are_square_and_come_back() {
    for lat in [-MAX_LATITUDE_DEGREES, MAX_LATITUDE_DEGREES] {
      for lon in [-180.0, 180.0] {
        let (x_m, y_m) = metres(lat, lon);
        assert_eq!(x_m.abs(), HALF_WIDTH_METERS);
        assert!((y_m.abs() - HALF_WIDTH_METERS).abs() < 1e-7);
        let back = unproject(x_m, y_m).unwrap();
        assert!((back.lat - lat).abs() < 1e-12);
        assert_eq!(back.lon, lon);
      }
    }
    project(unproject(HALF_WIDTH_METERS, HALF_WIDTH_METERS).unwrap()).unwrap();
  }

  #[test]
  fn ends_at_the_edge() {
    let beyond = MAX_LATITUDE_DEGREES.next_up();
    for lat in [beyond, -beyond, 90.0, -90.0] {
      assert_eq!(project(Point::new(lat, 0.0).unwrap()), None);
    }
    for bad in [HALF_WIDTH_METERS.next_up(), f64::INFINITY, f64::NEG_INFINITY, f64::NAN] {
      assert_eq!(unproject(bad, 0.0), None);
      assert_eq!(unproject(0.0, bad), None);
    }
  }

  #[test]
  fn message_names_the_same_edge() {
    assert!(AREA.contains(&MAX_LATITUDE_DEGREES.to_string()));
    assert!(AREA.contains(&HALF_WIDTH_METERS.to_string()));
  }
}

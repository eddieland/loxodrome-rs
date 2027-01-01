//! Positions are whole numbers, so Python and the browser read the same ones.

use serde::{Deserialize, Serialize};

use crate::space::Space;

/// The number of units of 10⁻⁹ degrees in one degree. One unit of latitude is
/// about 0.11 mm.
pub const NDEG: i64 = 1_000_000_000;

/// How far a position may lie from the first one of its thing, in meters. At
/// this distance a plane shortens a length by a few parts in 1,000,000.
pub const MAX_EXTENT_M: f64 = Space::MAX_EXTENT_M;

/// Exact coordinates in whole numbers. This struct does no validation.
///
/// On Earth `y` is the latitude and `x` the longitude, both in nanodegrees, see
/// [`NDEG`]. On a [flat plane](Space::Flat) they are y and x in micrometres.
/// Ask the [`Space`] of the map which of the two it is.
///
/// `y` stands first, unlike in row arrays, because the order of two positions
/// compares it first. In JSON the fields are still `lat_ndeg` and `lon_ndeg`.
#[doc = include_str!("grid-to-point.md")]
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct GridPosition {
  /// On Earth north positive, −90 × [`NDEG`] through 90 × [`NDEG`], inclusive.
  #[serde(rename = "lat_ndeg")]
  pub y: i64,
  /// On Earth east positive in [−180°, 180°), scaled by [`NDEG`]. Zero at
  /// either pole.
  #[serde(rename = "lon_ndeg")]
  pub x: i64,
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn y_decides_the_order_and_the_json_keeps_its_names() {
    let mower = GridPosition { y: 1, x: 9 };
    let shed = GridPosition { y: 2, x: 3 };
    assert!(mower < shed);
    assert!(GridPosition { y: 1, x: 3 } < mower);
    let json = r#"{"lat_ndeg":1,"lon_ndeg":9}"#;
    assert_eq!(serde_json::to_string(&mower).unwrap(), json);
    assert_eq!(serde_json::from_str::<GridPosition>(json).unwrap(), mower);
    assert!(serde_json::from_str::<GridPosition>(r#"{"y":1,"x":9}"#).is_err());
  }
}

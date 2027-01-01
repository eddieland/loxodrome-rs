//! Positions are whole numbers, so Python and the browser read the same ones.

use serde::{Deserialize, Serialize};

use crate::space::Space;

/// The number of units of 10⁻⁹ degrees in one degree. One unit of latitude is
/// about 0.11 mm.
pub const NDEG: i64 = 1_000_000_000;

/// How far a position may lie from the first one of its thing, in meters. At
/// this distance a plane shortens a length by a few parts in 1,000,000.
pub const MAX_EXTENT_M: f64 = Space::MAX_EXTENT_M;

/// Exact angular coordinates. This struct does no validation.
///
/// On a [flat plane](Space::Flat) `lon_ndeg` holds x and `lat_ndeg` holds y,
/// both in whole micrometres. What the fields below say about degrees is then
/// not true. Ask the [`Space`] of the map before reading them.
///
/// Row arrays put longitude first, unlike the field order here.
#[doc = include_str!("grid-to-point.md")]
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct GridPosition {
  /// North positive, −90 × [`NDEG`] through 90 × [`NDEG`], inclusive.
  pub lat_ndeg: i64,
  /// East positive in [−180°, 180°), scaled by [`NDEG`]. Zero at either pole.
  pub lon_ndeg: i64,
}

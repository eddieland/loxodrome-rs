//! Positions are whole numbers, so Python and the browser read the same ones.

use serde::{Deserialize, Serialize};

/// Billionths of a degree in one degree. One of latitude is about 0.11 mm.
pub const NDEG: i64 = 1_000_000_000;

/// How far a position may lie from the first one of its thing, in meters. At
/// this distance a plane shortens a length by a few parts in a million.
pub const MAX_EXTENT_M: f64 = 20_000.0;

/// A position on the grid.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct GridPosition {
  pub lat_ndeg: i64,
  pub lon_ndeg: i64,
}

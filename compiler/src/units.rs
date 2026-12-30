//! Python spellings for the default tables. Schema quantities get separate
//! identities even when their names match one of these.
use loxodrome_digest::units::QUANTITIES;

use crate::types::LENGTH;

pub const DURATION: usize = 1;
pub const AREA_SIZE: usize = 2;
pub const SPEED: usize = 3;
pub const SLOPE: usize = 4;
pub const ANGLE: usize = 5;
pub const HEIGHT_ADVICE: &str =
  "Subtract two heights for a fall, or write height.above_datum() for the length above the datum.";
pub const BEARING_ADVICE: &str = "Use a.turn_to(b) for the signed turn between bearings.";
pub const UNIT_PRODUCT: &str = "Give each unit a number before multiplying, as in m(5) * m(2).";

pub fn quantity(name: &str) -> Option<usize> {
  QUANTITIES.iter().position(|q| q.0 == name)
}

pub fn unit(name: &str) -> Option<(usize, &'static str)> {
  Some(match name {
    "um" => (LENGTH, "um"),
    "mm" => (LENGTH, "mm"),
    "cm" => (LENGTH, "cm"),
    "m" | "meters" => (LENGTH, "m"),
    "km" => (LENGTH, "km"),
    "ms" => (DURATION, "ms"),
    "s" => (DURATION, "s"),
    "dm2" => (AREA_SIZE, "dm2"),
    "m2" => (AREA_SIZE, "m2"),
    "mm_per_s" => (SPEED, "mm/s"),
    "m_per_s" => (SPEED, "m/s"),
    "mm_per_m" => (SLOPE, "mm/m"),
    "pct" => (SLOPE, "pct"),
    "mdeg" => (ANGLE, "mdeg"),
    "deg" => (ANGLE, "deg"),
    _ => return None,
  })
}

/// Repairs for errors where naming the two types alone leaves the author stuck.
pub fn repair(left: &crate::types::Type, right: &crate::types::Type) -> Option<&'static str> {
  use crate::types::Type::{Height, Quantity};
  match (left, right) {
    (Height, _) | (_, Height) => Some(HEIGHT_ADVICE),
    (Quantity(a), Quantity(b)) => match (a.number, b.number) {
      (LENGTH, ANGLE) | (ANGLE, LENGTH) => Some("Compare lengths with m(5) and angles with deg(5)."),
      (LENGTH, AREA_SIZE) | (AREA_SIZE, LENGTH) => Some("Use one side for a length, or compare the area with m2(5)."),
      _ => None,
    },
    (Quantity(q), n) | (n, Quantity(q)) if q.number == SLOPE && n.is_number() => {
      Some("Compare a Slope with pct(5) for five percent, or use slope(fall, run).")
    }
    _ => None,
  }
}

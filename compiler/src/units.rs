//! Python spellings for the default tables. Schema quantities get separate
//! identities even when their names match one of these.
use loxodrome_digest::units::QUANTITIES;

use crate::types::LENGTH;

pub const DURATION: usize = 1;
pub const AREA_SIZE: usize = 2;
pub const SPEED: usize = 3;
pub const SLOPE: usize = 4;
pub const ANGLE: usize = 5;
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
    "s" | "seconds" => (DURATION, "s"),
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

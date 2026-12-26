//! A door with two shapes in the invented park.
pub mod kinds {
  include!(concat!(env!("OUT_DIR"), "/kinds.rs"));
}

pub mod rules {
  loxodrome_rules::rules!(door_height);
}

//! The rules about a playground that are written in Rust.

pub mod kinds {
  //! Printed from `schema.toml`: a type for each kind.
  include!(concat!(env!("OUT_DIR"), "/kinds.rs"));
}
mod words;

pub mod rules {
  // A new rule is a file in `rules/`, and its name here.
  loxodrome_rules::rules!(swing_room);
}

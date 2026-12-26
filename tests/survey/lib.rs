//! The rules of the park that are written in Rust.

pub mod kinds {
  //! Printed from `schema.toml`: a type for each kind.
  include!(concat!(env!("OUT_DIR"), "/kinds.rs"));
}

pub mod rules {
  loxodrome_rules::rules!(chute_drop, chute_exit);
}

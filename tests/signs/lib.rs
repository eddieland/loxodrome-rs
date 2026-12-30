//! Check free text on park signs in all three rule languages.

pub mod kinds {
  include!(concat!(env!("OUT_DIR"), "/kinds.rs"));
}

pub mod rules {
  loxodrome_rules::rules!(sign_slow, sign_match);
}

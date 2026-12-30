//! Check free text on notice boards in the park in all three rule languages.

pub mod kinds {
  include!(concat!(env!("OUT_DIR"), "/kinds.rs"));
}

pub mod rules {
  loxodrome_rules::rules!(notice_slow, notice_match);
}

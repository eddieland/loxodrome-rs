//! Fixed rule sources for compatibility checks.

pub mod kinds {
  //! Printed from `schema.toml`: a type for each kind.
  include!(concat!(env!("OUT_DIR"), "/kinds.rs"));
}

pub mod rules {
  loxodrome_rules::rules!(
    chute_band,
    chute_ends,
    chute_grade,
    chute_run,
    frame_posts,
    frame_sheet,
    net_tested,
    pit_size,
    post_load,
    post_near,
    post_pair,
    post_room
  );
}

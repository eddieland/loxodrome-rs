//! The rules of the park that are written in Rust.

pub mod kinds {
  //! Printed from `schema.toml`: a type for each kind.
  include!(concat!(env!("OUT_DIR"), "/kinds.rs"));
}

pub mod rules {
  loxodrome_rules::rules!(
    chute_drops,
    chute_band,
    chute_bare,
    chute_crossings,
    chute_surveys,
    chute_enters,
    chute_turns,
    chute_shade,
    chute_ends,
    chute_grade,
    chute_steep,
    chute_run,
    frame_posts,
    frame_sheet,
    net_tested,
    pit_sides,
    pit_size,
    post_apron,
    post_clear,
    post_depth,
    post_doubles,
    post_keeps,
    post_load,
    post_near,
    post_tether,
    post_passage,
    post_strip,
    post_pair,
    post_rope,
    post_room,
    slide_offset,
    slide_total,
    post_stops
  );
}

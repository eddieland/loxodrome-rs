//! Check the host against the same invented park in several rule languages.
//! Some rules fail on purpose. Keep these fixtures out of a real judgement.
//!
//! Begin with [`kinds::Chute`], [`kinds::Frame`] and [`kinds::Post`].
//! Use [`Example`](../loxodrome_rules/struct.Example.html) to describe a new edge case.
//!
//! ```
//! use park::rules::{all, chute_crossings};
//! assert!(all().iter().any(|r| r.name == "chute_crossings"));
//! assert!(!chute_crossings::examples().is_empty());
//! ```
//!
//! A choice works on either side of a text test inside a judge.
//!
//! ```
//! use loxodrome_rules::Text;
//! use park::kinds::FrameAgeGroup;
//! fn matches(group: FrameAgeGroup, words: Text) -> bool {
//!   group.starts_with("t") && words.contains(group) && group.ends_with(words)
//! }
//! ```
//!
//! Run `make try rule=tests/park/rules/chute_crossings.rs` to judge
//! the examples. See [which rule to copy](https://github.com/eddieland/loxodrome-rs/blob/main/RULES.md#which-one-to-copy)
//! and [the survey guide](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md).

#![deny(
  missing_docs,
  rustdoc::broken_intra_doc_links,
  rustdoc::private_intra_doc_links,
  rustdoc::invalid_codeblock_attributes
)]

#[allow(missing_docs, reason = "The schema compiler generates these types in OUT_DIR.")]
pub mod kinds {
  //! The local [schema](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/schema.toml) fixes the columns and units.
  //! Construct example rows with `draw`. Read handles only inside the host.
  include!(concat!(env!("OUT_DIR"), "/kinds.rs"));
}

/// [`all`](rules::all) builds the registry in declaration order without
/// calling a judge. Each cases link opens a native function which draws
/// fresh examples in metres east and north. Run the judge in WebAssembly.
///
/// The declaration names the [setting](https://github.com/eddieland/loxodrome-rs/blob/main/docs/numbers.md).
/// `AtMost` and `AtLeast` include equality. `Below` excludes it.
/// Lengths use millimetres unless the name ends in `_m`.
///
/// # Errors
/// An unknown read can leave a gap. A skipped comparison gives no pass.
/// Read the case with the missing value before changing a default.
///
/// # Panics
/// Map calls need the host. The doubling, indexing and negative repeat
/// cases below exercise the host's response to a trap.
#[doc = include_str!("rules.md")]
#[allow(
  missing_docs,
  reason = "rules! generates these modules from fixture files stamped byte for byte."
)]
pub mod rules {
  loxodrome_rules::rules!(
    walk_first,
    walk_sideways,
    chute_drops,
    chute_band,
    chute_bare,
    chute_crossings,
    chute_surveys,
    chute_enters,
    chute_turns,
    chute_bend,
    chute_shade,
    chute_ends,
    chute_grade,
    chute_steep,
    chute_over,
    chute_spike,
    chute_rises,
    chute_run,
    frame_posts,
    frame_sheet,
    net_tested,
    permit_signed,
    pit_sides,
    pit_size,
    post_apron,
    post_clear,
    post_depth,
    post_doubles,
    post_entries,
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
    post_stops,
    walk_outline,
    walk_middle,
    walk_pace
  );
}

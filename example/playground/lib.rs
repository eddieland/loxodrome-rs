//! Run the small swing example from [the rule guide](https://github.com/eddieland/loxodrome-rs/blob/main/AGENTS.md).
//! Use this crate to test a change to the schema or the rule generator.
//! Other parks need their own kinds.
//!
//! Start with [`kinds::Swing`], [`kinds::SwingAgeGroup`] and
//! [`Example`](../loxodrome_rules/struct.Example.html). Inspect the drawings before building
//! a module.
//!
//! ```
//! use playground::rules::{all, swing_room};
//! assert_eq!(all()[0].name, "swing_room");
//! assert_eq!(swing_room::examples().len(), 7);
//! ```
//!
//! Run `make try rule=example/playground/rules/swing_room.rs` from the root
//! to judge those swings.

#![deny(
  missing_docs,
  rustdoc::broken_intra_doc_links,
  rustdoc::private_intra_doc_links,
  rustdoc::invalid_codeblock_attributes
)]

#[allow(missing_docs, reason = "The schema compiler generates these types in OUT_DIR.")]
pub mod kinds {
  //! The local [schema](https://github.com/eddieland/loxodrome-rs/blob/main/example/playground/schema.toml) fixes the columns and units.
  //! Construct example rows with `draw`. Read handles only inside the host.
  include!(concat!(env!("OUT_DIR"), "/kinds.rs"));
}
mod words;

/// [`swing_room::RULE`](rules::swing_room::RULE) takes an inclusive minimum in millimetres.
/// [`swing_room::judge`](rules::swing_room::judge) divides the plan length along the beam by the seat
/// count. A bend adds both stretches. Zero seats skip the comparison.
/// [`swing_room::examples`](rules::swing_room::examples) includes the exact minimum, one millimetre
/// less per seat and a different minimum for toddlers. [`all`](rules::all)
/// lists the source names without drawing the cases.
///
/// # Errors
/// An omitted seat count gives `missing_value`, even on a short beam.
///
/// # Panics
/// Reading the swing outside the WebAssembly host calls a stub.
#[allow(
  missing_docs,
  reason = "rules! generates these modules from fixture files stamped byte for byte."
)]
pub mod rules {
  // A new rule is a file in `rules/`, and its name here.
  loxodrome_rules::rules!(swing_room);
}

//! Exercise a named height survey on an otherwise undrawn chute.
//! Use the [survey guide](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md) for map input.
//! The drawings below use local offsets, never longitude or latitude.
//!
//! [`kinds::Chute`] carries the survey. [`Json`](../loxodrome_rules/enum.Json.html)
//! holds the triples in each [`Example`](../loxodrome_rules/struct.Example.html).
//!
//! ```
//! use survey::rules::{chute_drop, chute_exit};
//! assert_eq!(chute_drop::examples().len(), 2);
//! assert_eq!(chute_exit::examples().len(), 2);
//! ```
//!
//! Run `make try rule=tests/survey/rules/chute_drop.rs` to check the
//! measurements in the host.

#![deny(
  missing_docs,
  rustdoc::broken_intra_doc_links,
  rustdoc::private_intra_doc_links,
  rustdoc::invalid_codeblock_attributes
)]

#[allow(missing_docs, reason = "The schema compiler generates these types in OUT_DIR.")]
pub mod kinds {
  //! The local [schema](https://github.com/eddieland/loxodrome-rs/blob/main/tests/survey/schema.toml) fixes the columns and units.
  //! Construct example rows with `draw`. Read handles only inside the host.
  include!(concat!(env!("OUT_DIR"), "/kinds.rs"));
}

/// [`all`](rules::all) lists the native descriptions. In
/// [`chute_drop::examples`](rules::chute_drop::examples) and [`chute_exit::examples`](rules::chute_exit::examples) the triples
/// give east and north in metres, then height in millimetres above the
/// park datum. Both limits are inclusive, in **micrometres**.
///
/// * [`chute_drop::judge`](rules::chute_drop::judge) subtracts exit height from
///   start height and pins the exit. A climb gives a negative value.
///   [`chute_drop::RULE`](rules::chute_drop::RULE) names `max_drop_um`. The two
///   cases differ by 1,000 µm.
/// * [`chute_exit::judge`](rules::chute_exit::judge) reads only the exit height
///   and only for a plan length strictly over 10 m.
///   [`chute_exit::RULE`](rules::chute_exit::RULE) names `max_exit_um`. A
///   shorter ride skips the comparison.
///
/// # Panics
/// Use the host for both judges. Native calls cannot read a descent.
/// A height read requires a surveyed position.
#[allow(
  missing_docs,
  reason = "rules! generates these modules from fixture files stamped byte for byte."
)]
pub mod rules {
  loxodrome_rules::rules!(chute_drop, chute_exit, edging_close, bench_lawn, bench_drawn, walk_peak);
}

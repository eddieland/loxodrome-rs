//! Read a park map, measure its drawings and turn rule answers into findings.
//!
//! Start with [`Schema`](schema::Schema), [`Map`](map::Map) and
//! [`Session`](session::Session). The [`judge`] example puts them together.
//! Use `loxodrome-host` to load and run a WebAssembly rule. The engine can
//! also judge measurements from ordinary Rust. It does not load modules.
//!
//! A gate and a bench straddle the date line. The straight chord between
//! them is short. It ignores heights.
//!
//! ```
//! use loxodrome_engine::frame::{chord_m, ecef};
//! use loxodrome_engine::grid::NDEG;
//!
//! let gate = ecef(0, 180 * NDEG - 5_000);
//! let bench = ecef(0, -180 * NDEG + 5_000);
//! assert!((1.11..1.12).contains(&chord_m(gate, bench)));
//! ```
//!
//! [Map rows](rows) give **longitude, latitude** in whole nanodegrees.
//! [`ecef`](frame::ecef) takes **latitude first**. Keep longitude in
//! [−180°, 180°) and latitude in [−90°, 90°]. Use zero longitude at a pole.
//! Planar measurements are local. Keep each drawing within 20 km of its
//! first vertex. For long walks on the ellipsoid use `loxodrome-rs`.
//!
//! See [surveyed lines](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md),
//! [rejected rows](https://github.com/eddieland/loxodrome-rs/blob/main/docs/bad-rows.md) and
//! [reports](https://github.com/eddieland/loxodrome-rs/blob/main/docs/results.md).

#![deny(
  missing_docs,
  rustdoc::broken_intra_doc_links,
  rustdoc::private_intra_doc_links,
  rustdoc::invalid_codeblock_attributes
)]

/// Engine release recorded by kept runs.
pub const VERSION: &str = env!("CARGO_PKG_VERSION");

/// Schema layout and measurement module format. See [rule::FORMAT] for rules.
pub const FORMAT: u32 = 3;

mod along;
#[cfg(test)]
mod contract_tests;
pub mod example;
mod fill;
#[cfg(test)]
mod format_four;
pub mod frame;
#[cfg(not(target_arch = "wasm32"))]
pub mod fuzz;
pub mod geometry;
#[cfg(test)]
mod geometry_tests;
pub mod grid;
pub mod judge;
pub use judge::pieces;
#[cfg(test)]
mod judge_tests;
pub mod made;
pub mod map;
pub mod measure;
pub mod measures;
pub mod meet;
pub mod nearby;
pub mod pin;
pub mod rows;
#[cfg(test)]
mod rows_tests;
pub mod rule;
pub mod schema;
pub mod session;
pub mod settings;
#[cfg(test)]
mod settings_tests;
pub mod space;
#[cfg(test)]
mod tests;
#[cfg(target_arch = "wasm32")]
mod web;

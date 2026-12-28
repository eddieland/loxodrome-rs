//! Points, lines, areas, links between things and typed columns.
//!
//! Nothing here knows what a thing is. A schema, as plain data, numbers the
//! kinds and their properties; the core keeps the columns, follows links, and
//! measures. Names serve to read [`rows`] and to say what is wrong with them.
//! A [`rule`] is plain data too, and [`judge`] does everything around the
//! measuring, which is all that a rule does itself, in whatever language.

/// Engine release recorded by kept runs.
pub const VERSION: &str = env!("CARGO_PKG_VERSION");

/// Shared by schema layouts, rules and measurement modules.
pub const FORMAT: u32 = 3;

mod along;
pub mod example;
mod fill;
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
pub mod rows;
pub mod rule;
pub mod schema;
pub mod session;
pub mod settings;
#[cfg(test)]
mod tests;
#[cfg(target_arch = "wasm32")]
mod web;

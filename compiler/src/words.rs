//! What a compiled rule may ask the core for: the only functions that a module
//! can import. Nothing in them says what a kind of thing is. They are the words
//! of `engine/src/session.rs`, with the same numbers in
//! and out as from Python.

use wasm_encoder::ValType;

const I: ValType = ValType::I32;
const F: ValType = ValType::F64;

pub struct Word {
  pub name: &'static str,
  pub takes: &'static [ValType],
  pub gives: ValType,
}

const fn word(name: &'static str, takes: &'static [ValType], gives: ValType) -> Word {
  Word { name, takes, gives }
}

/// The module that rules import these words from.
pub const FROM: &str = "core";
/// The one that they import measurements from.
pub const MEASURE: &str = "measure";
/// The reason that a measurement gave. The number for it follows.
pub const AS_SAID: i32 = 6;

#[rustfmt::skip]
pub const WORDS: &[Word] = &[
  word("emit_begin", &[I, I], I),
  word("emit_gap", &[I, I, I, I], I),
  word("knows_height", &[I, I], I),
  word("written", &[I, I], I),
  word("precedes", &[I, I], I),
  word("search_bound", &[], I),
  word("rule_bound", &[I, I, I], I),
  word("emit", &[I, F, I], I),
  word("emit_decided",&[I,I,I,I],I),
  word("emit_show", &[I, I], I),
  word("natural_log", &[F], F),
  word("name", &[I], I),
  word("kind", &[I], I),
  word("rule_input", &[I], F),
  word("rule_also", &[I,F], I),
  word("drawing_state", &[I, I], I),
  word("geometry_of", &[I, I, I], I),
  word("geometry_length", &[I], F),
  word("geometry_vertex", &[I, I], I),
  word("vertex_height", &[I, I], F),
  word("geometry_size", &[I], F),
  word("geometry_holds", &[I, I], I),
  word("number_of", &[I, I], F),
  word("text_of", &[I, I], I),
  word("text_ends_with", &[I, I, I], I),
  word("text_starts_with", &[I, I, I], I),
  word("text_contains", &[I, I, I], I),
  word("links_to", &[I, I, I], I),
  word("incoming", &[I, I], I),
  word("link_count", &[I, I], I),
  word("link_at", &[I, I, I], I),
  word("position_count", &[I], I),
  word("place_on", &[I, I], I),
  word("geometry_height", &[I,I], F),
  word("distance_to_thing", &[I, I], F),
  word("thing_distance", &[I, I], F),
  word("place_distance", &[I, I], F),
  word("place_thing", &[I], I),
  word("area_holds", &[I, I], I),
  word("area_size", &[I], F),
  word("line_new", &[], I),
  word("line_extend", &[I, I, I], I),
  word("line_has_extent", &[I], I),
  word("line_length", &[I], F),
  word("line_nearest", &[I, I], I),
  word("along_open", &[I, I, I], I),
  word("along_change", &[I, F], I),
  word("along_slice", &[I, I, F, F], I),
  word("along_read", &[I, I, F], I),
  word("along_stat", &[I, I, F], F),
  word("along_walk", &[I], I),
  word("along_budget", &[F], I),
  word("along_steps", &[], I),
  word("reading_length", &[I, I], F),
  word("reading_place", &[I, I], I),
  word("near_place_if_covered", &[I, I, F], I),
  word("near_place", &[I, I, F], I),
  word("near_place_drawn", &[I, I, F], I),
  word("near_thing_if_covered", &[I, I, F], I),
  word("near_pair", &[I, I, F], I),
  word("near_thing", &[I, I, F], I),
  word("near_thing_drawn", &[I, I, F], I),
  word("list_new", &[], I),
  word("list_add", &[I, F], I),
  word("list_count", &[I], I),
  word("list_at", &[I, I], F),
  word("why", &[], I),
];

/// Reasons that a rule may give. The order is that of `NoVerdict.REASONS`.
pub const REASONS: [&str; 8] = [
  "missing_value",
  "missing_link",
  "missing_thing",
  "missing_height",
  "too_short",
  "not_in_data",
  "arithmetic",
  "cannot_measure",
];

pub fn number(name: &str) -> usize {
  let at = WORDS.iter().position(|word| word.name == name);
  // Only names from this crate come here.
  at.unwrap_or_else(|| unreachable!("there is no word {name}"))
}

pub fn reason(name: &str) -> i32 {
  let at = REASONS.iter().position(|one| *one == name).unwrap_or_default() as i32;
  // The two intervening reasons are reserved for the engine.
  if at >= AS_SAID { at + 2 } else { at }
}

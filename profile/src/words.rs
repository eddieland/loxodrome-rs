//! What the words of the engine are for, and what they take.

use loxodrome_engine::session::WORDS;

/// What a number stands for that a word takes.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Takes {
  Thing,
  /// A place of this judgement. The same one can have several numbers.
  Place,
  /// Anything that is the same if the number is.
  Other,
}
use Takes::{Other, Place, Thing};

pub struct Word {
  pub name: &'static str,
  /// For whoever wrote the rule: no language has these names.
  pub about: &'static str,
  pub takes: &'static [Takes],
  /// It gives a place, and which one follows from what it takes.
  pub gives_place: bool,
  /// Charge every position of the first thing, even if a search skips some.
  pub reads_all: bool,
  /// Asking again gives the same, so once would have been enough. Not so for
  /// what makes or fills a list.
  pub is_question: bool,
}

const ALL: &[Word] = &[
  word("emit_begin", "starts a measurement for one partner", &[Thing, Place]),
  word(
    "emit_gap",
    "records a gap for one partner",
    &[Other, Other, Other, Other],
  ),
  asks("knows_height", "whether a height was measured", &[Other, Place]),
  asks("written", "counts the ids written in a link list", &[Thing, Other]),
  asks("precedes", "orders two things for a symmetric rule", &[Thing, Thing]),
  word("search_bound", "marks a lower bound after leaving a survey", &[]),
  word("rule_bound", "marks a lower or upper bound", &[Other, Other, Thing]),
  word(
    "emit_decided",
    "decides or skips for one other thing",
    &[Thing, Other, Other, Place],
  ),
  word("emit", "measures for one other thing", &[Thing, Other, Place]),
  word("emit_show", "shows another place on that measurement", &[Other, Place]),
  word("natural_log", "the natural logarithm of a number", &[Other]),
  word("name", "says which things a finding names", &[Thing]),
  // The library of a language looks at it, and nobody can keep the answer.
  word("kind", "the kind of a thing", &[Thing]),
  asks("rule_input", "reads a number used while measuring", &[Other]),
  word("rule_also", "gives a reading for an additional limit", &[Other, Other]),
  asks(
    "number_of",
    "a number, a length or yes and no of a thing",
    &[Thing, Other],
  ),
  asks("drawing_state", "checks whether a drawing is known", &[Thing, Other]),
  asks("geometry_of", "opens a named plan", &[Thing, Other, Other]),
  asks("geometry_length", "length seen from above", &[Other]),
  place("geometry_vertex", "a drawn vertex", &[Other, Other]),
  asks("vertex_height", "a surveyed height", &[Place, Other]),
  asks("geometry_size", "area of a shell", &[Other]),
  asks("geometry_holds", "whether a shell holds a place", &[Other, Place]),
  asks("text_of", "a text or a choice of a thing", &[Thing, Other]),
  word(
    "text_ends_with",
    "whether one text ends with another",
    &[Other, Other, Other],
  ),
  word(
    "text_starts_with",
    "whether one text starts with another",
    &[Other, Other, Other],
  ),
  word(
    "text_contains",
    "whether one text contains another",
    &[Other, Other, Other],
  ),
  asks("links_to", "whether a link names a thing", &[Thing, Other, Thing]),
  asks(
    "incoming",
    "incoming links in source row order, including repeats",
    &[Thing, Other],
  ),
  asks("link_count", "how many links a thing has", &[Thing, Other]),
  asks("link_at", "a thing at a link", &[Thing, Other, Other]),
  asks("position_count", "how many positions a thing has", &[Thing]),
  place("place_on", "a position of a thing", &[Thing, Other]),
  asks("geometry_height", "the height of a place", &[Other, Place]),
  all(asks(
    "distance_to_thing",
    "how far a place is from a thing",
    &[Place, Thing],
  )),
  all(asks("thing_distance", "how far two things are apart", &[Thing, Thing])),
  all(asks(
    "border_distance",
    "how far a place is from a border",
    &[Thing, Place],
  )),
  asks("place_distance", "how far two places are apart", &[Place, Place]),
  asks("place_thing", "the thing that a place is on", &[Place]),
  all(asks("area_holds", "whether a place is in an area", &[Thing, Place])),
  all(asks("area_size", "the size of an area", &[Thing])),
  all(asks("line_length", "the length of a line", &[Thing])),
  all(place(
    "nearest_pin",
    "the first nearly closest place for display",
    &[Thing, Place],
  )),
  all(place("line_nearest", "the nearest place of a line", &[Thing, Place])),
  all(place("place_along", "the place so far along a line", &[Thing, Other])),
  all(asks(
    "length_before",
    "how far along a line a place is",
    &[Thing, Place],
  )),
  asks(
    "direction_deg",
    "the direction from one place to another",
    &[Place, Place],
  ),
  all(asks(
    "line_direction_deg",
    "the direction of a line at a place",
    &[Thing, Place],
  )),
  asks("vertex_turn_deg", "the signed turn at a drawn vertex", &[Thing, Place]),
  word("turn_deg", "how far one direction is from another", &[Other, Other]),
  asks("left_of", "how far a place is to the left", &[Place, Place, Place]),
  all(place(
    "border_nearest",
    "the nearest place of the border of an area",
    &[Thing, Place],
  )),
  all(asks("crossings", "where two lines cross", &[Thing, Thing])),
  all(asks("own_crossings", "where a line crosses itself", &[Thing])),
  word("along_open", "starts measuring along lines", &[Other, Other, Other]),
  asks(
    "along_change",
    "measures the height change over each window",
    &[Other, Other],
  ),
  asks(
    "along_slice",
    "selects a stretch of a profile",
    &[Other, Other, Other, Other],
  ),
  asks("along_read", "finds a reading along a line", &[Other, Other, Other]),
  asks("along_stat", "summarizes a stretch", &[Other, Other, Other]),
  asks("along_walk", "lists the readings along a line", &[Other]),
  word("along_budget", "limits the steps to measure along lines", &[Other]),
  word("along_steps", "counts the steps to measure along lines", &[]),
  word(
    "reading_length",
    "a measured length or how far along the line",
    &[Other, Other],
  ),
  place("reading_place", "the place of a reading", &[Other, Other]),
  asks("near_place", "which things lie near a place", &[Place, Other, Other]),
  asks(
    "near_place_drawn",
    "which drawn things lie near a place",
    &[Place, Other, Other],
  ),
  asks(
    "near_place_if_covered",
    "which things lie near a place if surveyed",
    &[Place, Other, Other],
  ),
  asks(
    "near_pair",
    "which things form a pair with this one",
    &[Thing, Other, Other],
  ),
  asks("near_thing", "which things lie near a thing", &[Thing, Other, Other]),
  asks(
    "near_thing_drawn",
    "which drawn things lie near a thing",
    &[Thing, Other, Other],
  ),
  asks(
    "near_thing_if_covered",
    "which things lie near a thing if surveyed",
    &[Thing, Other, Other],
  ),
  word("line_new", "starts a line that is not on the map", &[]),
  word(
    "line_extend",
    "appends consecutive places and keeps the route for pins",
    &[Other, Place, Place],
  ),
  word("line_add", "puts a place at the end of such a line", &[Other, Place]),
  word(
    "line_has_extent",
    "checks for two distinct positions on the plan grid",
    &[Other],
  ),
  word("list_new", "starts a list for a measurement", &[]),
  word("list_add", "fills a list for a measurement", &[Other, Other]),
  word("list_count", "how long a list of a measurement is", &[Other]),
  word("list_at", "reads a list of a measurement", &[Other, Other]),
  word(
    "unknown",
    "says why a value is not known",
    &[Other, Other, Other, Other],
  ),
  word("why", "asks why a value is not known", &[]),
];

const fn word(name: &'static str, about: &'static str, takes: &'static [Takes]) -> Word {
  Word {
    name,
    about,
    takes,
    gives_place: false,
    reads_all: false,
    is_question: false,
  }
}
const fn asks(name: &'static str, about: &'static str, takes: &'static [Takes]) -> Word {
  Word {
    is_question: true,
    ..word(name, about, takes)
  }
}
const fn place(name: &'static str, about: &'static str, takes: &'static [Takes]) -> Word {
  Word {
    gives_place: true,
    ..asks(name, about, takes)
  }
}
const fn all(word: Word) -> Word {
  Word {
    reads_all: true,
    ..word
  }
}

/// How many words the engine has.
pub const COUNT: usize = WORDS.len();

/// Each word, by its number in [`WORDS`]. One that is not in the list above, as
/// it is newer, has only its name.
pub fn word_at(number: usize) -> &'static Word {
  static NEW: Word = word("a newer word", "", &[]);
  let name = WORDS.get(number).copied().unwrap_or_default();
  ALL.iter().find(|word| word.name == name).unwrap_or(&NEW)
}

pub const fn number_of(name: &str) -> usize {
  let name = name.as_bytes();
  let mut at = 0;
  while at < WORDS.len() {
    let other = WORDS[at].as_bytes();
    let mut same = name.len() == other.len();
    let mut letter = 0;
    while same && letter < name.len() {
      same = name[letter] == other[letter];
      letter += 1;
    }
    if same {
      return at;
    }
    at += 1;
  }
  panic!("the engine has no such word")
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn each_word_of_the_engine_is_explained() {
    for name in WORDS {
      let word = word_at(number_of(name));
      assert_eq!(
        (word.name, word.about.is_empty()),
        (*name, false),
        "{name}: add it to ALL"
      );
    }
  }
}

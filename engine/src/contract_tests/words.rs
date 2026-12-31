//! What each word of the engine takes and gives.

use super::*;
use crate::session::*;

/// How a word is called and what it gives, as in `core-3.txt`.
trait Number: Copy {
  const NAME: &'static str;
  fn of(value: f64) -> Self;
  fn told(self) -> String;
}

impl Number for i32 {
  const NAME: &'static str = "i32";
  fn of(value: f64) -> Self {
    value as i32
  }
  fn told(self) -> String {
    self.to_string()
  }
}

impl Number for f64 {
  const NAME: &'static str = "f64";
  fn of(value: f64) -> Self {
    value
  }
  fn told(self) -> String {
    format!("{self:?}")
  }
}

macro_rules! table {
  ($($name:ident($($arg:ident: $kind:ident),*) -> $gives:ident;)*) => {
    /// Each word with its types.
    fn offered() -> Vec<String> {
      vec![$({
        let takes: &[&str] = &[$(<$kind as Number>::NAME),*];
        format!("{}({}) -> {}", stringify!($name), takes.join(", "), <$gives as Number>::NAME)
      }),*]
    }

    /// Call a word with these numbers.
    fn call(name: &str, with: &[f64]) -> String {
      let mut _with = with.iter();
      match name {
        $(stringify!($name) => {
          $(let $arg = <$kind as Number>::of(*_with.next().expect(name));)*
          Number::told($name($($arg),*))
        })*
        _ => panic!("no word {name}"),
      }
    }
  };
}
crate::each_word!(table);

#[test]
fn a_word_of_this_revision_keeps_its_types() {
  assert_eq!(crate::rule::WORDS, 3);
  // A new word needs no other revision, but its line in the list: the compiler
  // and the Rust library hold theirs against that.
  let mut offered = offered();
  offered.sort_by_cached_key(|line| line.split_once('(').unwrap().0.to_owned());
  let listed: Vec<_> = include_str!("../../../tests/contract/core-3.txt").lines().collect();
  assert_eq!(offered, listed);
}

#[track_caller]
fn gives(cases: &[(&str, &[f64], &str)]) {
  let mut wrong = String::new();
  for (name, with, wanted) in cases {
    let got = call(name, with);
    if got != *wanted {
      wrong += &format!("\n{name}{with:?} gives {got}, not {wanted}");
    }
  }
  assert!(wrong.is_empty(), "{wrong}");
}

/// Begin to judge this swing.
fn judging(id: &str) -> f64 {
  yard();
  let first = thing(id);
  begin(first, -1);
  f64::from(first)
}

const NONE: f64 = f64::INFINITY;

#[test]
fn what_nobody_knows_and_what_is_not_there_are_two_answers() {
  let (posts, age, seats, load) = (
    f64::from(POSTS),
    f64::from(AGE_GROUP),
    f64::from(SEATS),
    f64::from(LOAD),
  );
  let swing = judging("S");
  gives(&[
    ("number_of", &[swing, seats], "2.0"),
    ("number_of", &[swing, load], "150000.0"),
    ("written", &[swing, posts], "3"),
    ("link_count", &[swing, posts], "3"),
    ("kind", &[swing], "1"),
  ]);
  let none = judging("T");
  gives(&[("number_of", &[none, load], &format!("{NONE:?}"))]);
  let unknown = judging("U");
  gives(&[
    ("number_of", &[unknown, load], "NaN"),
    ("number_of", &[unknown, seats], "NaN"),
    ("text_of", &[unknown, age], "-1"),
    ("written", &[unknown, posts], "-1"),
    ("link_count", &[unknown, posts], "-1"),
    ("link_at", &[unknown, posts, 0.0], "-1"),
    ("links_to", &[unknown, posts, 0.0], "-1"),
  ]);
  map(&json!({"swing": [{"id": "S", "age_group": null, "geometry": [[0, 0], [9, 0]], "seats": 1}]})).unwrap();
  begin(0, -1);
  gives(&[("text_of", &[0.0, age], "-2")]);
}

/// Words that take a ticket or a property and stop the rule on a wrong one.
const TICKETS: &[&str] = &[
  "drawing_state",
  "geometry_of",
  "geometry_length",
  "geometry_vertex",
  "vertex_height",
  "geometry_size",
  "geometry_holds",
  "geometry_height",
  "knows_height",
  "incoming",
];

#[test]
fn a_number_that_stands_for_nothing_gives_no_answer() {
  for line in offered() {
    let (name, rest) = line.split_once('(').unwrap();
    let (takes, gives) = rest.split_once(") -> ").unwrap();
    let takes: Vec<_> = takes.split(", ").filter(|one| !one.is_empty()).collect();
    let wanted = match name {
      // These calculate, or make something new, or only count.
      "natural_log" | "turn_deg" | "line_new" | "list_new" | "along_budget" | "along_steps" => continue,
      // Nothing can be drawn there, so there is nothing to know.
      "position_count" | "knows_height" => "0",
      // A name beside the others is left out without a word.
      "name" => "0",
      _ if gives == "f64" => "NaN",
      _ => "-1",
    };
    for bad in [-1.0, 99.0, f64::from(i32::MIN), f64::from(i32::MAX)] {
      judging("S");
      let with: Vec<f64> = takes.iter().map(|_| bad).collect();
      assert_eq!(call(name, &with), wanted, "{name}{with:?}");
      let stops = TICKETS.contains(&name);
      assert_eq!(read_status(), if stops { 2 } else { 0 }, "{name}{with:?}");
    }
  }
}

#[test]
fn a_handle_ends_with_its_judgement() {
  let swing = judging("S") as i32;
  let (place, list, line) = (place_on(swing, 0), list_new(), line_new());
  let ticket = geometry_of(swing, 2, 0);
  assert_eq!(list_add(list, 1.0), 1);
  assert_eq!(line_add(line, place), 1);
  assert!(place >= 0 && ticket <= -2, "{place} {ticket}");
  begin(swing, -1);
  gives(&[
    ("place_thing", &[place.into()], "-1"),
    ("list_count", &[list.into()], "-1"),
    ("list_at", &[list.into(), 0.0], "NaN"),
    ("position_count", &[line.into()], "0"),
    ("geometry_length", &[ticket.into()], "NaN"),
  ]);
}

#[test]
fn a_list_counts_from_zero_and_ends_with_no_number() {
  judging("S");
  let list = f64::from(list_new());
  gives(&[
    ("list_count", &[list], "0"),
    ("list_add", &[list, 7.5], "1"),
    ("list_add", &[list, -1.0], "2"),
    // That is no number.
    ("list_add", &[list, f64::NAN], "-1"),
    ("list_count", &[list], "2"),
    ("list_at", &[list, 0.0], "7.5"),
    ("list_at", &[list, 1.0], "-1.0"),
    ("list_at", &[list, 2.0], "NaN"),
    ("list_at", &[list, -1.0], "NaN"),
  ]);
}

#[test]
fn links_keep_their_order_and_a_reverse_names_each_thing_once() {
  let swing = judging("S");
  let (p, q) = (f64::from(thing("P")), f64::from(thing("Q")));
  let (posts, carries) = (f64::from(POSTS), 1.0);
  let text = |id: f64| format!("{id:.0}");
  for (at, wanted) in [(0.0, text(p)), (1.0, text(q)), (2.0, text(p)), (3.0, "-1".to_owned())] {
    assert_eq!(call("link_at", &[swing, posts, at]), wanted, "{at}");
  }
  gives(&[
    ("links_to", &[swing, posts, q], "1"),
    ("links_to", &[f64::from(thing("T")), posts, p], "0"),
  ]);
  // Nobody knows where `U` hangs, so nobody knows all that a post carries.
  gives(&[("link_count", &[p, carries], "-1")]);
  assert_eq!(read_status(), 1);
}

#[test]
fn a_reason_is_said_once() {
  let swing = judging("S") as i32;
  assert_eq!(why(), -1);
  let said = unknown(9, 1, swing, 0);
  assert!(said >= 0);
  assert_eq!(why(), said);
  assert_eq!(why(), -1);
  // A text has a number in one module only.
  assert_eq!(unknown(0, 0, 0, 0), -1);
  let reasons = read(include_str!("../../../tests/contract/answer.json"))["reasons"].clone();
  for (number, name) in reasons.as_array().unwrap().iter().enumerate() {
    // This one only hands on what a measurement said.
    let is_said = name == "as a measurement said";
    let subject = if is_said { said } else { swing };
    assert!(unknown(number as i32, 1, subject, 0) >= 0, "{name}");
    let known = crate::judge::reason_of(number as i32);
    assert_eq!(known, name.as_str().filter(|_| !is_said));
  }
  // Nobody gave this one before.
  assert_eq!(unknown(6, 1, 1 << 30, 0), -1);
  assert_eq!(unknown(99, 1, swing, 0), -1);
}

/// Posts on one line to the east, and how many meters from the first.
fn row_of_posts(meters: &[(&str, f64)]) {
  let posts: Vec<_> = meters
    .iter()
    .map(|(id, east)| json!({"id": id, "geometry": [(east * 8_983.152_841) as i64, 0]}))
    .collect();
  map(&json!({ "post": posts, "swing": [] })).unwrap();
}

/// The ids in a list of things.
fn ids(list: i32) -> Vec<String> {
  let things = (0..list_count(list)).map(|at| list_at(list, at) as u32);
  things
    .map(|one| with(|s| s.map().unwrap().id(one).to_owned()))
    .collect()
}

/// Judge a post with a rule that looks 5 m far. Gives a list with its kind.
fn looking(id: &str) -> (i32, i32, i32) {
  let mut section = rule();
  section["rule"]["kind"] = json!("post");
  section["rule"]["exceptions"] = json!([]);
  section["examples"] = json!([]);
  let rule = open(&section).unwrap();
  let first = thing(id);
  assert_eq!((judge_begin(rule, first), judge_at(rule, first, 0)), (1, -1));
  let kinds = list_new();
  list_add(kinds, 0.0);
  (rule, first, kinds)
}

#[test]
fn an_empty_live_answer_still_knows_which_posts_it_read() {
  use crate::judge::{judge_live, judge_passes, judge_reads};

  row_of_posts(&[("P", 0.), ("Q", 2.)]);
  let (rule, first, kinds) = looking("P");
  judge_reads(rule, 1);
  assert_eq!(ids(near_thing(first, kinds, 3e6)), ["Q"]);
  judge_measured(rule, 2e6, -1);
  assert_eq!(judge_live(rule).unwrap(), (None, vec![0, 1]));

  // A recorded pass does contribute to the report.
  judge_passes(rule, 1);
  judge_begin(rule, first);
  judge_at(rule, first, 0);
  judge_measured(rule, 2e6, -1);
  let (said, reads) = judge_live(rule).unwrap();
  assert_eq!(reads, [0]);
  assert_eq!(said.unwrap()["passed"].as_array().unwrap().len(), 1);
  assert_eq!(judge_live(rule).unwrap(), (None, vec![]));
}

#[test]
fn live_drains_the_same_findings_and_errors_as_a_whole_run() {
  use crate::judge::{judge_gap_said, judge_live, judge_reads, judge_said};

  row_of_posts(&[("P", 0.)]);
  let (rule, first, _) = looking("P");
  judge_measured(rule, 1e6, -1);
  let expected = judge_said(rule).unwrap();
  assert_eq!(expected["findings"].as_array().unwrap().len(), 1);

  judge_reads(rule, 1);
  judge_begin(rule, first);
  judge_at(rule, first, 0);
  judge_measured(rule, 1e6, -1);
  assert_eq!(judge_live(rule).unwrap(), (Some(expected), vec![0]));

  // A count alone matters even with no findings or gaps.
  for reason in ["not_in_data", "missing_value"] {
    judge_begin(rule, first);
    judge_at(rule, first, 0);
    judge_gap_said(rule, reason, "age_group").unwrap();
    let expected = judge_said(rule).unwrap();
    judge_begin(rule, first);
    judge_at(rule, first, 0);
    judge_gap_said(rule, reason, "age_group").unwrap();
    let (said, reads) = judge_live(rule).unwrap();
    let mut actual = said.unwrap();
    actual["reads"] = json!(reads);
    assert_eq!(actual, expected);
  }

  judge_begin(rule, first);
  judge_at(rule, first, 0);
  near_thing(first, list_new(), 6e6);
  judge_measured(rule, 2e6, -1);
  assert!(judge_live(rule).is_err());
  assert_eq!(judge_live(rule).unwrap(), (None, vec![]));
}

#[test]
fn what_is_near_comes_nearest_first_and_then_by_its_id() {
  row_of_posts(&[("M", 10.0), ("b", 12.0), ("a", 8.0), ("c", 11.0), ("far", 16.0)]);
  let (_, first, kinds) = looking("M");
  assert_eq!(ids(near_thing(first, kinds, 4e6)), ["c", "a", "b"]);
  // The place lies on the post, and the post is near it.
  assert_eq!(ids(near_place(place_on(first, 0), kinds, 1.5e6)), ["M", "c"]);
  // Below zero is nothing near.
  assert_eq!(list_count(near_thing(first, kinds, -1.0)), 0);
}

#[test]
fn a_rule_that_looks_beyond_its_reach_stops() {
  for name in ["near_thing", "near_thing_drawn", "near_thing_if_covered", "near_pair"] {
    row_of_posts(&[("M", 10.0), ("far", 16.0)]);
    let (rule, first, kinds) = looking("M");
    let with = |within: f64| [f64::from(first), f64::from(kinds), within];
    // Half a micrometer is left for rounding.
    assert_ne!(call(name, &with(5e6 + 0.5)), "-1", "{name}");
    assert_eq!(near_error(), None);
    assert_eq!(call(name, &with(5e6 + 1.0)), "-1", "{name}");
    assert!(near_error().unwrap().contains("5000 mm"));
    // Whatever the module makes of it.
    judge_measured(rule, 1e9, -1);
    assert!(crate::judge::judge_said(rule).is_err(), "{name}");
  }
}

#[test]
fn a_bound_has_one_direction_and_a_reason_that_names_something_unknown() {
  let first = judging("S");
  for (direction, reason, fits) in [
    (1.0, 0.0, true),
    (-1.0, 9.0, true),
    (0.0, 0.0, false),
    (2.0, 0.0, false),
    // `not_in_data` and what a measurement said.
    (1.0, 5.0, false),
    (1.0, 6.0, false),
    (1.0, 99.0, false),
  ] {
    let rule = open(&rule()).unwrap();
    let first = first as i32;
    judge_begin(rule, first);
    judge_at(rule, first, 0);
    let given = call("rule_bound", &[direction, reason, f64::from(first)]);
    assert_eq!(given == "0", fits, "{direction}, {reason}");
    judge_measured(rule, 1e9, -1);
    assert_eq!(crate::judge::judge_said(rule).is_ok(), fits, "{direction}, {reason}");
  }
}

#[test]
fn a_reading_has_one_bound() {
  let first = judging("S") as i32;
  let rule = open(&rule()).unwrap();
  for (second, answer) in [(None, 0), (Some(1), -1), (Some(-1), -1)] {
    judge_begin(rule, first);
    judge_at(rule, first, 0);
    assert_eq!(rule_bound(1, 0, first), 0);
    if let Some(direction) = second {
      assert_eq!(rule_bound(direction, 0, first), answer);
    }
    judge_measured(rule, 1e9, -1);
    assert_eq!(crate::judge::judge_said(rule).is_ok(), second.is_none(), "{second:?}");
  }
}

#[test]
fn a_line_of_places_is_a_line_but_not_on_the_map() {
  row_of_posts(&[("A", 0.0), ("B", 3.0), ("C", 19_999.0), ("D", 20_010.0)]);
  let (rule, first, kinds) = looking("A");
  let line = line_new();
  // No thing has such a number.
  assert!(line >= 1 << 30);
  assert_eq!((kind(line), line_has_extent(line)), (-1, -1));
  let place = |id: &str| place_on(thing(id), 0);
  assert_eq!([line_add(line, place("A")), line_add(line, place("A"))], [1, 2]);
  assert_eq!((line_has_extent(line), line_length(line)), (0, 0.0));
  assert_eq!([line_add(line, place("B")), line_add(line, place("C"))], [3, 4]);
  assert_eq!((line_has_extent(line), position_count(line)), (1, 4));
  assert!((line_length(line) - 19_999e6).abs() < 1e5);
  assert_eq!(why(), -1);
  assert_eq!(line_add(line, place("D")), -1);
  assert!(why() >= 0);
  assert_eq!(line_add(first, place("B")), -1);
  assert_eq!(why(), -1);
  assert_eq!(near_thing(line, kinds, 1e6), -1);
  assert!(near_error().unwrap().contains("line"));
  judge_measured(rule, 1e9, -1);
  assert!(crate::judge::judge_said(rule).is_err());
}

#[test]
fn a_run_of_places_has_one_to_256_in_their_order() {
  row_of_posts(&[("A", 0.0)]);
  let (_, first, _) = looking("A");
  let places: Vec<i32> = (0..257).map(|_| place_on(first, 0)).collect();
  let line = line_new();
  let run = |from: usize, to: usize| line_extend(line, places[from], places[to]);
  assert_eq!([run(0, 0), run(1, 2), run(0, 255)], [1, 3, 259]);
  assert_eq!([run(2, 1), run(0, 256)], [-1, -1]);
}

#[test]
fn a_direction_and_a_turn_stay_in_their_ranges() {
  gives(&[
    ("turn_deg", &[350.0, 10.0], "20.0"),
    ("turn_deg", &[10.0, 350.0], "-20.0"),
    ("turn_deg", &[0.0, 180.0], "180.0"),
    ("turn_deg", &[180.0, 0.0], "180.0"),
    ("natural_log", &[1.0], "0.0"),
    ("natural_log", &[0.0], "-inf"),
    ("natural_log", &[-1.0], "NaN"),
  ]);
  let swing = judging("S") as i32;
  let [west, east] = [0, 1].map(|at| place_on(swing, at));
  assert!((direction_deg(west, east) - 90.0).abs() < 1e-6);
  assert!((direction_deg(east, west) - 270.0).abs() < 1e-6);
  // Two places in one have no direction, and that is known.
  assert_eq!(direction_deg(west, west), NONE);
  assert_eq!(vertex_turn_deg(swing, west), NONE);
}

#[test]
fn an_earlier_name_goes_by_its_bytes() {
  row_of_posts(&[("a", 0.0), ("B", 1.0), ("é", 2.0), ("a1", 3.0)]);
  begin(thing("a"), -1);
  let order = |one: &str, other: &str| precedes(thing(one), thing(other));
  assert_eq!([order("B", "a"), order("a", "B")], [1, 0]);
  assert_eq!([order("a", "a1"), order("a1", "é"), order("a", "a")], [1, 1, 0]);
}

#[test]
fn a_text_is_compared_by_its_bytes_and_up_to_4096_of_them() {
  let long = "x".repeat(4096);
  let texts = [
    "Swing",
    "swing",
    "ing",
    "",
    "Sw",
    "e\u{301}",
    "é",
    &long,
    &(long.clone() + "x"),
  ];
  let mut section = rule();
  section["texts"] = json!(texts);
  let rule = open(&section).unwrap();
  let number = |text: &str| -3 - texts.iter().position(|one| *one == text).unwrap() as i32;
  for (text, part, answers) in [
    ("Swing", "ing", [1, 0, 1]),
    ("Swing", "Sw", [1, 1, 0]),
    // Neither the case nor the way to write an accent is made equal.
    ("Swing", "swing", [0, 0, 0]),
    ("é", "e\u{301}", [0, 0, 0]),
    ("Swing", "", [1, 1, 1]),
    ("", "", [1, 1, 1]),
    ("", "ing", [0, 0, 0]),
    (&long, &long, [1, 1, 1]),
  ] {
    yard();
    let first = thing("S");
    judge_begin(rule, first);
    judge_at(rule, first, 0);
    let got = [text_contains, text_starts_with, text_ends_with].map(|word| word(number(text), number(part), -1));
    assert_eq!(got, answers, "{part:?} in {text:.9?}");
    assert_eq!(read_status(), 0);
  }
  yard();
  let first = thing("S");
  judge_begin(rule, first);
  judge_at(rule, first, 0);
  assert_eq!(text_contains(number(texts[8]), number("ing"), -1), -1);
  assert_eq!(read_status(), 1);
}

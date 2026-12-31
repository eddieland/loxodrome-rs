//! What a rule in Rust leaves for its host and asks of the engine, on the
//! examples in `tests/contract` that the hosts and the engine read too.

use std::mem::{offset_of, size_of};

use serde_json::Value;

use super::*;
use crate::measure::{Passed, Raw};

fn answer() -> Value {
  serde_json::from_str(include_str!("../../../tests/contract/answer.json")).unwrap()
}

#[test]
fn an_answer_lies_where_the_host_reads_it() {
  let memory = answer()["memory"].clone();
  for (name, at) in [
    ("value", VALUE),
    ("place", PLACE),
    ("shown", SHOWN),
    ("reason", REASON),
    // One after the other, as `NoVerdict` has them.
    ("about", REASON + 4),
    ("subject", REASON + 8),
    ("property", REASON + 12),
  ] {
    assert_eq!(memory[name], at, "{name}");
  }
}

#[test]
fn a_list_of_shown_places_has_the_form_that_the_host_reads() {
  let form = answer()["list of shown places"].clone();
  // An address has four bytes in a module.
  let entries = offset_of!(List, first);
  for (name, at) in [
    ("count", offset_of!(List, count)),
    ("entries", entries),
    ("bytes of an entry", size_of::<Shown>()),
    ("label", offset_of!(Shown, label)),
    ("place", offset_of!(Shown, place)),
  ] {
    assert_eq!(form[name], at, "{name}");
  }
}

#[test]
fn a_reason_has_the_number_that_the_engine_knows() {
  let reasons = answer()["reasons"].clone();
  for (reason, name) in [
    (Reason::MissingValue, "missing_value"),
    (Reason::MissingLink, "missing_link"),
    (Reason::MissingThing, "missing_thing"),
    (Reason::MissingHeight, "missing_height"),
    (Reason::TooShort, "too_short"),
    (Reason::NotInData, "not_in_data"),
    (Reason::Arithmetic, "arithmetic"),
    (Reason::CannotMeasure, "cannot_measure"),
    (Reason::Horizon, "horizon"),
  ] {
    assert_eq!(reasons[reason as usize], name);
  }
  let said = NoVerdict::as_said(7).said;
  assert_eq!(reasons[said[0] as usize], "as a measurement said");
  assert_eq!(said[2], 7);
}

#[test]
fn a_gap_says_what_its_number_stands_for() {
  let abouts = answer()["about"].clone();
  let [reason, about, subject, _] = NoVerdict::on(Reason::TooShort, crate::AnyThing::at(7)).said;
  assert_eq!((reason, subject), (4, 7));
  assert_eq!(abouts[about as usize], "a thing");
}

#[test]
fn a_word_is_asked_as_the_engine_offers_it() {
  let offered: Vec<_> = include_str!("../../../tests/contract/core-3.txt").lines().collect();
  let source = include_str!("../core.rs");
  let words = source.split_once("\"core\" {").unwrap().1.split_once('}').unwrap().0;
  let mut count = 0;
  for word in words.split(';').map(str::trim).filter(|word| word.contains("->")) {
    let (name, rest) = word.split_once('(').unwrap();
    let (takes, gives) = rest.split_once(')').unwrap();
    let takes: Vec<_> = takes
      .split(',')
      .filter_map(|one| Some(one.split_once(':')?.1.trim()))
      .collect();
    let line = format!("{name}({}) {}", takes.join(", "), gives.trim());
    // A new word gets its line there too.
    assert!(offered.contains(&line.as_str()), "{line}");
    count += 1;
  }
  assert!(count >= 60, "{count}");
}

fn stops_at_unknown<T: Passed<Raw = f64>>() -> bool {
  std::panic::catch_unwind(|| T::back(f64::UNKNOWN)).is_err()
}

#[test]
fn an_unknown_number_is_not_the_same_as_none() {
  let (unknown, none) = (<f64 as Raw>::UNKNOWN, <f64 as Raw>::NONE);
  // Each number that is none stands for a gap, whatever its bits are.
  for one in [unknown, -unknown, f64::from_bits(0x7ff0_0000_0000_0001)] {
    assert!(one.is(unknown) && !one.is(none) && !none.is(one));
  }
  assert!(none.is(none) && !0.0.is(none) && !0.0.is(unknown));
  assert!(stops_at_unknown::<Option<f64>>() && stops_at_unknown::<Option<i64>>());
  assert!(stops_at_unknown::<Option<crate::Length>>());
  assert_eq!(Option::<f64>::back(none), None);
  let (unknown, none) = (<i32 as Raw>::UNKNOWN, <i32 as Raw>::NONE);
  assert!(unknown.is(unknown) && !unknown.is(none));
}

#[test]
fn a_measurement_passes_what_nobody_knows_and_what_is_not_there() {
  assert_eq!((<i32 as Raw>::UNKNOWN, <i32 as Raw>::NONE), (-1, -2));
  assert!(<f64 as Raw>::UNKNOWN.is_nan());
  assert_eq!(<f64 as Raw>::NONE, f64::INFINITY);
  assert_eq!((true.out(), false.out(), None::<bool>.out()), (1, 0, -2));
  assert_eq!((3_i64.out(), None::<i64>.out()), (3.0, f64::INFINITY));
  // In its smallest unit.
  assert_eq!(crate::mm(2.0).out(), 2000.0);
}

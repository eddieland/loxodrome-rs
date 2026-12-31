//! Tests of what counts as a change between two runs: more than what two runs
//! of the same rule differ by.

use std::time::Duration;

use serde_json::{Value, json};

use crate::compare::with_report;
use crate::report::{middle, round};

/// A report on one rule, on a map with so many things.
fn report(ms: f64, noise: f64, things: u64) -> Value {
  json!({"map": {"things": things}, "rules": [{"id": "post.near", "version": 4, "steps": 10, "ms": ms, "noise": noise, "words": []}]})
}

/// What it says about a run that took `now` instead of `was`.
fn compared(was: (f64, f64), now: (f64, f64)) -> Value {
  let now = report(now.0, now.1, 3);
  with_report(&now, &now["rules"][0], &report(was.0, was.1, 3)).expect("the rule is in it")
}

#[test]
fn a_small_difference_between_two_runs_is_not_told() {
  for (was, now, text) in [
    (
      (10.0, 0.0),
      (11.4, 0.0),
      "no difference that can be told, as it is less than 15 %",
    ),
    ((10.0, 0.0), (11.6, 0.0), "1.2 times as slow"),
    (
      (11.4, 0.0),
      (10.0, 0.0),
      "no difference that can be told, as it is less than 15 %",
    ),
    ((11.6, 0.0), (10.0, 0.0), "1.2 times as fast"),
    ((10.0, 0.0), (250.0, 0.0), "25 times as slow"),
    // Either of them can be the unsteady one: three times its noise.
    (
      (10.0, 0.1),
      (12.9, 0.0),
      "no difference that can be told, as it is less than 30 %",
    ),
    (
      (10.0, 0.0),
      (12.9, 0.1),
      "no difference that can be told, as it is less than 30 %",
    ),
    ((10.0, 0.0), (13.1, 0.1), "1.3 times as slow"),
  ] {
    let said = compared(was, now);
    assert_eq!(said["text"], text, "{was:?} to {now:?}");
    assert_eq!(said["is_clear"], !text.starts_with("no difference"));
  }
}

#[test]
fn only_the_same_rule_on_the_same_map_is_compared() {
  let now = report(10.0, 0.0, 3);
  let rule = &now["rules"][0];
  assert!(with_report(&now, rule, &report(10.0, 0.0, 3)).is_some());
  assert!(with_report(&now, rule, &report(10.0, 0.0, 4)).is_none());
  let mut other = report(10.0, 0.0, 3);
  other["rules"][0]["id"] = json!("post.far");
  assert!(with_report(&now, rule, &other).is_none());
  let mut stopped = report(10.0, 0.0, 3);
  stopped["rules"][0]["stopped"] = json!("too many steps");
  assert!(with_report(&now, rule, &stopped).is_none());
}

#[test]
fn the_five_words_that_changed_most_are_told() {
  let with = |calls: &[(&str, u64)]| {
    let mut one = report(10.0, 0.0, 3);
    one["rules"][0]["words"] = calls
      .iter()
      .map(|(word, calls)| json!({"word": word, "calls": calls}))
      .collect();
    one
  };
  let was = with(&[
    ("a", 10),
    ("b", 10),
    ("c", 10),
    ("d", 10),
    ("e", 10),
    ("gone", 7),
    ("same", 90),
  ]);
  let now = with(&[
    ("a", 11),
    ("b", 12),
    ("c", 4),
    ("d", 14),
    ("e", 60),
    ("new", 8),
    ("same", 90),
  ]);
  let said = with_report(&now, &now["rules"][0], &was).unwrap();
  let told: Vec<_> = said["calls"]
    .as_array()
    .unwrap()
    .iter()
    .map(|one| (&one["word"], &one["was"], &one["now"]))
    .collect();
  let wanted = [
    ("e", 10, 60),
    ("new", 0, 8),
    ("gone", 7, 0),
    ("c", 10, 4),
    ("d", 10, 14),
  ];
  let wanted = wanted.map(|(word, was, now)| (json!(word), json!(was), json!(now)));
  assert_eq!(
    told,
    wanted
      .iter()
      .map(|(word, was, now)| (word, was, now))
      .collect::<Vec<_>>()
  );
}

#[test]
fn the_noise_leaves_out_the_run_that_is_furthest_off() {
  let runs = |all: &[u64]| middle(&all.iter().map(|&ms| Duration::from_millis(ms)).collect::<Vec<_>>());
  assert_eq!(runs(&[]), (0.0, 0.0));
  assert_eq!(runs(&[10]), (10.0, 0.0));
  assert_eq!(runs(&[90, 10, 11, 10, 9]), (10.0, 0.2));
  assert_eq!(runs(&[10, 1, 11, 12]), (11.0, 2.0 / 11.0));
}

#[test]
fn a_time_is_told_to_four_digits() {
  for (value, told) in [
    (1234.56, 1235.0),
    (0.000_123_456, 0.000_123_5),
    (12.0, 12.0),
    (0.0, 0.0),
    (f64::NAN, 0.0),
  ] {
    assert_eq!(round(value), told, "{value}");
  }
}

//! Tests of what makes a rule slow, and which reason is told.

use std::time::Duration;

use serde_json::{Value, json};

use crate::growth::growth;
use crate::hints::hints;
use crate::look::{Asked, Judged};
use crate::measure::Thing;

/// A thing that takes `us` and has read so many positions and things.
fn thing(us: u64, positions: u64, things: u32) -> Thing {
  let (judged, words, again) = (Judged::default(), vec![], vec![]);
  Thing {
    ids: vec!["A".into()],
    at: None,
    map: 0,
    time: Duration::from_micros(us),
    is_nothing: false,
    size: 0,
    asked: Asked {
      judged,
      words,
      again,
      things,
      positions,
      gone_through: 0,
    },
  }
}

#[test]
fn a_growth_goes_by_positions_unless_another_count_explains_it_clearly_better() {
  let with = |positions: fn(u32) -> u64| {
    let all: Vec<_> = (1..200)
      .map(|n| thing(u64::from(10 * n * n), positions(n), n))
      .collect();
    growth(&all)["with"].clone()
  };
  assert_eq!(with(|n| u64::from(3 * n)), "positions read");
  assert_eq!(with(|n| u64::from(1 + n * 37 % 200)), "things read");
}

#[test]
fn one_thing_is_told_when_many_others_take_far_less() {
  let told = |count: u32, us: f64| {
    let worst = json!([{"ids": ["BIG"], "us": us, "share": 0.5, "positions_read": 8000}]);
    let rule =
      json!({"each": {"count": count, "us": {"half": 5.0}, "half_has": {"positions_read": 20}, "worst": worst}});
    hints(&rule).iter().any(|hint: &Value| hint["what"] == "one thing")
  };
  assert!(told(10, 101.0));
  assert!(!told(9, 101.0));
  assert!(!told(10, 100.0));
}

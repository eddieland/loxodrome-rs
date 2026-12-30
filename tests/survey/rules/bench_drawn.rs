//! Count other surveyed benches within a metre.
use loxodrome_rules::{AtMost, Example, Judged, Rule, example, is_drawn, measured, meters, near_drawn, nothing};

use crate::kinds::Bench;

pub const RULE: Rule<i64> = Rule::new("bench.drawn", 1, AtMost("max_nearby")).reach(meters(1.));

pub fn judge(bench: Bench) -> Judged<i64> {
  if !is_drawn(bench) {
    return nothing();
  }
  Ok(measured(near_drawn::<Bench>(bench, meters(1.))?.len() as i64))
}

pub fn examples() -> Vec<Example> {
  let a = || Bench::draw("A", &[(0., 0.)]);
  let c = || Bench::draw("C", &[]);
  vec![
    example("One surveyed", [a(), c()]),
    example("Two close", [a(), Bench::draw("B", &[(0.5, 0.)]), c()])
      .fails("A", 1_i64, (0., 0.))
      .fails("B", 1_i64, (0.5, 0.)),
  ]
}

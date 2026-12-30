//! Keep the pace down from the first kerb.

use loxodrome_rules::{AtMost, Example, Judged, Line, Rule, example, measured};

use crate::kinds::{Kerb, Walk};

pub const RULE: Rule<i64> = Rule::new("walk.pace", 1, AtMost("max_pace"));

pub fn judge(walk: Walk) -> Judged<i64> {
  Ok(measured(walk.pace()?).at(walk.kerb()?[0].start()))
}

pub fn examples() -> Vec<Example> {
  let edge = || Kerb::draw("K", &[(2., 0.), (3., 0.)]);
  let walk = |pace| Walk::draw("W", &[(0., 0.), (1., 0.)]).with(Walk::PACE, pace);
  vec![
    example("At the limit", [walk(100).with(Walk::KERB, ["K"]), edge()]),
    example("Too fast", [walk(101).with(Walk::KERB, ["K"]), edge()]).fails("W", 101, (2., 0.)),
    example("No kerb", [Walk::draw("A/B", &[(0., 0.), (1., 0.)]).with(Walk::PACE, 100).with(Walk::KERB, [])]).no_verdict("A%2FB", "schema"),
    example("No list", [walk(100)]).no_verdict("W", "schema"),
    example("Missing row", [walk(100).with(Walk::KERB, ["K"])]).no_verdict("W", "schema"),
  ]
}

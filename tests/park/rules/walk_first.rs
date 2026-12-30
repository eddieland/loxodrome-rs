//! The first walk beside this one, in id order, keeps a slow pace.

use loxodrome_rules::{AtMost, Example, Judged, Rule, example, in_order, measured, nothing};

use crate::kinds::{Kerb, Walk};

pub const RULE: Rule<i64> = Rule::new("walk.first", 1, AtMost("max_paces"));

pub fn judge(walk: Walk) -> Judged<i64> {
  let side = in_order(&walk.beside()?);
  let Some(first) = side.first() else { return nothing() };
  Ok(measured(first.pace()?))
}

pub fn examples() -> Vec<Example> {
  let edge = || Kerb::draw("K", &[(0., 3.), (1., 3.)]);
  let a = || Walk::draw("A", &[(0., 0.), (1., 0.)]).with(Walk::KERB, ["K"]);
  let pair = |b: i64, c: i64| {
    [
      edge(),
      a().with(Walk::BESIDE, ["C", "B"]),
      Walk::draw("C", &[(0., 2.), (1., 2.)])
        .with(Walk::KERB, ["K"])
        .with(Walk::PACE, c)
        .with(Walk::BESIDE, []),
      Walk::draw("B", &[(0., 1.), (1., 1.)])
        .with(Walk::KERB, ["K"])
        .with(Walk::PACE, b)
        .with(Walk::BESIDE, []),
    ]
  };
  vec![
    example("B is first by id", pair(3, 9)),
    example("Swap the paces", pair(9, 3)).fails("A", 9, (0., 0.)),
    example("At the limit", pair(5, 9)),
    example("One over", pair(6, 3)).fails("A", 6, (0., 0.)),
    example("Unknown list", [edge(), a()]).no_verdict("A", "missing_link"),
  ]
}

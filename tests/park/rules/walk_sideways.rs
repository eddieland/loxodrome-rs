//! Count the walks reachable sideways from this one, through any number of neighbours.

use loxodrome_rules::{AtMost, Example, Judged, Rule, example, measured, reachable};

use crate::kinds::{Kerb, Walk};

pub const RULE: Rule<i64> = Rule::new("walk.sideways", 1, AtMost("max_others"));

pub fn judge(walk: Walk) -> Judged<i64> {
  let others = reachable(walk, |w| {
    let mut next = w.beside()?;
    next.extend(w.left()?.right_of()?);
    next.extend(w.right()?.left_of()?);
    Ok(next)
  })?;
  Ok(measured(others.len() as i64))
}

pub fn examples() -> Vec<Example> {
  let route = |a| {
    let side = |id, y, left: &str, right: &str| {
      Walk::draw(id, &[(0., y), (1., y)])
        .with(Walk::LEFT, left)
        .with(Walk::RIGHT, right)
        .with(Walk::KERB, [left, right])
    };
    let kerb = |id, y| Kerb::draw(id, &[(0., y), (1., y)]);
    [
      a,
      side("B", 1., "K", "R").with(Walk::BESIDE, []),
      side("C", 2., "L", "K").with(Walk::BESIDE, []),
      side("D", 3., "L", "R").with(Walk::BESIDE, []),
      kerb("K", 1.5),
      kerb("L", 4.),
      kerb("R", -1.),
    ]
  };
  let a = || {
    Walk::draw("A", &[(0., 0.), (1., 0.)])
      .with(Walk::LEFT, "L")
      .with(Walk::RIGHT, "R")
      .with(Walk::KERB, ["L", "R"])
  };
  vec![
    example(
      "Self and repeats, then across K",
      route(a().with(Walk::BESIDE, ["A", "B", "B"])),
    ),
    example("Connected through B", route(a().with(Walk::BESIDE, ["D", "B"]))).fails("A", 3, (0., 0.)),
    example("Across K the other way", route(a().with(Walk::BESIDE, ["D", "C"]))).fails("A", 3, (0., 0.)),
  ]
}

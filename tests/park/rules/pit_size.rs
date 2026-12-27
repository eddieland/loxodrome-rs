//! A pit has room, seen from above.

use loxodrome_rules::{AtLeast, Example, Judged, Rule, checked_round, example, measured};

use crate::kinds::Pit;

pub const RULE: Rule<i64> = Rule::new(
  "pit.size",
  1,
  // 1 square meter is 100 square decimeters. A corner lies on 0.1 mm, so
  // smaller units would count that.
  AtLeast("min_size_dm2"),
);

pub fn judge(pit: Pit) -> Judged<i64> {
  Ok(measured(checked_round(pit.geometry().square_meters() * 100.0, pit)?))
}

pub fn examples() -> Vec<Example> {
  // 2 m wide.
  let pit = |north: f64| Pit::draw("P", &[(0.0, 0.0), (2.0, 0.0), (2.0, north), (0.0, north)]);
  let origin = (0.0, 0.0);
  vec![
    example("4 square meters", [pit(2.0)]),
    example("Two square decimeters less", [pit(1.99)]).fails("P", 398, origin),
    example(
      "Half of a square",
      [Pit::draw("P", &[(0.0, 0.0), (2.0, 0.0), (0.0, 2.0)])],
    )
    .fails("P", 200, origin),
  ]
}

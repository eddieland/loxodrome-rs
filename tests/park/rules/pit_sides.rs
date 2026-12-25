//! No side of a pit is too long, from one corner to the next.

use loxodrome_rules::{Area, AtMost, Example, Judged, Length, Rule, example, measured, mm};

use crate::kinds::Pit;

pub const RULE: Rule<Length> = Rule::new("pit.sides", 1, AtMost("max_side_mm"));

pub fn judge(pit: Pit) -> Judged<Length> {
  let corners: Vec<_> = pit.places().collect();
  // The last corner is joined to the first.
  let mut before = corners[corners.len() - 1];
  let (mut longest, mut begin) = (mm(0.0), before);
  for corner in corners {
    let side = before.distance_to(corner);
    if side > longest {
      (longest, begin) = (side, before);
    }
    before = corner;
  }
  Ok(measured(longest).at(begin))
}

pub fn examples() -> Vec<Example> {
  vec![
    example(
      "3 m, back to the first corner",
      [Pit::draw("P", &[(0.0, 0.0), (2.0, 0.0), (2.0, 3.0), (0.0, 3.0)])],
    ),
    example(
      "1 mm more, only from the last corner to the first",
      [Pit::draw("P", &[(0.0, 0.0), (2.0, 1.0), (0.0, 3.001)])],
    )
    .fails("P", mm(3001.0), (0.0, 3.001)),
    example(
      "1 mm more on the way",
      [Pit::draw("P", &[(0.0, 0.0), (3.001, 0.0), (1.0, 2.0)])],
    )
    .fails("P", mm(3001.0), (0.0, 0.0)),
  ]
}

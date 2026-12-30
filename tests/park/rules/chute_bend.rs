//! How sharply does the chute turn at its sharpest corner?

use loxodrome_rules::{AtMost, Example, Judged, Line, Rule, example, measured};

use crate::kinds::{Angle, Chute, turns};

pub const RULE: Rule<Angle> = Rule::new("chute.bend", 1, AtMost("max_bend_deg"));

pub fn judge(chute: Chute) -> Judged<Angle> {
  let mut worst = Angle::new(0., "deg");
  let mut at = chute.start();
  for (corner, turn) in turns(chute)? {
    if turn.abs() > worst {
      (worst, at) = (turn.abs(), corner);
    }
  }
  Ok(measured(worst).at(at))
}

pub fn examples() -> Vec<Example> {
  vec![
    example("One piece", [Chute::draw("C", &[(0., 0.), (10., 0.)])]),
    example("Just under", [Chute::draw("C", &[(0., 0.), (10., 0.), (10.05, 10.)])]),
    example(
      "Just over to the left",
      [Chute::draw("C", &[(0., 0.), (10., 0.), (10., 0.), (9.95, 10.)])],
    )
    .fails("C", Angle::new(90.286, "deg"), (10., 0.))
    .within(Angle::new(5., "mdeg")),
    example(
      "Back at the second corner",
      [Chute::draw("C", &[(0., 0.), (10., 0.), (14., -3.), (10., 0.)])],
    )
    .fails("C", Angle::new(180., "deg"), (14., -3.)),
  ]
}

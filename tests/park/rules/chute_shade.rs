//! A chute does not head south, as a whole or at its end. Measured from north, to either side.

use loxodrome_rules::{AtMost, Drawn, Example, Judged, Line, Rule, example, measured, nothing};

use crate::kinds::{Angle, Chute, angle_between, direction_deg, line_direction_deg};

pub const RULE: Rule<Angle> = Rule::new(
  "chute.shade",
  1,
  AtMost("max_turn_deg"),
);

pub fn judge(chute: Chute) -> Judged<Angle> {
  let Some(whole) = direction_deg(chute.start(), chute.end())? else {
    return nothing();
  };
  let at_end = line_direction_deg(chute, chute.end())?;
  let turn = angle_between(0.0, whole)?.max(angle_between(0.0, at_end)?);
  // Keep this rule's original rounding to whole millidegrees.
  Ok(measured(Angle::new(turn.count("mdeg").round(), "mdeg")).at(chute.end()))
}

pub fn examples() -> Vec<Example> {
  let chute = |at: &[(f64, f64)]| -> Drawn { Chute::draw("C", at) };
  vec![
    example("To the north", [chute(&[(0.0, 0.0), (0.0, 5.0)])]).north_up(),
    example("To the west", [chute(&[(0.0, 0.0), (-5.0, 0.0)])]).north_up(),
    example("To the south", [chute(&[(0.0, 0.0), (0.0, -5.0)])])
      .fails("C", Angle::new(180.0, "deg"), (0.0, -5.0))
      .north_up(),
    example("To the south and west", [chute(&[(0.0, 0.0), (-5.0, -5.0)])])
      .fails("C", Angle::new(135.0, "deg"), (-5.0, -5.0))
      .north_up(),
    example("Only its end turns south", [chute(&[(0.0, 0.0), (0.0, 9.0), (3.0, 9.0), (3.0, 6.0)])])
      .fails("C", Angle::new(180.0, "deg"), (3.0, 6.0))
      .north_up(),
    example("It ends where it starts", [chute(&[(0.0, 0.0), (3.0, 0.0), (3.0, 3.0), (0.0, 0.0)])]).north_up(),
  ]
}

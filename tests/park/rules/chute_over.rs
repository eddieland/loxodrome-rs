//! Limit the fall over exactly five meters.

use loxodrome_rules::{AtMost, Example, Judged, Length, Rule, example, heights, measured, meters, mm};

use crate::kinds::Chute;

pub const RULE: Rule<Length> = Rule::new("chute.over", 1, AtMost("max_fall_mm")).shows(&["to"]);

pub fn judge(chute: Chute) -> Judged<Length> {
  let fall = heights(chute)?.change_over(meters(5.))?.min()?;
  Ok(measured((mm(0.) - fall.value).max(mm(0.))).at(fall.at).show("to", fall.beside))
}

pub fn examples() -> Vec<Example> {
  vec![
    example(
      "First window ending at the foot",
      [Chute::draw("C", &[(0., 0.), (3., 0.), (7., 0.), (10., 0.)]).heights(&[mm(800.), mm(800.), mm(0.), mm(0.)])],
    )
    .fails("C", mm(800.), (2., 0.))
    .showing("to", (7., 0.)),
    example(
      "Uphill",
      [Chute::draw("C", &[(0., 0.), (6., 0.)]).heights(&[mm(0.), mm(800.)])],
    ),
    example("Short", [Chute::draw("C", &[(0., 0.), (4., 0.)])]).no_verdict("C", "too_short"),
    example("Missing height", [Chute::draw("C", &[(0., 0.), (6., 0.)])]).no_verdict("C", "missing_height"),
  ]
}

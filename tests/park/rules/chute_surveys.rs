//! Mark each crossing over a frame where a survey is needed.

use loxodrome_rules::{AtMost, Example, Judged, Rule, example, measured, meters, mm, near, nothing};

use crate::kinds::{Chute, Frame, Slide, crossings};

pub const RULE: Rule<i64> = Rule::new("chute.surveys", 1, AtMost("max_missing")).reach(meters(1.));

pub fn judge(chute: Chute) -> Judged<i64> {
  for frame in near::<Frame>(chute, meters(1.))? {
    for at in crossings(chute, frame)? {
      RULE.emit_at(frame, at, || {
        Ok(measured(i64::from(!chute.geometry().knows_height(at))).at(at))
      });
    }
  }
  nothing()
}

pub fn examples() -> Vec<Example> {
  let bend = || Slide::draw("S", &[(1., -1.), (1., 0.), (1., 1.), (3., 1.), (3., 0.), (3., -1.)]);
  vec![
    example(
      "Two surveys needed",
      [Chute::draw("C", &[(0., 0.), (1., 0.), (3., 0.), (4., 0.)]), bend()],
    )
    .fails("C@S#1", 1, (1., 0.))
    .fails("C@S#2", 1, (3., 0.)),
    example(
      "Even zero is known",
      [Chute::draw("C", &[(0., 0.), (4., 0.)]).heights(&[mm(0.); 2]), bend()],
    ),
  ]
}

//! Check exit height only on long park slides.
use loxodrome_rules::{AtMost, Example, Json, Judged, Rule, example, measured, nothing};

use crate::kinds::Chute;

pub const RULE: Rule<i64> = Rule::new("chute.exit", 1, AtMost("max_exit_um"));

pub fn judge(chute: Chute) -> Judged<i64> {
  let run = chute.descent();
  if run.length().count("m") > 10.0 {
    return Ok(measured(run.end().height_um()));
  }
  nothing()
}

pub fn examples() -> Vec<Example> {
  let slide =
    |id, x: i32| Chute::draw(id, &[]).with(Chute::DESCENT, Json::from(vec![vec![0, 0, 1500], vec![x, 0, 300]]));
  vec![
    example("Short slide", [slide("A", 2)]),
    example("Long slide", [slide("B", 12)]).fails("B", 300000_i64, (0.0, 0.0)),
  ]
}

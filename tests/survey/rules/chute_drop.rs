//! Limit the vertical drop from the slide platform to the exit.
use loxodrome_rules::{AtMost, Example, Json, Judged, Rule, example, measured};

use crate::kinds::Chute;

pub const RULE: Rule<i64> = Rule::new("chute.drop", 1, AtMost("max_drop_um"));

pub fn judge(chute: Chute) -> Judged<i64> {
  let descent = chute.descent();
  Ok(measured(descent.start().height_um() - descent.end().height_um()).at(descent.end()))
}

pub fn examples() -> Vec<Example> {
  let slide = |id, h: i32| Chute::draw(id, &[]).with(Chute::DESCENT, Json::from(vec![vec![0, 0, h], vec![3, 1, 70]]));
  vec![
    example("At the limit", [slide("A", 1320)]),
    example("One mm over", [slide("B", 1321)]).fails("B", 1251000_i64, (3.0, 1.0)),
  ]
}

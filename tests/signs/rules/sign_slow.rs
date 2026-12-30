//! Mark signs that say SLOW.

use loxodrome_rules::{AtMost, Example, Judged, Point, Rule, example, measured};

use crate::kinds::Sign;

pub const RULE: Rule<i64> = Rule::new("sign.slow", 1, AtMost("maximum"));

pub fn judge(sign: Sign) -> Judged<i64> {
  let count = i64::from(sign.words()?.contains("SLOW"));
  Ok(measured(count).at(sign.place()))
}

pub fn examples() -> Vec<Example> {
  let sign = || Sign::draw("A", &[(0.0, 0.0)]);
  vec![
    example("In the middle", [sign().with(Sign::WORDS, "GO SLOW HERE")]).fails("A", 1, (0.0, 0.0)),
    example("Lower case", [sign().with(Sign::WORDS, "slow")]),
    example("Blank", [sign().with(Sign::WORDS, "")]),
    example("Unread", [sign()]).no_verdict("A", "missing_value"),
  ]
}

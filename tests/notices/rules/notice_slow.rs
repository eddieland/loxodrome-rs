//! Mark notice boards that say SLOW.

use loxodrome_rules::{AtMost, Example, Judged, Point, Rule, example, measured};

use crate::kinds::Notice;

pub const RULE: Rule<i64> = Rule::new("notice.slow", 1, AtMost("maximum"));

pub fn judge(notice: Notice) -> Judged<i64> {
  let count = i64::from(notice.words()?.contains("SLOW"));
  Ok(measured(count).at(notice.place()))
}

pub fn examples() -> Vec<Example> {
  let notice = || Notice::draw("A", &[(0.0, 0.0)]);
  vec![
    example("In the middle", [notice().with(Notice::WORDS, "GO SLOW HERE")]).fails("A", 1, (0.0, 0.0)),
    example("Lower case", [notice().with(Notice::WORDS, "slow")]),
    example("Blank", [notice().with(Notice::WORDS, "")]),
    example("Unread", [notice()]).no_verdict("A", "missing_value"),
  ]
}

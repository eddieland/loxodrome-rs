//! Score a match with 1 anywhere, 2 more at the start and 4 more at the end.

use loxodrome_rules::{AtMost, Example, Judged, Point, Rule, example, measured};

use crate::kinds::Notice;

pub const RULE: Rule<i64> = Rule::new("notice.match", 1, AtMost("maximum"));

pub fn judge(notice: Notice) -> Judged<i64> {
  let text = notice.words()?;
  let Some(part) = notice.part()? else {
    return Ok(measured(0).at(notice.place()));
  };
  let count =
    i64::from(text.contains(part)) + 2 * i64::from(text.starts_with(part)) + 4 * i64::from(text.ends_with(part));
  Ok(measured(count).at(notice.place()))
}

pub fn examples() -> Vec<Example> {
  let notice = || Notice::draw("A", &[(0.0, 0.0)]);
  vec![
    example(
      "At both ends",
      [notice().with(Notice::WORDS, "é🦆é").with(Notice::PART, "é".to_owned())],
    )
    .fails("A", 7, (0.0, 0.0)),
    example(
      "In the middle",
      [notice().with(Notice::WORDS, "a🦆b").with(Notice::PART, "🦆".to_owned())],
    )
    .fails("A", 1, (0.0, 0.0)),
    example(
      "Different spelling",
      [notice().with(Notice::WORDS, "é").with(Notice::PART, "é".to_owned())],
    ),
    example(
      "Empty phrase",
      [notice().with(Notice::WORDS, "").with(Notice::PART, "".to_owned())],
    )
    .fails("A", 7, (0.0, 0.0)),
    example(
      "Explicitly none",
      [notice().with(Notice::WORDS, "STOP").with(Notice::PART, None)],
    ),
    example("No phrase", [notice().with(Notice::WORDS, "STOP")]).no_verdict("A", "missing_value"),
  ]
}

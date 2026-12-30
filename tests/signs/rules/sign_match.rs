//! Score a match with 1 anywhere, 2 more at the start and 4 more at the end.

use loxodrome_rules::{AtMost, Example, Judged, Point, Rule, example, measured};

use crate::kinds::Sign;

pub const RULE: Rule<i64> = Rule::new("sign.match", 1, AtMost("maximum"));

pub fn judge(sign: Sign) -> Judged<i64> {
  let text = sign.words()?;
  let Some(part) = sign.part()? else {
    return Ok(measured(0).at(sign.place()));
  };
  let count =
    i64::from(text.contains(part)) + 2 * i64::from(text.starts_with(part)) + 4 * i64::from(text.ends_with(part));
  Ok(measured(count).at(sign.place()))
}

pub fn examples() -> Vec<Example> {
  let sign = || Sign::draw("A", &[(0.0, 0.0)]);
  vec![
    example(
      "At both ends",
      [sign().with(Sign::WORDS, "é🦆é").with(Sign::PART, "é".to_owned())],
    )
    .fails("A", 7, (0.0, 0.0)),
    example(
      "In the middle",
      [sign().with(Sign::WORDS, "a🦆b").with(Sign::PART, "🦆".to_owned())],
    )
    .fails("A", 1, (0.0, 0.0)),
    example(
      "Different spelling",
      [sign().with(Sign::WORDS, "é").with(Sign::PART, "é".to_owned())],
    ),
    example(
      "Empty phrase",
      [sign().with(Sign::WORDS, "").with(Sign::PART, "".to_owned())],
    )
    .fails("A", 7, (0.0, 0.0)),
    example(
      "Explicitly none",
      [sign().with(Sign::WORDS, "STOP").with(Sign::PART, None)],
    ),
    example("No phrase", [sign().with(Sign::WORDS, "STOP")]).no_verdict("A", "missing_value"),
  ]
}

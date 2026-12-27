//! Check the average fall of a chute. A wet surface needs a separate survey.

use loxodrome_rules::{AtMost, Example, Judged, Line, NoVerdict, Reason, Rule, checked_round, divide, example, measured, mm};

use crate::kinds::Chute;

pub const RULE: Rule<i64> = Rule::new("chute.grade", 1, AtMost("max_fall_mm_for_each_m"));

pub fn judge(chute: Chute) -> Judged<i64> {
  if chute.is_wet()? {
    return Err(NoVerdict::on(Reason::CannotMeasure, chute));
  }
  let fall = chute.geometry().height_at(chute.start())? - chute.geometry().height_at(chute.end())?;
  let grade = divide(fall.count("mm"), chute.length().count("m"), chute)?;
  Ok(measured(checked_round(grade, chute)?))
}

pub fn examples() -> Vec<Example> {
  let chute = |id, run| Chute::draw(id, &[(0.0, 0.0), (run, 0.0)]);
  let dry = |id, run, fall| chute(id, run).with(Chute::IS_WET, false).heights(&[mm(fall), mm(0.0)]);
  vec![
    example(
      "A vertical drop and a wet chute do not hide a steep one",
      [dry("A", 0.0, 500.0), chute("B", 1.0).with(Chute::IS_WET, true), dry("C", 1.0, 501.0)],
    )
    .no_verdict("A", "schema")
    .no_verdict("B", "cannot_measure")
    .fails("C", 501, (0.0, 0.0)),
    example("At the limit", [dry("D", 1.0, 500.0)]),
    example("No survey", [chute("E", 1.0)]).no_verdict("E", "missing_value"),
  ]
}

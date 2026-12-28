//! Both ends of a ride must be low enough.

use loxodrome_rules::{AtMost, Drawn, Example, Judged, Length, Line, Rule, example, input, measured, mm, nothing};

use crate::kinds::Chute;

pub const RULE: Rule<Length> = Rule::new("chute.run", 1, AtMost("max_start_mm"))
  .numbers(&[input::<Length>("min_run_mm"), AtMost::<Length>("max_end_mm").number()]);

pub fn judge(chute: Chute) -> Judged<Length> {
  if mm(chute.geometry().length().count("mm").round()) < RULE.setting::<Length>("min_run_mm") {
    return nothing();
  }
  RULE.also("max_end_mm", chute.geometry().height_at(chute.end())?);
  Ok(measured(chute.geometry().height_at(chute.start())?))
}

pub fn examples() -> Vec<Example> {
  let ride = |start: i32, end: i32| {
    Chute::draw("C", &[(0.0, 0.0), (2.0, 0.0)]).heights(&[mm(start.into()), mm(end.into())])
  };
  let alone = |start, end| -> Drawn { ride(start, end).with(Chute::STAFFED, false).with(Chute::HAS_RAIL, false) };
  let at = (0.0, 0.0);
  vec![
    example("At both limits", [alone(2000, 300)]),
    example("High platform", [alone(2001, 300)]).fails("C", mm(2001.0), at).breaking("max_start_mm"),
    example("High exit", [alone(1900, 301)]).fails("C", mm(301.0), at).breaking("max_end_mm"),
    example("Both high", [alone(2001, 301)]).fails("C", mm(2001.0), at).breaking("max_start_mm"),
    example("Staff", [ride(1800, 450).with(Chute::STAFFED, true)]),
    example("Rail", [ride(1800, 450).with(Chute::HAS_RAIL, true)]),
    example("Either might help", [ride(1800, 301)]).no_verdict("C", "missing_value"),
    example("Too high either way", [ride(1800, 451)]).fails("C", mm(451.0), at).breaking("max_end_mm"),
    example("Short step", [Chute::draw("C", &[(0.0, 0.0), (0.999, 0.0)])]),
    example("Just long enough", [Chute::draw("C", &[(0.0, 0.0), (1.0, 0.0)])]).no_verdict("C", "missing_height"),
  ]
}

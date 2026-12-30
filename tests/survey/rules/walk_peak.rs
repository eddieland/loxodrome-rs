//! Use the separate peak survey until the walk is drawn.
use loxodrome_rules::{AtMost, Example, Judged, Length, Rule, example, heights, is_drawn, measured, mm};

use crate::kinds::Walk;

pub const RULE: Rule<Length> = Rule::new("walk.peak", 1, AtMost("max_peak_mm"));

pub fn judge(walk: Walk) -> Judged<Length> {
  if !is_drawn(walk) {
    return Ok(measured(walk.recorded_peak()?));
  }
  let peak = heights(walk)?.max()?;
  Ok(measured(peak.value).at(peak.at))
}

pub fn examples() -> Vec<Example> {
  let plan = || Walk::draw("W", &[(0., 0.), (2., 0.)]);
  vec![
    example(
      "Separate survey",
      [Walk::draw("W", &[]).with(Walk::RECORDED_PEAK, mm(900.))],
    ),
    example(
      "Missing pin",
      [Walk::draw("W", &[]).with(Walk::RECORDED_PEAK, mm(901.))],
    )
    .no_verdict("W", "missing_value"),
    example("High end", [plan().heights(&[mm(0.), mm(901.)])]).fails("W", mm(901.), (2., 0.)),
    example("Plan only", [plan()]).no_verdict("W", "missing_height"),
  ]
}

//! Limit the largest rise of at least 100 mm over at most five meters.

use loxodrome_rules::{AtMost, Example, Judged, Length, Rule, example, heights, measured, meters, mm, nothing};

use crate::kinds::Chute;

pub const RULE: Rule<Length> = Rule::new("chute.rises", 1, AtMost("max_rise_mm")).shows(&["to"]);

pub fn judge(chute: Chute) -> Judged<Length> {
  let mut most = mm(0.);
  let mut answer = nothing();
  for rise in heights(chute)?.swings(mm(100.))? {
    if rise.change > most && rise.length <= meters(5.) {
      most = rise.change;
      answer = Ok(measured(most).at(rise.start.at).show("to", rise.end.at));
    }
  }
  answer
}

pub fn examples() -> Vec<Example> {
  let levels = [200., 0., 0., 80., 60., 200., 200., 100.].map(mm);
  let places: Vec<_> = (0..8).map(|i| (f64::from(i), 0.)).collect();
  vec![
    example(
      "Leave the low late and reach the high early",
      [Chute::draw("C", &places).heights(&levels)],
    )
    .fails("C", mm(200.), (2., 0.))
    .showing("to", (5., 0.)),
    example(
      "Long climb",
      [Chute::draw("C", &[(0., 0.), (6., 0.)]).heights(&[mm(0.), mm(500.)])],
    ),
    example("Missing height", [Chute::draw("C", &[(0., 0.), (2., 0.)])]).no_verdict("C", "missing_height"),
  ]
}

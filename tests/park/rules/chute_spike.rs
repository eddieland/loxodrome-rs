//! Check the chute survey for a wrong height, either a bump or a hollow.

use loxodrome_rules::{AtMost, Example, Judged, Length, Rule, example, heights, measured, mm};

use crate::kinds::Chute;

pub const RULE: Rule<Length> = Rule::new("chute.spike", 1, AtMost("max_deviation_mm"));

pub fn judge(chute: Chute) -> Judged<Length> {
  let second = heights(chute)?.change_over(mm(200.))?.change_over(mm(200.))?;
  let bump = second.min()?;
  let hollow = second.max()?;
  if hollow.value > mm(0.) - bump.value {
    return Ok(measured(hollow.value * 0.5).at(hollow.beside));
  }
  Ok(measured(bump.value * -0.5).at(bump.beside))
}

pub fn examples() -> Vec<Example> {
  let survey = |middle| {
    [
      Chute::draw("C", &[(0., 0.), (0.3, 0.), (0.4, 0.), (0.5, 0.), (0.8, 0.)]).heights(&[
        mm(100.),
        mm(100.),
        mm(middle),
        mm(100.),
        mm(100.),
      ]),
    ]
  };
  vec![
    example("Bump", survey(120.)).fails("C", mm(20.), (0.4, 0.)),
    example("Hollow", survey(80.)).fails("C", mm(20.), (0.4, 0.)),
    example("At the limit", survey(115.)),
    example("Just above", survey(116.)).fails("C", mm(16.), (0.4, 0.)),
    example(
      "Even slope",
      [Chute::draw("C", &[(0., 0.), (0.8, 0.)]).heights(&[mm(160.), mm(0.)])],
    ),
    example(
      "Bend",
      [Chute::draw("C", &[(0., 0.), (0.4, 0.), (0.8, 0.)]).heights(&[mm(120.), mm(80.), mm(0.)])],
    ),
    example(
      "Step",
      [Chute::draw("C", &[(0., 0.), (0.3, 0.), (0.4, 0.), (0.55, 0.)]).heights(&[mm(100.), mm(100.), mm(0.), mm(0.)])],
    )
    .fails("C", mm(50.), (0.2, 0.)),
    example("Missing height", [Chute::draw("C", &[(0., 0.), (0.8, 0.)])]).no_verdict("C", "missing_height"),
    example(
      "Short",
      [Chute::draw("C", &[(0., 0.), (0.3, 0.)]).heights(&[mm(100.), mm(100.)])],
    )
    .no_verdict("C", "too_short"),
  ]
}

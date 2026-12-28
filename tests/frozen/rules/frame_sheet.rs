//! Require at least one page in the installation sheet.

use loxodrome_rules::{Above, Example, Judged, Rule, example, measured};

use crate::kinds::{Frame, Slide};

pub const RULE: Rule<i64> = Rule::new("frame.sheet", 1, Above("blank_at"));

pub fn judge(frame: Frame) -> Judged<i64> {
  Ok(measured(frame.pages()?))
}

pub fn examples() -> Vec<Example> {
  let slide = || Slide::draw("S", &[(0., 0.), (1., 0.)]);
  vec![
    example("Missing count", [slide()]).no_verdict("S", "missing_value"),
    example("Blank sheet", [slide().with(Frame::PAGES, 0_i64)]).fails("S", 0, (0., 0.)),
    example("One page", [slide().with(Frame::PAGES, 1_i64)]),
  ]
}

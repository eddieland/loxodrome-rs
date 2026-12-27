//! Check each installation sheet for a post entry.

use loxodrome_rules::{AtLeast, Example, Judged, NoVerdict, Reason, Rule, Thing, example, measured};

use crate::kinds::{Frame, Slide};

pub const RULE: Rule<i64> = Rule::new("frame.sheet", 1, AtLeast("min_posts"));

pub fn judge(frame: Frame) -> Judged<i64> {
  if !frame.knows(Frame::POSTS) {
    return Err(NoVerdict::on(Reason::MissingLink, frame));
  }
  Ok(measured(frame.written(Frame::POSTS)?))
}

pub fn examples() -> Vec<Example> {
  let slide = || Slide::draw("S", &[(0., 0.), (1., 0.)]);
  vec![
    example("Missing sheet", [slide()]).no_verdict("S", "missing_link"),
    example("Blank sheet", [slide().with(Frame::POSTS, [])]).fails("S", 0, (0., 0.)),
    example("One entry without its post", [slide().with(Frame::POSTS, ["P"])]),
  ]
}

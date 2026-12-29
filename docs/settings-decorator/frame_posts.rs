//! Count every post entry on the installation sheet.

use loxodrome_rules::{AtMost, Example, Judged, Rule, Thing, example, measured};

use crate::kinds::{Frame, Post, Slide};

pub const RULE: Rule<i64> = Rule::new(
  "frame.posts",
  1,
  AtMost("max_posts").value(2, "The installation sheet has room for two entries."),
)
.severity(loxodrome_rules::Severity::Warning);

pub fn judge(frame: Frame) -> Judged<i64> {
  Ok(measured(frame.written(Frame::POSTS)?))
}

pub fn examples() -> Vec<Example> {
  let post = || Post::draw("P", &[(0., 0.)]);
  let slide = || Slide::draw("S", &[(0., 0.), (1., 0.)]);
  vec![
    example(
      "Two entries, one post on the map",
      [post(), slide().with(Frame::POSTS, ["P", "Q"])],
    ),
    example("Repeats count", [post(), slide().with(Frame::POSTS, ["P", "Q", "P"])]).fails("S", 3, (0., 0.)),
    example("No list", [slide()]).no_verdict("S", "missing_link"),
  ]
}

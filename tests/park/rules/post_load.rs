//! A post carries few frames for toddlers.
//!
//! Frames marked with no age group also count. An omitted age group leaves a gap.

use loxodrome_rules::{Below, Drawn, Example, Judged, Rule, Thing, example, measured};

use crate::kinds::{Frame, FrameAgeGroup, Post, Slide};

pub const RULE: Rule<i64> = Rule::new("post.load", 1, Below("crowded_at"));

pub fn judge(post: Post) -> Judged<i64> {
  let mut count = 0;
  for frame in post.carries()? {
    if frame.age_group()? != Some(FrameAgeGroup::All) {
      frame.name_in_finding();
      count += 1;
    }
  }
  Ok(measured(count))
}

pub fn examples() -> Vec<Example> {
  let bare = |id: &str| Slide::draw(id, &[(0.0, 0.0), (4.0, 0.0)]).with(Frame::POSTS, "P");
  let slide = |id: &str, group: Option<FrameAgeGroup>| -> Drawn { bare(id).with(Frame::AGE_GROUP, group) };
  let toddlers = Some(FrameAgeGroup::Toddlers);
  let post = || Post::draw("P", &[(2.0, 1.0)]).with(Post::AGE_GROUP, None);
  vec![
    example("No frames", [post()]),
    example("It carries nothing", [post(), slide("S", None).with(Frame::POSTS, "Q")]),
    example(
      "One of each",
      [post(), slide("S", toddlers), slide("T", Some(FrameAgeGroup::All))],
    ),
    example("Two for toddlers", [post(), slide("S", toddlers), slide("T", toddlers)]).fails("P", 2, (2.0, 1.0)),
    example("One for nobody", [post(), slide("S", None), slide("T", toddlers)]).fails("P", 2, (2.0, 1.0)),
    example("Nobody looked", [post(), bare("S")]).no_verdict("P", "missing_value"),
    example("One toddler slide fastened twice", [post(), slide("S", toddlers).with(Frame::POSTS, ["P", "P"])]),
  ]
}

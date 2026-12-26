//! Where a post carries two frames, leave room between them all the way along.

use loxodrome_rules::{AtLeast, Example, Judged, Length, Rule, example, gap, measured, mm, nothing};

use crate::kinds::{Frame, Post, Slide};

pub const RULE: Rule<Length> = Rule::new("post.passage", 1, AtLeast("min_gap_mm")).shows(&["beside"]);

pub fn judge(post: Post) -> Judged<Length> {
  let frames = post.carries()?;
  let &[left, right] = frames.as_slice() else { return nothing() };
  let least = gap(left, right)?.min()?;
  Ok(measured(least.value).at(least.at).show("beside", least.beside))
}

pub fn examples() -> Vec<Example> {
  let post = || Post::draw("P", &[(0., 0.)]);
  let left = || Slide::draw("A", &[(0., 0.), (4., 0.)]).with(Frame::POSTS, "P");
  let right = |start, end| Slide::draw("B", &[(4., end), (0., start)]).with(Frame::POSTS, "P");
  vec![
    example("At the limit", [post(), left(), right(1., 1.)]),
    example("A millimeter too little at the start", [post(), left(), right(0.999, 2.)])
      .fails("P", mm(999.), (0., 0.))
      .showing("beside", (0., 0.999)),
    example("They cross between drawn places", [post(), left(), right(-1., 1.)])
      .fails("P", mm(0.), (2., 0.))
      .showing("beside", (2., 0.)),
    example("One frame", [post(), left()]),
    example("Nobody knows what it carries", [post()]).no_verdict("P", "missing_link"),
  ]
}

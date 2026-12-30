//! Count every mounting on a post and mark the first frame.

use loxodrome_rules::{AtMost, Example, Judged, Line, Rule, example, incoming, measured};

use crate::kinds::{Frame, Post, Slide};

pub const RULE: Rule<i64> = Rule::new("post.entries", 1, AtMost("max_entries"));

pub fn judge(post: Post) -> Judged<i64> {
  let frames = incoming(post, Post::CARRIES)?;
  match frames.first() {
    Some(first) => Ok(measured(frames.len() as i64).at(first.start())),
    None => Ok(measured(0)),
  }
}

pub fn examples() -> Vec<Example> {
  let post = || Post::draw("P", &[(0., 0.)]);
  let first = || Slide::draw("Z", &[(1., 0.), (2., 0.)]).with(Frame::POSTS, "P");
  let last = || Slide::draw("A", &[(3., 0.), (4., 0.)]);
  vec![
    example("No frame", [post()]),
    example("One mounting", [post(), first()]),
    example("Two on one frame", [post(), last().with(Frame::POSTS, ["P", "P"])]).fails("P", 2, (3., 0.)),
    example("First row wins", [post(), first(), last().with(Frame::POSTS, "P")]).fails("P", 2, (1., 0.)),
  ]
}

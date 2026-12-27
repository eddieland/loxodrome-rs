//! Deliberately faulty fixture. Indexing an empty list must stop the rule.

use loxodrome_rules::{AtMost, Example, Judged, Rule, example, measured};

use crate::kinds::{Frame, Post, Slide};

pub const RULE: Rule<i64> = Rule::new("post.stops", 1, AtMost("max_posts"));

pub fn judge(post: Post) -> Judged<i64> {
  let frames = post.carries()?;
  Ok(measured(frames[0].posts()?.len() as i64))
}

pub fn examples() -> Vec<Example> {
  vec![example(
    "One post carries nothing",
    [
      Slide::draw("S", &[(0.0, 0.0), (4.0, 0.0)])
        .with(Frame::POSTS, "Q")
        .with(Frame::AGE_GROUP, None),
      Post::draw("P", &[(2.0, 1.0)]).with(Post::AGE_GROUP, None),
    ],
  )
  .fails("P", 2, (2.0, 1.0))]
}

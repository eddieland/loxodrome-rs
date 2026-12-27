//! Measure the offset of each listed post.

use loxodrome_rules::{AtMost, Example, Judged, Length, Line, Point, Rule, example, measured, mm, nothing};

use crate::kinds::{Frame, Post, Slide};

pub const RULE: Rule<Length> = Rule::new("slide.offset", 1, AtMost("max_offset_mm"));

pub fn judge(slide: Slide) -> Judged<Length> {
  for post in slide.posts()? {
    RULE.emit_with(post, || Ok(measured(slide.distance_to(post.place())?)));
  }
  nothing()
}

pub fn examples() -> Vec<Example> {
  vec![example(
    "One post too far",
    [
      Slide::draw("S", &[(0., 0.), (1., 0.)]).with(Frame::POSTS, ["P", "Q"]),
      Post::draw("P", &[(0., 1.)]),
      Post::draw("Q", &[(1., 1.001)]),
    ],
  )
  .fails("S@Q", mm(1001.), (0., 0.))]
}

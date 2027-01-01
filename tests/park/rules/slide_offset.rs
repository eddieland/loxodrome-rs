//! Measure the offset once per distinct post, even on a repeated link.

use loxodrome_rules::{AtMost, Example, Judged, Length, Line, Point, Rule, example, measured, mm, nothing};

use crate::kinds::{Frame, Post, Slide};

pub const RULE: Rule<Length> = Rule::new("slide.offset", 2, AtMost("max_offset_mm"));

pub fn judge(slide: Slide) -> Judged<Length> {
  let mut seen = Vec::new();
  for post in slide.posts()? {
    if seen.contains(&post) {
      continue;
    }
    seen.push(post);
    RULE.emit_with(post, || Ok(measured(slide.distance_to(post.place())?)));
  }
  nothing()
}

pub fn examples() -> Vec<Example> {
  vec![
    example(
      "Fuzz stop seed 61 case 0",
      [
        Slide::draw("t2_2", &[(0., 0.), (0., 0.0001)]).with(Frame::POSTS, ["t3_0", "t3_0"]),
        Post::draw("t3_0", &[(0., 0.)]),
      ],
    )
    .north_up(),
    example(
      "One post too far",
      [
        Slide::draw("S", &[(0., 0.), (1., 0.)]).with(Frame::POSTS, ["P", "Q", "P", "Q"]),
        Post::draw("P", &[(0., 1.)]),
        Post::draw("Q", &[(1., 1.001)]),
      ],
    )
    .fails("S@Q", mm(1001.), (0., 0.)),
    example(
      "The only post is two meters away",
      [
        Slide::draw("S", &[(0., 0.), (1., 0.)]).with(Frame::POSTS, "P"),
        Post::draw("P", &[(0., 2.)]),
      ],
    )
    .fails("S@P", mm(2000.), (0., 0.)),
  ]
}

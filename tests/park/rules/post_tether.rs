//! How long is the tether from the start of a frame to each post?

use loxodrome_rules::{AtMost, Example, Judged, Length, Line, Point, Rule, example, measured, mm};

use crate::kinds::{Frame, Post, Slide};

pub const RULE: Rule<Length> = Rule::new("post.tether", 1, AtMost("max_tether_mm").exact()).each(Frame::POSTS);

pub fn judge(frame: Frame, post: Post) -> Judged<Length> {
  Ok(measured(frame.start().distance_to(post.place())).at(post.place()))
}

pub fn examples() -> Vec<Example> {
  let slide = || Slide::draw("S", &[(0., 0.), (0., 2.)]).with(Frame::POSTS, "P");
  let post = |x| Post::draw("P", &[(x, 0.)]);
  vec![
    example("Exactly 1.5 m", [slide(), Post::draw("P", &[(0., 1.5)])]).at_limit("S/P", "max_tether_mm"),
    example("Just short", [slide(), post(1.4997)]),
    example("Just long", [slide(), post(1.5003)])
      .fails("S/P", mm(1500.3), (1.5003, 0.))
      .within(mm(0.2)),
    example("Missing post", [slide()]).no_verdict("S/P", "schema"),
  ]
}

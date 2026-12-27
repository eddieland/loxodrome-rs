//! A post stands apart from other posts and from what it does not carry.

use loxodrome_rules::{AtLeast, Example, Judged, Length, Line, Point, Rule, Thing, example, measured, meters, mm, near, nothing};

use crate::kinds::{Frame, Net, Post, Slide};

pub const RULE: Rule<Length> = Rule::new(
  "post.clear",
  1,
  AtLeast("min_room_mm"),
)
.reach(meters(2.0))
.horizon(meters(2.0));

pub fn judge(post: Post) -> Judged<Length> {
  let place = post.place();
  // The post itself is there too.
  if near::<Post>(place, mm(300.0))?.len() > 1 {
    return Ok(measured(mm(0.0)).at(place));
  }
  for frame in near::<Frame>(post, meters(2.0))? {
    if !frame.links_to(Frame::POSTS, post)? {
      frame.name_in_finding();
      return Ok(measured(frame.distance_to(place)?).at(frame.nearest(place)?));
    }
  }
  nothing()
}

pub fn examples() -> Vec<Example> {
  let post = |id, at| Post::draw(id, &[at]);
  vec![
    example(
      "The nearest one of any kind that it does not carry",
      [
        post("P", (0.0, 0.0)),
        Slide::draw("S", &[(0.0, 0.0), (4.0, 0.0)]).with(Frame::POSTS, "P"),
        Net::draw("N", &[(-1.0, 1.0), (1.0, 1.0)]).with(Frame::POSTS, "Q"),
        Slide::draw("T", &[(-1.0, -1.4), (1.0, -1.4)]).with(Frame::POSTS, "Q"),
        post("Q", (-9.0, 0.0)),
      ],
    )
    .fails("P", mm(1000.0), (0.0, 1.0)),
    example(
      "Far enough, and beyond what it looks at",
      [
        post("P", (0.0, 0.0)),
        Net::draw("N", &[(-1.0, 1.6), (1.0, 1.6)]).with(Frame::POSTS, "Q"),
        Slide::draw("T", &[(-1.0, -3.0), (1.0, -3.0)]).with(Frame::POSTS, "Q"),
        post("Q", (-9.0, 0.0)),
      ],
    ),
    example("Two posts in one place", [post("P", (0.0, 0.0)), post("Q", (0.2, 0.0))])
      .fails("P", mm(0.0), (0.0, 0.0))
      .fails("Q", mm(0.0), (0.2, 0.0)),
  ]
}

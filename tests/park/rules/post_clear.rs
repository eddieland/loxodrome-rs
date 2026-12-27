//! A post stands apart from other posts and from what it does not carry.

use loxodrome_rules::{
  AtLeast, Example, Judged, Length, Point, Rule, example, measured, meters, mm, near, nearest_unlinked,
};

use crate::kinds::{Frame, Net, Post, Slide};

pub const RULE: Rule<Length> = Rule::new("post.clear", 4, AtLeast("min_room_mm"))
  .reach(meters(2.0))
  .horizon(meters(2.0));

pub fn judge(post: Post) -> Judged<Length> {
  let place = post.place();
  // The post itself is there too.
  if near::<Post>(place, mm(300.0))?.len() > 1 {
    return Ok(measured(mm(0.0)).at(place));
  }
  nearest_unlinked(post, Frame::POSTS, meters(2.0))
}

pub fn examples() -> Vec<Example> {
  let post = |id, at| Post::draw(id, &[at]);
  vec![
    example(
      "Fuzz ids seed 61 case 32",
      [
        Net::draw("u0003", &[(0., 0.), (0.0001, 0.)]),
        Slide::draw("u0002", &[(0., 0.), (0.0001, 0.)]).with(Frame::POSTS, "u0001"),
        post("u0001", (0., 0.4999)),
        post("u0000", (0., 0.)),
      ],
    )
    .fails("u0000", mm(0.), (0., 0.))
    .no_verdict("u0001", "missing_link")
    .north_up(),
    example(
      "Every choice writes zero millimetres",
      [
        post("P", (0., 0.)),
        post("Q", (9., 0.)),
        Net::draw("A", &[(-1., 0.), (1., 0.)]),
        Slide::draw("B", &[(-1., 0.), (1., 0.)]),
        Slide::draw("C", &[(-1., 0.0001), (1., 0.0001)]).with(Frame::POSTS, "Q"),
      ],
    )
    .fails("P", mm(0.), (0., 0.)),
    example(
      "The nearest possible frame is already far enough",
      [post("P", (0., 0.)), Net::draw("A", &[(-1., 1.6), (1., 1.6)])],
    ),
    example(
      "An unknown first cannot hide a known fault",
      [
        post("P", (0., 0.)),
        post("Q", (9., 0.)),
        Net::draw("A", &[(-1., 0.), (1., 0.)]),
        Slide::draw("B", &[(-1., 0.), (1., 0.)]).with(Frame::POSTS, "Q"),
      ],
    )
    .fails("P", mm(0.), (0., 0.)),
    example(
      "One carried and one unknown block a farther fault",
      [
        post("P", (0., 0.)),
        post("Q", (9., 0.)),
        Net::draw("A", &[(-1., 0.), (1., 0.)]).with(Frame::POSTS, "P"),
        Slide::draw("B", &[(-1., 0.), (1., 0.)]),
        Slide::draw("C", &[(-1., 1.), (1., 1.)]).with(Frame::POSTS, "Q"),
      ],
    )
    .no_verdict("P", "missing_link"),
    example(
      "Both carried so the next distance counts",
      [
        post("P", (0., 0.)),
        post("Q", (9., 0.)),
        Net::draw("A", &[(-1., 0.), (1., 0.)]).with(Frame::POSTS, "P"),
        Slide::draw("B", &[(-1., 0.), (1., 0.)]).with(Frame::POSTS, "P"),
        Slide::draw("C", &[(-1., 1.), (1., 1.)]).with(Frame::POSTS, "Q"),
      ],
    )
    .fails("P", mm(1000.), (0., 1.)),
    example(
      "Just inside the post search",
      [post("P", (0., 0.)), post("Q", (0., 0.2995))],
    )
    .fails("P", mm(0.), (0., 0.))
    .fails("Q", mm(0.), (0., 0.2995)),
    example(
      "Just outside the post search",
      [post("P", (0., 0.)), post("Q", (0., 0.3005))],
    ),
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

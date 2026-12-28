//! Leave room between a post and every frame it does not carry.

use loxodrome_rules::{
  AtLeast, Example, Judged, Length, Line, Point, Reason, Rule, Thing, example, measured, meters, mm, near,
  nothing,
};

use crate::kinds::{Frame, Post, Slide};

pub const RULE: Rule<Length> = Rule::new("post.room", 4, AtLeast("min_room_mm"))
  .reach(meters(2.1))
  .horizon(meters(2.1))
  .shows(&["post"]);

pub fn judge(post: Post) -> Judged<Length> {
  for frame in near::<Frame>(post, meters(2.1))? {
    let carried = frame.links_to(Frame::POSTS, post);
    if !matches!(carried, Ok(true)) {
      RULE.emit_with(frame, || {
        let room = measured(post.distance_to(frame)?);
        if carried.is_err() {
          return Ok(room.lower_bound(Reason::MissingLink, frame));
        }
        Ok(room.at(frame.nearest(post.place())?).show("post", post.place()))
      });
    }
  }
  nothing()
}

pub fn examples() -> Vec<Example> {
  let post = || Post::draw("P", &[(0.0, 0.0)]);
  let frame = |id, y| Slide::draw(id, &[(-1.0, y), (1.0, y)]).with(Frame::POSTS, "Q");
  vec![
    example(
      "Two close frames and one at the limit",
      [
        post(),
        Post::draw("Q", &[(9.0, 0.0)]),
        frame("A", 1.0),
        frame("B", -1.499),
        frame("C", 1.5),
      ],
    )
    .fails("P@A", mm(1000.0), (0.0, 1.0))
    .showing("post", (0.0, 0.0))
    .fails("P@B", mm(1499.0), (0.0, -1.499))
    .showing("post", (0.0, 0.0)),
    example(
      "Missing and empty lists leave the other finding intact",
      [
        post(),
        Post::draw("Q", &[(9., 0.)]),
        frame("A", 1.),
        Slide::draw("B", &[(-1., 1.), (1., 1.)]),
        Slide::draw("C", &[(-1., 1.), (1., 1.)]).with(Frame::POSTS, []),
      ],
    )
    .fails("P@A", mm(1000.), (0., 1.))
    .showing("post", (0., 0.))
    .no_verdict("P@B", "missing_link")
    .no_verdict("P@C", "missing_link"),
    example(
      "Far enough even if free",
      [post(), Slide::draw("S", &[(-1., 1.6), (1., 1.6)])],
    ),
    example(
      "Its own frame",
      [
        post(),
        Slide::draw("S", &[(0.0, 0.0), (1.0, 0.0)]).with(Frame::POSTS, "P"),
      ],
    ),
  ]
}

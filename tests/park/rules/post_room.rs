//! Leave room between a post and every frame it does not carry.

use loxodrome_rules::{
  AtLeast, Example, Judged, Length, Line, Point, Rule, Thing, example, measured, meters, mm, near, nothing,
};

use crate::kinds::{Frame, Post, Slide};

pub const RULE: Rule<Length> = Rule::new("post.room", 2, AtLeast("min_room_mm"))
  .reach(meters(2.1))
  .horizon(meters(2.1))
  .shows(&["post"]);

pub fn judge(post: Post) -> Judged<Length> {
  for frame in near::<Frame>(post, meters(2.1))? {
    if !frame.links_to(Frame::POSTS, post)? {
      let foot = frame.nearest(post.place())?;
      RULE.emit(
        frame,
        measured(post.distance_to(frame)?).at(foot).show("post", post.place()),
      );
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
      "Its own frame",
      [
        post(),
        Slide::draw("S", &[(0.0, 0.0), (1.0, 0.0)]).with(Frame::POSTS, "P"),
      ],
    ),
  ]
}

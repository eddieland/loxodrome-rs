//! One rope of 10 m reaches from a post along all that it carries.

use loxodrome_rules::{
  AnyLine, AtMost, Drawn, Example, Judged, Length, Line, Point, Rule, example, measured, meters, nothing,
};

use crate::kinds::{Frame, Post, Slide, rope};

pub const RULE: Rule<Length> = Rule::new("post.rope", 2, AtMost("max_rope_m"));

pub fn judge(post: Post) -> Judged<Length> {
  let carried: Vec<_> = post.carries()?.into_iter().map(AnyLine::of).collect();
  if carried.is_empty() {
    return nothing();
  }
  let line = rope(&carried, post.place())?;
  Ok(measured(line.length()).at(line.end()))
}

pub fn examples() -> Vec<Example> {
  let post = || Post::draw("P", &[(0.0, 0.0)]);
  let slide = |id: &str, at: &[(f64, f64)]| -> Drawn { Slide::draw(id, at).with(Frame::POSTS, "P") };
  let other = Slide::draw("S", &[(0.0, 0.0), (90.0, 0.0)]).with(Frame::POSTS, "Q");
  // Drawn towards the post, so a rope takes it the other way.
  let first = || slide("S", &[(4.0, 0.0), (1.0, 0.0)]);
  vec![
    // Centre the post to keep the tie at every test longitude.
    example(
      "Fuzz ids seed 61 case 26",
      [
        Slide::draw("u0002", &[(-5., 0.), (-5., 0.125), (6., 0.)]).with(Frame::POSTS, "u0000"),
        Slide::draw("u0001", &[(5., 0.), (5., 1.)]).with(Frame::POSTS, "u0000"),
        Post::draw("u0000", &[(0., 0.)]),
      ],
    )
    .fails("u0000", meters(18.), (5., 1.))
    .north_up(),
    // 1 m to the first, 3 along it, 3 to the second and 5 along that.
    example(
      "Too far along two",
      [post(), slide("T", &[(4.0, 3.0), (9.0, 3.0)]), first()],
    )
    .fails("P", meters(12.0), (9.0, 3.0)),
    example(
      "Two meters less",
      [post(), slide("T", &[(4.0, 3.0), (7.0, 3.0)]), first()],
    ),
    example("It carries nothing", [post(), other]),
    example(
      "One six-meter slide fastened twice",
      [post(), slide("S", &[(1.0, 0.0), (7.0, 0.0)]).with(Frame::POSTS, ["P", "P"])],
    ),
  ]
}

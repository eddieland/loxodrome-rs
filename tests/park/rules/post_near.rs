//! A post stands near what it carries.

use loxodrome_rules::{AtMost, Example, Judged, Length, Point, Rule, example, measured, meters, mm};

use crate::kinds::{Frame, Post, PostAgeGroup, Slide, nearest_pin};

pub const RULE: Rule<Length> = Rule::new("post.near", 4, AtMost("max_gap_mm"))
  .each(Frame::POSTS)
  .shows(&["near"]);

pub fn judge(frame: Frame, post: Post) -> Judged<Length> {
  let near = nearest_pin(frame, post.place())?;
  Ok(
    measured(post.place().distance_to(frame)?)
      .at(post.place())
      .show("near", near),
  )
}

pub fn examples() -> Vec<Example> {
  let bare = || Slide::draw("S", &[(0.0, 0.0), (4.0, 0.0)]);
  let slide = || bare().with(Frame::AGE_GROUP, None).with(Frame::POSTS, "P");
  let post = |gap: f64| Post::draw("P", &[(2.0, gap)]).with(Post::AGE_GROUP, None);
  vec![
    example(
      "Equal kerb ends",
      [
        Slide::draw("S", &[(0., 0.), (5., -5.), (10., 0.)])
          .with(Frame::AGE_GROUP, None)
          .with(Frame::POSTS, "P"),
        Post::draw("P", &[(5., 5.)]).with(Post::AGE_GROUP, None),
      ],
    )
    .fails("S/P", mm(7071.), (5., 5.))
    .showing("near", (0., 0.)),
    example("Half a meter", [slide(), post(0.5)]),
    example("A little more", [slide(), post(0.6)])
      .fails("S/P", mm(600.0), (2.0, 0.6))
      .showing("near", (2.0, 0.0)),
    example(
      "The stricter limit of both",
      [slide(), post(0.3).with(Post::AGE_GROUP, PostAgeGroup::Toddlers)],
    )
    .fails("S/P", mm(300.0), (2.0, 0.3)),
    example(
      "Twice linked",
      [
        bare().with(Frame::AGE_GROUP, None).with(Frame::POSTS, ["P", "P"]),
        post(1.0),
      ],
    )
    .fails("S/P", meters(1.0), (2.0, 1.0))
    .fails("S/P", meters(1.0), (2.0, 1.0)),
    example(
      "Far away",
      [
        Slide::draw("S", &[(0.0, -15_000.0), (4.0, -15_000.0)])
          .with(Frame::AGE_GROUP, None)
          .with(Frame::POSTS, "P"),
        post(15_000.0),
      ],
    )
    .no_verdict("S/P", "too_short"),
    example(
      "No post is given",
      [bare().with(Frame::AGE_GROUP, None).with(Frame::POSTS, [])],
    )
    .no_verdict("S", "missing_link"),
    example("The post is not there", [slide()]).no_verdict("S/P", "schema"),
    example("Nobody knows for whom", [bare().with(Frame::POSTS, "P"), post(0.3)]).no_verdict("S/P", "missing_value"),
  ]
}

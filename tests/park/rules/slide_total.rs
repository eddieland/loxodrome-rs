//! What it measures means nothing. It passes and gets all that a measurement can take and give.

use loxodrome_rules::{AtMost, Example, Judged, Length, Line, Point, Rule, example, measured, meters, mm};

use crate::kinds::{Frame, Post, PostAgeGroup, Slide, closest, for_toddlers, how_many, leaning, total};

pub const RULE: Rule<Length> = Rule::new("slide.total", 1, AtMost("max_total_mm"));

pub fn judge(slide: Slide) -> Judged<Length> {
  let posts = leaning(slide, slide.start())?;
  let is_twice = for_toddlers(&posts)?;
  // Below 0 for more than three.
  let times = 3 - how_many(&posts)?;
  let total = total(&[mm(100.0), mm(200.0)], times, is_twice, slide, 0.5)?;
  let spots: Vec<_> = slide.places().collect();
  Ok(measured(total).at(closest(&posts, &spots)?.place()))
}

pub fn examples() -> Vec<Example> {
  let slide = || Slide::draw("S", &[(0.0, 0.0), (2.0, 0.0)]);
  let post = |id: &str| Post::draw(id, &[(0.0, 0.0)]);
  let toddlers = |id: &str| post(id).with(Post::AGE_GROUP, PostAgeGroup::Toddlers);
  vec![
    example("Four times and half of its length", [slide().with(Frame::POSTS, "P"), toddlers("P")])
      .fails("S", mm(2200.0), (0.0, 0.0)),
    example(
      "Once and half of its length",
      [slide().with(Frame::POSTS, ["P", "Q"]), toddlers("P"), post("Q").with(Post::AGE_GROUP, None)],
    ),
    example("Nobody knows for whom", [slide().with(Frame::POSTS, ["P", "Q"]), toddlers("P"), post("Q")])
      .no_verdict("S", "missing_value"),
    example(
      "Longer",
      [
        Slide::draw("S", &[(0.0, 0.0), (0.0, 2.0), (2.0, 2.0)]).with(Frame::POSTS, ["P", "P"]),
        post("P").with(Post::AGE_GROUP, PostAgeGroup::All),
      ],
    )
    .fails("S", meters(2.3), (0.0, 0.0)),
  ]
}

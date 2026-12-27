//! Keep pits clear of each slide where it passes a post.

use loxodrome_rules::{AtMost, Example, Judged, Line, Point, Rule, example, measured, meters, near, nothing};

use crate::kinds::{Pit, Post, Slide};

pub const RULE: Rule<i64> = Rule::new("post.apron", 2, AtMost("max_pits")).reach(meters(3.1));

pub fn judge(post: Post) -> Judged<i64> {
  for slide in near::<Slide>(post, meters(2.))? {
    RULE.emit_with(slide, || {
      let foot = slide.nearest(post.place())?;
      Ok(measured(near::<Pit>(foot, meters(1.))?.len() as i64).at(foot))
    });
  }
  nothing()
}

pub fn examples() -> Vec<Example> {
  let post = || Post::draw("P", &[(0., 0.)]);
  let slide = |id, x| Slide::draw(id, &[(x, -1.), (x, 1.)]);
  let pit = Pit::draw("A", &[(-1.5, 0.), (-2., 0.), (-2., 1.)]);
  vec![
    example("Clear on both sides", [post(), slide("L", -1.), slide("R", 1.)]),
    example(
      "A pit beside the left slide",
      [post(), slide("L", -1.), slide("R", 1.), pit],
    )
    .fails("P@L", 1, (-1., 0.)),
  ]
}

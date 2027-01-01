//! Two frames carried by a post must enclose one simple strip.

use loxodrome_rules::{AtMost, Example, Judged, Rule, example, measured, nothing};

use crate::kinds::{Frame, Post, Slide, strip_crossings};

pub const RULE: Rule<i64> = Rule::new("post.strip", 1, AtMost("max_crossings"));

pub fn judge(post: Post) -> Judged<i64> {
  let sides = post.carries()?;
  let &[left, right] = sides.as_slice() else {
    return nothing();
  };
  let places = strip_crossings(left, right)?;
  match places.first() {
    Some(&at) => Ok(measured(places.len() as i64).at(at)),
    None => Ok(measured(0)),
  }
}

pub fn examples() -> Vec<Example> {
  let post = || Post::draw("P", &[(0., 0.)]);
  let left = || Slide::draw("L", &[(0., 0.), (0., 1.)]).with(Frame::POSTS, "P");
  let strip = |right: &[(f64, f64)]| [post(), left(), Slide::draw("R", right).with(Frame::POSTS, "P")];
  vec![
    example("One frame", [post(), left()]),
    example("Straight strip", strip(&[(1., 0.), (1., 1.)])),
    example("The sides cross", strip(&[(1., 0.), (-1., 1.)])).fails("P", 1, (0., 0.5)),
    example(
      "The far join cuts the right side",
      strip(&[(1., 0.), (1., 1.1), (1.1, 0.9)]),
    )
    .fails("P", 1, (1., 0.9091)),
    example(
      "The near join cuts the right side",
      strip(&[(1.1, 0.1), (1., -0.1), (1., 1.)]),
    )
    .fails("P", 1, (1., 0.0909)),
    example("The sides share both corners", strip(&[(0., 0.), (1., 0.5), (0., 1.)])),
    example("Opposite directions cross the joins", strip(&[(1., 1.), (1., 0.)])).fails("P", 1, (0.5, 0.5)),
    example("One side drawn twice", strip(&[(0., 0.), (0., 1.)])).fails("P", 2, (0., 0.)),
    example("One side fastened twice", [post(), left().with(Frame::POSTS, ["P", "P"])]),
  ]
}

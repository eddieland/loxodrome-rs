//! Count the longest chain of corners responsible for a frame on this post.

use loxodrome_rules::{AtMost, Example, Judged, Reason, Rule, example, measured};

use crate::kinds::{Corner, Frame, Post, Slide};

const HORIZON: i64 = 4;
pub const RULE: Rule<i64> = Rule::new("post.depth", 1, AtMost("max_levels")).horizon(HORIZON);

pub fn judge(post: Post) -> Judged<i64> {
  let mut longest = 0;
  let mut unknown = None;
  for frame in post.carries()? {
    let mut next = frame.corner();
    let mut depth = 0;
    while let Ok(Some(corner)) = next {
      depth += 1;
      if depth == HORIZON {
        return Ok(measured(depth).lower_bound(Reason::Horizon, frame));
      }
      next = corner.part_of();
    }
    if next.is_err() {
      unknown = Some(frame);
    }
    longest = longest.max(depth);
  }
  match unknown {
    Some(frame) => Ok(measured(longest).lower_bound(Reason::MissingLink, frame)),
    None => Ok(measured(longest)),
  }
}

pub fn examples() -> Vec<Example> {
  let post = || Post::draw("P", &[(0., 0.)]);
  let frame = || {
    Slide::draw("S", &[(0., 0.), (1., 0.)])
      .with(Frame::POSTS, "P")
      .with(Frame::CORNER, Some("A".into()))
  };
  let unknown = || Slide::draw("U", &[(0., 0.), (0., 1.)]).with(Frame::POSTS, "P");
  let corner = |id, parent: Option<&str>| Corner::draw(id, &[]).with(Corner::PART_OF, parent.map(Into::into));
  let a = || corner("A", Some("B"));
  let two = || vec![post(), frame(), a(), corner("B", None)];
  let three = || vec![post(), frame(), a(), corner("B", Some("C")), corner("C", None)];
  vec![
    example("Two levels", two()),
    example("Three levels", three()).fails("P", 3, (0., 0.)),
    example("One branch is enough", three().into_iter().chain([unknown()])).fails("P", 3, (0., 0.)),
    example("The other could be longer", two().into_iter().chain([unknown()])).no_verdict("P", "missing_link"),
    example("Stop after four", [post(), frame(), a(), corner("B", Some("A"))]).fails("P", 4, (0., 0.)),
    example("A corner is part of itself", [post(), frame(), corner("A", Some("A"))]).fails("P", 4, (0., 0.)),
  ]
}

//! Count metre marks with no post within a metre, starting at zero.

use loxodrome_rules::{AtMost, Example, Judged, Line, Rule, example, measured, meters, mm, near_if_covered};

use crate::kinds::{Chute, Post, place_along};

pub const RULE: Rule<i64> = Rule::new("chute.bare", 1, AtMost("max_bare")).reach(meters(1.));

pub fn judge(chute: Chute) -> Judged<i64> {
  let mut bare = 0;
  let mut distance = meters(0.);
  // Allow one map grid step for the last mark.
  let end = chute.length() + mm(0.1);
  while distance <= end {
    let mark = place_along(chute, distance)?.unwrap_or_else(|| chute.end());
    let Some(posts) = near_if_covered::<Post>(mark, meters(1.))? else {
      return Ok(measured(bare).so_far());
    };
    if posts.len() == 0 {
      bare += 1;
    }
    distance = distance + meters(1.);
  }
  Ok(measured(bare))
}

pub fn examples() -> Vec<Example> {
  let chute = |length| Chute::draw("C", &[(0., 0.), (length, 0.)]);
  vec![
    example("One post covers two of seven marks", [chute(6.), Post::draw("P", &[(0.5, 0.)])]),
    example("A millimetre short of the sixth mark", [chute(4.999)]),
    example("Six bare marks", [chute(5.)]).fails("C", 6, (0., 0.)),
    example("Both ends count", [chute(20.)]).fails("C", 21, (0., 0.)),
  ]
}

//! It counts until the number is too large, and must not go on with another one.

use loxodrome_rules::{AtMost, Example, Judged, Rule, example, measured};

use crate::kinds::Post;

pub const RULE: Rule<i64> = Rule::new("post.doubles", 1, AtMost("max_posts"));

pub fn judge(_: Post) -> Judged<i64> {
  let doubled = (0..64).fold(1_i64, |count, _| count * 2);
  Ok(measured(doubled))
}

pub fn examples() -> Vec<Example> {
  vec![example("One", [Post::draw("P", &[(2.0, 1.0)])]).fails("P", 1_i64, (2.0, 1.0))]
}

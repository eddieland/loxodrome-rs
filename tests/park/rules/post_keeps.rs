//! Deliberately faulty fixture. A counter survives between judgements.
//! The answer changes on the second or third call.

use std::sync::atomic::{AtomicI64, Ordering};

use loxodrome_rules::{AtMost, Example, Judged, Rule, example, measured};

use crate::kinds::{Post, PostAgeGroup};

pub const RULE: Rule<i64> = Rule::new("post.keeps", 1, AtMost("max_posts"));

static ASKED: AtomicI64 = AtomicI64::new(0);

pub fn judge(post: Post) -> Judged<i64> {
  let right = if post.age_group()? == Some(PostAgeGroup::Toddlers) { 2 } else { 1 };
  Ok(measured(if ASKED.fetch_add(1, Ordering::Relaxed) < right { 2 } else { 0 }))
}

pub fn examples() -> Vec<Example> {
  [("toddlers", PostAgeGroup::Toddlers), ("all", PostAgeGroup::All)]
    .map(|(name, group)| {
      let post = Post::draw("P", &[(2.0, 1.0)]).with(Post::AGE_GROUP, group);
      example(name, [post]).fails("P", 2, (2.0, 1.0))
    })
    .into()
}

// region lox
// severity = "info"
// max_posts = 1
// why = "So that somebody sees what it keeps"
// endregion

//! What `@rule(…)` says, as the compiler reads it.

use serde_json::{Value, json};

use super::yard::KINDS;
use crate::{Problem, declare, read};

/// The rule with these arguments, on what its function takes.
fn note(arguments: &str, takes: &str) -> Result<Value, Problem> {
  let source = format!(
    "from loxodrome.rules import Above, AtLeast, AtMost, Band, Below, Input, Length, Measured, meters, mm, pairs, rule\n\
     from kinds import Frame, Pit, Post, Slide, Walk, Weight\n\
     FAR = mm(3)\nNAME = \"most\"\n\
     @rule(\"post.some\", version=1, {arguments})\ndef some({takes}) -> Measured:\n    return Measured(1)\n"
  );
  let files = [
    ("rules.some".to_owned(), source),
    ("kinds".to_owned(), KINDS.to_owned()),
  ];
  declare::rule(&read(&files, None)?).map(|rule| rule.said)
}

#[track_caller]
fn says(arguments: &str, part: &str, wanted: Value) {
  let said = note(arguments, "post: Post").unwrap_or_else(|problem| panic!("{arguments}: {problem}"));
  assert_eq!(said[part], wanted, "{arguments}");
}

#[track_caller]
fn refused(cases: &[(&str, &str)]) {
  for (arguments, words) in cases {
    let problem = note(arguments, "post: Post").expect_err(arguments);
    assert!(problem.text.contains(words), "{arguments}: {problem}");
  }
}

#[test]
fn a_limit_says_which_side_is_stricter() {
  for (limit, stricter, break_at) in [
    ("AtMost", 1, false),
    ("AtLeast", -1, false),
    ("Below", 1, true),
    ("Above", -1, true),
  ] {
    let wanted = json!({"name": "most", "stricter": stricter, "break_at": break_at});
    says(&format!("limit={limit}(\"most\")"), "limit", wanted);
  }
  let wanted = json!({"name": "low", "stricter": 1, "break_at": false, "upper": "high", "value": {"of": "Length"}});
  says("limit=Band(\"low\", \"high\", Length)", "limit", wanted);
  let wanted = json!({"name": "most", "stricter": 1, "break_at": false, "exact": true, "value": {"of": "Weight"}});
  says("limit=AtMost(NAME, Weight, exact=True)", "limit", wanted);
}

#[test]
fn a_limit_is_a_name_and_a_quantity() {
  refused(&[
    ("reach=mm(1)", "`@rule` needs `limit`"),
    ("limit=3", "`@rule` needs `limit`"),
    ("limit=mm(3)", "`@rule` needs `limit`"),
    ("limit=AtMost()", "`@rule` needs `limit`"),
    ("limit=AtMost(3)", "a compiled rule needs a text here"),
    (
      "limit=AtMost(\"most\", Post)",
      "a limit is a quantity, such as `Length`, or a whole number",
    ),
    (
      "limit=AtMost(\"most\", mm(3))",
      "The number stands in the file beside the rule",
    ),
    (
      "limit=AtMost(\"most\", Length, exact=1)",
      "use exact=True or exact=False on a limit",
    ),
    ("limit=Band(\"low\")", "`@rule` needs `limit`"),
  ]);
}

#[test]
fn further_numbers_keep_their_order() {
  says(
    "limit=AtMost(\"most\"), numbers=[Input(\"some\", Length), Above(\"more\"), Band(\"low\", \"high\")]",
    "numbers",
    json!([
      {"name": "some", "stricter": 0, "of": "Length", "break_at": false},
      {"name": "more", "stricter": -1, "of": null, "break_at": true},
      {"name": "low", "stricter": 1, "of": null, "break_at": false, "upper": "high"},
    ]),
  );
  refused(&[
    (
      "limit=AtMost(\"most\"), numbers=Input(\"some\")",
      "write numbers as a list of Input, Band",
    ),
    ("limit=AtMost(\"most\"), numbers=[3]", "`@rule` needs `numbers`"),
    ("limit=AtMost(\"most\"), numbers=[mm(3)]", "`@rule` needs `numbers`"),
    (
      "limit=AtMost(\"most\"), numbers=[Input(\"some\", 3)]",
      "some needs a quantity type or no type for a count",
    ),
  ]);
}

#[test]
fn a_reach_is_a_length_in_the_smallest_unit() {
  let most = "limit=AtMost(\"most\")";
  for (reach, count) in [
    ("mm(3)", 3e3),
    ("FAR", 3e3),
    ("meters(0.5)", 5e5),
    ("Length(2, \"cm\")", 2e4),
    ("mm(-1)", -1e3),
  ] {
    says(
      &format!("{most}, reach={reach}"),
      "reach",
      json!({"count": count, "unit": "um", "of": "Length"}),
    );
  }
  says(&format!("{most}, reach=None"), "reach", Value::Null);
  says(&format!("{most}, horizon=4"), "horizon", json!(4.0));
  says(
    "limit=AtMost(\"most\", Weight), horizon=Weight(2, \"kg\")",
    "horizon",
    json!({"count": 2000.0, "unit": "g", "of": "Weight"}),
  );
  refused(&[
    ("limit=AtMost(\"most\"), reach=3", "`reach` is a length"),
    ("limit=AtMost(\"most\"), reach=Weight(1, \"kg\")", "`reach` is a length"),
    (
      "limit=AtMost(\"most\"), reach=Length(1, \"yd\")",
      "a compiled rule needs a length such as `mm(300)`",
    ),
    (
      "limit=AtMost(\"most\"), reach=mm(1 + 1)",
      "a compiled rule needs a plain number here",
    ),
    (
      "limit=AtMost(\"most\"), horizon=mm(3)",
      "give the horizon in the same quantity as the limit",
    ),
    (
      "limit=AtMost(\"most\", Length), horizon=3",
      "give the horizon in the same quantity as the limit",
    ),
  ]);
}

#[test]
fn a_rule_on_a_link_takes_both_of_its_ends() {
  let on =
    |each: &str, takes: &str| note(&format!("each={each}, limit=AtMost(\"most\")"), takes).map_err(|one| one.text);
  let said = on("Post.walks", "post: Post, walk: Walk").unwrap();
  assert_eq!((&said["kind"], &said["link"]), (&json!("post"), &json!("walks")));
  let said = on("Slide", "slide: Slide").unwrap();
  assert_eq!((&said["kind"], &said["link"]), (&json!("slide"), &Value::Null));
  // The link is that of the frame, and a slide is one.
  assert_eq!(on("Slide.posts", "slide: Slide, post: Post").unwrap()["kind"], "frame");
  for each in ["Post.load", "Post.none", "3", "mm", "Length"] {
    assert_eq!(
      on(each, "post: Post").unwrap_err(),
      "`each` is a kind or a link",
      "{each}"
    );
  }
}

#[test]
fn a_pair_is_of_kinds_that_do_not_overlap() {
  use super::made_of;
  let pair = |one: &str, other: &str| {
    let source = format!(
      "from loxodrome.rules import AtMost, Result, check, limit, mm, pairs, rule\nfrom kinds import Frame, Post, Slide, Walk\n\n\
       @rule(\"post.some\", version=1, each=pairs({one}, {other}, within=mm(1)))\n\
       def some(one: {one}, other: {other}, most: AtMost[int] = limit(3)) -> Result:\n    return check(1 <= most)\n"
    );
    made_of(&source).map(drop).map_err(|(_, text)| text)
  };
  assert_eq!(pair("Slide", "Walk"), Ok(()));
  assert_eq!(
    pair("Slide", "Frame"),
    Err("Slide and Frame overlap. Use pairs(Frame, within=…)".into())
  );
  assert_eq!(
    pair("Frame", "Slide"),
    Err("Frame and Slide overlap. Use pairs(Frame, within=…)".into())
  );
}

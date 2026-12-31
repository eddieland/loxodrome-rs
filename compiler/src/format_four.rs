//! Compile in memory, including from declarations written by older tools.

use loxodrome_digest::module::{imports, section};
use serde_json::{Value, json};

use super::{Build, declare, made, read};

const KINDS: &str = r#"from loxodrome.rules import Point
class Post(Point):
    """A signpost."""
"#;

fn files(source: &str) -> [(String, String); 2] {
  [
    ("rules.post_survey".into(), source.into()),
    ("kinds".into(), KINDS.into()),
  ]
}

fn written(source: &str, mut said: Value, build: Build) -> Value {
  said["plain_source"] = loxodrome_digest::digest(source).into();
  let wasm = made(&files(source), &said, 1, build, None).unwrap();
  let result: Value = serde_json::from_slice(section(&wasm, "rule").unwrap()).unwrap();
  let mut reads = imports(&wasm, "core").unwrap();
  reads.sort_unstable();
  assert_eq!(result["reads"], json!(reads));
  result
}

#[test]
fn literal_decision_section_matches_the_engine_fixture() {
  let source = r#"from loxodrome.rules import Fail, Result, rule
from kinds import Post

@rule("post.survey", version=1)
def survey(post: Post) -> Result:
    """Flag a missing survey."""
    return Fail("survey missing")
"#;
  let expected: Value = serde_json::from_str(include_str!("../../tests/format-four.json")).unwrap();
  let input = json!({
    "format":3, "words_of_core":3, "schema":expected["schema"],
    "rule":expected["rule"], "examples":expected["examples"],
  });
  assert_eq!(written(source, input, Build::Normal), expected);
}

const NUMERIC: &str = r#"from loxodrome.rules import AtLeast, Length, Result, Skip, check, distance, limit, m, mm, pairs, rule
from kinds import Post

@rule("post.survey", version=1, each=pairs(Post, within=m(1)))
def survey(post: Post, other: Post, min_mm: AtLeast[Length] = limit(exact=True)) -> Result:
    return check(distance(post, other) >= min_mm)
"#;

fn declaration(source: &str) -> Value {
  let world = read(&files(source), None).unwrap();
  let rule = declare::rule(&world).unwrap();
  json!({"format":3, "rule":rule.said})
}

#[test]
fn pair_import_alone_requires_four_even_without_distance_limits() {
  let old = declaration(NUMERIC);
  assert!(old["rule"].get("distance_limits").is_none());
  for build in [Build::Normal, Build::Lines, Build::Explain] {
    let out = written(NUMERIC, old.clone(), build);
    assert_eq!(out["format"], 4);
    let reads = out["reads"].as_array().unwrap();
    assert!(reads.contains(&json!("near_pair")));
    assert!(!reads.contains(&json!("emit_decided")));
  }
}

#[test]
fn plain_numeric_three_survives_until_a_skip_or_step_needs_four() {
  let source = NUMERIC
    .replace(", each=pairs(Post, within=m(1))", "")
    .replace("other: Post, ", "")
    .replace("distance(post, other)", "mm(25)");
  let mut old = declaration(&source);
  assert_eq!(written(&source, old.clone(), Build::Normal)["format"], 3);
  old["format"] = json!(4);
  assert_eq!(written(&source, old, Build::Normal)["format"], 4);
  for changed in [
    source.replace("exact=True", "round_to=mm(0.5)"),
    source.replace(
      "return check",
      "if mm(1) < mm(2):\n        return Skip(\"closed\")\n    return check",
    ),
  ] {
    let out = written(&changed, declaration(&changed), Build::Normal);
    assert_eq!(out["format"], 4);
    assert!(!out["reads"].as_array().unwrap().contains(&json!("emit_decided")));
  }
}

#[test]
fn empty_text_stays_a_map_literal_in_both_formats() {
  let source = NUMERIC
    .replace(", each=pairs(Post, within=m(1))", "")
    .replace("other: Post, ", "")
    .replace("distance(post, other)", r#"(mm(10) if "" in "oak" else mm(25))"#);
  let mut said = declaration(&source);
  assert_eq!(
    written(&source, said.clone(), Build::Normal)["texts"],
    json!(["", "oak"])
  );
  said["format"] = json!(4);
  assert_eq!(
    written(&source, said, Build::Normal)["texts"],
    json!([{"literal":""}, "oak"])
  );
}

#[test]
fn either_new_import_or_a_new_field_upgrades_an_old_declaration() {
  use loxodrome_digest::module::finish_rule;

  let old = declaration(NUMERIC);
  for word in ["near_pair", "emit_decided"] {
    let mut s = old.clone();
    finish_rule(&mut s, vec![word], false);
    assert_eq!(s["format"], 4);
  }
  for (field, value) in [
    ("distance_limits", json!(["min_mm"])),
    (
      "numbers",
      json!([{"name":"max_mm","round_to":{"count":1,"unit":"mm","ties":"away_from_zero"}}]),
    ),
  ] {
    let mut s = old.clone();
    s["rule"][field] = value;
    finish_rule(&mut s, vec!["emit"], false);
    assert_eq!(s["format"], 4);
  }
}

/// 0.1.1 has neither these units nor their operations, so it has to refuse the
/// module at the header.
#[test]
fn newer_units_need_four() {
  let source = NUMERIC
    .replace(", each=pairs(Post, within=m(1))", "")
    .replace("other: Post, ", "")
    .replace("m, mm, pairs", "Slope, cm, deg, m, mm, pct, slope")
    .replace("distance(post, other)", "mm(25)");
  assert_eq!(written(&source, declaration(&source), Build::Normal)["format"], 3);
  for reading in [
    "cm(3)",
    "mm(25) * (mm(1) / mm(2))",
    "(mm(25) if deg(1) < deg(2) else mm(3))",
    "mm_of(slope(mm(1), mm(20)))",
    r#"mm(Slope(5, "pct").count("pct"))"#,
  ] {
    let helper = "def mm_of(grade: Slope) -> Length:\n    return grade.over(mm(500))\n\n@rule";
    let source = source
      .replace("@rule", helper)
      .replace("mm(25) >=", &format!("{reading} >="));
    assert_eq!(
      written(&source, declaration(&source), Build::Normal)["format"],
      4,
      "{reading}"
    );
  }
  let source = source
    .replace("AtLeast[Length]", "AtLeast[Slope]")
    .replace("min_mm", "min_pct")
    .replace("mm(25)", "slope(mm(1), mm(20))");
  assert_eq!(written(&source, declaration(&source), Build::Normal)["format"], 4);
}

/// Only a recorded number changes with the format. A computed count keeps the
/// instructions that it had.
#[test]
fn first_constructors_round_a_recorded_number_in_three() {
  let kinds = r#"from loxodrome.rules import Point, Schema, value

SCHEMA = Schema("park", version=1)

class Post(Point):
    """A signpost."""
    size: float = value()
"#;
  let build = |reading: &str, format: u32| {
    let source = format!(
      r#"from loxodrome.rules import AtMost, Length, Measured, meters, mm, rule
from kinds import Post

@rule("post.survey", version=1, limit=AtMost("max_mm", Length))
def survey(post: Post) -> Measured:
    """Measure a post."""
    return Measured({reading})
"#
    );
    let files = [("rules.post_survey".into(), source), ("kinds".into(), kinds.into())];
    let world = read(&files, None).unwrap();
    let said = json!({"format":format, "rule":declare::rule(&world).unwrap().said});
    made(&files, &said, 1, Build::Normal, None).map(|wasm| {
      // Without the section that says the format.
      let rule = section(&wasm, "rule").unwrap();
      let at = wasm.windows(rule.len()).position(|part| part == rule).unwrap();
      [&wasm[..at], &wasm[at + rule.len()..]].concat()
    })
  };
  for reading in ["mm(post.size)", "meters(post.size)", "Length(post.size, \"ft\")"] {
    assert_ne!(build(reading, 3).unwrap(), build(reading, 4).unwrap(), "{reading}");
  }
  assert_eq!(
    build("mm(mm(5).count(\"m\"))", 3).unwrap(),
    build("mm(mm(5).count(\"m\"))", 4).unwrap()
  );
  assert!(build("mm(1.0004)", 3).is_ok());
  let refused = build("mm(1.0004)", 4).unwrap_err().to_string();
  assert!(refused.contains("mm cannot hold 1.0004 exactly"), "{refused}");
}

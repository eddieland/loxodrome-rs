//! The format 4 reader. No files at run time, generated bindings or guest VM.

use serde_json::{Value, json};

use crate::judge::{drop_rule, open_rule};
use crate::rule::Section;
use crate::tests::signed;

const SURVEY: &str = include_str!("../../tests/format-four.json");

fn schema() -> Value {
  signed(json!({
    "format":3,"name":"park","version":1,"crs":"OGC:CRS84","limits_by":[],
    "quantities":{"Length":{"um":1,"mm":1000,"m":1000000}},
    "kinds":[{"name":"post","number":0,"is":[],"properties":[
      {"name":"geometry","number":0,"type":"point","optional":false,"required":true,"severity":"error","link":"","at_least":0}
    ]}]
  }))
}

fn survey() -> Value {
  serde_json::from_str(SURVEY).unwrap()
}

fn spacing() -> Value {
  json!({
    "format":4, "words_of_core":3, "schema":schema()["digest"],
    "reads":["emit", "near_pair"],
    "rule":{"id":"post.spacing","version":1,"kind":"post","text":"Leave walking room.",
      "reach":{"count":101,"unit":"mm","of":"Length"}, "distance_limits":["min_mm"],
      "limit":{"name":"min_mm","stricter":-1,"why":"Path width",
        "value":{"count":100,"unit":"mm","of":"Length"},
        "round_to":{"count":1,"denominator":2,"unit":"mm","ties":"away_from_zero"}},
      "numbers":[]}
  })
}

fn open(s: &Value) -> Result<(), String> {
  let number = open_rule(&schema().to_string(), &s.to_string(), "", "")?;
  drop_rule(number);
  Ok(())
}

#[track_caller]
fn refused(s: &Value) {
  assert!(Section::parse(&s.to_string()).is_err(), "accepted {s}");
}

#[test]
fn literal_section_from_the_compiler() {
  assert_eq!(schema()["digest"], survey()["schema"]);
  open(&survey()).unwrap();
  let s = Section::parse(SURVEY).unwrap();
  assert_eq!(s.format, 4);
  assert!(s.rule.limit.is_none());
  assert_eq!(s.texts, ["survey missing"]);
  assert_eq!(s.examples.len(), 1);
}

#[test]
fn old_headers_cannot_hide_new_fields_imports_or_decisions() {
  let mut old = spacing();
  old["format"] = json!(3);
  old["rule"].as_object_mut().unwrap().remove("distance_limits");
  old["rule"]["limit"].as_object_mut().unwrap().remove("round_to");
  old["reads"] = json!(["emit"]);
  open(&old).unwrap();
  for word in ["near_pair", "emit_decided"] {
    let mut s = old.clone();
    s["reads"] = json!([word]);
    refused(&s);
  }
  let mut other = old.clone();
  other["rule"]["distance_limits"] = json!([]);
  refused(&other);
  let mut decision = survey();
  decision["format"] = json!(3);
  refused(&decision);
  for field in ["numbers", "ends"] {
    let mut s = old.clone();
    s["rule"][field] = json!([{"name":"other_mm","stricter":1,"round_to":spacing()["rule"]["limit"]["round_to"]}]);
    refused(&s);
  }
  // Previously optional numeric fields could be explicitly null in format 3.
  old["rule"]["range"] = Value::Null;
  old["rule"]["horizon"] = Value::Null;
  old["texts"] = json!([""]);
  open(&old).unwrap();
}

#[test]
fn absence_is_distinct_from_null() {
  for mut s in [spacing(), survey()] {
    Section::parse(&s.to_string()).unwrap();
    for name in ["range", "horizon", "limit"] {
      let mut bad = s.clone();
      bad["rule"][name] = Value::Null;
      refused(&bad);
    }
    s["rule"].as_object_mut().unwrap().remove("numbers");
    refused(&s);
  }
  for name in ["format", "words_of_core", "rule", "schema"] {
    let mut s = survey();
    s.as_object_mut().unwrap().remove(name);
    refused(&s);
  }
  for value in [json!(null), json!("4"), json!(4.5), json!(5), json!(-1)] {
    let mut s = survey();
    s["format"] = value;
    refused(&s);
  }
}

#[test]
fn a_decision_has_no_numeric_controls() {
  for (field, value) in [
    ("range", json!([0, 1])),
    ("horizon", json!(1)),
    ("numbers", json!([{"name":"min","stricter":-1}])),
    ("comparison", json!({"min":"rounded"})),
    ("exceptions", json!([{"where":{"sort":"x"},"limit":3}])),
    ("verdict", json!("pass")),
  ] {
    let mut s = survey();
    s["rule"][field] = value;
    refused(&s);
  }
}

#[test]
fn even_unused_texts_need_one_visible_line_in_512_utf8_bytes() {
  let mut s = survey();
  s["texts"] = json!(["survey missing", "é".repeat(256)]);
  Section::parse(&s.to_string()).unwrap();
  for invalid in [
    json!(null),
    json!(3),
    json!(""),
    json!(" \u{200b}"),
    json!("a\tb"),
    json!("a\nb"),
    json!("a\u{2028}b"),
    json!("a\u{2029}b"),
    json!("é".repeat(256) + "x"),
  ] {
    s["texts"][1] = invalid;
    refused(&s);
  }
  s["texts"] = json!(null);
  refused(&s);
}

#[test]
fn a_map_literal_can_never_supply_a_reason() {
  use crate::judge::on;
  let mut s = survey();
  s["texts"] = json!([{"literal":""}, "survey missing", {"literal":"a\nb"}]);
  let rule = open_rule(&schema().to_string(), &s.to_string(), "", "").unwrap();
  let parsed = Section::parse(&s.to_string()).unwrap();
  assert_eq!(parsed.texts, ["", "survey missing", "a\nb"]);
  for code in [4, 5] {
    assert!(on(rule, |r| r.outcome(code, 1, -1)).is_ok());
    for index in [0, 2] {
      assert!(on(rule, |r| r.outcome(code, index, -1)).is_err());
    }
  }
  drop_rule(rule);
  for invalid in [
    json!({}),
    json!({"literal":null}),
    json!({"literal":42}),
    json!({"literal":"visible"}),
    json!({"literal":"","extra":0}),
  ] {
    s["texts"][0] = invalid;
    refused(&s);
  }
  let mut old = spacing();
  old["format"] = json!(3);
  old["rule"].as_object_mut().unwrap().remove("distance_limits");
  old["rule"]["limit"].as_object_mut().unwrap().remove("round_to");
  old["reads"] = json!([]);
  old["texts"] = json!([{"literal":""}]);
  refused(&old);
}

#[test]
fn expected_decisions_need_a_reason_and_a_pin_field() {
  let mut s = survey();
  s["examples"][0]["expect"][0]["at"] = Value::Null; // An explicit absence of geometry is allowed.
  Section::parse(&s.to_string()).unwrap();
  for reason in [
    json!(""),
    json!(null),
    json!(false),
    json!("a\nb"),
    json!("x".repeat(513)),
  ] {
    s["examples"][0]["expect"][0]["reason"] = reason;
    refused(&s);
  }
  let mut s = survey();
  s["examples"][0]["expect"][0].as_object_mut().unwrap().remove("reason");
  refused(&s);
  for (field, value) in [("value", json!(5)), ("limit", json!("min")), ("typo", json!(true))] {
    let mut s = survey();
    s["examples"][0]["expect"][0][field] = value;
    refused(&s);
  }
  // Without 'at', the same shape describes an expected gap.
  let mut s = survey();
  s["examples"][0]["expect"] = json!([{"on":"A","reason":"missing_value"}]);
  Section::parse(&s.to_string()).unwrap();
}

#[test]
fn a_step_needs_a_count_unit_and_tie_policy() {
  let mut s = spacing();
  open(&s).unwrap();
  s["rule"]["limit"]["round_to"]
    .as_object_mut()
    .unwrap()
    .remove("denominator");
  open(&s).unwrap();
  for field in ["count", "unit", "ties"] {
    let mut bad = s.clone();
    bad["rule"]["limit"]["round_to"].as_object_mut().unwrap().remove(field);
    refused(&bad);
  }
  for (name, value) in [
    ("other", json!(1)),
    ("unit", json!(null)),
    ("unit", json!(1)),
    ("ties", json!("to_even")),
    ("ties", json!(null)),
    ("ties", json!(1)),
  ] {
    let mut bad = s.clone();
    bad["rule"]["limit"]["round_to"][name] = value;
    refused(&bad);
  }
  for value in [json!(null), json!(1), json!("mm"), json!({})] {
    s["rule"]["limit"]["round_to"] = value;
    refused(&s);
  }
}

#[test]
fn both_parts_of_a_step_are_reduced_positive_safe_integers() {
  for name in ["count", "denominator"] {
    let mut s = spacing();
    for value in [
      json!(null),
      json!("1"),
      json!(-1),
      json!(0),
      json!(0.5),
      json!(1_u64 << 53),
    ] {
      s["rule"]["limit"]["round_to"][name] = value;
      refused(&s);
    }
    s["rule"]["limit"]["round_to"][name] = json!((1_u64 << 53) - 1);
    Section::parse(&s.to_string()).unwrap();
  }
  let mut s = spacing();
  s["rule"]["limit"]["round_to"]["count"] = json!(2);
  refused(&s);
}

#[test]
fn step_must_fit_the_declared_limit_and_its_settings() {
  let mut s = spacing();
  s["rule"]["limit"]["round_to"]["unit"] = json!("m");
  assert!(open(&s).unwrap_err().contains("unit"));
  let mut s = spacing();
  s["rule"]["limit"]["exact"] = json!(true);
  assert!(open(&s).unwrap_err().contains("exact"));
  let mut s = spacing();
  s["rule"]["limit"]["round_to"]["count"] = json!(3);
  assert!(open(&s).unwrap_err().contains("multiple"));
  let mut s = spacing();
  s["rule"]["numbers"] = json!([{"name":"max_mm","of":"Length","stricter":1,"why":"Gate","value":100,
    "round_to":s["rule"]["limit"]["round_to"]}]);
  open(&s).unwrap();
  s["rule"]["numbers"][0]["stricter"] = json!(0);
  assert!(open(&s).unwrap_err().contains("input"));
}

#[test]
fn pair_reach_and_distance_limits_are_enforced() {
  let mut s = spacing();
  s["rule"].as_object_mut().unwrap().remove("reach");
  refused(&s);
  let mut s = spacing();
  s["rule"]["reach"]["count"] = json!(99);
  assert!(open(&s).unwrap_err().contains("beyond the horizon"));
  let mut s = spacing();
  s["reads"] = json!(["emit"]);
  refused(&s);
  for invalid in [
    json!(null),
    json!("min_mm"),
    json!([1]),
    json!(["other"]),
    json!(["min_mm", "min_mm"]),
  ] {
    let mut s = spacing();
    s["rule"]["distance_limits"] = invalid;
    assert!(open(&s).is_err(), "accepted {s}");
  }
}

#[test]
fn return_codes_reason_indices_and_pins() {
  use crate::judge::on;
  use crate::session::Outcome;
  let layout = schema();
  let rule = open_rule(&layout.to_string(), SURVEY, "", "").unwrap();
  let answer = |code, reason, pin| on(rule, |r| r.outcome(code, reason, pin));
  assert!(matches!(answer(3, -1, -1), Ok(Outcome::Pass)));
  assert!(matches!(answer(4, 0, -1), Ok(Outcome::Fail(0))));
  assert!(matches!(answer(5, 0, -1), Ok(Outcome::Skip(0))));
  for (code, reason, pin) in [
    (2, 0, -1),
    (6, 0, -1),
    (3, 0, -1),
    (3, -1, 0),
    (4, -1, -1),
    (4, 1, -1),
    (4, 0, -2),
    (5, -1, -1),
    (5, 0, 0),
    (5, i32::MAX, -1),
  ] {
    assert!(answer(code, reason, pin).is_err(), "{code} {reason} {pin}");
  }
  drop_rule(rule);

  let mut s = spacing();
  s["texts"] = json!(["shared footing"]);
  let rule = open_rule(&layout.to_string(), &s.to_string(), "", "").unwrap();
  assert!(on(rule, |r| r.outcome(3, -1, -1)).is_err());
  assert!(on(rule, |r| r.outcome(4, 0, -1)).is_err());
  assert!(matches!(on(rule, |r| r.outcome(5, 0, -1)), Ok(Outcome::Skip(0))));
  drop_rule(rule);
}

#[test]
fn unknown_section_and_rule_fields_are_rejected() {
  let mut s = survey();
  s["verdict"] = json!("pass");
  refused(&s);
  let mut s = spacing();
  s["rule"]["limit"]["rounding"] = json!(1);
  refused(&s);
  let mut s = spacing();
  s["rule"]["limit"].as_object_mut().unwrap().remove("value");
  refused(&s);
}

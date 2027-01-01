//! What a module can do wrong, and that the host says so and goes on. Rules in
//! real languages are compared in `tests/native.mjs`.

use loxodrome_host::{Host, Rule, open_map};
use serde_json::{Value, json};

const SCHEMA: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/../tests/park/schema.toml");
/// A word of the core, a text, and a memory.
const START: &str = r#"
  (import "core" "number_of" (func $number_of (param i32 i32) (result f64)))
  (import "text" "number" (func $text_number (param i32) (result i32)))
  (import "text" "0" (global $text i32))
  (memory (export "memory") 1)
"#;

/// A rule that wants 5 mm of each post, with this as its module.
fn module(rest: &str) -> Vec<u8> {
  let layout = loxodrome_schema::open(SCHEMA).expect("the schema is sound");
  let mm = |count: i64| json!({"count": count, "unit": "mm", "of": "Length"});
  let example = |id: &str, count: i64| {
    json!({
      "name": id,
      "things": [{"kind": "post", "id": id, "values":{"geometry":[0,0],}}],
      "expect": [{"on": id, "value": mm(count), "at": [0, 0], "shown": {}}],
    })
  };
  let section = json!({
    "format": 3, "words_of_core": 3, "schema": layout.digest(), "words": {},
    "properties": [], "kinds": [], "texts": ["toddlers"], "labels": [], "files": ["rules/some.wat"],
    "rule": {"numbers": [],
      "id": "post.some", "version": 1, "text": "Some.", "kind": "post", "link": null,
      "limit": {"name": "min_mm", "value": mm(5), "stricter": -1, "why": "So"}, "exceptions": [],
    },
    "examples": [example("A", 1), example("B", 1)],
  });
  let text = section.to_string();
  let text = text.replace('\\', "\\\\").replace('"', "\\\"");
  let all = format!("(module {START} {rest} (@custom \"rule\" \"{text}\"))");
  wat::parse_str(all).expect("the module is sound")
}

/// `judge` with this body. The answer lies there already: 1 mm, at the first
/// position.
fn judge(body: &str) -> Vec<u8> {
  module(&format!(
    r#"(global $calls (mut i32) (i32.const 0))
    (func (export "judge") (param $first i32) (param $second i32) (result i32)
      (f64.store (i32.const 16) (f64.const 1000)) (i32.store (i32.const 24) (i32.const -1)) {body})"#
  ))
}

fn layout() -> String {
  loxodrome_schema::open(SCHEMA).expect("the schema is sound").json()
}

fn load(bytes: &[u8]) -> Result<Rule, String> {
  Rule::new(&Host::new()?, &layout(), bytes, &[])
}

fn check(bytes: &[u8]) -> Result<Vec<String>, String> {
  load(bytes)?.check()
}

#[track_caller]
fn refused<T>(said: Result<T, String>, text: &str) {
  let error = said.err().expect("it is refused");
  assert!(error.contains(text), "{error}");
}

#[test]
fn a_custom_section_alone_is_no_rule() {
  for text in ["?", "[]", "{}", r#"{\"rule\":{}}"#] {
    let bytes = wat::parse_str(format!(r#"(module (@custom "rule" "{text}"))"#)).unwrap();
    refused(loxodrome_host::says(&bytes), "Rebuild");
  }
  refused(loxodrome_host::says(&module("")), "judge");
  refused(
    loxodrome_host::says(&module(r#"(@custom "rule" "{}")"#)),
    "rule section appears twice",
  );
  let bytes = judge("(i32.const 0)");
  let text = loxodrome_host::says(&bytes).unwrap();
  assert_eq!(Some(text.as_bytes()), loxodrome_digest::module::section(&bytes, "rule"));
}

#[test]
fn a_sound_one_is_judged() {
  assert_eq!(check(&judge("(i32.const 0)")), Ok(vec![]));
}

#[test]
fn what_does_not_end_is_stopped() {
  // Wasmtime charges the constants even though it folds away the drops.
  // Exhaust the full budget with fewer trips round the infinite loop.
  let work = "(drop (i32.const 1))".repeat(1024);
  let body = format!("(loop $on {work} (br $on)) (i32.const 0)");
  refused(check(&judge(&body)), "it stopped at A: it takes more than");
}

#[test]
fn memory_has_an_end() {
  // As much as it gets, and then it stops if that was too much.
  let body = "(loop $on (br_if $on (i32.ne (memory.grow (i32.const 1)) (i32.const -1))))
    (if (i32.gt_u (memory.size) (i32.const 512)) (then unreachable)) (i32.const 0)";
  assert_eq!(check(&judge(body)), Ok(vec![]));
  // Tables lie outside of its memory.
  let body = "(if (i32.ne (table.grow (ref.null func) (i32.const 200000000)) (i32.const -1)) (then unreachable))
    (i32.const 0)";
  let bytes = module(&format!(
    r#"(table 1 funcref) (func (export "judge") (param i32 i32) (result i32)
      (f64.store (i32.const 16) (f64.const 1000)) (i32.store (i32.const 24) (i32.const -1)) {body})"#
  ));
  assert_eq!(check(&bytes), Ok(vec![]));
}

#[test]
fn words_have_an_end() {
  // Each leaves a place in the core.
  let body = "(local $n i32) (loop $on (local.set $n (i32.add (local.get $n) (i32.const 1)))
    (drop (call $number_of (local.get $n) (i32.const 0))) (br_if $on (i32.lt_s (local.get $n) (i32.const 2000000))))
    (i32.const 1)";
  let bytes = module(&format!(
    r#"(func (export "judge") (param i32 i32) (result i32) {body})"#
  ));
  refused(check(&bytes), "it stopped at A: it takes more than");
}

#[test]
fn it_says_where_it_stopped_and_why() {
  let body = r#"(i32.store (i32.const 48) (i32.const 7)) (i32.store (i32.const 52) (i32.const 1024)) unreachable"#;
  let bytes = module(&format!(
    r#"(data (i32.const 1024) "no swing\00") (func (export "judge") (param i32 i32) (result i32) {body})"#
  ));
  refused(
    check(&bytes),
    "post.some: it stopped at A: rules/some.wat, line 7: no swing",
  );
  let body = "(i32.const -83886089)";
  refused(
    check(&judge(body)),
    "it stopped at A: rules/some.wat, line 9: the rule module stopped with code 5",
  );
}

#[test]
fn after_a_stop_it_starts_anew() {
  // It stops at the second thing that one start of it sees.
  let body = "(global.set $calls (i32.add (global.get $calls) (i32.const 1)))
    (if (i32.eq (global.get $calls) (i32.const 2)) (then unreachable)) (i32.const 0)";
  let mut rule = load(&judge(body)).expect("it can be loaded");
  let two = r#"{"crs":"OGC:CRS84","post": [{"id": "A", "geometry":[0,0]}, {"id": "B", "geometry":[0,0]}]}"#;
  let one = r#"{"crs":"OGC:CRS84","post": [{"id": "A", "geometry":[0,0]}]}"#;
  let open = |rows: &str| open_map(&layout(), rows).expect("the map is sound");
  open(two);
  refused(rule.all(), "it stopped at B");
  open(one);
  let said = rule.all().expect("it judges again");
  assert_eq!(said["findings"].as_array().map(Vec::len), Some(1), "{said}");
}

#[test]
fn nothing_goes_from_one_map_to_the_next() {
  // It finds something the first time only, as if it knew the thing already.
  let body = "(global.set $calls (i32.add (global.get $calls) (i32.const 1)))
    (if (i32.gt_s (global.get $calls) (i32.const 1)) (then (f64.store (i32.const 16) (f64.const 9000))))
    (i32.const 0)";
  let mut rule = load(&judge(body)).expect("it can be loaded");
  for _ in 0..2 {
    open_map(
      &layout(),
      r#"{"crs":"OGC:CRS84","post": [{"id": "A", "geometry":[0,0]}]}"#,
    )
    .expect("the map is sound");
    let said = rule.all().expect("it judges");
    assert_eq!(said["findings"].as_array().map(Vec::len), Some(1), "{said}");
  }
}

#[test]
fn it_can_ask_for_its_texts_as_it_starts() {
  // 9 mm, which passes, if the number is another one later.
  let bytes = module(
    r#"(func $begin (i32.store (i32.const 100) (call $text_number (i32.const 0)))) (start $begin)
    (func $same (result i32) (i32.and
      (i32.eq (i32.load (i32.const 100)) (call $text_number (i32.const 0)))
      (i32.eq (i32.load (i32.const 100)) (global.get $text))))
    (func (export "judge") (param i32 i32) (result i32)
      (f64.store (i32.const 16) (select (f64.const 1000) (f64.const 9000) (call $same)))
      (i32.store (i32.const 24) (i32.const -1)) (i32.const 0))"#,
  );
  let mut rule = load(&bytes).expect("it can be loaded");
  assert_eq!(rule.check(), Ok(vec![]));
  let rows = r#"{"crs":"OGC:CRS84","post": [{"id": "A", "geometry":[0,0], "age_group": "all"},
    {"id": "B", "geometry":[0,0], "age_group": "toddlers"}]}"#;
  open_map(&layout(), rows).expect("the map is sound");
  let said = rule.all().expect("it judges");
  assert_eq!(said["findings"].as_array().map(Vec::len), Some(2), "{said}");
}

#[test]
fn each_example_gets_a_start_and_is_judged_twice() {
  let after = |right: i32| {
    judge(&format!(
      "(global.set $calls (i32.add (global.get $calls) (i32.const 1)))
      (if (i32.gt_s (global.get $calls) (i32.const {right})) (then (f64.store (i32.const 16) (f64.const 2000))))
      (i32.const 0)"
    ))
  };
  assert_eq!(check(&after(2)), Ok(vec![]));
  assert!(!check(&after(1)).expect("it does not stop").is_empty());
}

#[test]
fn a_map_on_another_schema_is_refused() {
  let mut rule = load(&judge("(i32.const 0)")).expect("it can be loaded");
  let mut other: Value = serde_json::from_str(&layout()).expect("it is JSON");
  other["name"] = json!("another park");
  let without_digest = other.to_string();
  refused(open_map(&without_digest, "{}"), "does not belong to what it says");
  other["digest"] = json!(loxodrome_digest::of_layout(&other));
  // It has no post, so nobody would ask the rule.
  open_map(&other.to_string(), r#"{"crs":"OGC:CRS84"}"#).expect("the map is sound");
  refused(rule.all(), "post.some: the open map has another schema");
}

#[test]
fn an_answer_outside_of_its_memory_is_refused() {
  let shown = |at: i64| format!("(i32.store (i32.const 28) (i32.const {at})) (i32.const 0)");
  refused(check(&judge(&shown(2_000_000_000))), "outside of the memory");
  let endless = "(i32.store (i32.const 28) (i32.const 1024)) (i32.store (i32.const 1024) (i32.const 2147483647))
    (i32.store (i32.const 1032) (i32.const -16)) (i32.const 0)";
  refused(check(&judge(endless)), "outside of the memory");
}

#[test]
fn what_is_no_rule_is_refused() {
  refused(load(b"nothing"), "does not say which rule");
  refused(load(&vec![0; 5 << 20]), "at most");
  refused(load(&module("")), "judge");
}

#[test]
fn a_rule_may_ask_only_what_the_contract_names() {
  let bytes = module(r#"(func (export "judge") (param i32 i32) (result i32) (i32.const 1))"#);
  // The name of a word, changed in the bytes to one of the same length that
  // only a host may call.
  let at = bytes
    .windows(9)
    .position(|some| some == b"number_of")
    .expect("it asks for a word");
  let mut other = bytes;
  other[at..at + 9].copy_from_slice(b"judge_gap");
  refused(load(&other), "judge_gap");
}

#[test]
fn a_map_keeps_its_place() {
  let mut rule = load(&judge("(i32.const 0)")).expect("it can be loaded");
  open_map(
    &layout(),
    r#"{"crs":"OGC:CRS84","post": [{"id": "C", "geometry":[0,0]}]}"#,
  )
  .expect("the map is sound");
  assert_eq!(rule.check(), Ok(vec![]));
  let said: Value = rule.all().expect("the map is still the selected one");
  assert_eq!(said["findings"].as_array().map(Vec::len), Some(1), "{said}");
}

#[test]
fn a_native_review_only_calls_the_module_again_for_an_input() -> Result<(), String> {
  let schema = layout();
  let bytes = judge("(i32.const 0)");
  let mut section: Value = serde_json::from_str(&loxodrome_host::says(&bytes)?).unwrap();
  section["rule"]["range"] = json!([1, 10]);
  // Even a path that didn't ask for the input must run again after an edit.
  section["rule"]["numbers"] = json!([
    {"name":"ahead_mm","of":"Length","stricter":0,"value":50,"range":[1,100],"why":"Search"}
  ]);
  let mut rule = load(&bytes)?.again(&schema, &section.to_string())?;
  open_map(&schema, r#"{"crs":"OGC:CRS84","post":[{"id":"P","geometry":[0,0]}]}"#)?;
  rule.remember(true);
  for (choice, calls, findings) in [
    ("", 1, 1),
    ("min_mm=1", 0, 0),
    ("min_mm=2", 0, 1),
    ("ahead_mm=60", 1, 1),
    ("ahead_mm=60\nmin_mm=1", 0, 0),
  ] {
    let profile = format!("['post.some']\nversion=1\nwhy='review'\n{choice}");
    rule.lay(&schema, "", &profile)?;
    let report = rule.all()?;
    assert_eq!(report["findings"].as_array().unwrap().len(), findings);
    assert_eq!(rule.asked().judged, calls);
  }
  Ok(())
}

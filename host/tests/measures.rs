//! A rule that calls a measurement in a module of its own, and what such a
//! module can do wrong. What real ones give is compared in `tests/native.mjs`.

use loxodrome_host::{Host, Measures, Rule, open_map};
use serde_json::{Value, json};

const SCHEMA: &str = r#"
  name = "park"
crs="OGC:CRS84"
  version = 1
  [kind.Post]

  about = "It stands."
[kind.Post.geometry]
holds="point"
required=true
about="Survey."
  [kind.Post.width]
  holds = "Length"
  unit = "mm"
  about = "From side to side."
  [measure.around]
  about = "Around it."
  takes = { post = "Post" }
  gives = "Length"
"#;

/// A module with this section, whose name has to be `rule` or `measures`.
fn module(name: &str, section: &Value, code: &str) -> Vec<u8> {
  let text = section.to_string().replace('\\', "\\\\").replace('"', "\\\"");
  wat::parse_str(format!("(module {code} (@custom \"{name}\" \"{text}\"))")).expect("the module is sound")
}

/// `around` with this body.
fn around(body: &str) -> Vec<u8> {
  let section = json!({
    "format": 3, "words_of_core": 3, "schema": layout().digest(),
    "properties": [["post", "width"]], "kinds": [], "texts": [], "files": ["measures/posts.wat"],
    "quantities": {"Length": {"um": 1}},
    "measures": {"around": {"takes": ["Post"], "gives": "Length", "may_be_none": false}},
  });
  module(
    "measures",
    &section,
    &format!(
      r#"(import "core" "number_of" (func $number_of (param i32 i32) (result f64)))
    (import "core" "unknown" (func $unknown (param i32 i32 i32 i32) (result i32)))
    (import "property" "0" (global $width i32))
    (memory (export "memory") 1) (data (i32.const 1024) "it is square\00") (global $calls (mut i32) (i32.const 0))
    (func (export "around") (param $post i32) (result f64) (local $value f64) {body})"#
    ),
  )
}

/// Three times its width, or why nobody knows that.
const SOUND: &str = "(local.set $value (call $number_of (local.get $post) (global.get $width)))
  (if (f64.ne (local.get $value) (local.get $value))
    (then (drop (call $unknown (i32.const 0) (i32.const 2) (local.get $post) (global.get $width)))))
  (f64.mul (local.get $value) (f64.const 3))";

fn layout() -> loxodrome_schema::Layout {
  loxodrome_schema::read("schema.toml", SCHEMA).expect("the schema is sound")
}

/// The schema with this module beside it.
fn beside(measures: &[u8]) -> loxodrome_schema::Layout {
  let mut layout = layout();
  layout.take(measures).expect("no other one measures this");
  layout
}

/// A rule that wants 5 mm around each post, and takes that as it comes. It does
/// this before.
fn rule(edition: &Option<String>, before: &str) -> Vec<u8> {
  let mm = |count: i64| json!({"count": count, "unit": "mm", "of": "Length"});
  let post = |mut values: Value| {
    values["geometry"] = json!([0, 0]);
    json!([{"kind":"post","id":"A","values":values}])
  };
  let section = json!({
    "format": 3, "words_of_core": 3, "schema": layout().digest(), "measures": {"around": edition},
    "rule": {"numbers": [],
      "id": "post.around", "version": 1, "text": "Some.", "kind": "post", "link": null,
      "limit": {"name": "min_mm", "value": mm(5), "stricter": -1, "why": "So"}, "exceptions": [],
    },
    "examples": [
      {"name": "thin", "things": post(json!({"width": mm(1)})), "expect": [{"on": "A", "value": mm(3), "at": [0, 0], "shown": {}}]},
      {"name": "thick", "things": post(json!({"width": mm(2)})), "expect": []},
      {"name": "not known", "things": post(json!({})), "expect": [{"on": "A", "reason": "missing_value"}]},
    ],
  });
  module(
    "rule",
    &section,
    &format!(
      r#"(import "measure" "around" (func $around (param i32) (result f64)))
    (import "core" "why" (func $why (result i32)))
    (memory (export "memory") 1)
    (func (export "judge") (param $post i32) (param $other i32) (result i32) (local $value f64)
      {before} (drop (call $why))
      (local.set $value (call $around (local.get $post)))
      (if (f64.ne (local.get $value) (local.get $value)) (then
        (i32.store (i32.const 32) (i32.const 6)) (i32.store (i32.const 40) (call $why))
        (return (i32.const 2))))
      (f64.store (i32.const 16) (local.get $value)) (i32.store (i32.const 24) (i32.const -1)) (i32.const 0))"#
    ),
  )
}

/// The rule with this module, both on the schema as it is with it.
fn load(measures: &[u8]) -> Result<Rule, String> {
  let layout = beside(measures);
  let host = Host::new()?;
  let schema = layout.json();
  let opened = Measures::new(&host, &schema, measures)?;
  Rule::new(&host, &schema, &rule(&layout.measures["around"].edition, ""), &[opened])
}

#[track_caller]
fn refused<T>(said: Result<T, String>, text: &str) {
  let error = said.err().expect("it is refused");
  assert!(error.contains(text), "{error}");
}

#[test]
fn a_rule_gets_what_was_measured_and_why_not() {
  let mut rule = load(&around(SOUND)).expect("it can be loaded");
  assert_eq!(rule.check(), Ok(vec![]));
  rule.count();
  let rows = r#"{"crs":"OGC:CRS84","units": {"post": {"width": "mm"}}, "post": [{"id": "A", "geometry":[0,0], "width": 1}, {"id": "B", "geometry":[0,0]}]}"#;
  open_map(&beside(&around(SOUND)).json(), rows).expect("the map is sound");
  for times in 1..3 {
    let said = rule.all().expect("it judges");
    assert_eq!(said["findings"][0]["measured"], 3, "{said}");
    // As if the rule had read it.
    assert_eq!(
      said["gaps"],
      json!([{"rule": "post.around", "subjects":["B"],"key":"post.around/B", "reason": "missing_value", "about": "width"}])
    );
    let costs = rule.costs();
    let [cost] = costs.as_slice() else { panic!("{costs:?}") };
    // One word for the one, and two for the other.
    assert_eq!(
      (cost.name.as_str(), cost.calls, cost.words),
      ("around", 2 * times, 3 * times)
    );
    assert!((10..200).contains(&(cost.steps / times)), "{cost:?}");
  }
}

#[test]
fn a_gap_without_a_reason_is_refused() {
  refused(
    load(&around("(f64.const nan)")).and_then(|mut rule| rule.check()),
    "reason that nobody gave",
  );
  // Also if there was one for something that the rule did without.
  let twice = "(global.set $calls (i32.add (global.get $calls) (i32.const 1)))
    (if (result f64) (i32.and (global.get $calls) (i32.const 1))
      (then (drop (call $unknown (i32.const 4) (i32.const 1) (local.get $post) (i32.const 0))) (f64.const nan))
      (else (f64.const nan)))";
  let measures = around(twice);
  let layout = beside(&measures);
  let host = Host::new().expect("there is a host");
  let opened = Measures::new(&host, &layout.json(), &measures).expect("it fits");
  let twice = rule(
    &layout.measures["around"].edition,
    "(drop (call $around (local.get $post)))",
  );
  let rule = Rule::new(&host, &layout.json(), &twice, &[opened]);
  refused(rule.and_then(|mut rule| rule.check()), "reason that nobody gave");
}

#[test]
fn another_module_than_the_rule_was_built_with_is_refused() {
  let (sound, other) = (around(SOUND), around("(f64.const 1)"));
  let host = Host::new().expect("there is a host");
  let schema = beside(&sound).json();
  refused(Measures::new(&host, &schema, &other).map(|_| ()), "another edition");
  refused(
    Measures::new(&host, &layout().json(), &sound).map(|_| ()),
    "another edition",
  );
  let with =
    |edition: Option<String>, all: &[Measures]| Rule::new(&host, &schema, &rule(&edition, ""), all).map(|_| ());
  let edition = beside(&sound).measures["around"].edition.clone();
  refused(
    with(beside(&other).measures["around"].edition.clone(), &[]),
    "another edition of the measurement around",
  );
  refused(
    with(edition.clone(), &[]),
    "post.around calls around, and nobody handed over",
  );
  let opened = Measures::new(&host, &schema, &sound).expect("it fits");
  assert_eq!(with(edition, &[opened]), Ok(()));
  // It is sound, and open for the schema as it was with another module beside.
  let newer = beside(&other);
  let rule = rule(&newer.measures["around"].edition, "");
  let open = |layout: &loxodrome_schema::Layout, bytes| Measures::new(&host, &layout.json(), bytes).expect("it fits");
  let (old, new) = (open(&beside(&sound), &sound), open(&newer, &other));
  let judged = |all: &[Measures]| Rule::new(&host, &newer.json(), &rule, all).map(|_| ());
  refused(judged(std::slice::from_ref(&old)), "in the edition");
  assert_eq!(judged(&[old, new]), Ok(()));
}

#[test]
fn it_says_which_module_stopped() {
  let line = "(i32.store (i32.const 48) (i32.const 7)) (i32.store (i32.const 52) (i32.const 1024)) unreachable";
  refused(
    load(&around(line)).and_then(|mut rule| rule.check()),
    "post.around: it stopped at A: measures/posts.wat, line 7: it is square",
  );
  // Wasmtime charges the constants even though it folds away the drops.
  // Exhaust the full budget with fewer trips round the infinite loop.
  let work = "(drop (i32.const 1))".repeat(1024);
  let body = format!("(loop $on {work} (br $on)) unreachable");
  refused(
    load(&around(&body)).and_then(|mut rule| rule.check()),
    "it stopped at A: it takes more than",
  );
}

#[test]
fn a_measurement_calls_no_other() {
  let mut section = json!({"format": 3, "words_of_core": 3, "schema": null, "quantities": {"Length": {"um": 1}},
    "measures": {"around": {"takes": ["Post"], "gives": "Length", "may_be_none": false}}});
  let code = r#"(import "measure" "around" (func $around (param i32) (result f64))) (memory (export "memory") 1)
    (func (export "around") (param i32) (result f64) (call $around (local.get 0)))"#;
  refused(
    load(&module("measures", &section, code)),
    "it calls around, and a measurement can call no other one",
  );
  // It has to export what it says, with the types that belong to it.
  let memory = r#"(memory (export "memory") 1)"#;
  refused(load(&module("measures", &section, memory)), "does not export around");
  let wrong = r#"(memory (export "memory") 1) (func (export "around") (param f64) (result f64) (local.get 0))"#;
  refused(load(&module("measures", &section, wrong)), "another type in the module");
  section["measure"] = json!({});
  let host = Host::new().expect("there is a host");
  refused(
    Measures::new(&host, &layout().json(), &module("measures", &section, memory)).map(|_| ()),
    "unknown field",
  );
}

#[test]
fn a_function_with_another_type_than_declared_is_refused() {
  let text = r#"(memory (export "memory") 1) (func (export "around") (param i32) (result i32) (i32.const -1))"#;
  let section = json!({
    "format": 3, "words_of_core": 3, "schema": layout().digest(),
    "properties": [], "kinds": [], "texts": [], "files": [], "quantities": {"Length": {"um": 1}},
    "measures": {"around": {"takes": ["Post"], "gives": "Length", "may_be_none": false}},
  });
  refused(
    load(&module("measures", &section, text)),
    "around has another type in the module",
  );
  let two = text.replace(
    "(param i32) (result i32) (i32.const -1)",
    "(param i32 i32) (result f64) (f64.const 1)",
  );
  refused(
    load(&module("measures", &section, &two)),
    "around has another type in the module",
  );
  let bare = text
    .replace("(memory (export \"memory\") 1)", "")
    .replace("(result i32) (i32.const -1)", "(result f64) (f64.const 1)");
  refused(load(&module("measures", &section, &bare)), "no memory");
}

/// What `lox-schema` prints for rules is what the engine has.
#[test]
fn the_engine_has_what_is_declared_for_it() {
  macro_rules! types {
    ($($name:ident($($value:ident: $kind:ty),*) -> $gives:ty;)*) => {
      [$((stringify!($name), concat!($(stringify!($kind), " ",)* "-> ", stringify!($gives)))),*]
    };
  }
  let words = std::collections::HashMap::from(loxodrome_engine::each_word!(types));
  let layout = std::env::temp_dir().join(format!("lox-{}.toml", std::process::id()));
  std::fs::write(&layout, SCHEMA).expect("there is room");
  let printed = loxodrome_schema::print("typescript", layout.to_str().expect("it is text"));
  std::fs::remove_file(&layout).expect("it was there");
  let mut count = 0;
  for line in printed.expect("the schema is sound").lines() {
    let Some((_, line)) = line.split_once("\"core.") else {
      continue;
    };
    let mut parts = line.split('"');
    let (name, types) = (parts.next().unwrap_or_default(), parts.nth(1).unwrap_or_default());
    let long = types.replace('i', "i32 ").replace('d', "f64 ").replace('-', "-> ");
    assert_eq!(words.get(name).copied(), Some(long.trim_end()), "{name}");
    count += 1;
  }
  assert!(count >= 9, "{count}");
}

#[test]
fn a_worker_starts_the_checked_measurement_on_its_own_thread() {
  use std::fs;
  use std::path::PathBuf;
  use std::process::Command;
  let folder = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("worker-measure");
  fs::create_dir_all(&folder).unwrap();
  let bytes = around(SOUND);
  let layout = beside(&bytes);
  fs::write(folder.join("schema.json"), layout.json()).unwrap();
  fs::write(folder.join("read.wasm"), rule(&layout.measures["around"].edition, "")).unwrap();
  fs::write(folder.join("measure.wasm"), bytes).unwrap();
  fs::write(folder.join("map.json"),r#"{"crs":"OGC:CRS84","units":{"post":{"width":"mm"}},"post":[{"id":"A","geometry":[0,0],"width":1},{"id":"B","geometry":[0,0]}]}"#).unwrap();
  let run = |jobs| {
    Command::new(env!("CARGO_BIN_EXE_lox-judge"))
      .current_dir(&folder)
      .args([
        "--jobs",
        jobs,
        "--cost",
        "schema.json",
        "map.json",
        "read.wasm",
        "measure.wasm",
      ])
      .output()
      .unwrap()
  };
  let (serial, parallel) = (run("1"), run("2"));
  assert_eq!(parallel.status.code(), Some(4));
  assert_eq!(serial.stdout, parallel.stdout);
  assert!(String::from_utf8_lossy(&parallel.stderr).contains("around: 2 calls"));
}

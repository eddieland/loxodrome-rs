//! What is counted, and that looking on changes no answer. That names and lines
//! are those of the author, for each language, is tried in `tests/profile.mjs`.

use std::path::Path;
use std::time::Duration;

use loxodrome_profile::{Counter, Profile, table};
use serde_json::{Value, json};

const SCHEMA: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/../tests/park/schema.toml");

fn layout() -> String {
  loxodrome_schema::open(SCHEMA).expect("the schema is sound").json()
}

/// A rule on frames whose `judge` has this body, after which it measured 1 mm.
fn module(version: i32, body: &str) -> Vec<u8> {
  module_with(version, body, "", None, None)
}

/// The same with more parts, and built for another schema.
fn module_with(version: i32, body: &str, parts: &str, schema: Option<&str>, link: Option<&str>) -> Vec<u8> {
  let layout = loxodrome_schema::open(SCHEMA).expect("the schema is sound");
  let section = json!({
    "format": 3, "words_of_core": 3, "schema": schema.unwrap_or(&layout.digest()), "words": {},
    "properties": [], "kinds": [], "texts": [], "labels": [], "files": ["rules/some.wat"], "examples": [],
    "rule": {"numbers": [],
      "id": "frame.some", "version": version, "text": "Some.", "kind": "frame", "link": link, "exceptions": [],
      "limit": {"name": "min_mm", "value": {"count": 5, "unit": "mm", "of": "Length"}, "stricter": -1, "why": "So"},
    },
  });
  let section = section.to_string().replace('\\', "\\\\").replace('"', "\\\"");
  let all = format!(
    r#"(module
      (import "core" "line_new" (func $line (result i32)))
      (import "core" "line_extend" (func $extend (param i32 i32 i32) (result i32)))
      (import "core" "line_add" (func $append (param i32 i32) (result i32)))
      (import "core" "line_length" (func $line_length (param i32) (result f64)))
      (import "core" "position_count" (func $position_count (param i32) (result i32)))
      (import "core" "place_on" (func $place_on (param i32 i32) (result i32)))
      (import "core" "place_distance" (func $place_distance (param i32 i32) (result f64)))
      (import "core" "list_new" (func $new (result i32)))
      (import "core" "list_add" (func $add (param i32 f64) (result i32)))
      (import "core" "along_open" (func $open (param i32 i32 i32) (result i32)))
      (import "core" "along_slice" (func $slice (param i32 i32 f64 f64) (result i32)))
      (import "core" "along_stat" (func $stat (param i32 i32 f64) (result f64)))
      (memory (export "memory") 1)
      (global $calls (mut i32) (i32.const 0))
      (func (export "judge") (param $one i32) (param $other i32) (result i32) (local $n i32) (local $p i32) (local $before f64)
        (f64.store (i32.const 16) (f64.const 1000)) (i32.store (i32.const 24) (i32.const -1)) {body} (i32.const 0))
      {parts}
      (@custom "rule" "{section}"))"#
  );
  wat::parse_str(all).expect("the module is sound")
}

/// Ask with this body so many times.
fn times(count: u32, body: &str) -> String {
  format!(
    "(local.set $n (i32.const 0)) (loop $on {body} (local.set $n (i32.add (local.get $n) (i32.const 1)))
      (br_if $on (i32.lt_s (local.get $n) (i32.const {count}))))"
  )
}

/// Nets of 2, 3 and 4 positions.
const ROWS: &str = r#"{"crs":"OGC:CRS84","net": [
  {"id": "A", "geometry":[[0,0],[0,1000]]},
  {"id": "B", "geometry":[[0,0],[0,1000],[0,2000]]},
  {"id": "C", "geometry":[[0,0],[0,1000],[0,2000],[0,3000]]}
]}"#;

fn look(module: &[u8], before: Option<&[u8]>) -> Value {
  let mut profile = Profile::new(&layout(), &[(module, before)], &[], 3).expect("the rule fits");
  profile
    .look_at("some", ROWS, 1, Duration::ZERO)
    .expect("the map is sound");
  let (report, flame) = profile.finish(Path::new("."), &[]);
  assert!(!table(&report).is_empty() && flame["profiles"].is_array());
  report["rules"][0].clone()
}

fn word<'a>(rule: &'a Value, name: &str) -> &'a Value {
  let all = rule["words"].as_array().expect("a list");
  all.iter().find(|one| one["word"] == name).expect("it asks this word")
}

#[test]
fn it_counts_what_is_asked_and_what_is_asked_again() {
  let rule = look(
    &module(1, &times(40, "(drop (call $line_length (local.get $one)))")),
    None,
  );
  let length = word(&rule, "line_length");
  assert_eq!(
    (&length["calls"], &length["again"], &length["each"]),
    (&json!(120), &json!(117), &json!(40.0))
  );
  assert_eq!(
    (&rule["things"], &rule["judged"], &rule["findings"]),
    (&json!(3), &json!(3), &json!(3))
  );
  assert_eq!(
    (&rule["again"][0]["times"], &rule["again"][0]["word"]),
    (&json!(40), &json!("line_length"))
  );
  // Each time it went through all positions.
  let worst = rule["each"]["worst"].as_array().expect("a list");
  let four = worst
    .iter()
    .find(|one| one["ids"] == json!(["C"]))
    .expect("it was judged");
  assert_eq!(
    (&four["positions_read"], &four["gone_through"], &four["calls"]),
    (&json!(4), &json!(160), &json!(40))
  );
}

#[test]
fn a_place_is_the_same_whatever_its_number() {
  let place = |at: &str| format!("(call $place_on (local.get $one) {at})");
  let ask = |at: &str| format!("(drop (call $place_distance {} {}))", place("(i32.const 0)"), place(at));
  let same = look(&module(1, &times(10, &ask("(i32.const 1)"))), None);
  assert_eq!(word(&same, "place_distance")["again"], json!(27));
  // Each time to another position, as far as there are any.
  let others = look(&module(1, &times(2, &ask("(local.get $n)"))), None);
  assert_eq!(word(&others, "place_distance")["again"], json!(0));
  assert_eq!(word(&others, "place_on")["again"], json!(6));
}

#[test]
fn an_older_module_shows_what_changed() {
  let (much, little) = (times(10, "(drop (call $line_length (local.get $one)))"), "");
  let rule = look(&module(2, little), Some(&module(1, &much)));
  let changed = &rule["compared"][0];
  assert_eq!(changed["finds_the_same"], json!(true));
  assert_eq!(changed["now_steps"], rule["steps"]);
  let was = changed["was_steps"].as_u64().expect("steps before");
  let now = changed["now_steps"].as_u64().expect("steps now");
  assert!(was > now && now > 0, "{changed}");
  let other = "(f64.store (i32.const 16) (f64.const 2000))";
  let changed = &look(&module(2, other), Some(&module(1, little)))["compared"][0];
  assert_eq!(changed["finds_the_same"], json!(false));
  assert_eq!(
    changed["differs"],
    json!({
      "findings": {"only_before": 3, "only_now": 3},
      "no_verdict": {"only_before": 0, "only_now": 0},
      "not_in_data": {"only_before": 0, "only_now": 0},
    })
  );
}

#[test]
fn what_a_rule_did_before_it_stopped_is_there() {
  let body = "(global.set $calls (i32.add (global.get $calls) (i32.const 1)))
    (drop (call $line_length (local.get $one)))
    (if (i32.eq (global.get $calls) (i32.const 2)) (then unreachable))";
  let rule = look(&module(1, body), None);
  assert!(
    rule["stopped"]
      .as_str()
      .is_some_and(|why| why.contains("it stopped at B")),
    "{rule}"
  );
  assert_eq!(word(&rule, "line_length")["calls"], json!(2));
  assert_eq!(rule["cost"], json!(null));
}

#[test]
fn what_starts_a_module_is_apart() {
  // Only the first call does more work. Later calls should cost the same.
  let run = |count| {
    let body = format!(
      "(if (i32.eqz (global.get $calls)) (then {})) (global.set $calls (i32.const 1))",
      times(count, "")
    );
    look(&module(1, &body), None)
  };
  let (short, long) = (run(1), run(1000));
  let start = |rule: &Value| rule["cost"]["start_steps"].as_f64().expect("start steps");
  assert!(start(&long) > start(&short));
  assert_eq!(long["cost"]["steps"], short["cost"]["steps"]);
  assert!(long["split_ms"]["start"].is_number());
}

const TRAP: &str = "(unreachable)";

#[test]
fn a_rule_that_stops_is_compared_with_nothing() {
  let works = times(10_000, "(drop (call $line_length (local.get $one)))");
  let stopped = look(&module(2, TRAP), Some(&module(1, &works)));
  assert_eq!(stopped["compared"], json!([]));
  // And where the one before stopped, that is said of it alone.
  let mended = look(&module(2, &works), Some(&module(1, TRAP)));
  assert_eq!((&mended["stopped"], &mended["judged"]), (&Value::Null, &json!(3)));
  let why = mended["compared"][0]["why_not"].as_str();
  assert!(why.is_some_and(|why| why.contains("it stopped at A")), "{mended}");
}

#[test]
fn an_older_module_for_another_schema_is_left_out() {
  let older = module_with(1, "", "", Some("0000000000000000"), None);
  let rule = look(&module(2, ""), Some(&older));
  let why = rule["compared"][0]["why_not"].as_str();
  assert!(
    rule["judged"] == json!(3) && why.is_some_and(|why| why.contains("another schema")),
    "{rule}"
  );
}

#[test]
fn a_stop_keeps_the_time_of_the_maps_before() {
  // Do the work only on the completed map. Z stops before the loop.
  let body = format!(
    "(if (f64.gt (call $line_length (local.get $one)) (f64.const 5000000)) (then unreachable)) {}",
    times(500_000, "")
  );
  let long = r#"{"crs":"OGC:CRS84","net": [{"id": "Z", "geometry":[[0,0],[0,9000000]]}]}"#;
  let mut profile = Profile::new(&layout(), &[(&module(1, &body), None)], &[], 3).expect("the rule fits");
  profile
    .look_at("short", ROWS, 2, Duration::ZERO)
    .expect("the map is sound");
  let (before, _) = profile.finish(Path::new("."), &[]);
  profile
    .look_at("long", long, 2, Duration::ZERO)
    .expect("the map is sound");
  let (after, _) = profile.finish(Path::new("."), &[]);
  let (first, all) = (&before["rules"][0], &after["rules"][0]);
  assert!(
    all["stopped"]
      .as_str()
      .is_some_and(|why| why.contains("it stopped at Z")),
    "{all}"
  );
  assert_eq!(all["judged"], json!(4));
  assert_eq!(word(all, "line_length")["calls"], json!(4));
  // Only completed maps contribute steps. The stop adds to every existing run.
  assert!(first["steps"].as_u64().is_some_and(|steps| steps > 0));
  assert_eq!(all["steps"], first["steps"]);
  let runs = first["runs_ms"].as_array().expect("runs before the stop");
  let totals = all["runs_ms"].as_array().expect("runs after the stop");
  assert_eq!((runs.len(), totals.len()), (3, 3));
  for (run, total) in runs.iter().zip(totals) {
    assert!(
      total.as_f64().expect("total") >= run.as_f64().expect("first map"),
      "{total} < {run}"
    );
  }
}

#[test]
fn odd_modules_stop_nobody() {
  // One asks as it starts, before there is a thing. One says that it has a
  // script, and gives an address outside of its memory.
  let asks = "(func $first (drop (call $line_length (i32.const 0)))) (start $first)";
  let script = r#"(func (export "frames") (result i32) (i32.const -2))
    (func (export "function") (param i32 i32) (result i32) (i32.const -2))"#;
  for parts in [asks, script] {
    let rule = look(&module_with(1, &times(100_000, ""), parts, None, None), None);
    assert_eq!((&rule["stopped"], &rule["judged"]), (&Value::Null, &json!(3)), "{rule}");
  }
}

#[test]
fn a_map_without_such_a_thing_is_no_measurement() {
  let mut profile = Profile::new(&layout(), &[(&module(1, ""), None)], &[], 3).expect("the rule fits");
  profile
    .look_at("none", r#"{"crs":"OGC:CRS84"}"#, 1, Duration::ZERO)
    .expect("the map is sound");
  let text = table(&profile.finish(Path::new("."), &[]).0);
  assert!(text.contains("Nothing was judged"), "{text}");
}

#[test]
fn a_rule_may_take_what_its_budget_gives_it() {
  // 48 MB, of which a rule usually has 32.
  let grows = "(if (i32.eqz (global.get $calls)) (then (global.set $calls (i32.const 1))
    (if (i32.eq (memory.grow (i32.const 768)) (i32.const -1)) (then unreachable))))";
  let module = module(1, grows);
  let stopped = |budgets: &loxodrome_host::Budgets| {
    let mut profile = Profile::new(&layout(), &[(&module, None)], &[], 1).expect("the rule fits");
    profile.allow(budgets);
    profile
      .look_at("some", ROWS, 1, Duration::ZERO)
      .expect("the map is sound");
    profile.finish(Path::new("."), &[]).0["rules"][0]["stopped"].clone()
  };
  assert!(stopped(&loxodrome_host::Budgets::new()).is_string());
  let file = std::env::temp_dir().join(format!("lox-profile-budgets-{}.toml", std::process::id()));
  std::fs::write(&file, "[\"frame.some\"]\ntimes = 2\nwhy = \"It keeps much.\"\n").expect("a file");
  let mut given = vec!["--budgets".to_owned(), file.display().to_string()];
  let budgets = loxodrome_host::budgets_given(&mut given).expect("sound budgets");
  assert_eq!(stopped(&budgets), Value::Null);
}

/// What a rule with this body costs on the map, as it is written down.
fn cost(body: &str, maps: usize) -> Value {
  let mut counter = Counter::new(&layout(), &module(1, body), &[]).expect("the rule fits");
  for _ in 0..maps {
    let map = loxodrome_host::open_map(&layout(), ROWS).expect("the map is sound");
    counter.look_at().expect("it judges all");
    loxodrome_engine::session::drop_map(map);
  }
  counter.each()
}

#[test]
fn a_cost_is_the_same_each_time_and_without_what_starts_a_module() {
  let length = "(drop (call $line_length (local.get $one)))";
  let once = cost(length, 1);
  assert_eq!(once, cost(length, 1));
  // Two maps cost as much for each thing as one.
  let mut twice = cost(length, 2);
  assert_eq!((&once["judged"], &twice["judged"]), (&json!(2), &json!(4)));
  twice["judged"] = json!(2);
  assert_eq!(once, twice);
  assert_eq!((&once["words"], &once["positions"]), (&json!(1.0), &json!(3.5)));
  let thrice = cost(&times(3, length), 1);
  assert_eq!((&thrice["words"], &thrice["positions"]), (&json!(3.0), &json!(10.5)));
  assert!(thrice["ns"].as_f64() > once["ns"].as_f64());
  let starts = format!(
    "(if (i32.eqz (global.get $calls)) (then {})) (global.set $calls (i32.const 1)) {length}",
    times(10_000, "")
  );
  let starts = cost(&starts, 1);
  assert!(starts["start_steps"].as_f64() > Some(10_000.0), "{starts}");
  assert!(starts["steps"].as_f64() < Some(100.0), "{starts}");
}

#[test]
fn a_cost_says_if_it_grows_faster_than_a_thing() {
  let nets = (1..100).map(|net| {
    let at: Vec<_> = (0..net * 2).map(|x| json!([x * 1000, net * 9000])).collect();
    json!({"id": format!("N{net}"), "geometry":at})
  });
  let rows = json!({"crs":"OGC:CRS84","net": nets.collect::<Vec<_>>()}).to_string();
  let twice = |body: &str| {
    let mut counter = Counter::new(&layout(), &module(1, body), &[]).expect("the rule fits");
    let map = loxodrome_host::open_map(&layout(), &rows).expect("the map is sound");
    counter.look_at().expect("it judges all");
    loxodrome_engine::session::drop_map(map);
    counter.each()["twice"].as_f64()
  };
  let length = "(drop (call $line_length (local.get $one)))";
  assert_eq!(twice(length), None);
  // As often as the net has positions, and each goes through all of them.
  let each = format!(
    "(local.set $n (call $position_count (local.get $one))) (loop $on {length}
      (local.set $n (i32.sub (local.get $n) (i32.const 1))) (br_if $on (local.get $n)))"
  );
  let twice = twice(&each).expect("it is steep");
  assert!((3.5..4.5).contains(&twice), "{twice}");
}

#[test]
fn repeated_profiles_depend_on_the_lines_and_arguments_not_the_handles() {
  let body = r#"
    (local.set $n (call $new))
    (drop (call $add (local.get $n) (f64.const 0)))
    (local.set $n (call $open (i32.const 0) (local.get $n) (local.get $n)))
    (drop (call $stat (local.get $n) (i32.const 0) (f64.const 0)))
    (drop (call $stat (local.get $n) (i32.const 0) (f64.const 0)))
    (drop (call $stat (local.get $n) (i32.const 2) (f64.convert_i32_s (local.get $one))))"#;
  let bytes = module(1, body);
  let mut profile = Profile::new(&layout(), &[(&bytes, None)], &[], 1).unwrap();
  for map in ["first", "second"] {
    profile.look_at(map, ROWS, 2, Duration::ZERO).unwrap();
  }
  let (report, _) = profile.finish(Path::new("."), &[]);
  let rule = &report["rules"][0];
  let across = rule["across"].as_array().unwrap();
  let find = |name: &str| across.iter().find(|one| one["word"] == name).unwrap();
  assert_eq!(find("along_open")["repeats"], 4);
  assert_eq!(find("along_stat")["repeats"], 4);
  assert_eq!(find("along_stat")["calls"], 18);
  assert_eq!(word(rule, "along_stat")["again"], 6);
  assert_eq!(find("along_stat")["lines"][0]["repeats"], 4);
  assert!(find("along_stat")["ms"].is_number());
  assert!(table(&report).contains("across judgements"));
}

#[test]
fn equal_means_repeat_within_one_judgement_even_on_fresh_slices() {
  let body = r#"
    (local.set $n (call $new))
    (drop (call $add (local.get $n) (f64.const 0)))
    (local.set $p (call $open (i32.const 0) (local.get $n) (local.get $n)))
    (local.set $n (call $slice (local.get $p) (i32.const 0) (f64.const 10) (f64.const 0)))
    (drop (call $stat (local.get $n) (i32.const 0) (f64.const 0)))
    (local.set $n (call $slice (local.get $p) (i32.const 0) (f64.const 10) (f64.const 0)))
    (drop (call $stat (local.get $n) (i32.const 0) (f64.const 0)))"#;
  let rule = look(&module(1, body), None);
  assert_eq!(rule["repeats_lower_bound"], false);
  assert!(table(&json!({"rules": [rule]})).contains("50 %  along_stat"));
  for name in ["along_slice", "along_stat"] {
    let one = word(&rule, name);
    assert_eq!(one["calls"], 6);
    assert_eq!(one["again"], 3);
    let across = rule["across"]
      .as_array()
      .unwrap()
      .iter()
      .find(|one| one["word"] == name)
      .unwrap();
    assert_eq!(across["repeats"], 2);
    let again = rule["again"]
      .as_array()
      .unwrap()
      .iter()
      .find(|one| one["word"] == name)
      .unwrap();
    assert_eq!(again["times"], 2);
    assert_eq!(again["of"], "");
  }
}

#[test]
fn keep_counting_calls_and_known_repeats_after_the_limit() {
  // A common question before and after a different run of 12,000 per thing.
  let common = "(drop (call $stat (local.get $p) (i32.const 0) (f64.const 0)))";
  let distinct = times(
    12_000,
    r#"(drop (call $stat (local.get $p) (i32.const 2)
    (f64.convert_i32_u (i32.add (i32.mul (local.get $one) (i32.const 12000)) (local.get $n)))))"#,
  );
  let body = format!(
    r#"
    (local.set $n (call $new))
    (drop (call $add (local.get $n) (f64.const 0)))
    (local.set $p (call $open (i32.const 0) (local.get $n) (local.get $n)))
    {common} {distinct} {common}"#
  );
  let bytes = module(1, &body);
  let mut profile = Profile::new(&layout(), &[(&bytes, None)], &[], 1).unwrap();
  profile.look_at("some", ROWS, 1, Duration::ZERO).unwrap();
  let (report, _) = profile.finish(Path::new("."), &[]);
  let rule = &report["rules"][0];
  assert_eq!(word(rule, "along_stat")["calls"], 36_006);
  assert_eq!(word(rule, "along_stat")["again"], 3);
  let stats = rule["across"]
    .as_array()
    .unwrap()
    .iter()
    .find(|one| one["word"] == "along_stat")
    .unwrap();
  assert_eq!(stats["calls"], 36_006);
  assert_eq!(stats["repeats"], 2);
  // One list prefix, one profile and one common mean also need entries.
  assert_eq!(rule["repeat_limit"], 32_768);
  assert_eq!(stats["untracked"], 36_000 + 3 - 32_768);
  assert_eq!(stats["lines"][0]["untracked"], stats["untracked"]);
  assert_eq!(rule["repeats_lower_bound"], true);
  assert!(table(&report).contains("lower bound"));
}

#[test]
fn a_joined_line_can_grow_between_two_calls() {
  let body = r#"
    (local.set $p (call $line))
    (local.set $n (call $place_on (local.get $one) (i32.const 0)))
    (drop (call $extend (local.get $p) (local.get $n) (call $place_on (local.get $one) (i32.const 1))))
    (local.set $before (call $line_length (local.get $p)))
    (drop (call $place_distance (local.get $n) (call $place_on (local.get $p) (i32.const -1))))
    (drop (call $append (local.get $p) (local.get $n)))
    (if (f64.le (call $line_length (local.get $p)) (local.get $before)) (then unreachable))
    (drop (call $place_distance (local.get $n) (call $place_on (local.get $p) (i32.const -1))))
    (local.set $n (call $new))
    (drop (call $add (local.get $n) (f64.convert_i32_u (local.get $p))))
    (local.set $p (call $open (i32.const 0) (local.get $n) (local.get $n)))
    (drop (call $stat (local.get $p) (i32.const 0) (f64.const 0)))
    (drop (call $stat (local.get $p) (i32.const 0) (f64.const 0)))"#;
  let rule = look(&module(1, body), None);
  assert_eq!(rule["stopped"], Value::Null);
  assert_eq!(word(&rule, "line_length")["calls"], 6);
  assert_eq!(word(&rule, "along_stat")["calls"], 6);
  for name in ["line_length", "place_on", "place_distance", "along_stat"] {
    assert_eq!(word(&rule, name)["again"], 0, "{name}");
  }
  assert_eq!(rule["across"], json!([]));
  assert!(table(&json!({"rules": [rule]})).contains("temporary lines"));
}

#[test]
fn each_occurrence_of_a_written_link_is_a_judgement() {
  let rows = r#"{"crs":"OGC:CRS84",
    "net":[{"id":"N","geometry":[[0,0],[0,1000]],"posts":["P","P"]}],
    "post":[{"id":"P","geometry":[0,0]}]}"#;
  let body = times(3, "(drop (call $line_length (local.get $one)))");
  let bytes = module_with(1, &body, "", None, Some("posts"));
  let mut profile = Profile::new(&layout(), &[(&bytes, None)], &[], 1).unwrap();
  profile.look_at("links", rows, 1, Duration::ZERO).unwrap();
  let (report, _) = profile.finish(Path::new("."), &[]);
  let rule = &report["rules"][0];
  assert_eq!(rule["judged"], 2);
  let length = word(rule, "line_length");
  assert_eq!(length["calls"], 6);
  assert_eq!(length["again"], 4);
  assert_eq!(length["each"], 3.0);
  assert_eq!(rule["across"][0]["calls"], 6);
  assert_eq!(rule["across"][0]["repeats"], 1);
  assert_eq!(rule["each"]["count"], 2);
  for link in rule["each"]["worst"].as_array().unwrap() {
    assert_eq!(link["ids"], json!(["N", "P"]));
    assert_eq!(link["calls"], 3);
  }
}

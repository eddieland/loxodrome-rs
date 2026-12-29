//! What `lox-try` says of rules that are weak, and not only of wrong ones.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use serde_json::{Value, json};

const SCHEMA: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/../tests/park/schema.toml");
/// The depth of a pit, or no verdict, or nothing if there is no sand.
const DEPTH: &str = r"(local $depth f64)
  (local.set $depth (call $number_of (local.get $first) (global.get $property)))
  (if (f64.ne (local.get $depth) (local.get $depth)) (then
    (i32.store (i32.const 36) (i32.const 2)) (i32.store (i32.const 40) (local.get $first)) (return (i32.const 2))))
  (if (f64.eq (local.get $depth) (f64.const inf)) (then (return (i32.const 1))))
  (f64.store (i32.const 16) (local.get $depth)) (i32.store (i32.const 24) (i32.const -1))";

fn mm(count: i64) -> Value {
  json!({"count": count, "unit": "mm", "of": "Length"})
}

fn pit(id: &str, depth: Option<i64>) -> Value {
  let values = depth.map_or(json!({}), |depth| json!({"depth": mm(depth)}));
  let mut values = values;
  values["geometry"] = json!({"shell":[[0,0],[2,0],[0,2]]});
  json!({"kind":"pit","id":id,"values":values})
}

/// An example with a pit, and whether it fails.
fn example(depth: i64, fails: bool) -> Value {
  let expect = json!([{"on": "A", "value": mm(depth), "at": [0, 0], "shown": {}}]);
  let expect = if fails { expect } else { json!([]) };
  json!({"name": format!("{depth} mm"), "things": [pit("A", Some(depth))], "expect": expect})
}

/// What it says of a rule that wants so much sand in each pit, on a map with
/// pits of these depths in millimeters. None: nobody knows it.
#[track_caller]
fn tried(name: &str, limit: (&str, i64), examples: &[Value], body: &str, map: &[Option<i64>]) -> Value {
  let about = json!({
    "properties": [["pit", "depth"]],
    "rule": {"numbers": [],
      "id": "pit.deep", "version": 1, "text": "Deep.", "kind": "pit", "link": null,
      "limit": {"name": limit.0, "value": mm(limit.1), "stricter": -1, "why": "So"}, "exceptions": [],
    },
    "examples": examples,
  });
  told(name, about, body, &pits(map))
}

fn pits(depths: &[Option<i64>]) -> Value {
  let pit = |(at, depth): (usize, &Option<i64>)| {
    let north = at as i64 * 10_000;
    let at_most = json!([[0, north], [2_000, north], [0, north + 2_000]]);
    let id = format!("pit-{at}");
    depth.map_or(
      json!({"id": id, "geometry": {"shell":at_most}}),
      |depth| json!({"id": id, "geometry": {"shell":at_most}, "depth": depth}),
    )
  };
  let pits: Vec<_> = depths.iter().enumerate().map(pit).collect();
  json!({"crs":"OGC:CRS84","units": {"pit": {"depth": "mm"}}, "pit": pits})
}

/// What it says of any rule, from what that says about itself, and a map.
#[track_caller]
fn told<'a>(name: &str, about: Value, body: &str, map: impl Into<Option<&'a Value>>) -> Value {
  let said = run(name, about, body, map.into(), true);
  let told: Value = serde_json::from_slice(&said.stdout).expect("it says JSON");
  assert_eq!(said.status.success(), told["wrong"].is_null(), "{told:#}");
  told
}

fn run(name: &str, about: Value, body: &str, map: Option<&Value>, as_json: bool) -> Output {
  let layout = loxodrome_schema::open(SCHEMA).expect("the schema is sound");
  let mut section = json!({
    "format": 3, "words_of_core": 3, "schema": layout.digest(), "words": {}, "kinds": [], "texts": [], "labels": [],
    "files": ["rules/some.py"],
  });
  for (key, value) in about.as_object().expect("it is an object") {
    section[key] = value.clone();
  }
  let text = section.to_string().replace('\\', "\\\\").replace('"', "\\\"");
  let module = format!(
    r#"(module (import "core" "number_of" (func $number_of (param i32 i32) (result f64)))
      (import "core" "link_count" (func $link_count (param i32 i32) (result i32)))
      (import "core" "name" (func $name (param i32) (result i32)))
      (import "core" "area_size" (func $area_size (param i32) (result f64)))
      (import "property" "0" (global $property i32)) (memory (export "memory") 1) (global $most (mut f64) (f64.const 0))
      (func (export "judge") (param $first i32) (param $second i32) (result i32) {body})
      (@custom "rule" "{text}"))"#
  );
  let folder = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(name);
  fs::create_dir_all(&folder).expect("there is room");
  let write = |file: &str, bytes: &[u8]| {
    let path = folder.join(file);
    fs::write(&path, bytes).expect("there is room");
    path
  };
  let budgets = "[\"pit.deep\"]\ntimes = 10\nwhy = \"All pairs.\"";
  let budgets = name
    .ends_with("-and-why")
    .then(|| write("budgets.toml", budgets.as_bytes()));
  Command::new(env!("CARGO_BIN_EXE_lox-try"))
    .args(budgets.iter().flat_map(|file| [Path::new("--budgets"), file]))
    .args(as_json.then_some("--json"))
    .arg(write("schema.json", layout.json().as_bytes()))
    .arg(
      map
        .map(|rows| write("map.json", rows.to_string().as_bytes()))
        .unwrap_or_default(),
    )
    .arg(write(
      "rule.wasm",
      &wat::parse_str(module).expect("the module is sound"),
    ))
    .output()
    .expect("it runs")
}

#[track_caller]
fn says(told: &Value, list: &str, texts: &[&str]) {
  let all = told[list].as_array().cloned().unwrap_or_default();
  let each = |(one, text): (&Value, &&str)| one.as_str().is_some_and(|one| one.contains(text));
  assert!(all.len() == texts.len() && all.iter().zip(texts).all(each), "{told:#}");
}

fn sound() -> Vec<Value> {
  vec![example(200, false), example(199, true)]
}

const SOME: [Option<i64>; 4] = [Some(150), Some(250), Some(300), None];

#[test]
fn a_sound_rule_and_what_it_measured() {
  let body = format!("{DEPTH} (i32.const 0)");
  let told = tried("sound", ("min_depth_mm", 200), &sound(), &body, &SOME);
  says(&told, "wrong", &[]);
  says(&told, "look", &[]);
  let map = &told["map"];
  assert_eq!(
    [&map["judged"], &map["findings"], &map["no_verdict"]],
    [4, 1, 1],
    "{map:#}"
  );
  assert_eq!([&map["lowest"], &map["highest"]], ["150 mm", "300 mm"]);
  let cost = &told["cost"];
  assert_eq!(cost["questions"], 1.0, "{cost}");
  assert!(
    cost["steps"].as_f64().is_some_and(|steps| steps > 5.0 && steps < 50.0),
    "{cost}"
  );
  assert_eq!(map["fail"], json!([["pit-0", "150 mm", "200 mm (min_depth_mm)"]]));
  assert_eq!(map["nearly_fail"][0], json!(["pit-1", "250 mm", "200 mm"]));
}

#[test]
fn a_gap_with_a_slash_in_its_id_is_not_a_near_pass() {
  let about = json!({
    "properties": [["chute", "staffed"]],
    "rule": {
      "id": "chute.clear", "version": 1, "text": "Clear.", "kind": "chute", "numbers": [],
      "limit": {"name": "min_width_mm", "value": mm(100), "stricter": -1, "why": "Space"},
      "exceptions": [{"where": {"staffed": true}, "limit": mm(50)}],
    },
    "examples": [{
      "name": "Unstaffed", "things": [{"id": "A", "kind": "chute", "values": {"geometry":[[0,0,null],[2,0,null]],"staffed": false}}],
      "expect": [{"on": "A", "value": mm(75), "at": [0, 0]}],
    }],
  });
  let map = json!({"crs":"OGC:CRS84","chute": [
    {"id": "c/one", "geometry": [[0,0,null],[2000,0,null]]},
    {"id": "staffed", "geometry": [[0,0,null],[2000,0,null]], "staffed": true},
  ]});
  let body = "(f64.store (i32.const 16) (f64.const 75000)) (i32.store (i32.const 24) (i32.const -1)) (i32.const 0)";
  let report = told("gap-with-slash", about, body, &map);
  assert_eq!(report["map"]["no_verdict"], 1, "{report:#}");
  assert_eq!(
    report["map"]["nearly_fail"],
    json!([["staffed", "75 mm", "50 mm"]]),
    "{report:#}"
  );
}

#[test]
fn what_a_finding_names_beside_the_thing() {
  let next = "(if (f64.eq (local.get $depth) (f64.const 150000)) (then (drop (call $name (i32.const 1)))))";
  let body = format!("{DEPTH} {next} (i32.const 0)");
  let told = tried("names", ("min_depth_mm", 200), &sound(), &body, &SOME);
  assert_eq!(
    told["map"]["fail"],
    json!([["pit-0", "150 mm", "200 mm (min_depth_mm)", "pit-1"]])
  );
}

#[test]
fn examples_that_would_not_notice_another_limit() {
  let body = format!("{DEPTH} (i32.const 0)");
  let far = [example(500, false), example(10, true)];
  let told = tried("weak", ("min_depth_mm", 200), &far, &body, &SOME);
  says(&told, "wrong", &[]);
  says(
    &told,
    "look",
    &[
      "a limit of 180 mm in place of 200 mm",
      "a limit of 220 mm in place of 200 mm",
    ],
  );
}

#[test]
fn a_limit_counted_in_units_as_large_as_itself() {
  let body = format!("{DEPTH} (i32.const 0)");
  let examples = [example(1000, false), example(0, true)];
  // 700 mm is 1 m, rounded.
  let told = tried(
    "lost",
    ("min_depth_m", 1000),
    &examples,
    &body,
    &[Some(700), Some(2000)],
  );
  says(&told, "wrong", &["such as pit-0 with 0.7 m"]);
  assert!(
    told["wrong"][0]
      .as_str()
      .is_some_and(|text| text.ends_with("Call it min_depth_cm")),
    "{told:#}"
  );
  let told = tried(
    "coarse",
    ("min_depth_m", 1000),
    &examples,
    &body,
    &[Some(400), Some(2000)],
  );
  says(&told, "wrong", &[]);
  says(&told, "look", &["0.6 m passes as 1 m"]);
}

#[test]
fn a_rule_that_remembers() {
  // The deepest pit so far. Each example has one pit only.
  let body = format!(
    "{DEPTH} (global.set $most (f64.max (global.get $most) (local.get $depth)))
    (f64.store (i32.const 16) (global.get $most)) (i32.const 0)"
  );
  let told = tried("remembers", ("min_depth_mm", 200), &sound(), &body, &SOME);
  says(&told, "wrong", &["when the things of the map come in another order"]);
}

#[test]
fn what_nobody_knows_taken_for_enough() {
  let body = format!(
    "{} (i32.const 0)",
    DEPTH.replace("(return (i32.const 2))", "(return (i32.const 1))")
  );
  let told = tried("unknown", ("min_depth_mm", 200), &sound(), &body, &SOME);
  says(&told, "wrong", &["if nobody knows pit.depth, it passes"]);
}

#[test]
fn what_nobody_knows_taken_for_none() {
  // It gives 0, where it should say that nobody knows.
  let body = "(local $depth f64) (local.set $depth (call $number_of (local.get $first) (global.get $property)))
    (if (f64.ne (local.get $depth) (local.get $depth)) (then (local.set $depth (f64.const 0))))
    (f64.store (i32.const 16) (local.get $depth)) (i32.store (i32.const 24) (i32.const -1)) (i32.const 0)";
  let told = tried("taken-for-none", ("min_depth_mm", 200), &sound(), body, &SOME);
  says(&told, "wrong", &[]);
  says(
    &told,
    "look",
    &["example 200 mm: if nobody knows pit.depth, it is a finding"],
  );
  let none = told["look"][0].to_string().contains("only null says");
  assert!(none, "the schema has null for it: {told:#}");
}

/// A chute that ends in a pit, for rules on that link.
fn into(depth: i64, fails: bool) -> Value {
  let mut one = example(depth, fails);
  one["things"] = json!([
    {"kind": "chute", "id": "C", "values":{"geometry":[[0,0,null],[4,0,null]],"into": "A"}},
    pit("A", Some(depth)),
  ]);
  if fails {
    one["expect"][0]["on"] = json!("C/A");
  }
  one
}

#[test]
fn what_nobody_knows_of_the_other_end() {
  let body = "(local $depth f64) (local.set $depth (call $number_of (local.get $second) (global.get $property)))
    (if (f64.ne (local.get $depth) (local.get $depth)) (then (local.set $depth (f64.const 0))))
    (f64.store (i32.const 16) (local.get $depth)) (i32.store (i32.const 24) (i32.const -1)) (i32.const 0)";
  let about = json!({
    "properties": [["pit", "depth"]],
    "rule": {"numbers": [],
      "id": "chute.sand", "version": 1, "text": "Sand.", "kind": "chute", "link": "into",
      "limit": {"name": "min_depth_mm", "value": mm(200), "stricter": -1, "why": "So"}, "exceptions": [],
    },
    "examples": [into(200, false), into(199, true)],
  });
  let told = told("other-end", about, body, None);
  says(
    &told,
    "look",
    &[
      "example 200 mm: if nobody knows pit.depth, it is a finding",
      "no map was given",
    ],
  );
}

#[test]
fn a_rule_that_stops_at_what_nobody_knows() {
  let body = format!(
    "{} (i32.const 0)",
    DEPTH.replace("(return (i32.const 2))", "(unreachable)")
  );
  // Each depth of the map is known, so that nothing there shows it.
  let told = tried("stops-unknown", ("min_depth_mm", 200), &sound(), &body, &SOME[..3]);
  says(&told, "wrong", &["if nobody knows pit.depth, it stops"]);
}

#[test]
fn a_link_taken_for_none() {
  // Whether a slide has posts, where nobody knowing is the same as none.
  let body = "(f64.store (i32.const 16) (f64.mul (f64.const 1000)
      (f64.convert_i32_s (i32.gt_s (call $link_count (local.get $first) (global.get $property)) (i32.const 0)))))
    (i32.store (i32.const 24) (i32.const -1)) (i32.const 0)";
  let post = json!({"kind": "post", "id": "P", "values":{"geometry":[0,0],}});
  let slide = |name: &str, posts: Value, expect: Value| {
    let slide = json!({"kind": "slide", "id": "S", "values":{"geometry":[[0, 0], [4, 0]],"posts": posts}});
    json!({"name": name, "things": [slide, post], "expect": expect})
  };
  let none = json!([{"on": "S", "value": mm(0), "at": [0, 0], "shown": {}}]);
  let about = json!({
    "properties": [["frame", "posts"]],
    "rule": {"numbers": [],
      "id": "slide.stands", "version": 1, "text": "Stands.", "kind": "slide", "link": null,
      "limit": {"name": "min_mm", "value": mm(1), "stricter": -1, "why": "So"}, "exceptions": [],
    },
    "examples": [slide("On a post", json!(["P"]), json!([])), slide("On none", json!([]), none)],
  });
  let told = told("link-none", about, body, None);
  says(
    &told,
    "look",
    &[
      "example On a post: if nobody knows slide.posts, it is a finding",
      "no map was given",
    ],
  );
  let none = told["look"][0].to_string().contains("only null says");
  assert!(!none, "a list has no null: {told:#}");
}

#[test]
fn a_whole_number_with_a_name_that_is_not_ascii() {
  let body = "(i64.store (i32.const 16) (i64.trunc_f64_s
      (f64.div (call $number_of (local.get $first) (global.get $property)) (f64.const 1000))))
    (i32.store (i32.const 24) (i32.const -1)) (i32.const 0)";
  let mut few = example(3, true);
  few["expect"][0]["value"] = json!(3);
  let mut about = json!({
    "properties": [["pit", "depth"]],
    "rule": {"numbers": [],
      "id": "pit.deep", "version": 1, "text": "Deep.", "kind": "pit", "link": null,
      "limit": {"name": "min_plätzé", "value": 5, "stricter": -1, "why": "So"}, "exceptions": [],
    },
  });
  about["examples"] = json!([example(5, false), few]);
  let told = told("not-ascii", about, body, &pits(&SOME[..3]));
  assert_eq!(told["map"]["judged"], 3, "{told:#}");
}

#[test]
fn a_link_that_nobody_knows_may_pass() {
  // A post that carries one slide only. If the slide does not say on which
  // posts it stands, this one carries nothing, and nobody can see that.
  let body = "(local $n i32) (local.set $n (call $link_count (local.get $first) (global.get $property)))
    (if (i32.lt_s (local.get $n) (i32.const 1)) (then (return (i32.const 1))))
    (f64.store (i32.const 16) (f64.mul (f64.convert_i32_s (local.get $n)) (f64.const 1000)))
    (i32.store (i32.const 24) (i32.const -1)) (i32.const 0)";
  let slide = |id: &str| json!({"kind": "slide", "id": id, "values":{"geometry":[[0, 0], [4, 0]],"posts": ["A"]}});
  let post = json!({"kind": "post", "id": "A", "values":{"geometry":[0,0],}});
  let one = json!([{"on": "A", "value": mm(1), "at": [0, 0], "shown": {}}]);
  let examples = [
    json!({"name": "One", "things": [post, slide("S")], "expect": one}),
    json!({"name": "Two", "things": [post, slide("S"), slide("T")], "expect": []}),
  ];
  let about = json!({
    "properties": [["post", "carries"]],
    "rule": {"numbers": [],
      "id": "post.alone", "version": 1, "text": "Alone.", "kind": "post", "link": null,
      "limit": {"name": "min_mm", "value": mm(2), "stricter": -1, "why": "So"}, "exceptions": [],
    },
    "examples": examples,
  });
  let missing = told("link", about.clone(), body, None);
  says(&missing, "wrong", &[]);
  says(&missing, "look", &["lox-try SCHEMA.json MAP.json RULE.wasm"]);
  let supplied = told(
    "link",
    about,
    body,
    &json!({"crs":"OGC:CRS84","post":[{"id":"P","geometry":[0,0]}]}),
  );
  says(&supplied, "wrong", &[]);
  assert_eq!(supplied["map"]["judged"], 1);
}

#[test]
fn a_size_is_a_little_off_and_not_the_same_everywhere() {
  // In 0.01 square centimeters, which is much finer than the positions.
  let body = "(f64.store (i32.const 16) (f64.mul (f64.nearest
      (f64.mul (call $area_size (local.get $first)) (f64.const 1000000))) (f64.const 1000)))
    (i32.store (i32.const 24) (i32.const -1)) (i32.const 0)";
  let square = |name: &str, side: f64, expect: Value| {
    let at = [[0.0, 0.0], [side, 0.0], [side, side], [0.0, side]];
    json!({"name": name, "things": [{"kind": "pit", "id": "A", "values":{"geometry":{"shell":at}}}], "expect": expect})
  };
  let less = json!([{"on": "A", "value": mm(1_000_000), "at": [0, 0], "shown": {}}]);
  let examples = [square("Just enough", 6.0, json!([])), square("Too small", 1.0, less)];
  let told = tried("size", ("min_mm", 36_000_000), &examples, body, &[]);
  says(
    &told,
    "look",
    &["round to the nearest one", "nothing that this rule judges"],
  );
}

#[test]
fn a_near_miss_on_an_exact_limit_keeps_the_full_reading() {
  let about = json!({
    "properties": [["pit", "depth"]],
    "rule": {"numbers": [], "comparison":{"min_mm":"exact"},
      "id": "pit.deep", "version": 1, "text": "Deep.", "kind": "pit", "link": null,
      "limit": {"name": "min_mm", "value": mm(2000), "stricter": -1, "why": "So"}, "exceptions": [],
    },
    "examples": [example(1999, false), example(1900, true)],
  });
  let report = told("exact", about, &format!("{DEPTH} (i32.const 0)"), &pits(&[]));
  says(&report, "look", &["at_limit", "nothing that this rule judges"]);
  assert!(!report["look"].to_string().contains("round"));
}

#[test]
fn what_a_map_shows_about_a_rule() {
  let body = format!("{DEPTH} (i32.const 0)");
  let look = |name: &str, map: &[Option<i64>], text: &str| {
    let told = tried(name, ("min_depth_mm", 200), &sound(), &body, map);
    says(&told, "look", &[text]);
  };
  look("nothing", &[Some(300)], "it finds nothing on this map");
  look("much", &[Some(1); 6], "it finds 6 of 6");
  look(
    "gaps",
    &[Some(1), None, None, None, None, None],
    "it has no verdict on 5 of 6",
  );
  look("none", &[], "nothing that this rule judges: no pit");
  let never = tried("never", ("min_depth_mm", 200), &sound(), "(i32.const 1)", &SOME);
  says(&never, "look", &["it measures nothing on the whole map"]);
}

#[test]
fn a_rule_that_stops_on_the_map_only() {
  let body = format!("{DEPTH} (loop $on (br_if $on (f64.eq (local.get $depth) (f64.const 250000)))) (i32.const 0)");
  let told = tried("stops", ("min_depth_mm", 200), &sound(), &body, &SOME);
  says(&told, "wrong", &["it stopped at pit-1: it takes more than"]);
}

fn um(count: i64) -> Value {
  json!({"count": count, "unit": "um", "of": "Length"})
}

/// The posts of a frame, a micrometer for each.
const POSTS: &str = "(f64.store (i32.const 16)
    (f64.convert_i32_s (call $link_count (local.get $first) (global.get $property))))
  (i32.store (i32.const 24) (i32.const -1)) (i32.const 0)";

/// A frame for somebody, on so many posts, and whether that is too many.
fn on_posts(group: &str, count: i64, fails: bool) -> Value {
  let ids: Vec<_> = (0..count).map(|at| format!("P{at}")).collect();
  let mut things =
    vec![json!({"kind": "net", "id": "F", "values":{"geometry":[[0, 0], [4, 0]],"posts": ids, "age_group": group}})];
  things.extend(
    ids
      .iter()
      .map(|id| json!({"kind": "post", "id": id, "values":{"geometry":[0,0],"age_group": "all"}})),
  );
  let finding = |id: &String| json!({"on": format!("F/{id}"), "value": um(count), "at": [0, 0], "shown": {}});
  let expect: Vec<_> = ids.iter().filter(|_| fails).map(finding).collect();
  json!({"name": format!("{group}: {count} posts"), "things": things, "expect": expect})
}

/// A rule on each post of a frame: 3 at most, and 1 for toddlers.
fn posts(examples: &[Value]) -> Value {
  json!({
    "properties": [["frame", "posts"]],
    "rule": {"numbers": [],
      "id": "frame.posts", "version": 1, "text": "Few.", "kind": "frame", "link": "posts",
      "limit": {"name": "max_um", "value": um(3), "stricter": 1, "why": "So"},
      "exceptions": [{"where": {"age_group": "toddlers"}, "limit": um(1), "off": null}],
    },
    "examples": examples,
  })
}

#[test]
fn an_exception_and_the_stricter_end_of_a_link() {
  let near = [
    on_posts("all", 3, false),
    on_posts("all", 4, true),
    on_posts("toddlers", 1, false),
    on_posts("toddlers", 2, true),
  ];
  // The frame is for all, and one of its posts for toddlers.
  let at = json!([[0, 0], [2_000, 0]]);
  let mut map = json!({
    "crs":"OGC:CRS84","net": [{"id": "F", "geometry": at, "posts": ["P", "Q"], "age_group": "all"}],
    "post": [{"id": "P", "geometry":[0,0], "age_group": "all"}, {"id": "Q", "geometry":[0,0], "age_group": "toddlers"}],
  });
  let partial = told("net-only", posts(&near), POSTS, &map);
  assert_eq!(partial["map"]["missing_tables"], json!({"slide": ["frame.posts"]}));
  says(
    &partial,
    "look",
    &[r#"The slide table is absent from the map. Supply it or write "slide": [] if it is empty."#],
  );
  map["slide"] = json!([]);
  let said = told("exception", posts(&near), POSTS, &map);
  says(&said, "wrong", &[]);
  says(&said, "look", &[]);
  assert_eq!(said["map"]["fail"], json!([["F/Q", "2 um", "1 um (max_um)"]]));
  assert_eq!(said["map"]["nearly_fail"], json!([["F/P", "2 um", "3 um"]]));

  let weak = [near[0].clone(), near[1].clone()];
  let said = told("no-exception", posts(&weak), POSTS, &map);
  says(
    &said,
    "look",
    &[r#"with the general limit in place of the exception for {"age_group":"toddlers"}"#],
  );
  // No example can say a severity, so none is asked for.
  let mut severe = posts(&near[..2]);
  let one = &mut severe["rule"]["exceptions"][0];
  one["limit"] = json!(null);
  one["severity"] = json!("error");
  let said = told("only-severity", severe, POSTS, &map);
  says(&said, "wrong", &[]);
  assert!(!said["look"].to_string().contains("exception"), "{said:#}");
  let far = [near[0].clone(), near[1].clone(), on_posts("toddlers", 3, true)];
  let said = told("far-exception", posts(&far), POSTS, &map);
  says(&said, "look", &["with a limit of 0 um or of 2 um in place of 1 um"]);
}

#[test]
fn what_the_engine_settles_before_it_asks_the_rule() {
  let near = [on_posts("all", 3, false), on_posts("all", 4, true)];
  let mut about = posts(&near);
  about["rule"]["exceptions"][0]["off"] = json!(true);
  let frames = |group: Value| {
    let frame = |id: &str| json!({"id": id, "geometry":[[0,0],[0,2_000]], "posts": ["P"], "age_group": group});
    json!({"crs":"OGC:CRS84","net": [frame("F"), frame("G")], "post": [{"id": "P", "geometry":[0,0], "age_group": group}]})
  };
  let last = |said: &Value| said["look"].as_array().and_then(|all| all.last()).cloned();
  let said = told("off", about.clone(), POSTS, &frames(json!("toddlers")));
  let text = "the map has nothing that this rule judges: no frame with posts, or an exception switches the rule off";
  assert_eq!(last(&said), Some(json!(text)), "{said:#}");

  // Too many for all, and nobody is judged where they are for toddlers.
  about["rule"]["limit"]["value"] = um(0);
  let mut unknown = frames(json!("all"));
  for kind in ["net", "post"] {
    for row in unknown[kind].as_array_mut().into_iter().flatten() {
      row.as_object_mut().expect("it is a row").remove("age_group");
    }
  }
  let said = told("unknown-place", about, POSTS, &unknown);
  let counts = [&said["map"]["judged"], &said["map"]["no_verdict"]];
  assert_eq!(counts, [2, 2], "{said:#}");
  assert!(
    !said["look"].to_string().contains("nothing that this rule judges"),
    "{said:#}"
  );
}

#[test]
fn a_limit_of_zero() {
  let body = format!("{DEPTH} (i32.const 0)");
  let about = |name: &str| {
    json!({
      "properties": [["pit", "depth"]],
      "rule": {"numbers": [],
        "id": "pit.empty", "version": 1, "text": "Empty.", "kind": "pit", "link": null,
        "limit": {"name": name, "value": mm(0), "stricter": 1, "why": "So"}, "exceptions": [],
      },
      "examples": [example(0, false), example(1_000, true), example(1, name.ends_with("mm"))],
    })
  };
  // Nothing about a limit of -1.
  let said = told("zero", about("max_over_mm"), &body, &pits(&[Some(0), Some(1_000)]));
  says(&said, "look", &[]);
  let said = told(
    "zero-in-m",
    about("max_over_m"),
    &body,
    &pits(&[Some(400), Some(1_000)]),
  );
  says(&said, "wrong", &[]);
  says(&said, "look", &["pit-0 with 0.4 m: values are rounded to whole m"]);
}

#[test]
fn two_things_that_nobody_knows() {
  let body = format!(
    "{} (i32.const 0)",
    DEPTH.replace("(return (i32.const 2))", "(return (i32.const 1))")
  );
  let mut both = example(199, true);
  both["things"] = json!([pit("A", Some(199)), pit("B", Some(199))]);
  let mut other = both["expect"][0].clone();
  other["on"] = json!("B");
  both["expect"] = json!([both["expect"][0], other]);
  let told = tried("two", ("min_depth_mm", 200), &[example(200, false), both], &body, &SOME);
  says(&told, "wrong", &["if nobody knows pit.depth, it passes"]);
}

#[test]
fn each_example_that_does_not_hold_once() {
  let body = format!("{DEPTH} (i32.const 0)");
  let named = |name: &str| {
    let mut one = example(100, false);
    one["name"] = json!(name);
    one
  };
  let examples = [named("Low: one"), named("Low: two"), example(199, true)];
  let told = tried("names", ("min_depth_mm", 200), &examples, &body, &SOME);
  says(&told, "wrong", &["example Low: one", "example Low: two"]);
}

#[test]
fn a_row_that_the_engine_left_out() {
  let body = format!("{DEPTH} (i32.const 0)");
  let mut map = pits(&[Some(150), Some(250)]);
  map["pit"][0]["geometry"]["shell"] = json!([[0, 0], [2_000, 0]]);
  let about = json!({
    "properties": [["pit", "depth"]],
    "rule": {"numbers": [],
      "id": "pit.deep", "version": 1, "text": "Deep.", "kind": "pit", "link": null,
      "limit": {"name": "min_depth_mm", "value": mm(200), "stricter": -1, "why": "So"}, "exceptions": [],
    },
    "examples": sound(),
  });
  let told = told("left-out", about, &body, &map);
  says(
    &told,
    "look",
    &[
      "pit row 1 (id \"pit-0\") was left out. It has {\"shell\":[[0,0],[2000,0]]} for geometry. Expected a polygon needs a shell with three corners and no holes.",
      "it finds nothing",
    ],
  );
}

#[test]
fn a_link_to_what_is_not_on_the_map() {
  let about = json!({
    "properties": [["pit", "depth"]],
    "rule": {"numbers": [],
      "id": "pit.deep", "version": 1, "text": "Deep.", "kind": "pit", "link": null,
      "limit": {"name": "min_depth_mm", "value": mm(200), "stricter": -1, "why": "So"}, "exceptions": [],
    },
    "examples": sound(),
  });
  let mut map = pits(&[Some(150), Some(250)]);
  let chute = |id: &str, into: &str| json!({"id": id, "geometry":[[0,0,null],[0,9_000,null]], "into": into});
  map["chute"] = json!([chute("A", "pit-0"), chute("B", "pitt-1"), chute("C", "pitt-1")]);
  let told = told("lost", about, &format!("{DEPTH} (i32.const 0)"), &map);
  says(
    &told,
    "look",
    &[concat!(
      "2 schema findings. chute row 2 (id \"B\") has {\"id\":\"pitt-1\",\"kind\":null} for into. ",
      "Expected an id of an existing pit. The target is unavailable."
    )],
  );
}

/// Each of 600 things, one after the other, with the whole example again: that
/// took ten minutes.
#[test]
fn an_example_with_very_many_things() {
  let crowd = |name: &str, one: Value| {
    let mut one = one;
    let things = one["things"].as_array_mut().expect("it is a list");
    // The one that the example is about comes last.
    things.splice(0..0, (0..300).map(|at| pit(&format!("more-{at}"), Some(900))));
    one["name"] = json!(name);
    one
  };
  let examples = [
    crowd("Many", example(200, false)),
    crowd("Many, and one fails", example(199, true)),
  ];
  let begun = std::time::Instant::now();
  let told = tried(
    "crowd",
    ("min_depth_mm", 200),
    &examples,
    &format!("{DEPTH} (i32.const 0)"),
    &SOME,
  );
  says(&told, "look", &[]);
  // Some seconds, and minutes if each of them is tried.
  assert!(begun.elapsed().as_secs() < 60, "{:?}", begun.elapsed());
  let told = tried(
    "crowd-guessed",
    ("min_depth_mm", 200),
    &examples,
    &format!(
      "{} (i32.const 0)",
      DEPTH.replace("(return (i32.const 2))", "(return (i32.const 1))")
    ),
    &SOME,
  );
  says(&told, "wrong", &["if nobody knows pit.depth, it passes"]);
}

/// The value of each of them is tried, but not against each finding.
#[test]
fn an_example_with_very_many_findings() {
  let mut many = example(199, true);
  let ids: Vec<_> = (0..60).map(|at| format!("P{at}")).collect();
  many["things"] = ids.iter().map(|id| pit(id, Some(199))).collect();
  let finding = many["expect"][0].clone();
  let on = |id: &String| {
    let mut one = finding.clone();
    one["on"] = json!(id);
    one
  };
  many["expect"] = ids.iter().map(on).collect();
  let begun = std::time::Instant::now();
  let told = tried(
    "all-fail",
    ("min_depth_mm", 200),
    &[example(200, false), many],
    &format!("{DEPTH} (i32.const 0)"),
    &SOME,
  );
  says(&told, "wrong", &[]);
  assert!(begun.elapsed().as_secs() < 60, "{:?}", begun.elapsed());
}

#[test]
fn a_rule_that_is_slow_for_each_thing() {
  let after = |name: &str, times: i64| {
    let body = format!(
      "(local $n i32) {DEPTH} (loop $on (local.set $n (i32.add (local.get $n) (i32.const 1)))
      (br_if $on (i32.lt_u (local.get $n) (i32.const {times})))) (i32.const 0)"
    );
    tried(name, ("min_depth_mm", 200), &sound(), &body, &SOME)
  };
  // It can be a long line, so everything else is looked at too.
  let told = after("slow", 5_000_000);
  says(&told, "wrong", &[]);
  says(&told, "look", &["steps for one thing. Along lines"]);
  assert_eq!(told["map"]["judged"], 4, "{told:#}");
  let told = after("too-slow", 30_000_000);
  says(&told, "wrong", &["hours for 1,000,000"]);
  says(&told, "wrong", &["[\"pit.deep\"] with times = 10 and why"]);
  // Somebody has said why, so the rest is looked at.
  let told = after("too-slow-and-why", 30_000_000);
  says(&told, "wrong", &[]);
  says(&told, "look", &[]);
  assert_eq!(told["budget"], json!({"times": 10, "why": "All pairs."}));
  assert_eq!(told["map"]["judged"], 4, "{told:#}");
}

#[test]
fn the_text_for_people() {
  let about = |examples: &[Value]| {
    json!({
      "properties": [["pit", "depth"]],
      "rule": {"numbers": [],
        "id": "pit.deep", "version": 1, "text": "Deep.", "kind": "pit", "link": null,
        "limit": {"name": "min_depth_mm", "value": mm(200), "stricter": -1, "why": "So"}, "exceptions": [],
      },
      "examples": examples,
    })
  };
  let body = format!("{DEPTH} (i32.const 0)");
  let said = run("text", about(&sound()), &body, Some(&pits(&[Some(100); 25])), false);
  let text = String::from_utf8(said.stdout).expect("it is a text");
  for line in [
    "pit.deep 1: 2 examples",
    "map: 25 judged, 25 findings, 0 no verdict, 0 with nothing to measure",
    "  fails: 5 more, which --json lists",
    "nothing is wrong that a machine can see. Think about what stands behind `look`",
  ] {
    assert!(text.lines().any(|one| one == line), "{text}");
  }
  assert!(text.contains("lox profile FILE --map FILE"), "{text}");
  // What the compiler of rules in Python gives for a division by zero in line
  // 3.
  let body = format!("(i32.const {})", -((2 << 24) + 3));
  let said = run("reason", about(&sound()), &body, Some(&pits(&[Some(100)])), false);
  let text = String::from_utf8(said.stdout).expect("it is a text");
  assert!(text.contains("rules/some.py, line 3: division by zero"), "{text}");
  assert!(!text.contains("budgets.toml"), "{text}");
  assert!(!said.status.success());
  // And if its own steps or memory are used up, which is no trap.
  for (reason, why) in [(3, "the rule ran out of steps"), (4, "the rule ran out of memory")] {
    let body = format!("(i32.const {})", -((reason << 24) + 3));
    let said = run("budget", about(&sound()), &body, Some(&pits(&[Some(100)])), false);
    let text = String::from_utf8(said.stdout).expect("it is a text");
    assert!(
      text.contains(why) && text.contains("It used ") && text.contains("[\"pit.deep\"] with times = 10"),
      "{text}"
    );
  }
}

#[test]
fn a_unit_too_coarse_for_an_exception_only() {
  // 0.7 m for each post. Half a meter is little of 14, and much of 1.
  let body = "(f64.store (i32.const 16) (f64.mul (f64.const 700000)
      (f64.convert_i32_s (call $link_count (local.get $first) (global.get $property)))))
    (i32.store (i32.const 24) (i32.const -1)) (i32.const 0)";
  let m = |count: i64| json!({"count": count, "unit": "m", "of": "Length"});
  let net = |name: &str, group: &str, posts: usize, found: Option<i64>| {
    let ids: Vec<_> = (0..posts).map(|at| format!("P{at}")).collect();
    let values = json!({"posts": ids, "age_group": group,"geometry":[[0,0],[4,0]]});
    let mut things = vec![json!({"kind": "net", "id": "N", "values":values})];
    let post = |id: &String| json!({"kind": "post", "id": id, "values":{"geometry":[0,0],"age_group": null}});
    things.extend(ids.iter().map(post));
    let expect: Vec<_> = found
      .iter()
      .map(|&value| json!({"on": "N", "value": m(value), "at": [0, 0], "shown": {}}))
      .collect();
    json!({"name": name, "things": things, "expect": expect})
  };
  let about = json!({
    "properties": [["frame", "posts"]],
    "rule": {"numbers": [],
      "id": "frame.room", "version": 1, "text": "Room.", "kind": "frame", "link": null,
      "limit": {"name": "max_room_m", "value": m(14), "stricter": 1, "why": "So"},
      "exceptions": [{"where": {"age_group": "toddlers"}, "limit": m(1), "off": null}],
    },
    "examples": [
      net("Enough", "all", 20, None), net("Too much", "all", 22, Some(15)),
      net("Small", "toddlers", 1, None), net("Too much for toddlers", "toddlers", 3, Some(2)),
    ],
  });
  let post = |id: &str| json!({"id": id, "geometry":[0,0], "age_group": null});
  let map = json!({
    "crs":"OGC:CRS84","net": [{"id": "M", "geometry":[[0,0],[0,2_000]], "posts": ["P", "Q"], "age_group": "toddlers"}],
    "post": [post("P"), post("Q")],
  });
  let told = told("coarse-exception", about, body, &map);
  says(
    &told,
    "wrong",
    &["1 on this map are over the limit of 1 m and pass, such as M with 1.4 m"],
  );
}

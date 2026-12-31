//! What is said about a rule from its module alone and about one of its
//! answers: a post has to stand near the frame that it carries.

use loxodrome_profile::{branches, expectations, explain, literals};
use serde_json::{Value, json};

const SCHEMA: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/../tests/park/schema.toml");

/// `text_of` in line 12, both answers below it and the distance in line 6.
const RULE: &str = r#"from loxodrome.rules import AtMost, Length, Measured, mm, rule
from kinds import Frame, Post


def gap(frame: Frame, post: Post) -> Length:
    return post.place().distance_to(frame)


@rule("post.near", version=4, each=Frame.posts, limit=AtMost("max_gap_mm", Length))
def post_near(frame: Frame, post: Post) -> Measured:
    """A post stands near what it carries."""
    if post.age_group == "toddlers":
        return Measured(gap(frame, post) + mm(300)).at(post.place())
    return Measured(gap(frame, post)).at(post.place())
"#;

/// Posts at 1 m, at 33 cm for toddlers, somewhere for who knows whom, at 33 cm.
/// The net says that `D` carries it too.
const ROWS: &str = r#"{"crs": "OGC:CRS84",
  "net": [{"id": "N", "geometry": [[0, 0], [0, 40000]], "age_group": null, "posts": ["A", "B", "C", "D"]}],
  "post": [
    {"id": "A", "geometry": [9000, 0], "age_group": null}, {"id": "B", "geometry": [3000, 0], "age_group": "toddlers"},
    {"id": "C", "geometry": [3000, 0]}, {"id": "D", "geometry": [3000, 0], "age_group": "all"}
]}"#;

fn layout() -> String {
  loxodrome_schema::open(SCHEMA).expect("the schema is sound").json()
}

/// The rule as a module with its lines, and with an example that expects this
/// of a post 2 m away.
fn module_that_expects(expect: &Value) -> Vec<u8> {
  let layout: Value = serde_json::from_str(&layout()).unwrap();
  let mm = |count: i64| json!({"count": count, "unit": "mm", "of": "Length"});
  let example = json!({"name": "two meters", "expect": expect, "things": [
    {"kind": "slide", "id": "S", "values": {"geometry": [[0, 0], [4, 0]], "age_group": null, "posts": ["P"]}},
    {"kind": "post", "id": "P", "values": {"geometry": [2, 2], "age_group": null}},
  ]});
  let near = json!({"name": "at it", "expect": [], "things": [
    {"kind": "slide", "id": "S", "values": {"geometry": [[0, 0], [4, 0]], "age_group": null, "posts": ["P"]}},
    {"kind": "post", "id": "P", "values": {"geometry": [2, 0], "age_group": null}},
  ]});
  let said = json!({
    "format": 3, "words_of_core": 3, "schema": layout["digest"], "examples": [example, near],
    "rule": {
      "id": "post.near", "version": 4, "text": "A post stands near what it carries.", "kind": "frame", "link": "posts",
      "numbers": [], "exceptions": [],
      "limit": {"name": "max_gap_mm", "value": mm(500), "stricter": 1, "break_at": false, "why": "Nobody walks into it"},
    },
  });
  let kinds = loxodrome_schema::print("python", SCHEMA).unwrap();
  let files = [
    ("rules.post_near".to_owned(), RULE.to_owned()),
    ("kinds".to_owned(), kinds),
  ];
  rule_compiler::compile_with_lines(&files, &said, 1).unwrap_or_else(|problem| panic!("{problem}"))
}

fn module() -> Vec<u8> {
  module_that_expects(&json!([{"on": "S/P", "value": {"count": 2000, "unit": "mm", "of": "Length"}, "at": [2, 2]}]))
}

fn explained(key: &str, module: &[u8], files: &Value) -> Value {
  explain::run(&layout(), ROWS, key, &[module.to_vec()], files, 1).unwrap()
}

/// The only answer about this key.
#[track_caller]
fn answer(key: &str, files: &Value) -> Value {
  let all = explained(key, &module(), files);
  let answers = all["occurrences"].as_array().expect("it was judged");
  assert_eq!(answers.len(), 1, "{all}");
  assert_eq!(all["status"], answers[0]["status"]);
  answers[0].clone()
}

/// What it asked, and in which line.
fn asked(answer: &Value) -> Vec<(&str, u64)> {
  let reads = answer["reads"].as_array().unwrap();
  reads
    .iter()
    .map(|one| (one["op"].as_str().unwrap(), one["code"]["line"].as_u64().unwrap()))
    .collect()
}

#[test]
fn a_finding_is_explained_by_what_the_rule_read_and_where() {
  let far = answer("post.near/N/A", &json!({}));
  assert_eq!(
    (&far["status"], &far["readings"][0]["measured"]),
    (&json!("finding"), &json!(1002))
  );
  assert_eq!(
    asked(&far),
    [
      ("text_of", 12),
      ("place_on", 6),
      ("distance_to_thing", 6),
      ("place_on", 14)
    ]
  );
  assert_eq!(far["reads"][2]["value"], 1001.875);
  // The other branch.
  let toddlers = answer("post.near/N/B", &json!({}));
  assert_eq!(
    (&toddlers["reads"][0]["value"], &toddlers["readings"][0]["measured"]),
    (&json!("toddlers"), &json!(634))
  );
  assert_eq!(asked(&toddlers).last(), Some(&("place_on", 13)));
}

#[test]
fn an_explanation_says_which_limit_would_change_the_answer() {
  let change = |key: &str| answer(key, &json!({}))["changes"][0].clone();
  // 1002 mm would need 502 less to pass, and 334 mm fails from 501 on.
  let far = change("post.near/N/A");
  assert_eq!((&far["to"], &far["delta"]), (&json!(500), &json!(-502)));
  let near = change("post.near/N/D");
  assert_eq!((&near["to"], &near["delta"]), (&json!(501), &json!(167)));
}

#[test]
fn a_gap_is_explained_by_the_value_that_is_missing() {
  let gap = answer("post.near/N/C", &json!({}));
  assert_eq!(
    (&gap["status"], &gap["gap"]["reason"]),
    (&json!("gap"), &json!("missing_value"))
  );
  assert_eq!(gap["missing"], json!({"id": "C", "property": "age_group"}));
  assert_eq!(
    (&gap["reads"][0]["known"], asked(&gap)),
    (&json!(false), vec![("text_of", 12)])
  );
}

#[test]
fn an_explanation_draws_each_thing_from_the_first_one() {
  let far = answer("post.near/N/A", &json!({}));
  let drawn: Vec<_> = far["things"]
    .as_array()
    .unwrap()
    .iter()
    .map(|one| (&one["id"], &one["kind"], &one["shape"]))
    .collect();
  assert_eq!(
    drawn,
    [
      (&json!("N"), &json!("net"), &json!("line")),
      (&json!("A"), &json!("post"), &json!("point"))
    ]
  );
  assert_eq!(far["origin"], json!({"lon_ndeg": 0, "lat_ndeg": 0}));
  // In micrometers east and north.
  assert_eq!(far["things"][1]["points"][0]["xy_um"], json!([1_001_875, 0]));
  assert_eq!(far["at"]["xy_um"], json!([1_001_875, 0]));
}

#[test]
fn an_explanation_uses_the_settings_and_the_profile() {
  let file = "severity = \"error\"\nmax_gap_mm = 1100\nrange = [100, 2000]\nwhy = \"so\"";
  let settings = json!({"override": {"text": file}});
  assert_eq!(answer("post.near/N/A", &settings)["status"], "pass");
  let profile = "[\"post.near\"]\nversion = 4\nmax_gap_mm = 100\nwhy = \"so\"";
  let both = json!({"override": {"text": file}, "profile": {"text": profile}});
  assert_eq!(answer("post.near/N/D", &both)["status"], "finding");
}

#[test]
fn what_cannot_be_explained_says_why() {
  let of =
    |key: &str, rows: &str, modules: &[Vec<u8>]| explain::run(&layout(), rows, key, modules, &json!({}), 1).unwrap();
  let rule = [module()];
  assert_eq!(of("post.near/N/X", ROWS, &rule)["status"], "not_judged");
  assert_eq!(of("post.near/N/A", ROWS, &[])["status"], "unknown_rule");
  let refused = of("post.near/N/A", r#"{"crs": "OGC:CRS84", "pots": []}"#, &rule);
  assert_eq!(
    (&refused["status"], &refused["problem"]["code"]),
    (&json!("refused"), &json!("unknown_kind"))
  );
  // A mistake in the data needs no rule.
  let without = ROWS.replace(r#""geometry": [9000, 0], "#, "");
  let schema = of("schema.geometry/A@geometry", &without, &[]);
  assert_eq!(
    (&schema["status"], &schema["problem"]["subjects"]),
    (&json!("schema"), &json!(["A"])),
    "{schema}"
  );
  // A rule that fails its own examples explains nothing.
  let stopped = explained("post.near/N/A", &module_that_expects(&json!([])), &json!({}));
  assert_eq!(stopped["status"], "stopped");
  assert!(
    stopped["why"].as_str().unwrap().contains("no example fails"),
    "{stopped}"
  );
}

#[test]
fn an_explanation_leaves_the_map_that_was_open() {
  let before = loxodrome_engine::session::selected();
  answer("post.near/N/A", &json!({}));
  explain::run(&layout(), "{}", "post.near/N/A", &[], &json!({}), 1).unwrap();
  assert_eq!(loxodrome_engine::session::selected(), before);
}

#[test]
fn a_rule_reads_what_its_code_can_ask() {
  let facts: Value = serde_json::from_str(&expectations::read(&layout(), &module(), &[]).unwrap()).unwrap();
  assert_eq!(
    (&facts["properties"], &facts["texts"]),
    (&json!([["post", "age_group"]]), &json!(["toddlers"]))
  );
  assert_eq!(facts["units"], json!([["Length", "mm"]]));
  assert!(
    facts["calls"]
      .as_array()
      .unwrap()
      .contains(&json!("Ground.distance_to"))
  );
  let site = |word: &str| {
    let one = facts["sites"]
      .as_array()
      .unwrap()
      .iter()
      .find(|one| one["word"] == word);
    let one = one.unwrap_or_else(|| panic!("it asks {word}"));
    (one["when"].as_str().unwrap(), one["line"].as_u64().unwrap())
  };
  // It asks for the age group of each post, and measures in one of two ways.
  assert_eq!(site("text_of"), ("always", 12));
  assert_eq!(site("distance_to_thing"), ("branch", 6));
}

#[test]
fn facts_need_the_layout_of_the_build() {
  let mut other: Value = serde_json::from_str(&layout()).unwrap();
  other["quantities"]["Weight"]["t"] = json!(1_000_000);
  other["digest"] = json!(loxodrome_digest::of_layout(&other));
  let error = expectations::read(&other.to_string(), &module(), &[]).unwrap_err();
  assert!(error.contains("was built for another schema"), "{error}");
}

#[test]
fn a_branch_counts_as_seen_on_each_side_alone() {
  let row = |id: &str, age: &str| {
    format!(
      r#"{{"crs": "OGC:CRS84", "net": [{{"id": "N", "geometry": [[0, 0], [0, 40000]], "age_group": null, "posts": ["{id}"]}}],
      "post": [{{"id": "{id}", "geometry": [3000, 0], "age_group": "{age}"}}]}}"#
    )
  };
  let mut seen = branches::Branches::new(&layout(), &module(), &[], "", 1).unwrap();
  let missing = |seen: &branches::Branches, line: u32| {
    let report = seen.report();
    let all = report["missing"].as_array().unwrap().iter().filter_map(Value::as_str);
    all
      .filter(|site| site.starts_with(&format!("rules/post_near.py:{line} ")))
      .count()
  };
  let (toddlers, all) = (missing(&seen, 13), missing(&seen, 14));
  assert_eq!(missing(&seen, 12) % 2, 0);
  seen.observe(&row("A", "all"));
  assert_eq!(missing(&seen, 13), toddlers, "nobody went there");
  assert!(missing(&seen, 14) < all);
  seen.observe(&row("B", "toddlers"));
  assert!(missing(&seen, 13) < toddlers);
  assert_eq!(seen.report()["incomplete"], 0);
  seen.observe("{}");
  assert_eq!(seen.report()["incomplete"], 1);
}

/// Two functions with counts, the second also with a share.
fn counts(first: i64) -> Vec<u8> {
  let text = format!(
    r#"(module
      (func (export "steps") (result i64) i64.const {first})
      (func (export "slats") (result i64) i64.const {first} i64.const 7 i64.add)
      (func (export "share") (result f64) f64.const 0.5)
      (@custom "lox.literals" "[]"))"#
  );
  wat::parse_str(text).unwrap()
}

/// Where the first number stands in each body: behind the count of locals.
const FIRST: usize = 1;

#[test]
fn one_number_of_a_copy_changes_and_no_other() {
  // One more can need one more byte.
  for (old, new) in [(2, 3), (63, 64), (8191, 8192), (64, 63), (-64, -65)] {
    let copy = literals::shifted(&counts(old), &[[1, FIRST]], old as f64, new as f64).unwrap();
    let wanted = counts(new);
    wasmtime::Module::validate(&wasmtime::Engine::default(), &copy).unwrap();
    // The first function keeps the old one.
    let bodies = |bytes: &[u8]| -> Vec<Vec<u8>> {
      let parts = wasmparser::Parser::new(0).parse_all(bytes).map(Result::unwrap);
      parts
        .filter_map(|part| match part {
          wasmparser::Payload::CodeSectionEntry(body) => {
            Some(bytes[body.range().start as usize..body.range().end as usize].to_vec())
          }
          _ => None,
        })
        .collect()
    };
    let (before, after, all) = (bodies(&counts(old)), bodies(&copy), bodies(&wanted));
    assert_eq!(
      (&after[0], &after[1], &after[2]),
      (&before[0], &all[1], &before[2]),
      "{old} to {new}"
    );
    // Its places are others now, so what is said about them goes.
    assert!(loxodrome_digest::module::section(&copy, "lox.literals").is_none());
  }
}

#[test]
fn a_share_can_change_by_a_fraction_and_a_count_cannot() {
  let shifted = |site: [usize; 2], old: f64, new: f64| literals::shifted(&counts(2), &[site], old, new).map(drop);
  assert_eq!(shifted([2, FIRST], 0.5, 0.75), Ok(()));
  assert_eq!(shifted([0, FIRST], 2.0, 3.0), Ok(()));
  for (site, old, new, words) in [
    ([0, FIRST], 2.0, 2.5, "literal does not match the module"),
    ([0, FIRST], 4.0, 5.0, "literal does not match the module"),
    // An addition stands there.
    ([1, FIRST + 4], 2.0, 3.0, "literal does not match the module"),
    ([0, FIRST + 1], 2.0, 3.0, "missing literal site"),
    ([3, FIRST], 2.0, 3.0, "missing literal site"),
    ([0, FIRST], 2.0, 2.0, "no representable change"),
    ([0, FIRST], 2.0, 9_007_199_254_740_992.0, "no representable change"),
    ([0, FIRST], 2.0, f64::NAN, "no representable change"),
  ] {
    assert_eq!(
      shifted(site, old, new),
      Err(words.to_owned()),
      "{site:?}: {old} to {new}"
    );
  }
}

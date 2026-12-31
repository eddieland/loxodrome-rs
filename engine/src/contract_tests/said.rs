//! What a rule and a module of measurements say about themselves.

use super::*;
use crate::example::{example_count, example_differs, example_open};
use crate::judge::{judge_decided, judge_gap, judge_said, rule_facts, rule_texts};
use crate::measures::{drop_measures, measures_facts, measures_texts, open_measures};
use crate::session::{rule_also, rule_input};

/// Whatever is written there, at every place where something has a name.
fn places(value: &Value, path: &str, all: &mut Vec<String>) {
  match value {
    Value::Object(inner) => {
      all.push(path.to_owned());
      for (name, value) in inner {
        places(value, &format!("{path}/{name}"), all);
      }
    }
    Value::Array(inner) => {
      for (at, value) in inner.iter().enumerate() {
        places(value, &format!("{path}/{at}"), all);
      }
    }
    _ => {}
  }
}

/// Open a rule and each of its examples, as a host does before the first map.
fn refused_with_its_examples(section: &Value) -> Result<(), String> {
  let rule = open(section)?;
  for at in 0..example_count(rule)? {
    example_open(rule, at)?;
    let first = thing("A");
    judge_begin(rule, first);
    judge_at(rule, first, 0);
    judge_measured(rule, 1e6, -1);
    let wrong = example_differs(rule, at)?;
    if wrong.contains("`count`") {
      return Err(wrong);
    }
  }
  Ok(())
}

#[track_caller]
fn refused(change: impl Fn(&mut Value), wrong: &str) {
  let mut section = rule();
  change(&mut section);
  let error = open(&section).expect_err(wrong);
  assert!(error.contains(wrong), "{wrong}: {error}");
}

#[test]
fn a_rule_of_each_format_opens() {
  for (format, text) in RULES {
    let section = read(text);
    assert_eq!(section["format"], *format);
    open(&section).unwrap();
  }
}

/// The rule with a limit in pct.
fn bend() -> Value {
  read(RULES[2].1)
}

#[test]
fn a_unit_of_the_library_needs_no_table_in_the_layout() {
  assert_eq!(read(LAYOUT)["quantities"].get("Slope"), None);
  yard();
  let rule = open(&bend()).unwrap();
  // In mm/m, the smallest unit: 3 pct is 30, for toddlers 2 pct is 20.
  let judged = |id: &str, value: f64| {
    let first = thing(id);
    judge_begin(rule, first);
    judge_at(rule, first, 0);
    judge_measured(rule, value, -1)
  };
  for (id, value, is_finding) in [("S", 30.0, 0), ("S", 30.04, 1), ("T", 20.0, 0), ("T", 20.04, 1)] {
    assert_eq!(judged(id, value), is_finding, "{id} {value}");
  }
  let said = judge_said(rule).unwrap();
  assert_eq!(said["findings"][0]["limit"]["value"], 3);
  assert_eq!(said["findings"][0]["measured"], 3.004);
}

#[test]
fn a_rule_of_format_3_has_no_unit_that_it_did_not_know() {
  let mut section = bend();
  section["format"] = json!(3);
  let error = open(&section).unwrap_err();
  assert!(error.contains("Slope") && error.contains("format 4"), "{error}");
}

#[test]
fn a_rule_says_to_its_host_what_the_page_names() {
  let mut facts = rule_facts(open(&rule()).unwrap()).unwrap();
  // Neither is on the page.
  for name in ["whole", "text", "rerun", "horizon", "optional_drawings"] {
    facts.as_object_mut().unwrap().remove(name).unwrap();
  }
  let reads = rule()["reads"].clone();
  assert_eq!(
    facts,
    json!({
      "id": "swing.room", "version": 1, "trial": true, "when": "instant", "kinds": [1], "has_place": true,
      "properties": [5, 4], "covers": ["1"], "texts": 1, "files": ["rules/swing_room.py", "kinds.py"], "examples": 3,
      "measures": {"sag": "5b1e0c9d7a3f2468"}, "reach_um": 5e6, "reads": reads,
    })
  );
}

#[test]
fn a_name_that_is_not_on_the_page_is_refused_at_every_place() {
  for (format, text) in RULES {
    let section = read(text);
    let mut all = Vec::new();
    places(&section, "", &mut all);
    let mut passed = Vec::new();
    for path in &all {
      let mut section = section.clone();
      section.pointer_mut(path).unwrap()["colour"] = json!("red");
      if refused_with_its_examples(&section).is_ok() {
        passed.push(path.as_str());
      }
    }
    assert_eq!(passed, Vec::<&str>::new(), "{format}");
    assert!(all.len() > 20, "{}", all.len());
  }
}

#[test]
fn what_a_rule_has_to_say_cannot_be_left_out() {
  for (path, name) in [
    ("", "format"),
    ("", "words_of_core"),
    ("", "schema"),
    ("", "rule"),
    ("/rule", "id"),
    ("/rule", "version"),
    ("/rule", "text"),
    ("/rule", "kind"),
    ("/rule", "limit"),
    ("/rule", "numbers"),
    ("/rule/limit", "name"),
    ("/rule/limit", "value"),
    ("/rule/limit", "stricter"),
    ("/rule/limit", "why"),
  ] {
    let mut section = rule();
    let inner = section.pointer_mut(path).unwrap().as_object_mut().unwrap();
    inner.remove(name).unwrap();
    assert!(open(&section).is_err(), "{path}/{name}");
  }
}

#[test]
fn an_example_of_a_rule_with_a_limit_expects_a_value_and_no_reason() {
  let expecting = |change: fn(&mut serde_json::Map<String, Value>)| {
    let mut section = load();
    change(section["examples"][0]["expect"][0].as_object_mut().unwrap());
    open(&section)
  };
  assert!(expecting(|_| ()).is_ok());
  for (what, change) in [
    (
      "no value",
      (|one| drop(one.remove("value"))) as fn(&mut serde_json::Map<_, _>),
    ),
    ("null", |one| one["value"] = json!(null)),
    ("a reason too", |one| {
      drop(one.insert("reason".into(), json!("too short")))
    }),
    ("a reason alone", |one| {
      one.remove("value");
      one.insert("reason".into(), json!("too short"));
    }),
  ] {
    assert!(expecting(change).is_err(), "{what}");
  }
}

#[test]
fn an_entry_of_numbers_has_only_the_fields_of_the_page() {
  for at in 0..2 {
    for (name, value) in [("colour", json!("red")), ("Exact", json!(true)), ("unit", json!("kg"))] {
      let mut section = load();
      section["rule"]["numbers"][at][name] = value;
      let error = open(&section).unwrap_err();
      assert!(error.contains(name), "{error}");
    }
  }
}

#[test]
fn a_rule_that_is_no_module_leaves_the_numbers_of_a_module_out() {
  let mut section = rule();
  for name in [
    "properties",
    "kinds",
    "texts",
    "labels",
    "files",
    "reads",
    "measures",
    "words",
    "examples",
  ] {
    section.as_object_mut().unwrap().remove(name).unwrap();
  }
  for name in ["link", "exceptions", "severity", "range", "trial", "when", "reach"] {
    section["rule"].as_object_mut().unwrap().remove(name).unwrap();
  }
  let facts = rule_facts(open(&section).unwrap()).unwrap();
  for (name, value) in [
    ("properties", json!([])),
    ("covers", json!([])),
    ("texts", json!(0)),
    ("files", json!([])),
    ("examples", json!(0)),
    ("trial", json!(false)),
    ("when", json!("instant")),
    ("reach_um", json!(null)),
  ] {
    assert_eq!(facts[name], value, "{name}");
  }
}

#[test]
fn a_rule_that_was_built_for_something_else_has_to_be_built_again() {
  refused(|said| said["format"] = json!(2), "format");
  refused(|said| said["format"] = json!(99), "format");
  refused(|said| said["words_of_core"] = json!(2), "words");
  refused(|said| said["words_of_core"] = json!(4), "words");
  refused(|said| said["schema"] = json!("0000000000000000"), "schema");
  refused(
    |said| said["words"] = json!({"words.py": "9d2f0a7b1c3e4f50"}),
    "words.py",
  );
  refused(|said| said["measures"]["sag"] = json!("0000000000000000"), "sag");
  refused(|said| said["measures"]["swell"] = json!("5b1e0c9d7a3f2468"), "swell");
}

#[test]
fn a_number_of_a_module_stands_for_something_in_the_schema() {
  for (name, value) in [
    ("properties", json!([["swing", "colour"]])),
    ("properties", json!([["slide", "seats"]])),
    ("kinds", json!(["slide"])),
  ] {
    let mut section = rule();
    section[name] = value.clone();
    let facts = open(&section).and_then(rule_facts);
    assert!(facts.is_err(), "{value}");
  }
}

#[test]
fn a_rule_judges_each_link_from_the_end_that_declares_it() {
  let with_link = |kind: &str, link: &str| {
    let mut section = rule();
    section["rule"]["kind"] = json!(kind);
    section["rule"]["link"] = json!(link);
    section["examples"] = json!([]);
    open(&section)
  };
  let rule = with_link("swing", "posts").unwrap();
  yard();
  let swing = thing("S");
  // The same post twice is two links.
  assert_eq!(judge_begin(rule, swing), 3);
  let ends: Vec<_> = (0..3).map(|at| judge_at(rule, swing, at)).collect();
  assert_eq!(ends, [thing("P"), thing("Q"), thing("P")]);
  assert!(with_link("post", "carries").unwrap_err().contains("posts"));
  assert!(with_link("swing", "seats").unwrap_err().contains("seats"));
}

#[test]
fn the_name_of_a_limit_ends_in_the_unit_in_which_it_is_counted() {
  for (name, fits) in [
    ("min_room_mm", true),
    ("min_room_cm", true),
    ("min_room", false),
    ("min_room_MM", false),
  ] {
    let mut section = rule();
    section["rule"]["limit"]["name"] = json!(name);
    assert_eq!(open(&section).is_ok(), fits, "{name}");
  }
}

#[test]
fn stricter_says_which_way_a_limit_is_stricter() {
  yard();
  for (stricter, answers) in [(-1, [1, 0]), (1, [0, 1])] {
    // Two seats on 2 m: 1 m each.
    let found = [1200, 800].map(|count| {
      let mut section = rule();
      section["rule"]["limit"]["stricter"] = json!(stricter);
      section["rule"]["limit"]["value"]["count"] = json!(count);
      room(open(&section).unwrap(), "S")
    });
    assert_eq!(found, answers, "{stricter}");
  }
  for stricter in [json!(0), json!(2), json!("-1")] {
    let mut section = rule();
    section["rule"]["limit"]["stricter"] = stricter.clone();
    assert!(open(&section).is_err(), "{stricter}");
  }
}

#[test]
fn an_exception_holds_for_its_value_and_brings_its_severity() {
  yard();
  let mut section = rule();
  // 1 m is enough for toddlers, who need 0.9 m.
  assert_eq!(room(open(&section).unwrap(), "T"), 0);
  section["rule"]["exceptions"][0]["limit"]["count"] = json!(1100);
  let rule = open(&section).unwrap();
  assert_eq!([room(rule, "S"), room(rule, "T")], [1, 1]);
  let said = judge_said(rule).unwrap();
  let found: Vec<_> = said["findings"]
    .as_array()
    .unwrap()
    .iter()
    .map(|one| {
      json!([
        one["key"],
        one["severity"],
        one["limit"]["value"],
        one["limit"]["where"]
      ])
    })
    .collect();
  let wanted = json!([
    ["swing.room/S", "error", 1200, {}],
    ["swing.room/T", "warning", 1100, {"age_group": "toddlers"}],
  ]);
  assert_eq!(json!(found), wanted);
  section["rule"]["exceptions"][0]["limit"] = json!(null);
  section["rule"]["exceptions"][0]["off"] = json!(true);
  let rule = open(&section).unwrap();
  let swing = thing("T");
  // Where it is off, it is not asked at all.
  let asked: Vec<_> = (0..judge_begin(rule, swing))
    .map(|at| judge_at(rule, swing, at))
    .collect();
  assert!(asked.iter().all(|&other| other == -2), "{asked:?}");
}

#[test]
fn an_exception_goes_by_a_value_that_the_schema_can_have() {
  refused(
    |said| said["rule"]["exceptions"][0]["where"] = json!({"age_group": "cats"}),
    "cats",
  );
  refused(
    |said| said["rule"]["exceptions"][0]["where"] = json!({"seats": 2}),
    "seats",
  );
}

#[test]
fn a_severity_that_is_left_out_is_a_warning() {
  yard();
  for (severity, wanted) in [
    (json!("info"), "info"),
    (json!("warning"), "warning"),
    (json!("error"), "error"),
    (json!(null), "warning"),
  ] {
    let mut section = rule();
    section["rule"]["severity"] = severity;
    let rule = open(&section).unwrap();
    room(rule, "S");
    assert_eq!(judge_said(rule).unwrap()["findings"][0]["severity"], wanted);
  }
  refused(|said| said["rule"]["severity"] = json!("fatal"), "fatal");
}

#[test]
fn others_set_a_limit_only_within_its_range() {
  let laid = |section: &Value, count: i64| {
    let profile = format!("[\"swing.room\"]\nmin_room_mm = {count}\nwhy = \"Taller children\"\nversion = 1\n");
    open_rule(LAYOUT, &section.to_string(), "", &profile)
  };
  let mut section = rule();
  for (count, fits) in [(499, false), (500, true), (3000, true), (3001, false)] {
    let done = laid(&section, count);
    assert_eq!(done.is_ok(), fits, "{count}: {done:?}");
  }
  section["rule"].as_object_mut().unwrap().remove("range");
  assert!(laid(&section, 1300).is_err());
}

#[test]
fn a_profile_that_sets_a_number_is_made_for_one_version_of_the_rule() {
  let mut section = rule();
  section["rule"]["version"] = json!(2);
  let laid = |lines: &str| {
    let profile = format!("[\"swing.room\"]\nwhy = \"Taller children\"\n{lines}");
    open_rule(LAYOUT, &section.to_string(), "", &profile)
  };
  for (lines, fits) in [
    ("min_room_mm = 1300\nversion = 1", false),
    ("min_room_mm = 1300\nversion = 2", true),
    ("min_room_mm = 1300\nversion = 3", false),
    ("min_room_mm = 1300", false),
    ("severity = \"info\"\nversion = 3", false),
    ("severity = \"error\"", true),
  ] {
    let done = laid(lines);
    assert_eq!(done.is_ok(), fits, "{lines}: {done:?}");
  }
}

/// The rule on each link to a post, with 1.2 m, or 0.9 m for toddlers.
fn each_link(severity: &str, for_toddlers: &str) -> Value {
  let mut section = rule();
  section["rule"]["link"] = json!("posts");
  section["rule"]["severity"] = json!(severity);
  section["rule"]["exceptions"][0]["severity"] = json!(for_toddlers);
  section["examples"] = json!([]);
  section
}

#[test]
fn of_two_broken_ends_the_higher_severity_is_told() {
  yard();
  // A post has no age group, so what holds for all holds at that end.
  for (severity, for_toddlers, higher) in [
    ("error", "info", "error"),
    ("info", "error", "error"),
    ("warning", "info", "warning"),
  ] {
    let rule = open(&each_link(severity, for_toddlers)).unwrap();
    let swing = thing("T");
    let told = |value: f64| {
      assert_eq!((judge_begin(rule, swing), judge_at(rule, swing, 0)), (1, thing("Q")));
      judge_measured(rule, value, -1);
      judge_said(rule).unwrap()["findings"][0]["severity"].clone()
    };
    assert_eq!(told(8e5), higher, "{severity}, {for_toddlers}");
    // Only the end of the post is broken.
    assert_eq!(told(1e6), severity, "{severity}, {for_toddlers}");
  }
}

#[test]
fn a_list_with_fewer_links_than_the_schema_asks_for_is_no_list() {
  let mut layout = read(LAYOUT);
  layout["kinds"][1]["properties"][1]["at_least"] = json!(2);
  layout["digest"] = json!(loxodrome_digest::of_layout(&layout));
  let mut section = each_link("error", "error");
  section["schema"] = layout["digest"].clone();
  section["measures"] = json!({});
  let layout = layout.to_string();
  let rule = open_rule(&layout, &section.to_string(), "", "").unwrap();
  let swing =
    |id: &str, posts: Value| json!({"id": id, "geometry": [[0, 0], [9, 0]], "posts": posts, "age_group": "all"});
  let mut map = Map::new(Schema::read(&layout).unwrap()).unwrap();
  let rows = json!({"crs": "OGC:CRS84", "post": [{"id": "P", "geometry": [0, 0]}], "swing": [
    swing("0", json!([])), swing("1", json!(["P"])), swing("2", json!(["P", "P"])),
  ]});
  edit(&mut map, &rows.to_string()).unwrap();
  with(|session| session.hold_map(map));
  let counts = ["0", "1", "2"].map(|id| judge_begin(rule, thing(id)));
  assert_eq!(counts, [0, 0, 2]);
  let gaps = judge_said(rule).unwrap()["gaps"].clone();
  let gaps: Vec<_> = gaps
    .as_array()
    .unwrap()
    .iter()
    .map(|one| json!([one["key"], one["reason"]]))
    .collect();
  assert_eq!(
    json!(gaps),
    json!([["swing.room/0", "missing_link"], ["swing.room/1", "missing_link"]])
  );
}

#[test]
fn a_rule_looks_no_farther_than_20_km() {
  for (count, fits) in [(20_000, true), (20_001, false), (-1, false)] {
    let mut section = rule();
    section["rule"]["reach"] = json!({"count": count, "unit": "m", "of": "Length"});
    assert_eq!(open(&section).is_ok(), fits, "{count}");
  }
}

#[test]
fn the_examples_of_a_rule_hold_in_the_engine() {
  let rule = open(&rule()).unwrap();
  // Each at four places on Earth.
  assert_eq!(example_count(rule).unwrap(), 12);
  for at in 0..12 {
    example_open(rule, at).unwrap();
    let first = thing("A");
    judge_begin(rule, first);
    judge_at(rule, first, 0);
    let seats = number_of(first, SEATS);
    if seats.is_nan() {
      judge_gap(rule, 0, 2, first, SEATS);
    } else {
      judge_measured(rule, line_length(first) / seats, -1);
    }
    assert_eq!(example_differs(rule, at).unwrap(), "", "{at}");
  }
}

/// The rule of format 4 as a function.
fn loaded(rule: i32, first: i32) -> i32 {
  if number_of(first, SEATS) < rule_input(1) {
    return judge_decided(rule, 5, 0, -1);
  }
  let load = number_of(first, LOAD);
  if load.is_infinite() {
    return judge_gap(rule, 9, 1, first, 0);
  }
  rule_also(0, load);
  judge_measured(rule, line_length(first), -1)
}

#[test]
fn the_examples_of_format_4_hold_in_the_engine() {
  let rule = open(&load()).unwrap();
  for at in 0..example_count(rule).unwrap() {
    example_open(rule, at).unwrap();
    let first = thing("A");
    judge_begin(rule, first);
    judge_at(rule, first, 0);
    loaded(rule, first);
    assert_eq!(example_differs(rule, at).unwrap(), "", "{at}");
  }
}

#[test]
fn a_rule_of_format_4_says_which_drawings_can_lack() {
  for (section, wanted) in [(load(), true), (rule(), false)] {
    let facts = rule_facts(open(&section).unwrap()).unwrap();
    assert_eq!(facts["optional_drawings"], wanted);
  }
}

#[test]
fn an_exact_limit_is_not_rounded() {
  yard();
  let measured = |section: &Value| {
    let rule = open(section).unwrap();
    let first = thing("S");
    judge_begin(rule, first);
    judge_at(rule, first, 0);
    rule_also(0, 0.0);
    judge_measured(rule, 1_499_600.0, -1)
  };
  let mut section = load();
  assert_eq!(measured(&section), 1);
  // Either place says it, and both have to say the same.
  section["rule"].as_object_mut().unwrap().remove("comparison").unwrap();
  assert_eq!(measured(&section), 1);
  section["rule"]["limit"]["exact"] = json!(false);
  assert_eq!(measured(&section), 0);
  section["rule"]["comparison"] = json!({"min_bar_mm": "exact"});
  assert!(open(&section).is_err());
  section["rule"]["limit"]
    .as_object_mut()
    .unwrap()
    .remove("exact")
    .unwrap();
  assert_eq!(measured(&section), 1);
}

#[test]
fn the_page_shows_a_rule_that_the_engine_reads() {
  let page = include_str!("../../../contract.md");
  let text = page.split("```json\n").nth(1).unwrap().split("```").next().unwrap();
  let mut section = read(text);
  let format = section["format"].as_u64().unwrap();
  assert!(format >= 3);
  // The page is about another schema and its files.
  section["schema"] = read(LAYOUT)["digest"].clone();
  section["words"] = json!({});
  open(&section).unwrap();
}

#[test]
fn a_text_has_its_number_on_the_map_or_one_of_the_rule() {
  let mut section = rule();
  section["texts"] = json!(["toddlers", "wood"]);
  let rule = open(&section).unwrap();
  yard();
  let texts = rule_texts(rule).unwrap();
  assert_eq!(texts[0], text_of(thing("T"), AGE_GROUP));
  assert!(texts[0] >= 0);
  // −3 less its place in the list.
  assert_eq!(texts[1], -4);
}

/// A module with nothing but its section.
fn module(section: &Value) -> Vec<u8> {
  let text = section.to_string();
  let mut inner = vec![8];
  inner.extend(b"measures");
  inner.extend(text.as_bytes());
  let size = inner.len();
  let mut all = b"\0asm\x01\0\0\0\0".to_vec();
  all.extend([(size & 0x7f) as u8 | 0x80, (size >> 7) as u8]);
  all.extend(inner);
  all
}

/// The layout with the edition of this module.
fn with_edition(module: &[u8]) -> String {
  let mut layout = read(LAYOUT);
  layout["measures"]["sag"]["edition"] = json!(loxodrome_digest::digest(module));
  layout.to_string()
}

#[test]
fn a_module_of_measurements_opens_with_the_layout_that_has_its_edition() {
  let module = module(&read(MEASURES));
  let layout = with_edition(&module);
  let number = open_measures(&layout, &module).unwrap();
  let facts = measures_facts(number).unwrap();
  assert_eq!(facts["measures"], json!({"sag": loxodrome_digest::digest(&module)}));
  assert_eq!(facts["properties"], json!([0, 1, 2, 3, 4, 5, 6, 7]));
  assert_eq!((&facts["covers"], &facts["texts"]), (&json!([]), &json!(2)));
  assert_eq!(facts["files"], json!(["measures/ropes.rs"]));
  yard();
  let texts = measures_texts(number).unwrap();
  assert_eq!(texts, ["T", "S"].map(|id| text_of(thing(id), AGE_GROUP)));
  drop_measures(number);
  assert!(measures_facts(number).is_err());
  let error = open_measures(LAYOUT, &module).unwrap_err();
  assert!(error.contains("sag"), "{error}");
}

#[test]
fn a_module_of_measurements_that_was_built_for_something_else_is_refused() {
  for (name, value) in [
    ("format", json!(2)),
    ("format", json!(99)),
    ("words_of_core", json!(2)),
    ("words_of_core", json!(4)),
    ("schema", json!("0000000000000000")),
    ("colour", json!("red")),
    ("measures", json!({})),
  ] {
    let mut said = read(MEASURES);
    said[name] = value.clone();
    let module = module(&said);
    assert!(
      open_measures(&with_edition(&module), &module).is_err(),
      "{name}: {value}"
    );
  }
  for name in ["format", "words_of_core", "measures"] {
    let mut said = read(MEASURES);
    said.as_object_mut().unwrap().remove(name).unwrap();
    let module = module(&said);
    assert!(open_measures(&with_edition(&module), &module).is_err(), "{name}");
  }
}

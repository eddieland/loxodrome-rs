//! Tests of what goes on around a rule. The rule itself is a function here.

use serde_json::{Value, json};

use crate::example::{example_count, example_differs, example_open};
use crate::judge::{
  drop_rule, judge_at, judge_begin, judge_gap, judge_gap_said, judge_measured, judge_near, judge_reads, judge_said,
  judge_shows, open_rule, rule_facts, rule_notes, rule_texts,
};
use crate::map::Map;
use crate::rows::edit;
use crate::schema::Schema;
use crate::session::{list_new, near_thing, number_of, place_on, unknown, why, with};
use crate::settings::strangers;
use crate::tests::{schema, signed};

const WIDTH: i32 = 4;

fn on() -> Value {
  let mut schema = schema();
  schema["limits_by"] = json!(["sort", "likes"]);
  signed(schema)
}

#[test]
fn a_bare_number_gets_a_unit_that_can_be_written() {
  let schema = crate::schema::Schema::default();
  for (name, of, says) in [
    ("mm", "Length", "mm(3)"),
    ("m", "Length", "m(3)"),
    ("cm", "Length", "Length(3, \"cm\")"),
    ("ft", "Length", "Length(3, \"ft\")"),
    ("kg", "Weight", "Weight(3, \"kg\")"),
  ] {
    let unit = crate::rule::Unit {
      name: name.into(),
      of: of.into(),
      factor: 1.0,
    };
    let said = unit.count(&schema, &json!(3)).unwrap_err();
    assert!(said.ends_with(&format!(". Give it the unit: {says}")), "{said}");
  }
}

/// Things are wide enough. In the corner of `z` others will do.
fn section() -> Value {
  let mm = |count: i64| json!({"count": count, "unit": "mm", "of": "Length"});
  json!({
    "format": 3, "words_of_core": 3, "schema": on()["digest"], "words": {},
    "properties": [["thing", "width"]], "kinds": ["both"], "texts": ["x", "never"], "labels": ["here"], "files": ["w"],
    "rule": {"numbers": [],
      "id": "thing.wide", "version": 7, "text": "Wide.", "kind": "thing", "link": null,
      "limit": {"name": "min_width_mm", "value": mm(100), "stricter": -1, "why": "so"},
      "exceptions": [
        {"where": {"sort": "x"}, "limit": mm(50), "off": null},
        {"where": {"likes": "z"}, "limit": null, "off": true},
        {"where": {"sort": "x", "likes": "z"}, "limit": null, "off": false},
      ],
    },
    "examples": [
      {"name": "wide", "things": [{"kind": "thing", "id": "a", "values": {"width": mm(100), "sort": null, "likes": []}}],
       "expect": []},
      {"name": "nobody knows", "things": [{"kind": "thing", "id": "a", "values": {"width": mm(70), "likes": []}}],
       "expect": [{"on": "a", "reason": "missing_value"}]},
    ],
  })
}

fn open(section: &Value) -> Result<i32, String> {
  open_rule(&on().to_string(), &section.to_string(), "", "")
}

fn laid(section: &Value, file: &str, profile: &str) -> Result<i32, String> {
  open_rule(&on().to_string(), &section.to_string(), file, profile)
}

fn map(rows: &Value) {
  // These small rule fixtures deliberately leave out link targets, as
  // examples do. Full snapshots also check the source row in rows::edit.
  let mut map = Schema::read(&on().to_string()).and_then(Map::new).unwrap();
  let mut rows = rows.clone();
  rows["crs"] = json!("OGC:CRS84");
  crate::rows::edit(&mut map, &rows.to_string()).unwrap();
  with(|session| session.hold_map(map));
}

/// What a host does, for a rule that gives back a number, or nothing.
fn judge(rule: i32, kinds: &[u8], measure: impl Fn(i32, i32) -> Option<f64>) {
  for &kind in kinds {
    let things: Vec<u32> = with(|session| session.map().unwrap().things(kind).collect());
    for thing in things.into_iter().map(|thing| thing as i32) {
      for at in 0..judge_begin(rule, thing) {
        let other = judge_at(rule, thing, at);
        if other >= -1
          && let Some(value) = measure(thing, other)
        {
          judge_measured(rule, value, 0);
        }
      }
    }
  }
}

fn width(thing: i32, _: i32) -> Option<f64> {
  Some(number_of(thing, WIDTH))
}

#[test]
fn round_a_reading_once_to_a_positive_step_in_the_limits_unit() {
  let mut s = section();
  let step = json!({"count":5,"unit":"mm","ties":"away_from_zero"});
  s["rule"]["limit"]["round_to"] = step.clone();
  assert!(open(&s).unwrap_err().contains("format 4"));
  s["format"] = json!(4);
  let rule = open(&s).unwrap();
  map(
    &json!({"thing":[{"id":"a","sort":null,"likes":[]},{"id":"b","sort":null,"likes":[]},
                        {"id":"c","sort":null,"likes":[]}]}),
  );
  for (id, raw, status) in [(0, 97500., 0), (1, 97499., 1), (2, -97500., 1)] {
    assert_eq!(judge_begin(rule, id), 1);
    judge_at(rule, id, 0);
    assert_eq!(judge_measured(rule, raw, -1), status);
  }
  let answer = judge_said(rule).unwrap();
  assert_eq!(answer["findings"][0]["measured"], 95);
  assert_eq!(answer["findings"][1]["measured"], -100);
  for (key, value) in [
    ("count", json!(0)),
    ("count", json!(-5)),
    ("count", json!(0.5)),
    ("count", json!(9007199254740992u64)),
    ("denominator", json!(0)),
    ("denominator", json!(-2)),
    ("denominator", json!(0.5)),
    ("denominator", json!(null)),
    ("denominator", json!("2")),
    ("denominator", json!(10)), // 5/10 is not reduced.
    ("denominator", json!(9007199254740992u64)),
    ("unit", json!("m")),
    ("ties", json!("to_even")),
    ("other", json!(false)),
  ] {
    let mut invalid = s.clone();
    invalid["rule"]["limit"]["round_to"][key] = value;
    assert!(open(&invalid).is_err());
  }
  let mut invalid = s.clone();
  invalid["rule"]["limit"]["round_to"] = Value::Null;
  assert!(open(&invalid).is_err());
  s["rule"]["limit"]["exact"] = json!(true);
  assert!(open(&s).unwrap_err().contains("step"));
  s["rule"]["limit"]["exact"] = json!(false);
  s["rule"]["exceptions"][0]["limit"]["count"] = json!(51);
  assert!(open(&s).unwrap_err().contains("multiple"));
}

#[test]
fn fractional_steps_preserve_ties_and_whole_settings() {
  let mut s = section();
  s["format"] = json!(4);
  s["rule"]["limit"]["round_to"] = json!({"count":1,"denominator":2,"unit":"mm","ties":"away_from_zero"});
  let rule = open(&s).unwrap();
  map(
    &json!({"thing":[{"id":"a","sort":null,"likes":[]},{"id":"b","sort":null,"likes":[]},
                       {"id":"c","sort":null,"likes":[]}]}),
  );
  for (id, raw, status) in [(0, 99750., 0), (1, 99749., 1), (2, -99750., 1)] {
    assert_eq!(judge_begin(rule, id), 1);
    judge_at(rule, id, 0);
    assert_eq!(judge_measured(rule, raw, -1), status);
  }
  let answer = judge_said(rule).unwrap();
  assert_eq!(answer["findings"][0]["measured"], 99.5);
  assert_eq!(answer["findings"][0]["limit"]["round_to"], 0.5);
  assert_eq!(answer["findings"][1]["measured"], -100);
  s["rule"]["limit"]["round_to"]["count"] = json!(5);
  open(&s).unwrap();
  s["rule"]["exceptions"][0]["limit"]["count"] = json!(51);
  assert!(open(&s).unwrap_err().contains("multiple"));
}

#[test]
fn the_limit_is_the_one_of_the_innermost_place() {
  let rule = open(&section()).unwrap();
  // An explicit pin on a line is valid even for things with no drawing.
  let row =
    |id: &str, width: i64, sort: Value, likes: Value| json!({"id": id, "width": width, "sort": sort, "likes": likes});
  map(&json!({"crs":"OGC:CRS84",
    "units": {"thing": {"width": "mm"}},
    "line": [{"id": "l", "plan":[[0,0,null],[9,0,null]]}],
    "thing": [
      row("everywhere", 99, json!(null), json!([])), row("enough", 100, json!("y"), json!([])),
      row("less", 49, json!("x"), json!([])), row("less-will-do", 50, json!("x"), json!([])),
      row("off", 1, json!(null), json!(["z"])), row("on-again", 1, json!("x"), json!(["z"])),
      row("in-it", 1, json!(null), json!(["off"])), row("round", 1, json!(null), json!(["round"])),
      {"id": "who-knows", "width": 70, "likes": []}, {"id": "wide-anywhere", "width": 100, "likes": []},
      {"id": "narrow-anywhere", "width": 49, "likes": []},
      row("z", 200, json!(null), json!([])),
    ],
  }));
  judge(rule, &[2], |thing, other| {
    place_on(0, 0);
    width(thing, other)
  });
  // The helper passed 0, an invalid explicit handle. Never treat it as the
  // default.
  assert!(
    judge_said(rule)
      .unwrap_err()
      .contains("has no place, so say where the finding points")
  );
  let mut found = Vec::new();
  for thing in 1..13 {
    for at in 0..judge_begin(rule, thing) {
      if judge_at(rule, thing, at) >= -1 {
        let line = place_on(0, 0);
        assert_eq!(judge_shows(rule, 0, line), 0);
        judge_measured(rule, number_of(thing, WIDTH), line);
      }
    }
  }
  let said = judge_said(rule).unwrap();
  for one in said["findings"].as_array().unwrap() {
    assert_eq!(
      (&one["unit"], &one["version"], &one["shown"]["here"]),
      (&json!("mm"), &json!(7), &one["at"])
    );
    found.push(json!([
      one["key"],
      one["measured"],
      one["limit"]["value"],
      one["limit"]["where"]
    ]));
  }
  let expected = [
    json!(["thing.wide/everywhere", 99, 100, {}]),
    json!(["thing.wide/in-it", 1, 100, {}]),
    json!(["thing.wide/less", 49, 50, {"sort": "x"}]),
    json!(["thing.wide/narrow-anywhere", 49, 50, {"sort": "x"}]),
    json!(["thing.wide/on-again", 1, 50, {"sort": "x"}]),
    json!(["thing.wide/round", 1, 100, {}]),
  ];
  // What is in `off` is not in `z`: only one thing can hold another, and these
  // links are several.
  assert_eq!(json!(found), json!(expected));
  let gap = json!({"rule": "thing.wide", "key":"thing.wide/who-knows", "subjects":["who-knows"], "code":"G001","reason": "missing_value", "about": "sort"});
  assert_eq!(said["gaps"], json!([gap]));
}

fn by_sort(link: bool, optional: bool, choices: &[&str], error_limit: i32) -> i32 {
  let mut schema = on();
  let sort = &mut schema["kinds"][2]["properties"][1];
  sort["optional"] = json!(optional);
  sort["choices"] = json!(choices);
  let schema = signed(schema);
  let mut section = section();
  section["schema"] = schema["digest"].clone();
  let rule = &mut section["rule"];
  if link {
    rule["link"] = json!("likes");
  }
  rule["limit"] = json!({"name": "max_count", "value": 2, "stricter": 1, "why": "two"});
  rule["exceptions"] = json!([
    {"where": {"sort": "x"}, "limit": 0, "off": null},
    {"where": {"sort": "y"}, "limit": error_limit, "off": null, "severity": "error"}
  ]);
  let text = schema.to_string();
  let mut map = Schema::read(&text).and_then(Map::new).unwrap();
  let rows = json!({"crs":"OGC:CRS84",
    "line": [{"id": "l", "plan":[[0,0,null],[1,0,null]]}],
    "thing": [{"id": "a", "sort": "x", "likes": ["b"]}, {"id": "b", "likes": []}]
  });
  edit(&mut map, &rows.to_string()).unwrap();
  with(|session| session.hold_map(map));
  open_rule(&text, &section.to_string(), "", "").unwrap()
}

#[test]
fn only_an_available_choice_can_select_the_default() {
  for (optional, choices, certain) in [
    (false, &["x", "y"][..], true),
    (true, &["x", "y"], false),
    (false, &["x", "y", "z"], false),
  ] {
    let rule = by_sort(false, optional, choices, 0);
    assert_eq!((judge_begin(rule, 2), judge_at(rule, 2, 0)), (1, -1));
    judge_measured(rule, 1.0, place_on(0, 0));
    let said = judge_said(rule).unwrap();
    if certain {
      assert_eq!(said["findings"][0]["measured"], 1, "{said}");
      assert_eq!(said["gaps"], json!([]));
    } else {
      assert_eq!(said["gaps"][0]["reason"], "missing_value");
    }
  }
}

#[test]
fn each_link_is_judged_and_a_missing_end_is_no_verdict() {
  let mut section = section();
  section["rule"]["link"] = json!("likes");
  section["rule"]["exceptions"] = json!([]);
  let rule = open(&section).unwrap();
  judge_reads(rule, 1);
  map(
    &json!({"crs":"OGC:CRS84","units": {"thing": {"width": "mm"}}, "thing": [
      {"id": "a", "width": 1, "likes": ["b", "b", "gone"]}, {"id": "b", "width": 300, "likes": []}, {"id": "c", "width": 1},
    ]}),
  );
  let seen = std::cell::RefCell::new(Vec::new());
  judge(rule, &[2], |thing, other| {
    seen.borrow_mut().push((thing, other));
    width(other, thing)
  });
  assert_eq!(seen.into_inner(), [(0, 1), (0, 1)]);
  let said = judge_said(rule).unwrap();
  assert_eq!((&said["findings"], &said["not_in_data"]), (&json!([]), &json!({})));
  let gaps = [
    json!({"rule":"thing.wide","subjects":["a","gone"],"key":"thing.wide/a/gone","reason":"schema","code":"G014","about":"gone","cause":"schema.missing_target/a@likes"}),
    json!({"rule":"thing.wide","subjects":["c"],"key":"thing.wide/c","reason":"missing_link","code":"G002","about":"likes"}),
  ];
  assert_eq!(said["gaps"], json!(gaps));
  // Also what is not there: it can come.
  assert_eq!(said["reads"], json!([0, 1, 2, 3]));
  assert_eq!(judge_said(rule).unwrap()["reads"], json!([]));
}

#[test]
fn an_example_gap_on_a_link_requires_both_known_ends() {
  for (on, accepted) in [("a/b", true), ("a", false)] {
    let mut section = section();
    section["rule"]["link"] = json!("likes");
    section["rule"]["exceptions"] = json!([]);
    section["examples"] = json!([{
      "name":"Missing other end",
      "things":[{"kind":"thing","id":"a","values":{"likes":["b"]}}],
      "expect":[{"on":on,"reason":"schema"}]
    }]);
    let rule = open(&section).unwrap();
    example_open(rule, 0).unwrap();
    judge(rule, &[2], width);
    assert_eq!(example_differs(rule, 0).unwrap().is_empty(), accepted, "{on}");
  }
}

/// Passed over, each would lose a finding or make one.
#[test]
fn a_name_that_nobody_knows_is_refused() {
  for path in [
    "",
    "/rule",
    "/rule/limit",
    "/rule/limit/value",
    "/rule/exceptions/0",
    "/rule/exceptions/0/limit",
    "/examples/0",
    "/examples/0/things/0",
    "/examples/0/things/0/values/width",
    "/examples/1/expect/0",
  ] {
    let mut section = section();
    section.pointer_mut(path).unwrap()["something"] = json!([]);
    let said = open(&section).and_then(|rule| {
      rule_facts(rule)?;
      example_open(rule, 0)
    });
    assert!(said.is_err(), "{path}");
  }
}

#[test]
fn a_map_on_another_schema_is_refused() {
  let rule = open(&section()).unwrap();
  // Its things are none of those that the rule judges, so nobody asks for one.
  let other = Schema::read(&schema().to_string()).and_then(Map::new).unwrap();
  let number = with(|session| session.hold_map(other));
  let said = rule_texts(rule).unwrap_err();
  assert_eq!(said, "thing.wide: the open map has another schema");
  with(|session| session.drop_map(number));
  assert_eq!(rule_texts(rule).unwrap_err(), "thing.wide: no map is open");
}

#[test]
fn text_lookup_distinguishes_an_omitted_table_from_an_empty_one() {
  let mut section = section();
  section["texts"] = json!([]);
  let rule = open(&section).unwrap();
  map(&json!({}));
  let why = rule_texts(rule).unwrap_err();
  assert!(
    why.contains("thing.wide") && why.contains("thing") && why.contains("[]"),
    "{why}"
  );
  assert!(crate::judge::report_texts(rule).unwrap().is_empty());
  map(&json!({"thing":[]}));
  assert!(rule_texts(rule).unwrap().is_empty());
  drop_rule(rule);
}

#[test]
fn text_tests_resolve_each_rules_own_literals_and_reject_bad_numbers() {
  use crate::session::{list_add, text_contains, text_ends_with, text_starts_with};

  map(&json!({"thing": [{"id":"a", "sort":"y"}]}));
  for (part, expected) in [("雪", 1), ("x", 0)] {
    let mut section = section();
    section["rule"]["exceptions"] = json!([]);
    section["texts"] = json!(["y雪", part, "y", ""]);
    let rule = open(&section).unwrap();
    assert_eq!(rule_texts(rule).unwrap(), [-3, -4, 0, -6]);
    assert_eq!((judge_begin(rule, 0), judge_at(rule, 0, 0)), (1, -1));
    assert_eq!(text_ends_with(-3, -4, -1), expected);
    assert_eq!(text_contains(-3, 0, -1), 1);
    assert_eq!(text_starts_with(-3, 0, -1), 1);
    assert_eq!(text_ends_with(-3, 0, -1), 0);
    assert_eq!(text_contains(0, -6, -1), 1);
    let bytes = list_new();
    for b in "雪".bytes() {
      list_add(bytes, b.into());
    }
    assert_eq!(text_ends_with(-3, 0, bytes), 1);
    list_add(bytes, 255.0);
    assert_eq!(text_contains(0, 0, bytes), -1);
    for bad in [-1, -2, -7, i32::MIN, i32::MAX] {
      assert_eq!(text_contains(bad, 0, -1), -1);
      assert_eq!(text_contains(0, bad, -1), -1);
    }
    judge_measured(rule, 200_000.0, -1);
    assert!(judge_said(rule).unwrap_err().contains("invalid text"));
    drop_rule(rule);
  }
}

#[test]
fn a_gap_says_what_is_missing() {
  let mut section = section();
  section["rule"]["exceptions"] = json!([]);
  let rule = open(&section).unwrap();
  map(&json!({"crs":"OGC:CRS84","thing": [{"id": "a", "sort": "y"}, {"id": "b"}]}));
  assert_eq!(rule_texts(rule).unwrap(), [-3, -4]);
  assert_eq!((judge_begin(rule, 0), judge_at(rule, 0, 0)), (1, -1));
  for (reason, about, subject, property) in [
    (4, 0, -4, 0),
    (4, 0, 0, 0),
    (2, 1, 1, 0),
    (0, 2, 0, WIDTH),
    (0, 2, 1, 1),
  ] {
    assert_eq!(judge_gap(rule, reason, about, subject, property), 0);
  }
  judge_gap_said(rule, "too_short", "by hand").unwrap();
  let said = judge_said(rule).unwrap();
  let about: Vec<_> = said["gaps"]
    .as_array()
    .unwrap()
    .iter()
    .map(|one| [&one["reason"], &one["about"]])
    .collect();
  let expected = [
    ["missing_thing", "b"],
    ["missing_value", "b"],
    ["missing_value", "width"],
    ["too_short", "by hand"],
    ["too_short", "never"],
    ["too_short", "y"],
  ];
  assert_eq!(json!(about), json!(expected));
  // Nothing of that kind is there at all.
  map(&json!({"crs":"OGC:CRS84","line": [{"id": "l", "plan":[[0,0,null],[9,0,null]]}]}));
  judge_begin(rule, 0);
  judge_at(rule, 0, 0);
  judge_gap(rule, 0, 2, 0, WIDTH);
  assert_eq!(judge_said(rule).unwrap()["not_in_data"], json!({"thing.width": 1}));
  assert!(
    judge_gap_said(rule, "no idea", "x")
      .unwrap_err()
      .contains("There are: missing_value")
  );
  // Nobody may miss that an answer was refused: the thing would pass.
  for (reason, about, subject, property) in [
    (6, 1, 0, 0),
    (-1, 1, 0, 0),
    (0, 2, 0, 99),
    (0, 2, 0, -1),
    (0, 0, i32::MAX, 0),
    (0, 0, -9, 0),
    (0, 1, 99, 0),
    (0, 2, -1, 0),
    (0, 3, 0, 0),
  ] {
    assert_eq!(judge_gap(rule, reason, about, subject, property), -1);
    assert!(judge_said(rule).is_err(), "{reason} {about} {subject} {property}");
  }
  assert!(judge_gap_said(rule, "no idea", "x").is_err() && judge_said(rule).is_err());
}

#[test]
fn a_reason_goes_from_a_measurement_to_a_rule() {
  let mut section = section();
  section["rule"]["exceptions"] = json!([]);
  let rule = open(&section).unwrap();
  map(&json!({"crs":"OGC:CRS84","thing": [{"id": "a"}, {"id": "b"}]}));
  judge_begin(rule, 0);
  judge_at(rule, 0, 0);
  assert_eq!(why(), -1);
  let first = unknown(0, 2, 1, WIDTH);
  // One that is asked for is gone, and one that nobody asked for makes room.
  assert_eq!((why(), why()), (first, -1));
  let other = unknown(4, 1, 0, 0);
  let same = unknown(6, 0, first, 0);
  assert!(first < other && other < same);
  assert_eq!(why(), same);
  for number in [first, other, same] {
    assert_eq!(judge_gap(rule, 6, 0, number, 0), 0);
  }
  let said = judge_said(rule).unwrap();
  let gaps = said["gaps"].as_array().unwrap().iter();
  let gaps: Vec<_> = gaps.map(|one| [&one["reason"], &one["about"]]).collect();
  // The same as if the rule had read it, so twice the same is there once.
  assert_eq!(json!([["missing_value", "b"], ["too_short", "a"]]), json!(gaps));
  // A text, no such reason, and one that nobody gave.
  for (reason, about, subject) in [(0, 0, -3), (11, 1, 0), (-1, 1, 0), (6, 0, 1 << 30)] {
    unknown(4, 1, 0, 0);
    assert_eq!((unknown(reason, about, subject, 0), why()), (-1, -1), "{reason}");
  }
  let old = unknown(4, 1, 0, 0);
  judge_begin(rule, 1);
  judge_at(rule, 1, 0);
  assert_eq!((why(), judge_gap(rule, 6, 0, old, 0)), (-1, -1));
  assert!(judge_said(rule).unwrap_err().contains("nobody gave"));
}

#[test]
fn the_same_gap_twice_in_a_row_is_one() {
  let rule = open(&section()).unwrap();
  map(&json!({"crs":"OGC:CRS84","thing": [{"id": "a", "sort": null, "likes": []}]}));
  assert_eq!((judge_begin(rule, 0), judge_at(rule, 0, 0)), (1, -1));
  for _ in 0..3 {
    judge_gap_said(rule, "too_short", "by hand").unwrap();
  }
  assert_eq!(judge_said(rule).unwrap()["gaps"].as_array().unwrap().len(), 1);
}

#[test]
fn a_certain_finding_takes_the_worst_possible_severity_of_either_end() {
  for (error_limit, severity) in [(0, "error"), (1, "warning")] {
    let rule = by_sort(true, false, &["x", "y", "z"], error_limit);
    assert_eq!((judge_begin(rule, 1), judge_at(rule, 1, 0)), (1, 2));
    judge_measured(rule, 1.0, place_on(0, 0));
    let said = judge_said(rule).unwrap();
    let finding = &said["findings"][0];
    assert_eq!(finding["severity"], severity, "{said}");
    assert_eq!(finding["limit"]["where"], json!({"sort": "x"}));
  }
}

#[test]
fn of_equal_limits_the_place_with_the_lower_name_is_told() {
  let mut section = section();
  let limit = json!({"count": 50, "unit": "mm", "of": "Length"});
  section["rule"]["link"] = json!("likes");
  section["rule"]["exceptions"] = ["y", "x"]
    .map(|sort| json!({"where": {"sort": sort}, "limit": limit, "off": null}))
    .into();
  let rule = open(&section).unwrap();
  map(&json!({"crs":"OGC:CRS84",
    "line": [{"id": "l", "plan":[[0,0,null],[9,0,null]]}],
    "thing": [{"id": "a", "sort": "x", "likes": ["b"]}, {"id": "b", "sort": "y", "likes": ["a"]}],
  }));
  for thing in [1, 2] {
    assert_eq!((judge_begin(rule, thing), judge_at(rule, thing, 0)), (1, 3 - thing));
    judge_measured(rule, 1.0, place_on(0, 0));
  }
  let said = judge_said(rule).unwrap();
  let place = |at: usize| &said["findings"][at]["limit"]["where"];
  assert_eq!([place(0), place(1)], [&json!({"sort": "x"}); 2]);
}

#[test]
fn what_a_host_does_wrong_is_told() {
  let rule = open(&section()).unwrap();
  assert_eq!(judge_begin(rule, 0), -1);
  assert!(judge_said(rule).unwrap_err().contains("no map is open"));
  assert_eq!(judge_measured(rule, 1.0, 0), -1);
  assert!(judge_said(rule).unwrap_err().contains("nothing is judged"));
  map(
    &json!({"crs":"OGC:CRS84","line": [{"id": "l", "plan":[[0,0,null],[9,0,null]]}], "thing": [{"id": "a", "sort": null, "likes": []}]}),
  );
  for value in [f64::NAN, f64::INFINITY, 1e300] {
    judge_begin(rule, 1);
    judge_at(rule, 1, 0);
    assert_eq!(judge_measured(rule, value, place_on(0, 0)), -1);
    assert!(judge_said(rule).unwrap_err().contains("no number that one can compare"));
  }
  for (label, place, wrong) in [(1, 0, "a place without a name"), (0, 1 << 20, "at no place")] {
    assert_eq!(judge_shows(rule, label, place), -1);
    assert!(judge_said(rule).unwrap_err().contains(wrong));
  }
  drop_rule(rule);
  assert_eq!(
    [judge_begin(rule, 0), judge_at(rule, 0, 0), judge_begin(-1, 0)],
    [-1, -2, -1]
  );
  assert!(judge_said(rule).unwrap_err().contains("not open"));
}

#[test]
fn a_rule_that_does_not_fit_is_refused() {
  let kilograms = json!({"count": 1, "unit": "kg", "of": "Weight"});
  let um = json!({"count": 1500, "unit": "um", "of": "Length"});
  for (path, value, wrong) in [
    ("/format", json!(2), "rebuild for format"),
    ("/format", json!(5), "rebuild for format"),
    ("/format", json!(0), "rebuild"),
    ("/words_of_core", json!(9), "rebuild for revision"),
    ("/words_of_core", json!(0), "rebuild"),
    ("/schema", json!("e"), "another schema"),
    ("/words", json!({"words.rs": "e"}), "other words than words.rs has now"),
    ("/rule/text", json!(" "), "does not say what it measures"),
    ("/rule/limit/why", json!(""), "where the limit comes from"),
    ("/rule/limit/stricter", json!(0), "`stricter` is 1 or -1"),
    ("/rule/limit/name", json!("min_width"), "does not say its unit"),
    ("/rule/limit/value", kilograms, "no Weight in \"kg\""),
    ("/rule/limit/value", um.clone(), "not a whole number of mm"),
    ("/rule/kind", json!("house"), "house"),
    ("/rule/link", json!("sort"), "is no link"),
    ("/rule/link", json!("loves"), "is no link"),
    ("/rule/link", json!("liked_by"), "turns likes around"),
    (
      "/rule/exceptions/0/where",
      json!({"size": "x"}),
      "limits_by of the schema has not got it",
    ),
    (
      "/rule/exceptions/0/where",
      json!({"sort": "q"}),
      "which can only be: x, y",
    ),
    (
      "/rule/exceptions/0/limit",
      json!(3),
      "the limit is a Length, and this is a whole number",
    ),
    ("/rule/exceptions/0/limit", um, "Take a smaller unit"),
  ] {
    let mut section = section();
    *section.pointer_mut(path).unwrap() = value;
    let said = open(&section).unwrap_err();
    assert!(said.contains(wrong), "{path}: {said}");
  }
  let mut section = section();
  section["properties"] = json!([["thing", "weight"]]);
  let rule = open(&section).unwrap();
  assert!(
    rule_facts(rule)
      .unwrap_err()
      .contains("a property that the schema has not got")
  );
}

#[test]
fn examples_are_judged_like_any_map() {
  let mut section = section();
  let rule = open(&section).unwrap();
  assert!(example_count(rule).unwrap_err().contains("no example fails"));
  let ways = |section: &Value| {
    let rule = open(section).unwrap();
    let count = example_count(rule).unwrap_or(section["examples"].as_array().unwrap().len() * 4);
    (0..count)
      .map(|at| {
        example_open(rule, at)?;
        judge(rule, &[2], width);
        example_differs(rule, at)
      })
      .collect::<Vec<_>>()
  };
  assert_eq!(ways(&section), vec![Ok(String::new()); 8]);
  section["examples"][0]["expect"] =
    json!([{"on": "a", "value": {"count": 1, "unit": "mm", "of": "Length"}, "at": [0, 0]}]);
  section["examples"][1]["expect"] = json!([]);
  let said = ways(&section);
  assert_eq!(
    said[0],
    Ok("wide: no finding on a. It says: everything passes".to_owned())
  );
  for (message, (lon, lat, turn)) in
    said[1..4]
      .iter()
      .zip([(100.0, 45.0, 90), (179.9999, -17.0, 200), (-40.0, 70.0, 315)])
  {
    let prefix = format!("wide, drawn at {lon} longitude, {lat} latitude and turned by {turn} degrees: ");
    assert!(message.as_ref().unwrap().starts_with(&prefix));
  }
  assert_eq!(
    said[4],
    Ok(
      "nobody knows: unexpected gap on thing.wide/a (missing_value, sort). If intended, expect this gap in the example."
        .to_owned()
    )
  );
  for (thing, wrong) in [
    (json!({"kind": "units", "id": "a"}), "units"),
    (
      json!({"kind": "thing", "id": "a", "values": {"width": {"count": 1, "unit": "kg", "of": "Length"}}}),
      "no Length in",
    ),
    (
      json!({"kind": "thing", "id": "a", "values": {"width": 5}}),
      "thing.width is a Length, so write it with a unit, not 5",
    ),
    (
      json!({"kind": "thing", "id": "a", "values": {"sort": "q"}}),
      "does not fit the schema",
    ),
    (
      json!({"kind": "line", "id": "a", "values":{"plan": [[1e300, 0,null]]}}),
      "no place",
    ),
  ] {
    section["examples"] = json!([{"name": "it", "things": [thing], "expect": []}]);
    let said = ways(&section).remove(0).unwrap_err();
    assert!(said.contains(wrong), "{said}");
  }
}

#[test]
fn an_example_says_where_a_finding_points_and_what_it_shows() {
  let mut section = section();
  let line = json!({"kind": "line", "id": "l", "values":{"plan": [[0, 0,null], [1, 0,null], [3, 0,null]]}});
  let mut thing = section["examples"][0]["things"][0].clone();
  thing["values"]["width"]["count"] = json!(1);
  let mut said = |at: Value, shown: Value| {
    let value = json!({"count": 1, "unit": "mm", "of": "Length"});
    let expect = json!([{"on": "a", "value": value, "at": at, "shown": shown}]);
    section["examples"] = json!([{"name": "it", "things": [line, thing], "expect": expect}]);
    let rule = open(&section).unwrap();
    example_open(rule, 1).unwrap();
    // Kinds are read in the order of their names: the line is 0.
    assert_eq!((judge_begin(rule, 1), judge_at(rule, 1, 0)), (1, -1));
    let start = place_on(0, 0);
    let end = place_on(0, -1);
    judge_shows(rule, 0, crate::session::line_nearest(0, start));
    judge_measured(rule, 1000.0, crate::session::nearest_pin(0, end));
    example_differs(rule, 1).unwrap()
  };
  assert!(said(Value::Null, json!({})).contains("expected no place"));
  assert_eq!(said(json!([3, 0]), json!({"here": [0, 0]})), "");
  let wrong = said(json!([0, 0]), json!({}));
  assert!(wrong.contains("the finding points 3000 mm away from (0, 0)"));
  assert!(!wrong.contains("nearest_pin"));
  let shown = said(json!([3, 0]), json!({"here": [0, 1]}));
  assert!(shown.contains("here points 1000 mm away"));
  assert!(!shown.contains("nearest_pin"));
  assert!(said(json!([3, 0]), json!({"there": [0, 0]})).contains("does not show there"));
}

#[test]
fn a_null_pin_is_an_assertion_in_every_drawing() {
  let mut section = section();
  let example = &mut section["examples"][0];
  example["things"][0]["values"]["width"]["count"] = json!(1);
  example["expect"] = json!([{"on":"a","value":{"count":1,"unit":"mm","of":"Length"}}]);
  assert!(open(&section).is_err());
  for (pin, error) in [(Value::Null, ""), (json!([0, 0]), "expected a pin")] {
    section["examples"][0]["expect"][0]["at"] = pin;
    let rule = open(&section).unwrap();
    assert_eq!(example_count(rule), Ok(8));
    for at in 0..4 {
      let handle = example_open(rule, at).unwrap();
      assert_eq!((judge_begin(rule, 0), judge_at(rule, 0, 0)), (1, -1));
      assert_eq!(judge_measured(rule, 1000., -1), 1);
      let message = example_differs(rule, at).unwrap();
      assert_eq!(message.is_empty(), error.is_empty(), "{message}");
      assert!(message.contains(error), "{message}");
      crate::session::drop_map(handle);
    }
    drop_rule(rule);
  }
}

#[test]
fn the_default_checks_both_ends_and_each_emitted_target() {
  use crate::judge::judge_emitted;
  use crate::session::emit;
  let mut section = section();
  section["rule"]["exceptions"] = json!([]);
  section["rule"]["link"] = json!("likes");
  let rule = open(&section).unwrap();
  map(&json!({"left":[{"id":"L","plan":[0,0]}],"thing":[{"id":"A","likes":["B"]},{"id":"B"}]}));
  let begin = || assert_eq!((judge_begin(rule, 1), judge_at(rule, 1, 0)), (1, 2));
  begin();
  assert_eq!(judge_measured(rule, 1000., -1), 1);
  let said = judge_said(rule).unwrap();
  assert_eq!(said["findings"][0]["key"], "thing.wide/A/B");
  assert_eq!(said["findings"][0]["no_place"], true);
  begin();
  assert_eq!(emit(2, 1000., -1), 0);
  assert_eq!(judge_emitted(rule), 1);
  let said = judge_said(rule).unwrap();
  assert_eq!(said["findings"][0]["key"], "thing.wide/A/B@B");
  assert_eq!(said["findings"][0]["no_place"], true);
  begin();
  assert_eq!(emit(0, 1000., -1), 0);
  assert_eq!(judge_emitted(rule), -1);
  assert!(judge_said(rule).unwrap_err().contains("say where"));

  // The second end has a point. The engine must not choose it silently.
  let mut layout = on();
  layout["kinds"][2]["properties"][2]["type"] = json!("left");
  layout["kinds"][2]["properties"][3]["reverse_of"] = Value::Null;
  let layout = signed(layout);
  section["schema"] = layout["digest"].clone();
  let rule = open_rule(&layout.to_string(), &section.to_string(), "", "").unwrap();
  let mut data = Map::new(Schema::read(&layout.to_string()).unwrap()).unwrap();
  edit(
    &mut data,
    r#"{"crs":"OGC:CRS84","left":[{"id":"L","plan":[0,0]}],"thing":[{"id":"A","likes":["L"]}]}"#,
  )
  .unwrap();
  with(|s| s.hold_map(data));
  assert_eq!((judge_begin(rule, 1), judge_at(rule, 1, 0)), (1, 0));
  assert_eq!(judge_measured(rule, 1000., -1), -1);
  assert!(judge_said(rule).unwrap_err().contains("say where"));
  assert_eq!((judge_begin(rule, 1), judge_at(rule, 1, 0)), (1, 0));
  assert_eq!(judge_measured(rule, 1000., place_on(0, 0)), 1);
  let said = judge_said(rule).unwrap();
  assert_eq!(said["findings"][0]["at"], json!({"lon_ndeg":0,"lat_ndeg":0}));
  assert!(said["findings"][0].get("no_place").is_none());
}

#[test]
fn missing_inherited_geometry_is_not_a_kind_without_geometry() {
  let mut layout = on();
  layout["kinds"][8]["properties"][0]["required"] = json!(false);
  let layout = signed(layout);
  let mut section = section();
  section["schema"] = layout["digest"].clone();
  section["rule"]["kind"] = json!("both");
  section["rule"]["exceptions"] = json!([]);
  let rule = open_rule(&layout.to_string(), &section.to_string(), "", "").unwrap();
  let mut data = Map::new(Schema::read(&layout.to_string()).unwrap()).unwrap();
  edit(
    &mut data,
    r#"{"crs":"OGC:CRS84","left":[{"id":"L"},{"id":"N","plan":null}],
    "right":[{"id":"R","plan":[23,27]}],"thing":[{"id":"T"}]}"#,
  )
  .unwrap();
  let [left, none, right, thing] = ["L", "N", "R", "T"].map(|id| data.ids.find(id).unwrap() as i32);
  with(|s| s.hold_map(data));
  assert_eq!((judge_begin(rule, left), judge_at(rule, left, 0)), (1, -1));
  assert_eq!(judge_measured(rule, 1000., -1), -1);
  assert!(judge_said(rule).unwrap_err().contains("say where"));
  drop_rule(rule);

  // The same witness on a new rule. Only the key decides the default pin.
  section["requires_optional_drawings"] = json!(true);
  for (kind, row) in [("both", left), ("both", none), ("thing", thing)] {
    section["rule"]["kind"] = json!(kind);
    let rule = open_rule(&layout.to_string(), &section.to_string(), "", "").unwrap();
    assert_eq!((judge_begin(rule, row), judge_at(rule, row, 0)), (1, -1));
    assert_eq!(judge_shows(rule, 0, place_on(right, 0)), 0);
    assert_eq!(judge_measured(rule, 1000., -1), if row == thing { 1 } else { 2 });
    let answer = judge_said(rule).unwrap();
    let record = if row == thing {
      let finding = &answer["findings"][0];
      assert_eq!(finding["no_place"], true);
      assert_eq!(finding.get("at"), Some(&Value::Null));
      finding
    } else {
      let gap = &answer["gaps"][0];
      assert_eq!(gap["reason"], "missing_value");
      assert_eq!(gap["about"], "plan");
      assert!(gap.get("at").is_none() && gap.get("no_place").is_none());
      gap
    };
    assert_eq!(record["shown"]["here"], json!({"lon_ndeg":23,"lat_ndeg":27}));
    drop_rule(rule);
  }
}

/// A module can come from anywhere, so its text can say anything.
#[test]
fn damaged_rules_are_refused_and_nothing_breaks() {
  let whole = section().to_string();
  let mut random = 7_u32;
  let mut next = move |below: usize| {
    random = random.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
    (random >> 8) as usize % below
  };
  let parts = [
    "null",
    "-1",
    "1e308",
    "\"units\"",
    "[]",
    "{}",
    "\"thing\"",
    "\"x\"",
    "0",
    "\"mm\"",
    "true",
  ];
  let mut damaged = Vec::new();
  for _ in 0..5000 {
    let mut all: Vec<&str> = whole.split_inclusive([',', ':', '[', '{', '}', ']']).collect();
    for _ in 0..=next(2) {
      let at = next(all.len());
      all[at] = match next(3) {
        0 => "",
        1 => all[next(all.len())],
        _ => parts[next(parts.len())],
      };
    }
    damaged.push(all.concat());
  }
  // The stricter section format refuses more mutations before they can be
  // judged.
  let opened = |damaged: &[String]| {
    let mut opened = 0;
    for text in damaged {
      let Ok(rule) = open_rule(&on().to_string(), text, "", "") else {
        continue;
      };
      opened += 1;
      let _ = rule_facts(rule);
      for at in 0..example_count(rule).unwrap_or(8) {
        if example_open(rule, at).is_ok() {
          judge(rule, &[0, 2, 3], width);
          let _ = example_differs(rule, at);
        }
      }
    }
    opened
  };
  // Each thread has an engine of its own.
  let opened: i32 = std::thread::scope(|threads| {
    let parts: Vec<_> = damaged
      .chunks(1250)
      .map(|part| threads.spawn(|| opened(part)))
      .collect();
    parts.into_iter().map(|part| part.join().unwrap()).sum()
  });
  assert!(opened > 50, "{opened}");
}

#[test]
fn a_rule_says_how_far_it_looks() {
  let reach = |reach: Value| {
    let mut section = section();
    section["rule"]["kind"] = json!("line");
    section["rule"]["exceptions"] = json!([]);
    section["rule"]["reach"] = reach;
    open(&section)
  };
  let meters = |count: f64| json!({"count": count, "unit": "mm", "of": "Length"});
  for wrong in [
    json!(5),
    meters(0.0),
    meters(2.1e7),
    json!({"count": 1, "unit": "mm", "of": "Width"}),
  ] {
    assert!(reach(wrong).is_err());
  }
  let (near, blind) = (reach(meters(100_000.0)).unwrap(), reach(Value::Null).unwrap());
  assert_eq!(rule_facts(near).unwrap()["reach_um"], json!(1e8));
  // Some 56 m from one to the next.
  let line = |id: &str, at: i64| json!({"id": id, "plan":[[0,at * 500_000,null],[100,at * 500_000,null]]});
  map(&json!({"crs":"OGC:CRS84","line": [line("a", 0), line("b", 1), line("c", 2), line("d", 9)]}));
  let look = |rule: i32, um: f64| {
    judge(rule, &[0], |thing, _| {
      near_thing(thing, list_new(), um);
      Some(1e6)
    });
    judge_said(rule)
  };
  assert!(look(near, 1e8).is_ok());
  // Also if nothing comes of it: it could have found something.
  assert!(
    look(near, 1.01e8)
      .unwrap_err()
      .contains("101000 mm but reach is 100000 mm")
  );
  assert!(
    look(blind, 1.0)
      .unwrap_err()
      .contains("0.001 mm but the rule declares no reach")
  );
  let mut around = judge_near(near, 0).unwrap();
  around.sort_unstable();
  assert_eq!((around, judge_near(blind, 0).unwrap()), (vec![0, 1], vec![]));
}

/// Each end of a link has its own limit and severity.
#[test]
fn of_two_ends_the_worse_one_that_is_broken_is_told() {
  let mut section = section();
  let mm = |count: i64| json!({"count": count, "unit": "mm", "of": "Length"});
  section["rule"]["link"] = json!("likes");
  section["rule"]["exceptions"] = json!([
    {"where": {"sort": "x"}, "limit": mm(200), "off": null, "severity": "info"},
    {"where": {"sort": "y"}, "limit": mm(50), "off": null, "severity": "error", "why": "so"},
  ]);
  let rule = open(&section).unwrap();
  map(&json!({"crs":"OGC:CRS84",
    "line": [{"id": "l", "plan":[[0,0,null],[9,0,null]]}],
    "thing": [{"id": "a", "sort": "x", "likes": ["b"]}, {"id": "b", "sort": "y", "likes": []}],
  }));
  let mut told = Vec::new();
  for value in [300_000.0, 100_000.0, 10_000.0] {
    assert_eq!((judge_begin(rule, 1), judge_at(rule, 1, 0)), (1, 2));
    judge_measured(rule, value, place_on(0, 0));
    let said = judge_said(rule).unwrap();
    let one = &said["findings"][0];
    told.push(json!([one["severity"], one["limit"]["value"]]));
  }
  assert_eq!(json!(told), json!([[null, null], ["info", 200], ["error", 50]]));
}

const FILE: &str = "severity = 'info'\nmin_width_mm = 80\nwhy = 'so'\nrange = [10, 120]\n\
  except = [{ where = { likes = 'z' }, min_width_mm = 60 }]";

#[test]
fn a_file_and_a_profile_change_the_limit_and_no_example() {
  let profile = "['thing.wide']\nversion = 7\nmin_width_mm = 50\nseverity = 'error'\nwhy = 'p'\n\
    except = [{ where = { sort = 'x' }, off = true }, { where = { sort = 'y' }, severity = 'info' }]\n\
    ['thing.other']\nwhy = 'not here'";
  let rule = laid(&section(), FILE, profile).unwrap();
  for number in 0..example_count(rule).unwrap_or(2) {
    example_open(rule, number).unwrap();
    judge(rule, &[2], width);
    assert_eq!(example_differs(rule, number).unwrap(), "");
  }
  map(&json!({"crs":"OGC:CRS84",
    "line": [{"id": "l", "plan":[[0,0,null],[9,0,null]]}],
    "thing": [
      {"id": "a", "sort": null, "likes": []}, {"id": "b", "sort": "x", "likes": []},
      {"id": "c", "sort": null, "likes": ["z"]}, {"id":"z","likes":[]},
    ],
  }));
  for thing in 1..4 {
    if judge_begin(rule, thing) == 1 && judge_at(rule, thing, 0) >= -1 {
      judge_measured(rule, 49_000.0, place_on(0, 0));
    }
  }
  let said = judge_said(rule).unwrap();
  let told = said["findings"].as_array().unwrap().iter();
  let told: Vec<Value> = told
    .map(|one| json!([one["key"], one["severity"], one["limit"]["value"]]))
    .collect();
  assert_eq!(
    json!(told),
    json!([["thing.wide/a", "error", 50], ["thing.wide/c", "error", 60]])
  );
  assert_eq!(
    rule_notes(rule).unwrap(),
    ["the profile has an exception for sort = \"y\", and nothing that was judged lies there",]
  );
}

#[test]
fn a_file_or_a_profile_that_does_not_fit_is_refused() {
  let file = |lines: &str| format!("severity = 'info'\nmin_width_mm = 80\nwhy = 'so'\n{lines}");
  let short = |lines: &str| lines.to_owned();
  for (text, wrong) in [
    (short("min_width_mm = 80\nwhy = 'so'"), "it needs `severity`"),
    (short("severity = 'info'\nwhy = 'so'"), "it needs `min_width_mm`"),
    (short("severity = 'info'\nmin_width_mm = 80"), "it needs `why`"),
    (short("severity = 'bad'"), "not \"bad\""),
    (short("why = 'so'\nwhy = 'so'"), "no TOML, line 2"),
    (short("severity = "), "no TOML, line 1"),
    (short("min_width_mm = 8.5"), "a whole number"),
    (short("min_width_cm = 8"), "There are: min_width_mm"),
    (file("range = [9, 1]"), "the smallest and the largest"),
    (file("range = [90, 99]"), "outside of its own range"),
    (file("when = 'later'"), "instant, debounced"),
    (file("trial = 'yes'"), "true or false"),
    (file("version = 7"), "there is no `version` here"),
    (file("except = [{ off = true }]"), "needs a place"),
    (file("except = [{ where = { sort = 'x' } }]"), "changes nothing"),
    (
      file("[[except]]\nwhere = { sort = 'x' }\noff = true\ntrial = true"),
      "an exception has no `trial`",
    ),
    (
      file("except = [{ where = { sort = 'x' }, off = true }, { where = { sort = 'x' }, off = false }]"),
      "two exceptions for sort = \"x\"",
    ),
    (
      file("except = [{ where = { sort = 'q' }, off = true }]"),
      "which can only be: x, y",
    ),
  ] {
    let said = laid(&section(), &text, "").unwrap_err();
    assert!(said.contains(wrong), "{text}: {said}");
  }
  let own = "severity = 'info'\nmin_width_mm = 80\nwhy = 'so'\nrange = [10, 120]\n\
    except = [{ where = { sort = 'x' }, min_width_mm = 100 }]";
  for (lines, wrong) in [
    ("min_width_mm = 50\nversion = 7", "it needs `why`"),
    ("min_width_mm = 50\nwhy = 'p'", "add `version = 7`"),
    ("min_width_mm = 5\nwhy = 'p'\nversion = 7", "it can be 10 to 120"),
    ("range = [1, 2]\nwhy = 'p'", "there is no `range` here"),
    (
      "why = 'p'\nexcept = { where = { sort = 'x' }, off = true }",
      "`except` is a list",
    ),
    ("why = 'p'\nwhere = { sort = 'x' }", "there is no `where` here"),
  ] {
    let said = laid(&section(), own, &format!("['thing.wide']\n{lines}")).unwrap_err();
    assert!(said.contains(wrong), "{lines}: {said}");
  }
  let said = laid(
    &section(),
    &file(""),
    "['thing.wide']\nmin_width_mm = 90\nwhy = 'p'\nversion = 7",
  )
  .unwrap_err();
  assert!(said.contains("nobody else may set min_width_mm"), "{said}");
}

/// A place that goes before another one must not change what holds there.
#[test]
fn a_profile_loosens_nothing_that_it_does_not_name() {
  let own = "severity = 'info'\nmin_width_mm = 80\nwhy = 'so'\nrange = [10, 120]\n\
    except = [{ where = { likes = 'z' }, min_width_mm = 100 }]";
  let profile = |lines: &str| format!("['thing.wide']\nwhy = 'p'\nversion = 7\n{lines}");
  let loosens = profile("except = [{ where = { sort = 'x' }, min_width_mm = 50 }]");
  let said = laid(&section(), own, &loosens).unwrap_err();
  assert!(
    said.contains("would also hold for likes = \"z\", where the rule has 100"),
    "{said}"
  );
  let named = "except = [{ where = { sort = 'x' }, min_width_mm = 50 }, \
    { where = { sort = 'x', likes = 'z' }, min_width_mm = 100 }]";
  laid(&section(), own, &profile(named)).unwrap();
  // A stricter one may, and what stays looser than the profile is said.
  laid(
    &section(),
    own,
    &profile("except = [{ where = { sort = 'x' }, min_width_mm = 110 }]"),
  )
  .unwrap();
  let rule = laid(&section(), own, &profile("min_width_mm = 120")).unwrap();
  assert_eq!(
    rule_notes(rule).unwrap(),
    ["min_width_mm = 120 for everywhere leaves 100 mm for likes = \"z\", as the rule has it"]
  );
}

/// What the engine says to a profile on top of the exceptions of a rule: why
/// it is refused, or its notes.
fn on_top(own: &str, lines: &str) -> Vec<String> {
  let file = format!("severity = 'warning'\nmin_width_mm = 80\nwhy = 'so'\nrange = [10, 200]\nexcept = [{own}]");
  let profile = format!("['thing.wide']\nwhy = 'p'\nversion = 7\n{lines}");
  let mut said = laid(&section(), &file, &profile).map_or_else(|wrong| vec![wrong], |rule| rule_notes(rule).unwrap());
  // There is no map yet.
  said.retain(|one| !one.ends_with("nothing that was judged lies there"));
  said
}

#[test]
fn a_profile_and_the_exceptions_of_a_rule() {
  let z = "{ where = { likes = 'z' }, min_width_mm = 150, severity = 'error' }";
  let off = "{ where = { likes = 'z' }, off = true }";
  let both = "{ where = { sort = 'x', likes = 'z' }, min_width_mm = 40 }";
  for (own, lines, says) in [
    // The rule itself says what holds where both meet.
    (
      format!("{z}, {both}"),
      "except = [{ where = { sort = 'x' }, min_width_mm = 60 }]",
      "leaves 40 mm for likes = \"z\", sort = \"x\"",
    ),
    // Only a number names a number.
    (
      z.to_owned(),
      "except = [{ where = { sort = 'x' }, min_width_mm = 60 }, { where = { sort = 'x', likes = 'z' }, off = false }]",
      "would also hold for likes = \"z\", where the rule has 150",
    ),
    // An exception without a number takes nothing from anyone.
    (
      "{ where = { likes = 'z' }, severity = 'error' }".to_owned(),
      "except = [{ where = { sort = 'x' }, min_width_mm = 60 }]",
      "",
    ),
    // The severity is as much worth as the number.
    (
      z.to_owned(),
      "except = [{ where = { sort = 'x' }, severity = 'info' }]",
      "severity = \"info\" for sort = \"x\" would also hold for likes = \"z\", where the rule has error",
    ),
    (
      z.replace("error", "info"),
      "severity = 'error'",
      "severity = \"error\" for everywhere leaves info for likes = \"z\"",
    ),
    // Where the rule is off, a number does nothing.
    (
      off.to_owned(),
      "except = [{ where = { likes = 'z' }, min_width_mm = 60 }]",
      "does nothing, since the rule is off for likes = \"z\". Add `off = false`",
    ),
    (
      off.to_owned(),
      "except = [{ where = { sort = 'x', likes = 'z' }, severity = 'info' }]",
      "does nothing, since the rule is off for likes = \"z\"",
    ),
    // Nor does it do anything to be off where the rule says that it is on.
    (
      "{ where = { likes = 'z' }, off = false }".to_owned(),
      "except = [{ where = { sort = 'x' }, off = true }]",
      "",
    ),
    (
      "{ where = { sort = 'x' }, off = false }".to_owned(),
      "except = [{ where = { likes = 'z' }, off = true }]",
      "off = true for likes = \"z\" leaves the rule on for sort = \"x\"",
    ),
    // What the profile itself says somewhere is what counts there.
    (
      z.to_owned(),
      "except = [{ where = { likes = 'z' }, min_width_mm = 55 }, { where = { sort = 'x' }, min_width_mm = 60 }]",
      "",
    ),
    (
      z.to_owned(),
      "except = [{ where = { likes = 'z' }, min_width_mm = 65 }, { where = { sort = 'x' }, min_width_mm = 60 }]",
      "where the profile has 65",
    ),
    (
      off.to_owned(),
      "min_width_mm = 90",
      "min_width_mm = 90 for everywhere leaves the rule off for likes = \"z\"",
    ),
  ] {
    let said = on_top(&own, lines);
    let fits = if says.is_empty() {
      said.is_empty()
    } else {
      said.len() == 1 && said[0].contains(says)
    };
    assert!(fits, "{own} and {lines}: {said:?}");
  }
  let on = "except = [{ where = { likes = 'z' }, min_width_mm = 60, off = false }]";
  assert!(on_top(off, on).is_empty());
}

#[test]
fn a_profile_without_quotes_or_a_table_is_refused() {
  for (profile, wrong) in [
    ("[thing.wide]\nwhy = 'p'", "write [\"thing.wide\"], with quotes"),
    (
      "[\"chute.run\".numbers]\nmin_run_mm = 700",
      "directly under [\"chute.run\"]",
    ),
    (
      "[thing.wide.numbers]\nmin_width_mm = 65",
      "[\"chute.run\"]\nversion = 1\nmin_run_mm = 700",
    ),
    ("[a.b.c]\nwhy = 'p'", "write [\"a.b.c\"], with quotes"),
    ("why = 'p'", "`why` stands outside of a table"),
    ("[", "the profile: this is no TOML, line 1"),
  ] {
    for said in [
      laid(&section(), "", profile).unwrap_err(),
      strangers(profile, &[]).unwrap_err(),
    ] {
      assert!(said.contains(wrong), "{profile}: {said}");
    }
  }
}

fn nested_places(optional: bool) -> Value {
  let mut schema = on();
  let mut within = schema["kinds"][2]["properties"][2].clone();
  for (name, value) in [
    ("number", json!(6)),
    ("name", json!("within")),
    ("link", json!("one")),
    ("optional", json!(optional)),
    ("reverse_of", json!(null)),
  ] {
    within[name] = value;
  }
  schema["kinds"][2]["properties"].as_array_mut().unwrap().push(within);
  for (n, i) in [3, 6, 7, 8].into_iter().enumerate() {
    schema["kinds"][i]["properties"][0]["number"] = json!(7 + n);
  }
  schema["limits_by"] = json!(["sort", "likes", "within"]);
  signed(schema)
}

/// A place can lie in another one, and nobody may know in which.
#[test]
fn places_in_places() {
  let schema = nested_places(false);
  let mut section = section();
  section["schema"] = schema["digest"].clone();
  let judged = |file: &str, profile: &str, rows: Value| {
    let file = format!("severity = 'info'\nmin_width_mm = 100\nwhy = 'so'\nrange = [1, 200]\n{file}");
    let profile = format!("['thing.wide']\nwhy = 'p'\nversion = 7\n{profile}");
    let rule = open_rule(&schema.to_string(), &section.to_string(), &file, &profile).unwrap();
    let mut map = Schema::read(&schema.to_string()).and_then(Map::new).unwrap();
    let rows = json!({"crs":"OGC:CRS84","line": [{"id": "l", "plan":[[0,0,null],[9,0,null]]}], "thing": rows});
    edit(&mut map, &rows.to_string()).unwrap();
    with(|session| session.hold_map(map));
    let thing = 1;
    if judge_begin(rule, thing) == 1 && judge_at(rule, thing, 0) >= -1 {
      judge_measured(rule, 90_000.0, place_on(0, 0));
    }
    let said = judge_said(rule).unwrap();
    let findings = said["findings"]
      .as_array()
      .unwrap()
      .iter()
      .map(|one| one["limit"]["value"].clone());
    let gaps = said["gaps"].as_array().unwrap().iter().map(|one| one["reason"].clone());
    (findings.chain(gaps).collect::<Vec<_>>(), rule_notes(rule).unwrap())
  };
  let two =
    "except = [{ where = { likes = 'in' }, min_width_mm = 95 }, { where = { likes = 'around' }, min_width_mm = 50 }]";
  let on = json!({"id": "a", "sort": null, "likes": ["in"]});
  let known = json!([on, {"id": "in", "within": "around", "likes": []}, {"id": "around", "within": null, "likes": []}]);
  assert_eq!(judged("", two, known.clone()), (vec![json!(95)], vec![]));
  // The inner place is named, so the outer one does not matter. Without it,
  // both can be.
  let lost = json!([on, {"id": "in", "likes": []}]);
  let note = |place: &str, what: &str| format!("the profile has an exception for likes = {place:?}, and {what}");
  let nothing = "nothing that was judged lies there";
  assert_eq!(
    judged("", two, lost.clone()),
    (vec![json!(95)], vec![note("around", nothing)])
  );
  let outer = "except = [{ where = { likes = 'around' }, min_width_mm = 50 }]";
  assert_eq!(judged("", outer, lost).0, [json!("missing_link")]);
  // It is off around, which nobody can tell before a map is there.
  let off = "except = [{ where = { likes = 'around' }, off = true }]";
  let inner = "except = [{ where = { likes = 'in' }, min_width_mm = 95 }]";
  let what = "all that lies there is where the rule is off, for likes = \"around\". To have it judged, say `off = false` \
    for likes = \"in\"";
  assert_eq!(judged(off, inner, known), (vec![], vec![note("in", what)]));
}

#[test]
fn a_link_with_one_unknown_parent_shared_by_both_ends() {
  let schema = nested_places(true);
  let mut section = section();
  section["schema"] = schema["digest"].clone();
  section["rule"]["link"] = json!("likes");
  let file = r#"
    severity = "warning"
    min_width_mm = 80
    why = "Room to pass"
    except = [
      { where = { sort = "y" }, min_width_mm = 100 },
      { where = { sort = "x", within = "north" }, min_width_mm = 100 },
      { where = { sort = "y", within = "north" }, min_width_mm = 80 },
    ]
  "#;
  let layout = schema.to_string();
  let rule = open_rule(&layout, &section.to_string(), file, "").unwrap();
  let run = |court: Value| {
    let rows = json!({
      "crs":"OGC:CRS84","line": [{"id": "l", "plan": [[0, 0, null], [9, 0, null]]}],
      "thing": [
        {"id": "a", "sort": "x", "within": "court", "likes": ["b"]},
        {"id": "b", "sort": "y", "within": "court"},
        court, {"id": "north", "within": null}, {"id": "south", "within": null}
      ]
    });
    let mut map = Map::new(Schema::read(&layout).unwrap()).unwrap();
    edit(&mut map, &rows.to_string()).unwrap();
    with(|s| s.hold_map(map));
    assert_eq!((judge_begin(rule, 1), judge_at(rule, 1, 0)), (1, 2));
    judge_measured(rule, 90_000.0, place_on(0, 0));
    judge_said(rule).unwrap()
  };
  for (parent, sort) in [(json!("north"), "x"), (json!("south"), "y"), (Value::Null, "y")] {
    let report = run(json!({"id": "court", "within": parent}));
    assert_eq!(report["gaps"], json!([]));
    let findings = report["findings"].as_array().unwrap();
    assert_eq!(findings.len(), 1);
    assert_eq!(findings[0]["limit"]["where"]["sort"], sort);
    assert_eq!(findings[0]["limit"]["value"], 100);
  }
  // The ends currently consider court.within independently. A pass would
  // require the same court to be outside north for a and inside it for b.
  let report = run(json!({"id": "court"}));
  assert_eq!(report["findings"], json!([]));
  assert_eq!(
    report["gaps"],
    json!([{
      "rule": "thing.wide", "key": "thing.wide/a/b", "subjects": ["a", "b"],
      "code":"G002","reason": "missing_link", "about": "within"
    }])
  );
  drop_rule(rule);
}

/// Of one map, and also where nobody knows something else about the thing.
#[test]
fn which_places_a_profile_names_for_nothing() {
  let profile = "['thing.wide']\nwhy = 'p'\nversion = 7\n\
    except = [{ where = { sort = 'x' }, severity = 'error' }, { where = { likes = 'z' }, min_width_mm = 70 }]";
  let rule = laid(
    &section(),
    "severity = 'info'\nmin_width_mm = 80\nwhy = 'so'\nrange = [10, 200]",
    profile,
  )
  .unwrap();
  let notes = |thing: Value| {
    map(
      &json!({"crs":"OGC:CRS84","line": [{"id": "l", "plan":[[0,0,null],[9,0,null]]}], "thing": [thing, {"id":"z","likes":[]}]}),
    );
    assert_eq!((judge_begin(rule, 1), judge_at(rule, 1, 0)), (1, -1));
    judge_measured(rule, 10_000.0, place_on(0, 0));
    assert_eq!(judge_said(rule).unwrap()["findings"].as_array().map(Vec::len), Some(1));
    rule_notes(rule).unwrap().len()
  };
  // It surely lies at z, and may be an x.
  assert_eq!(notes(json!({"id": "a", "likes": ["z"]})), 1);
  assert_eq!(notes(json!({"id": "a", "sort": "x", "likes": ["z"]})), 0);
  assert_eq!(notes(json!({"id": "a", "sort": "y", "likes": []})), 2);
  // The next map has nothing that is judged.
  assert_eq!(notes(json!({"id": "a", "sort": "x", "likes": ["z"]})), 0);
  map(&json!({"crs":"OGC:CRS84","thing": []}));
  assert_eq!(rule_notes(rule).unwrap().len(), 2);
}

/// Off is where nobody can doubt it.
#[test]
fn a_rule_that_may_be_off_is_not_said_to_be() {
  let file = "severity = 'info'\nmin_width_mm = 80\nwhy = 'so'\nrange = [10, 200]\n\
    except = [{ where = { sort = 'x' }, off = true }]";
  let profile = "['thing.wide']\nwhy = 'p'\nversion = 7\nexcept = [{ where = { likes = 'z' }, min_width_mm = 70 }]";
  let rule = laid(&section(), file, profile).unwrap();
  let notes = |thing: Value| {
    map(&json!({"crs":"OGC:CRS84","thing": [thing, {"id":"z","likes":[]}]}));
    if judge_begin(rule, 0) == 1 && judge_at(rule, 0, 0) >= -1 {
      judge_measured(rule, 90_000.0, -1);
    }
    judge_said(rule).unwrap();
    let mut said = rule_notes(rule).unwrap();
    assert_eq!(
      said.remove(0),
      "min_width_mm = 70 for likes = \"z\" leaves the rule off for sort = \"x\""
    );
    said
  };
  assert!(notes(json!({"id": "a", "likes": ["z"]})).is_empty());
  let said = notes(json!({"id": "a", "sort": "x", "likes": ["z"]}));
  let advice =
    "where the rule is off, for sort = \"x\". To have it judged, say `off = false` for likes = \"z\", sort = \"x\"";
  assert!(said.len() == 1 && said[0].contains(advice), "{said:?}");
}

#[test]
fn gaps_identify_each_link_even_when_the_reason_is_the_same() {
  let mut section = section();
  section["rule"]["link"] = json!("likes");
  section["rule"]["exceptions"] = json!([]);
  let rule = open(&section).unwrap();
  map(
    &json!({"crs":"OGC:CRS84","thing":[{"id":"a","likes":["c","b","b","lost"]},{"id":"b","likes":[]},{"id":"c","likes":[]}]}),
  );
  judge(rule, &[2], |first, _| {
    assert_eq!(judge_gap(rule, 3, 1, first, 0), 0);
    None
  });
  let said = judge_said(rule).unwrap();
  let gaps = said["gaps"].as_array().unwrap();
  assert_eq!(gaps.len(), 4);
  for (gap, target) in gaps.iter().zip(["b", "b", "c", "lost"]) {
    assert_eq!(gap["key"], format!("thing.wide/a/{target}"));
    assert_eq!(gap["subjects"], json!(["a", target]));
    assert_eq!(gap["subjects"][0], "a");
  }
}

#[test]
fn local_failures_are_gaps_with_distinct_reasons() {
  let rule = open(&section()).unwrap();
  map(&json!({"crs":"OGC:CRS84","thing":[{"id":"a","likes":[]}]}));
  for (code, reason) in [(8, "arithmetic"), (9, "cannot_measure")] {
    judge_at(rule, 0, 0);
    assert_eq!(judge_gap(rule, code, 1, 0, 0), 0);
    let said = judge_said(rule).unwrap();
    assert_eq!(said["gaps"][0]["reason"], reason);
    assert_eq!(said["gaps"][0]["about"], "a");
  }
}

#[test]
fn a_gap_can_name_a_thing_with_an_empty_id() {
  let rule = open(&section()).unwrap();
  // A link can name the empty id even though a row with that id is anonymous.
  map(&json!({"thing":[{"id":"a","likes":[""]}]}));
  judge_at(rule, 1, 0);
  judge_gap_said(rule, "arithmetic", "").unwrap();
  let interpreted = judge_said(rule).unwrap();

  judge_at(rule, 1, 0);
  assert_eq!(judge_gap(rule, 8, 1, 1, 0), 0);
  assert_eq!(judge_said(rule).unwrap(), interpreted);
  assert_eq!(interpreted["gaps"][0]["subjects"], json!([""]));

  judge_at(rule, 1, 0);
  assert_eq!(judge_gap(rule, 8, 1, 2, 0), -1);
  assert!(judge_said(rule).unwrap_err().contains("something that there is not"));
}

#[test]
fn a_gap_can_give_empty_text() {
  let mut section = section();
  section["texts"] = json!([""]);
  let rule = open(&section).unwrap();
  map(&json!({"crs":"OGC:CRS84","thing":[{"id":"a","likes":[]}]}));
  judge_at(rule, 0, 0);
  judge_gap_said(rule, "cannot_measure", "").unwrap();
  let interpreted = judge_said(rule).unwrap();

  judge_at(rule, 0, 0);
  assert_eq!(judge_gap(rule, 9, 0, crate::judge::ABSENT, 0), 0);
  assert_eq!(judge_said(rule).unwrap(), interpreted);
  assert_eq!(interpreted["gaps"][0]["about"], "");
}

#[test]
fn flags_and_alternatives_only_admit_possible_limits() {
  let mut layout = on();
  layout["limits_by"] = json!(["sort", "count"]);
  for at in [1, 5] {
    let property = &mut layout["kinds"][2]["properties"][at];
    property["type"] = json!("bool");
    property["optional"] = json!(false);
    property["choices"] = Value::Null;
  }
  let schema = signed(layout);
  let mut said = section();
  said["schema"] = schema["digest"].clone();
  said["rule"]["exceptions"] = json!([]);
  let file = "severity='error'\nwhy='test'\nmin_width_mm=100\nrange=[1,120]\n";
  let either = "except=[{any=[{sort=true},{count=true}],min_width_mm=50}]";
  let open = |lines: &str| open_rule(&schema.to_string(), &said.to_string(), &format!("{file}{lines}"), "");
  let rule = open(either).unwrap();
  let mut data = Map::new(Schema::read(&schema.to_string()).unwrap()).unwrap();
  edit(
    &mut data,
    &json!({"crs":"OGC:CRS84","line":[{"id":"l","plan":[[0,0,null],[9,0,null]]}],"thing":[
      {"id":"a","sort":true},{"id":"b","count":true},{"id":"c","count":false},
      {"id":"d","count":false,"sort":false},{"id":"e"},{"id":"f"}
    ]})
    .to_string(),
  )
  .unwrap();
  with(|s| s.hold_map(data));
  let run = |rule| {
    for i in 1..=6 {
      judge_at(rule, i, 0);
      let value = match i {
        5 => 49.,
        6 => 100.,
        _ => 75.,
      };
      judge_measured(rule, value * 1000., place_on(0, 0));
    }
    judge_said(rule).unwrap()
  };
  let result = run(rule);
  assert_eq!(result["findings"].as_array().unwrap().len(), 2, "{result}");
  assert_eq!(result["gaps"].as_array().unwrap().len(), 1);
  assert_eq!(result["gaps"][0]["subjects"][0], "c");
  let both = open("except=[{where={sort=false},min_width_mm=60},{where={sort=true},min_width_mm=70}]").unwrap();
  assert_eq!(run(both)["gaps"], json!([]));
  for wrong in [
    "any=[]",
    "any=[{}]",
    "where={sort='true'}",
    "any=[{sort=false}],where={count=true}",
  ] {
    assert!(open(&format!("except=[{{{wrong},off=true}}]")).is_err(), "{wrong}");
  }
}

const NUMBERS: &str = "severity='warning'\nmin_width_mm=100\nwhy='space'\nrange=[1,200]\n[numbers]\nahead_mm={value=80,why='look',range=[1,90]}\nmax_posts={value=2,why='room',range=[1,5]}";

#[test]
fn settings_require_a_rule_object() {
  let layout = on().to_string();
  for input in [
    "[]",
    "true",
    "42",
    "null",
    r#""gate""#,
    "{}",
    r#"{"rule":[]}"#,
    r#"{"rule":null}"#,
  ] {
    let error = crate::settings::fill(&layout, input, "").unwrap_err();
    assert!(error.contains("object") && error.contains("rule"), "{input}: {error}");
  }
}

#[test]
fn a_rule_needs_the_current_format_and_number_declarations_even_with_a_settings_file() {
  let mut old = section();
  old["rule"].as_object_mut().unwrap().remove("numbers");
  old["format"] = json!(2);
  assert_eq!(
    laid(&old, FILE, "").unwrap_err(),
    "Rule format 2 is unsupported, rebuild for format 4."
  );
  old["format"] = json!(3);
  assert!(open(&old).unwrap_err().contains("missing field `numbers`"));
}

#[test]
fn any_is_reserved_for_selectors() {
  let mut said = section();
  said["rule"]["limit"] = json!({"name":"any","value":2,"stricter":1,"why":"space"});
  said["rule"]["exceptions"] = json!([]);
  let file = "severity='warning'\nany=2\nwhy='space'\nexcept=[{where={sort='x'},any=4}]";
  let error = crate::settings::fill(&on().to_string(), &said.to_string(), file).unwrap_err();
  assert!(error.contains("`any`") && error.contains("reserved"), "{error}");
}

fn numbered() -> Value {
  let mut said = section();
  said["rule"]["numbers"] = json!([
    {"name":"ahead_mm","of":"Length","stricter":0},
    {"name":"max_posts","stricter":1}
  ]);
  said
}

#[test]
fn declare_each_setting_once_in_both_the_source_and_the_module() {
  let fill = |text: &str| crate::settings::fill(&on().to_string(), text, NUMBERS);
  let mut source = numbered();
  source["rule"]["comparison"] = json!({"min_width_mm":"exact"});
  let repeat = |s: &str| {
    s.replace(
      r#""min_width_mm":"exact""#,
      r#""min_width_mm":"rounded","min_width_mm":"exact""#,
    )
  };
  let text = source.to_string();
  let error = fill(&repeat(&text)).unwrap_err();
  assert!(error.contains("min_width_mm") && error.contains("once"), "{error}");
  let complete = fill(&text).unwrap();
  let error = crate::rule::Section::parse(&repeat(&complete)).unwrap_err();
  assert!(error.contains("min_width_mm") && error.contains("once"), "{error}");
  crate::rule::Section::parse(&complete).unwrap();
}

#[test]
fn named_numbers_need_a_reason_range_and_version() {
  let fill = |file: &str| crate::settings::fill(&on().to_string(), &numbered().to_string(), file);
  let said: Value = serde_json::from_str(&fill(NUMBERS).unwrap()).unwrap();
  for (from, to, what) in [
    ("ahead_mm", "ahead_m", "ahead_m"),
    ("80", "91", "ahead_mm"),
    ("'room'", "''", "max_posts"),
    ("value=2", "value=2.5", "max_posts"),
  ] {
    let error = fill(&NUMBERS.replace(from, to)).unwrap_err();
    assert!(error.contains(what), "{error}");
  }
  let change = |line: &str| laid(&said, "", &format!("['thing.wide']\nwhy='crowd'\n{line}"));
  assert!(change("ahead_mm=40").unwrap_err().contains("version"));
  assert!(change("version=7\nmax_posts=6").unwrap_err().contains("max_posts"));
  assert!(change("version=7\nmax_post=4").unwrap_err().contains("max_post"));
  assert!(change("version=7\nmax_posts=4\nahead_mm=60").is_ok());
}

#[test]
fn number_declaration_errors_tell_authors_what_to_change() {
  let mut declared = numbered();
  let fill = |said: &Value, file: &str| crate::settings::fill(&on().to_string(), &said.to_string(), file);
  let missing = NUMBERS
    .lines()
    .filter(|line| !line.starts_with("max_posts"))
    .collect::<Vec<_>>()
    .join("\n");
  for (file, fix) in [
    (missing, "Add max_posts = { value = …, why = … } under [numbers]"),
    (
      format!("{NUMBERS}\nextra={{value=1,why='room'}}"),
      "Remove `extra` from [numbers] or declare it in the rule",
    ),
    (
      NUMBERS.replace("value=2", "value=nan"),
      "max_posts: Use a whole number for `value` in its named unit",
    ),
    (
      NUMBERS.replace("value=2", "value=2.5"),
      "max_posts: Use a whole number for `value` in its named unit",
    ),
  ] {
    assert_eq!(fill(&declared, &file).unwrap_err(), fix);
  }
  let numbers = declared["rule"]["numbers"].as_array_mut().unwrap();
  numbers.push(numbers[1].clone());
  assert_eq!(
    fill(&declared, NUMBERS).unwrap_err(),
    "Declare `max_posts` only once in the rule"
  );
}

#[test]
fn changing_an_input_is_different_from_changing_a_limit() {
  let fill = crate::settings::fill(&on().to_string(), &numbered().to_string(), NUMBERS).unwrap();
  let rule = open_rule(&on().to_string(), &fill, "", "").unwrap();
  let facts = rule_facts(rule).unwrap();
  assert_eq!(facts["rerun"], json!(["ahead_mm"]));
}

#[test]
fn malformed_additional_readings_stop_even_when_nothing_is_returned() {
  use crate::judge::judge_nothing;
  use crate::session::rule_also;

  let filled = crate::settings::fill(&on().to_string(), &numbered().to_string(), NUMBERS).unwrap();
  let rule = open_rule(&on().to_string(), &filled, "", "").unwrap();
  map(&json!({"line":[{"id":"L","geometry":[[0,0],[9,0]]}],"thing":[{"id":"A"}]}));
  for (value, expected) in [(1.5, "whole number"), (f64::NAN, "finite number")] {
    for measured in [false, true] {
      assert_eq!(judge_at(rule, 1, 0), -1);
      rule_also(1, value);
      if measured {
        judge_measured(rule, 101_000., place_on(0, 0));
      } else {
        judge_nothing(rule);
      }
      let error = judge_said(rule).unwrap_err();
      assert!(error.contains("max_posts") && error.contains(expected), "{error}");
    }
  }
}

#[test]
fn an_edited_map_drops_old_exception_observations() {
  use crate::judge::judge_remember;

  let profile = "['thing.wide']\nwhy='review'\nversion=7\nexcept=[{where={sort='x'},severity='info'}]";
  let rule = laid(&section(), "", profile).unwrap();
  map(&json!({"thing":[{"id":"A","sort":"x","likes":[]}]}));
  judge_remember(rule, 1);
  judge(rule, &[2], |_, _| Some(100_000.));
  judge_said(rule).unwrap();
  assert!(rule_notes(rule).unwrap().is_empty());

  with(|session| edit(session.map_mut().unwrap(), r#"{"crs":"OGC:CRS84","removed":["A"]}"#).unwrap());
  judge(rule, &[2], |_, _| Some(100_000.));
  assert_eq!(judge_said(rule).unwrap()["findings"], json!([]));
  let fresh = laid(&section(), "", profile).unwrap();
  assert_eq!(rule_notes(rule).unwrap(), rule_notes(fresh).unwrap());
  assert!(rule_notes(rule).unwrap()[0].contains("nothing that was judged"));
}

#[test]
fn only_input_edits_need_another_measurement() {
  use crate::judge::{judge_remember, judge_reuse};
  use crate::session::{rule_also, rule_input};

  let filled = crate::settings::fill(&on().to_string(), &numbered().to_string(), NUMBERS).unwrap();
  let open = |profile: &str| open_rule(&on().to_string(), &filled, "", profile).unwrap();
  map(&json!({"crs":"OGC:CRS84","line":[{"id":"L","plan":[[2,1,null],[3,2,null]]}],"thing":[{"id":"A"}]}));
  let mut rule = open("");
  judge_remember(rule, 1);
  let mut calls = 0;
  for (choice, expected_calls, name, value) in [
    ("", 1, "min_width_mm", 99),
    ("min_width_mm=99", 1, "max_posts", 3),
    ("min_width_mm=99\nmax_posts=3", 1, "", 0),
    ("ahead_mm=40", 2, "min_width_mm", 59),
    ("ahead_mm=40\nmin_width_mm=50", 2, "max_posts", 3),
  ] {
    let next = open(&format!("['thing.wide']\nwhy='review'\nversion=7\n{choice}"));
    judge_reuse(rule, next);
    drop_rule(rule);
    rule = next;
    assert_eq!(judge_begin(rule, 1), 1);
    if judge_at(rule, 1, 0) == -1 {
      calls += 1;
      assert_eq!(rule_also(1, 3.), 0);
      let reading = rule_input(0) + 19_000.;
      let place = place_on(0, 1);
      judge_shows(rule, 0, place);
      judge_measured(rule, reading, place);
    }
    let said = judge_said(rule).unwrap();
    assert_eq!(calls, expected_calls);
    assert_eq!(said["gaps"], json!([]));
    let findings = said["findings"].as_array().unwrap();
    if name.is_empty() {
      assert!(findings.is_empty());
    } else {
      assert_eq!(findings.len(), 1);
      let found = &findings[0];
      assert_eq!(found["limit"]["name"], name);
      assert_eq!(found["measured"], value);
      assert_eq!(found["unit"], if name == "max_posts" { "" } else { "mm" });
      assert_eq!(found["shown"]["here"], found["at"]);
    }
  }
}

#[test]
fn one_unknown_limit_compares_each_emission_on_its_own() {
  use crate::judge::judge_emitted;
  use crate::session::{emit, emit_show, name};

  let rule = open(&section()).unwrap();
  map(&json!({"crs":"OGC:CRS84",
    "line": [{"id": "a/b", "plan":[[0,0,null],[9,0,null]]}, {"id": "a%2Fb", "plan":[[0,0,null],[9,0,null]]}],
    "thing": [{"id": "first", "likes": []}, {"id": "extra"}, {"id": "passes"}],
  }));
  assert_eq!(judge_at(rule, 2, 0), -1);
  let at = place_on(0, 0);
  name(3);
  assert_eq!(emit(0, 49_000.0, at), 0);
  assert_eq!(emit_show(0, at), 0);
  assert_eq!(emit(1, 70_000.0, at), 0);
  assert_eq!(emit(4, 100_000.0, at), 0);
  assert_eq!(judge_emitted(rule), 2);
  let said = judge_said(rule).unwrap();
  let findings = said["findings"].as_array().unwrap();
  assert_eq!(findings.len(), 1);
  assert_eq!(findings[0]["subjects"], json!(["first", "a/b", "extra"]));
  assert_eq!(findings[0]["key"], "thing.wide/first@a%2Fb");
  assert_eq!(findings[0]["shown"]["here"], findings[0]["at"]);
  let gaps = said["gaps"].as_array().unwrap();
  assert_eq!(gaps.len(), 1);
  assert_eq!(gaps[0]["subjects"], json!(["first", "a%2Fb"]));
  assert_eq!(gaps[0]["key"], "thing.wide/first@a%252Fb");
}

#[test]
fn emissions_belong_to_one_judgement_on_one_map() {
  use crate::judge::judge_emitted;
  use crate::session::{emit, select, selected};

  let rule = open(&section()).unwrap();
  map(&json!({"crs":"OGC:CRS84","thing":[{"id":"a","likes":[]},{"id":"b","likes":[]}]}));
  judge_at(rule, 0, 0);
  assert_eq!(emit(1, 100_000.0, -1), 0);
  assert_eq!(judge_emitted(rule), 1);
  judge_said(rule).unwrap();
  select(selected());
  assert_eq!(emit(1, 100_000.0, -1), -1);
  judge_at(rule, 0, 0);
  assert_eq!(emit(1, 100_000.0, -1), 0);
  assert_eq!(emit(1, 100_000.0, -1), -1);
  judge_emitted(rule);
  assert!(judge_said(rule).unwrap_err().contains("emit repeated partner \"b\""));
}

#[test]
fn a_local_gap_does_not_hide_invalid_emissions() {
  use crate::session::{emit, emit_show};

  let mut count = section();
  count["rule"]["limit"] = json!({"name": "max_count", "value": 2, "stricter": 1, "why": "two"});
  count["rule"]["exceptions"] = json!([]);
  let rule = open(&count).unwrap();
  map(&json!({"crs":"OGC:CRS84",
    "line": [{"id": "b", "plan":[[0,0,null],[9,0,null]]}],
    "thing": [{"id": "a", "likes": []}],
  }));

  for bad_label in [false, true] {
    assert_eq!(judge_at(rule, 1, 0), -1);
    let accepted = if bad_label {
      let place = place_on(0, 0);
      assert_eq!(emit(0, 1.0, place), 0);
      emit_show(1, place)
    } else {
      emit(0, 1.5, -1)
    };
    assert_eq!(judge_gap(rule, 9, 1, 1, 0), 0);
    assert_eq!(accepted, -1);
    let error = judge_said(rule).unwrap_err();
    assert!(
      error.contains(if bad_label {
        "unknown label in emit"
      } else {
        "whole number"
      }),
      "{error}"
    );
  }
}

#[test]
fn a_flag_that_can_be_empty_still_admits_the_default() {
  let mut schema = on();
  schema["limits_by"] = json!(["sort"]);
  let sort = &mut schema["kinds"][2]["properties"][1];
  sort["type"] = json!("bool");
  sort["choices"] = Value::Null;
  let schema = signed(schema);
  let mut said = section();
  said["schema"] = schema["digest"].clone();
  said["rule"]["exceptions"] = json!([]);
  let file =
    "severity='error'\nwhy='access'\nmin_width_mm=100\nexcept=[{any=[{sort=false},{sort=true}],min_width_mm=50}]";
  let rule = open_rule(&schema.to_string(), &said.to_string(), file, "").unwrap();
  let mut data = Map::new(Schema::read(&schema.to_string()).unwrap()).unwrap();
  edit(
    &mut data,
    &json!({"crs":"OGC:CRS84","line":[{"id":"l","plan":[[0,0,null],[9,0,null]]}],
    "thing":[{"id":"empty","sort":null},{"id":"unknown"},{"id":"no","sort":false}]})
    .to_string(),
  )
  .unwrap();
  with(|s| s.hold_map(data));
  for (subject, result) in [(1, 1), (2, 2), (3, 0)] {
    judge_at(rule, subject, 0);
    assert_eq!(judge_measured(rule, 75_000., place_on(0, 0)), result);
  }
}

#[test]
fn replay_keeps_every_target_even_a_gap_and_a_pass() {
  use crate::judge::{judge_emitted, judge_remember, judge_reuse};
  use crate::session::{emit, emit_show, name};

  let mut declared = section();
  declared["rule"]["range"] = json!([10, 200]);
  map(&json!({"crs":"OGC:CRS84",
    "line": [{"id":"home","plan":[[0,0,null],[9,0,null]]}],
    "thing": [{"id":"first@/%","likes":[]},{"id":"A@/B"},{"id":"A%40%2FB"},{"id":"C"},{"id":"extra"}]
  }));
  let run = |rule, expected_call| {
    crate::judge::judge_passes(rule, 1);
    let asked = judge_at(rule, 1, 0) == -1;
    assert_eq!(asked, expected_call);
    if asked {
      for (target, value) in [(2, 49_000.), (3, 70_000.), (4, 110_000.)] {
        let at = place_on(0, target % 2);
        if target != 4 {
          name(5);
        }
        assert_eq!(emit(target, value, at), 0);
        assert_eq!(emit_show(0, place_on(0, 1 - target % 2)), 0);
      }
      assert!(judge_emitted(rule) > 0);
    }
    judge_said(rule).unwrap()
  };
  let mut rule = open(&declared).unwrap();
  judge_remember(rule, 1);
  let initial = run(rule, true);
  assert_eq!(initial["passed"], json!(["thing.wide/first%40%2F%25@C"]));
  assert_eq!(initial["findings"][0]["key"], "thing.wide/first%40%2F%25@A%40%2FB");
  assert_eq!(initial["gaps"][0]["key"], "thing.wide/first%40%2F%25@A%2540%252FB");
  for (limit, special, failures, gaps) in [(120, 50, 1, 2), (120, 90, 2, 1), (120, 120, 3, 0), (100, 50, 1, 1)] {
    let profile = format!(
      "['thing.wide']\nversion=7\nwhy='test'\nmin_width_mm={limit}\nexcept=[{{where={{sort='x'}},min_width_mm={special}}}]"
    );
    let next = laid(&declared, "", &profile).unwrap();
    assert_eq!(judge_reuse(rule, next), 1);
    drop_rule(rule);
    rule = next;
    let fresh = laid(&declared, "", &profile).unwrap();
    let expected = run(fresh, true);
    assert_eq!(expected["findings"].as_array().unwrap().len(), failures);
    assert_eq!(expected["gaps"].as_array().unwrap().len(), gaps);
    assert_eq!(expected["passed"].as_array().unwrap().len(), 3 - failures - gaps);
    assert_eq!(run(rule, false), expected);
    drop_rule(fresh);
  }
  drop_rule(rule);
}

#[test]
fn each_emission_keeps_its_own_additional_reading() {
  use crate::judge::{judge_emitted, judge_remember, judge_reuse};
  use crate::session::{emit, rule_also, rule_input};
  let filled = crate::settings::fill(&on().to_string(), &numbered().to_string(), NUMBERS).unwrap();
  let open = |profile| open_rule(&on().to_string(), &filled, "", profile).unwrap();
  map(
    &json!({"crs":"OGC:CRS84","line":[{"id":"L","plan":[[0,0,null],[9,0,null]]}],"thing":[{"id":"P"},{"id":"A"},{"id":"B"}]}),
  );
  let rule = open("");
  judge_remember(rule, 1);
  assert_eq!(judge_at(rule, 1, 0), -1);
  for (target, count) in [(2, 3.), (3, 4.)] {
    assert_eq!(rule_input(0), 80_000.);
    assert_eq!(rule_also(1, count), 0);
    assert_eq!(emit(target, 101_000., place_on(0, 0)), 0);
  }
  assert_eq!(judge_emitted(rule), 1);
  let initial = judge_said(rule).unwrap();
  assert_eq!(initial["findings"].as_array().unwrap().len(), 2);
  let next = open("['thing.wide']\nversion=7\nwhy='crowd'\nmax_posts=3");
  assert_eq!(judge_reuse(rule, next), 1);
  assert_eq!(judge_at(next, 1, 0), -2);
  let said = judge_said(next).unwrap();
  assert_eq!(said["findings"].as_array().unwrap().len(), 1);
  assert_eq!(said["findings"][0]["key"], "thing.wide/P@B");
  assert_eq!(said["findings"][0]["limit"]["name"], "max_posts");
  assert_eq!(said["findings"][0]["measured"], 4);
}

#[test]
fn a_rule_gap_cancels_pending_readings_and_replays_its_own_names() {
  use crate::judge::judge_remember;
  use crate::session::{emit, name};
  let rule = open(&section()).unwrap();
  map(&json!({"crs":"OGC:CRS84","thing":[{"id":"P@/%","likes":[]},{"id":"discarded"},{"id":"missing"}]}));
  judge_remember(rule, 1);
  assert_eq!(judge_at(rule, 0, 0), -1);
  crate::judge::judge_passes(rule, 1);
  emit(1, 110_000., -1);
  name(2);
  judge_gap_said(rule, "cannot_measure", "missing").unwrap();
  let original = judge_said(rule).unwrap();
  assert_eq!(original["findings"], json!([]));
  assert_eq!(original["passed"], json!([]));
  assert_eq!(original["gaps"][0]["key"], "thing.wide/P%40%2F%25");
  assert_eq!(original["gaps"][0]["subjects"], json!(["P@/%", "missing"]));
  assert_eq!(judge_at(rule, 0, 0), -2);
  assert_eq!(judge_said(rule).unwrap(), original);
}

#[test]
fn a_constructed_line_is_not_the_map_row_at_its_start() {
  use crate::judge::explain::{finish, start, word};
  use crate::session::{line_add, line_length, line_new, position_count};

  let rule = open(&section()).unwrap();
  map(&json!({
    "line":[{"id":"L","plan":[[0,0,null],[9000,0,null]]}],
    "thing":[{"id":"P","sort":null,"likes":[]}]
  }));
  start(rule, "thing.wide/P", &json!({})).unwrap();
  assert_eq!(judge_at(rule, 1, 0), -1);
  let line = line_new();
  let at = place_on(0, 0);
  assert_eq!(line_add(line, at), 1);
  assert_eq!(line_add(line, place_on(0, 1)), 2);
  assert_eq!(line_add(line, at), 3);
  let count = position_count(line);
  let length = line_length(line);
  word(
    rule,
    "position_count",
    &[f64::from(line)],
    f64::from(count),
    Value::Null,
  );
  word(rule, "line_length", &[f64::from(line)], length, Value::Null);
  assert_eq!(judge_measured(rule, length, at), 0);
  let answers = finish(rule, &judge_said(rule).unwrap()).unwrap();
  let reads = answers[0]["reads"].as_array().unwrap();
  let constructed: Vec<_> = reads
    .iter()
    .filter(|r| r["op"] == "line_length" || r["op"] == "position_count")
    .collect();
  assert_eq!(constructed.len(), 2);
  for read in constructed {
    assert_eq!(read["constructed"], true, "{read}");
    assert!(read.get("id").is_none(), "{read}");
  }
}

#[test]
fn a_later_gap_cannot_hide_a_malformed_additional_reading() {
  use crate::session::{emit, rule_also};

  let filled = crate::settings::fill(&on().to_string(), &numbered().to_string(), NUMBERS).unwrap();
  let rule = open_rule(&on().to_string(), &filled, "", "").unwrap();
  map(&json!({"crs":"OGC:CRS84","thing":[{"id":"P"},{"id":"A"},{"id":"B"}]}));
  for count in [None, Some(1.5), Some(f64::NAN)] {
    assert_eq!(judge_at(rule, 0, 0), -1);
    assert_eq!(rule_also(1, 3.), 0);
    assert_eq!(emit(1, 101_000., -1), 0);
    if let Some(count) = count {
      rule_also(1, count);
    }
    let accepted = emit(2, 101_000., -1);
    judge_gap_said(rule, "cannot_measure", "missing").unwrap();
    assert_eq!(accepted, -1);
    assert!(judge_said(rule).unwrap_err().contains("additional reading"));
  }
}

#[test]
fn a_key_recovers_the_rule_judged_ids_and_targets() {
  use crate::judge::result_key;

  let mut seed = 43_u32;
  let mut pick = |n: usize| {
    seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
    (seed >> 8) as usize % n
  };
  let parts = ["a", "b", "/", "@", "%", "%2F", "%40", "%25", "é"];
  let decode = |id: &str| id.replace("%2F", "/").replace("%40", "@").replace("%25", "%");
  for _ in 0..1000 {
    let ids: Vec<String> = (0..2 + pick(6))
      .map(|_| (0..pick(8)).map(|_| parts[pick(parts.len())]).collect())
      .collect();
    let (rule, rest) = ids.split_first().unwrap();
    for split in 1..=rest.len() {
      let (judged, targets) = rest.split_at(split);
      let key = result_key(
        rule,
        judged.iter().map(String::as_str),
        targets.iter().map(String::as_str),
      );
      let (left, right) = key.split_once('@').map_or((key.as_str(), None), |(l, r)| (l, Some(r)));
      let mut fields = left.split('/').map(decode);
      assert_eq!(fields.next().as_ref(), Some(rule));
      assert!(fields.eq(judged.iter().cloned()));
      assert!(
        right
          .into_iter()
          .flat_map(|s| s.split('/'))
          .map(decode)
          .eq(targets.iter().cloned())
      );
    }
  }
  assert_eq!(result_key("post.near", ["P", "A"], []), "post.near/P/A");
  assert_eq!(result_key("post.near", ["P"], ["A"]), "post.near/P@A");
  assert_eq!(result_key("post.near", ["A", "B"], ["C"]), "post.near/A/B@C");
  assert_eq!(result_key("post.near", ["A"], ["B", "C"]), "post.near/A@B/C");
}

fn judge_unknown_flags(exceptions: &str, width: f64) -> Value {
  let mut layout = on();
  layout["limits_by"] = json!(["sort", "count"]);
  for at in [1, 5] {
    let property = &mut layout["kinds"][2]["properties"][at];
    property["type"] = json!("bool");
    property["optional"] = json!(false);
    property["choices"] = Value::Null;
  }
  let layout = signed(layout);
  let mut declaration = numbered();
  declaration["schema"] = layout["digest"].clone();
  let file = NUMBERS.replace("[numbers]", &format!("except=[{exceptions}]\n[numbers]"));
  let schema = layout.to_string();
  let filled = crate::settings::fill(&schema, &declaration.to_string(), &file).unwrap();
  let rule = open_rule(&schema, &filled, "", "").unwrap();
  let mut data = Map::new(Schema::read(&schema).unwrap()).unwrap();
  edit(
    &mut data,
    &json!({"crs":"OGC:CRS84","line":[{"id":"L","plan":[[0,0,null],[9,0,null]]}],"thing":[{"id":"P"}]}).to_string(),
  )
  .unwrap();
  with(|s| s.hold_map(data));
  assert_eq!(judge_at(rule, 1, 0), -1);
  crate::session::rule_also(1, 3.);
  judge_measured(rule, width, place_on(0, 0));
  judge_said(rule).unwrap()
}

#[test]
fn joint_failure_can_switch_between_a_length_and_a_count() {
  let report = judge_unknown_flags(
    "{where={sort=true},min_width_mm=80,severity='error'}, {where={sort=false},max_posts=4}",
    90000.,
  );
  assert_eq!(report["gaps"], json!([]));
  let finding = &report["findings"][0];
  assert_eq!(finding["limit"]["name"], "min_width_mm");
  assert_eq!(finding["limit"]["alternatives"], json!(["max_posts"]));
  assert_eq!(finding["limit"]["certain"], false);
  assert_eq!(finding["severity"], "error");
  assert_eq!(finding["measured"], 90);
}

#[test]
fn joint_gap_ignores_a_flag_that_only_changes_severity() {
  let report = judge_unknown_flags(
    "{where={sort=true},severity='info'}, {where={count=true},max_posts=4}",
    120000.,
  );
  assert_eq!(report["gaps"][0]["about"], "count");
}

#[test]
fn an_emission_owns_its_reads_its_place_and_its_extra_names() {
  use crate::judge::{judge_emitted, judge_remember};
  use crate::session::{emit, emit_begin, emit_gap, name};
  let mut section = section();
  section["rule"]["kind"] = json!("line");
  section["rule"]["exceptions"] = json!([]);
  let rule = open(&section).unwrap();
  map(&json!({"crs":"OGC:CRS84",
    "line":[{"id":"L#1","plan":[[0,0,null],[90,0,null]]}],
    "thing":[{"id":"P"},{"id":"extra"}]
  }));
  judge_remember(rule, 1);
  assert_eq!(judge_at(rule, 0, 0), -1);
  let a = place_on(0, 0);
  let b = place_on(0, 1);
  assert_eq!(emit_begin(1, b), 0);
  name(2);
  assert_eq!(emit_gap(0, 2, 1, 0), 0);
  assert_eq!(emit_begin(1, a), 0);
  assert_eq!(emit(-1, 99_000., a), 0);
  assert_eq!(judge_emitted(rule), 2);
  let said = judge_said(rule).unwrap();
  assert_eq!(said["findings"][0]["key"], "thing.wide/L%231@P#0");
  assert_eq!(said["findings"][0]["subjects"], json!(["L#1", "P"]));
  assert_eq!(said["gaps"][0]["key"], "thing.wide/L%231@P#1");
  assert_eq!(said["gaps"][0]["subjects"], json!(["L#1", "P", "extra"]));
  assert_eq!(said["gaps"][0]["reason"], "missing_value");
  assert_eq!(judge_at(rule, 0, 0), -2);
  assert_eq!(judge_said(rule).unwrap(), said);
}

#[test]
fn a_started_measurement_must_finish_even_on_an_empty_return() {
  use crate::judge::judge_nothing;
  use crate::session::{emit_begin, emit_gap};
  let mut section = section();
  section["rule"]["exceptions"] = json!([]);
  for duplicate in [false, true] {
    let rule = open(&section).unwrap();
    map(&json!({"crs":"OGC:CRS84","thing":[{"id":"first"},{"id":"second"}]}));
    assert_eq!(judge_at(rule, 0, 0), -1);
    assert_eq!(emit_begin(1, -1), 0);
    if duplicate {
      assert_eq!(emit_gap(3, 1, 1, 0), 0);
      assert_eq!(emit_begin(1, -1), 0);
      assert_eq!(emit_gap(3, 1, 1, 0), -1);
    }
    if crate::judge::judge_emitted(rule) == 0 {
      judge_nothing(rule);
    }
    let error = judge_said(rule).unwrap_err();
    assert!(
      error.contains(if duplicate {
        "emit repeated partner \"second\""
      } else {
        "unfinished emission"
      }),
      "{error}"
    );
  }
}

#[test]
fn a_search_bound_belongs_to_one_delivered_reading() {
  use crate::judge::{judge_emitted, judge_nothing, judge_passes};
  use crate::session::{emit, emit_begin, list_add, near_thing_if_covered, read_status, rule_bound, search_bound};

  let mut section = section();
  section["rule"]["kind"] = json!("line");
  section["rule"]["exceptions"] = json!([]);
  section["rule"]["reach"] = json!({"count":1000, "unit":"mm", "of":"Length"});
  section["rule"]["limit"]["stricter"] = json!(1);
  section["rule"]["limit"]["name"] = json!("max_width_mm");
  let rule = open(&section).unwrap();
  judge_passes(rule, 1);
  map(&json!({
    "covers":{"shell":[[0,0],[10000,0],[0,10000]]},
    "line":[{"id":"first","plan":[[0,0,null],[100,0,null]]},
            {"id":"second","plan":[[0,0,null],[200,0,null]]}],
    "left":[], "right":[]
  }));
  let ask = |kind| {
    let kinds = list_new();
    list_add(kinds, kind);
    assert_eq!(near_thing_if_covered(0, kinds, 1e6), -2);
    assert_eq!(read_status(), 0);
  };
  for action in ["nothing", "exact", "upper", "unrelated", "orphan", "open", "proved"] {
    assert_eq!(judge_at(rule, 0, 0), -1);
    ask(3.);
    ask(4.);
    match action {
      "upper" => assert_eq!(rule_bound(-1, 1, 0), 0),
      "unrelated" => assert_eq!(rule_bound(1, 1, 0), 0),
      "orphan" | "open" | "proved" => assert_eq!(search_bound(), 0),
      _ => {}
    }
    if matches!(action, "nothing" | "orphan") {
      judge_nothing(rule);
    } else {
      let reading = if matches!(action, "unrelated" | "proved") {
        101_000.
      } else {
        100_000.
      };
      assert_eq!(
        judge_measured(rule, reading, -1),
        if action == "proved" { 1 } else { 2 }
      );
    }
    let said = judge_said(rule).unwrap();
    assert_eq!(said["passed"], json!([]));
    if action == "proved" {
      assert_eq!(said["findings"][0]["bound"], "lower");
      assert_eq!(said["gaps"], json!([]));
    } else {
      assert_eq!(said["findings"], json!([]));
      assert_eq!(said["gaps"][0]["reason"], "outside_coverage");
      assert_eq!(said["gaps"][0]["about"], "left");
    }
  }

  assert_eq!(judge_at(rule, 0, 0), -1);
  assert_eq!(emit_begin(1, -1), 0);
  ask(3.);
  assert_eq!(search_bound(), 0);
  assert_eq!(emit(-1, 101_000., -1), 0);
  assert_eq!(emit_begin(0, -1), 0);
  ask(4.);
  assert_eq!(emit(-1, 0., -1), 0);
  assert_eq!(judge_emitted(rule), 2);
  let said = judge_said(rule).unwrap();
  assert_eq!(said["findings"][0]["bound"], "lower");
  assert_eq!(said["gaps"][0]["about"], "right");
  assert_eq!(said["passed"], json!([]));

  assert_eq!(judge_at(rule, 0, 0), -1);
  assert_eq!(search_bound(), -1);
  assert!(judge_said(rule).unwrap_err().contains("uncovered search"));
}

#[test]
fn only_an_explicit_bound_can_settle_a_walk_outside_the_survey() {
  use crate::judge::{judge_nothing, judge_passes};
  use crate::session::{link_count, place_at, read_status, rule_bound};

  let mut section = section();
  section["rule"]["exceptions"] = json!([]);
  let rule = open(&section).unwrap();
  judge_passes(rule, 1);
  map(&json!({
    "covers":{"shell":[[0,0],[10000,0],[0,10000]]},
    "thing":[{"id":"first","likes":["away"]}]
  }));
  for (direction, width, expected) in [(0, 101, 2), (1, 99, 2), (1, 100, 0), (-1, 100, 2), (-1, 99, 1)] {
    assert_eq!(judge_at(rule, 0, 0), -1);
    assert_eq!(link_count(0, 2), -1);
    assert_eq!(read_status(), 0);
    if direction != 0 {
      assert_eq!(rule_bound(direction, 1, 0), 0);
    }
    let at = place_at(0., 0., 0., 0., 0.);
    assert_eq!(judge_measured(rule, f64::from(width) * 1000., at), expected);
    let said = judge_said(rule).unwrap();
    let key = "thing.wide/first";
    assert_eq!(said["passed"], if expected == 0 { json!([key]) } else { json!([]) });
    if expected == 2 {
      assert_eq!(said["gaps"][0]["reason"], "outside_coverage");
      assert_eq!(said["gaps"][0]["about"], "thing");
    } else {
      assert_eq!(said["gaps"], json!([]));
    }
    if expected == 1 {
      assert_eq!(said["findings"][0]["bound"], "upper");
    }
  }
  assert_eq!(judge_at(rule, 0, 0), -1);
  assert_eq!(link_count(0, 2), -1);
  judge_nothing(rule);
  assert_eq!(judge_said(rule).unwrap()["gaps"][0]["reason"], "outside_coverage");

  // A gap about a survey must not hide an undeclared stopping point.
  assert_eq!(judge_at(rule, 0, 0), -1);
  assert_eq!(link_count(0, 2), -1);
  assert_eq!(rule_bound(1, 10, 0), 0);
  let at = place_at(0., 0., 0., 0., 0.);
  assert_eq!(judge_measured(rule, 99_000., at), -1);
  assert!(judge_said(rule).unwrap_err().contains("declare the horizon"));
}

#[test]
fn inclusive_limits_compare_the_entire_half_line() {
  use crate::session::rule_bound;
  for stricter in [-1, 1] {
    let mut section = section();
    section["rule"]["exceptions"] = json!([]);
    section["rule"]["limit"]["stricter"] = json!(stricter);
    let rule = open(&section).unwrap();
    map(&json!({"crs":"OGC:CRS84","thing":[{"id":"first"},{"id":"branch"}]}));
    for direction in [-1, 1] {
      for distance in [-1, 0, 1] {
        assert_eq!(judge_at(rule, 0, 0), -1);
        assert_eq!(rule_bound(direction, 1, 1), 0);
        let certain_failure = stricter == direction && distance > 0;
        let certain_pass = stricter != direction && distance <= 0;
        let at = crate::session::place_at(0., 0., 0., 0., 0.);
        let result = judge_measured(rule, f64::from(100_000 + 1000 * stricter * distance), at);
        let said = judge_said(rule).unwrap();
        if certain_failure {
          assert_eq!(result, 1);
          assert_eq!(
            said["findings"][0]["bound"],
            if direction == 1 { "lower" } else { "upper" }
          );
        } else if certain_pass {
          assert_eq!(result, 0);
          assert_eq!(said["gaps"], json!([]));
          assert_eq!(said["findings"], json!([]));
        } else {
          assert_eq!(result, 2);
          assert_eq!(said["gaps"][0]["about"], "branch");
        }
      }
    }
  }
}

#[test]
fn an_additional_band_has_one_slot_and_cannot_be_emptied() {
  let mut said = numbered();
  said["rule"]["numbers"][1]["upper"] = json!("enough_posts");
  let file = format!("{NUMBERS}\nenough_posts={{value=5,why='support',range=[2,8]}}");
  let fill = |file: &str| crate::settings::fill(&on().to_string(), &said.to_string(), file);
  assert!(
    fill(&file.replace("value=5", "value=3"))
      .unwrap_err()
      .contains("enough_posts")
  );
  let filled = fill(&file).unwrap();
  let rule = open_rule(&on().to_string(), &filled, "", "").unwrap();
  map(&json!({"line":[{"id":"L","plan":[[0,0,null],[9,0,null]]}],"thing":[{"id":"A"}]}));
  for value in 1..=6 {
    assert_eq!(judge_at(rule, 1, 0), -1);
    crate::session::rule_also(1, f64::from(value));
    let fails = (3..=4).contains(&value);
    assert_eq!(judge_measured(rule, 101_000., place_on(0, 0)), i32::from(fails));
    let result = judge_said(rule).unwrap();
    if fails {
      assert_eq!(result["findings"][0]["limit"]["upper"]["value"], 5);
    }
  }
}

#[test]
fn the_same_threshold_can_pass_or_fail_at_equality() {
  map(&json!({"line":[{"id":"L","plan":[[0,0,null],[9,0,null]]}],"thing":[{"id":"A"}]}));
  for direction in [-1, 1] {
    for break_at in [false, true] {
      let mut said = section();
      said["rule"]["limit"]["stricter"] = json!(direction);
      said["rule"]["limit"]["break_at"] = json!(break_at);
      said["rule"]["exceptions"] = json!([]);
      let rule = open(&said).unwrap();
      for delta in [-1, 0, 1] {
        assert_eq!(judge_at(rule, 1, 0), -1);
        let failure = delta * direction > 0 || break_at && delta == 0;
        assert_eq!(
          judge_measured(rule, f64::from(100 + delta) * 1000., place_on(0, 0)),
          i32::from(failure)
        );
        let report = judge_said(rule).unwrap();
        if failure {
          assert_eq!(report["findings"][0]["limit"]["break_at"] == true, break_at);
        }
      }
    }
  }
}

#[test]
fn none_is_a_choice_even_when_all_text_choices_have_exceptions() {
  let mut said = section();
  said["rule"]["limit"] = json!({"name":"max_count","value":2,"stricter":1,"why":"two"});
  said["rule"]["exceptions"] = json!([
    {"where":{"sort":"x"},"limit":0},
    {"where":{"sort":"y"},"limit":0},
    {"where":{"sort":false},"limit":0}
  ]);
  map(&json!({"line":[{"id":"L","plan":[[0,0,null],[9,0,null]]}],"thing":[{"id":"A"},{"id":"B","sort":null}]}));
  for (threshold, mixed) in [(0, false), (2, true)] {
    said["rule"]["exceptions"][2]["limit"] = json!(threshold);
    let rule = open(&said).unwrap();
    for thing in [1, 2] {
      assert_eq!(judge_at(rule, thing, 0), -1);
      let expected = if !mixed {
        1
      } else if thing == 1 {
        2
      } else {
        0
      };
      assert_eq!(judge_measured(rule, 1., place_on(0, 0)), expected);
      let out = judge_said(rule).unwrap();
      if !mixed && thing == 2 {
        assert_eq!(out["findings"][0]["limit"]["where"], json!({"sort":null}));
      }
    }
  }
  let mut layout = on();
  layout["kinds"][2]["properties"][1]["optional"] = json!(false);
  let layout = signed(layout);
  said["schema"] = layout["digest"].clone();
  assert!(
    open_rule(&layout.to_string(), &said.to_string(), "", "")
      .unwrap_err()
      .contains("cannot select none")
  );
}

#[test]
fn a_possible_band_breach_cannot_hide_a_certain_breach_of_another_limit() {
  let mut said = numbered();
  said["rule"]["limit"]["stricter"] = json!(1);
  said["rule"]["limit"]["upper"] = json!("high_mm");
  let file = format!("{NUMBERS}\nhigh_mm={{value=300,why='clearance'}}");
  let filled = crate::settings::fill(&on().to_string(), &said.to_string(), &file).unwrap();
  let rule = open_rule(&on().to_string(), &filled, "", "").unwrap();
  map(&json!({"line":[{"id":"L","plan":[[0,0,null],[9,0,null]]}],"thing":[{"id":"A"}]}));
  for (direction, start, possible) in [(1, 100, true), (1, 300, false), (-1, 300, true), (-1, 100, false)] {
    assert_eq!(judge_at(rule, 1, 0), -1);
    assert_eq!(crate::session::rule_also(1, 3.), 0);
    assert_eq!(crate::session::rule_bound(direction, 1, 1), 0);
    assert_eq!(judge_measured(rule, f64::from(start) * 1000., place_on(0, 0)), 1);
    let report = judge_said(rule).unwrap();
    let finding = &report["findings"][0];
    assert_eq!(finding["limit"]["name"], "max_posts");
    assert!(finding.get("bound").is_none());
    let others = if possible { json!(["min_width_mm"]) } else { json!([]) };
    assert_eq!(finding["limit"]["alternatives"], others);
  }
}

#[test]
fn a_shared_pin_keeps_both_emissions_but_cannot_be_replayed() {
  use crate::judge::{judge_emitted, judge_passes};
  use crate::session::{crossings, emit, emit_begin, list_at};
  let mut section = section();
  section["rule"]["kind"] = json!("line");
  section["rule"]["exceptions"] = json!([]);
  let rule = open(&section).unwrap();
  map(&json!({"crs":"OGC:CRS84","line":[
    {"id":"A","plan":[[0,0,0],[10,0,1000]]},
    {"id":"B","plan":[[4,-1,0],[5,3,0],[4,-2,0]]}
  ]}));
  judge_passes(rule, 1);
  assert_eq!(judge_at(rule, 0, 0), -1);
  // Iterate backwards, taking a fresh list each time. The crossings
  // have one public pin but independent outcomes.
  for (i, value) in [(1, 100_000.), (0, 99_000.)] {
    let spot = list_at(crossings(0, 1), i) as i32;
    assert_eq!(emit_begin(1, spot), 0);
    assert_eq!(emit(-1, value, spot), 0);
  }
  judge_emitted(rule);
  let said = judge_said(rule).unwrap();
  assert_eq!(said["passed"], json!(["thing.wide/A@B#0:4:0"]));
  assert_eq!(said["findings"][0]["key"], "thing.wide/A@B#0:4:0");
  assert_eq!(judge_at(rule, 0, 0), -1);
  for status in [0, -1] {
    let spot = list_at(crossings(0, 1), 1) as i32;
    assert_eq!(emit_begin(1, spot), 0);
    assert_eq!(emit(-1, 99_000., spot), status);
  }
}

#[test]
fn exact_limits_keep_the_side_of_every_edge_including_a_fraction_of_a_micrometre() {
  map(&json!({"line":[{"id":"L","plan":[[0,0,null],[9,0,null]]}],"thing":[{"id":"A"}]}));
  let edge = 1_500_000_f64;
  for direction in [-1, 1] {
    for strict in [false, true] {
      for exact in [true, false] {
        let mut rule = section();
        rule["rule"]["limit"] = json!({"name":"width_mm","value":{"of":"Length","unit":"mm","count":1500},
          "stricter":direction,"why":"width","break_at":strict,"exact":exact});
        rule["rule"]["exceptions"] = json!([]);
        let rule = open(&rule).unwrap();
        crate::judge::judge_passes(rule, 1);
        for value in [
          1_499_600.,
          1_499_970.,
          edge.next_down(),
          edge,
          edge.next_up(),
          1_500_030.,
          1_500_300.,
          1_500_500.,
        ] {
          let count = if exact { value / 1000. } else { (value / 1000.).round() };
          let fails = (count - 1500.) * f64::from(direction) > 0. || strict && count == 1500.;
          for bound in [-1, 0, 1] {
            assert_eq!(judge_at(rule, 1, 0), -1);
            if bound != 0 {
              crate::session::rule_bound(bound, 3, 1);
            }
            let gap = bound != 0 && fails != (bound == direction);
            let code = judge_measured(rule, value, place_on(0, 0));
            assert_eq!(
              code,
              if gap { 2 } else { i32::from(fails) },
              "{value}, {direction}, {bound}"
            );
            let said = judge_said(rule).unwrap();
            if gap {
              assert_eq!(said["gaps"][0]["reason"], "missing_height");
              assert_eq!(said["passed"], json!([]));
            } else if fails {
              let finding = &said["findings"][0];
              assert_eq!(finding["measured"].as_f64(), Some(count));
              assert_eq!(finding["limit"]["comparison"] == "exact", exact);
              assert_eq!(finding.get("bound").is_some(), bound != 0);
            } else if exact {
              let pass = &said["pass_readings"][0];
              assert_eq!(pass["key"], said["passed"][0]);
              assert_eq!(pass["readings"][0]["measured"].as_f64(), Some(count));
            } else {
              assert!(said.get("pass_readings").is_none());
            }
          }
        }
        drop_rule(rule);
      }
    }
  }
}

// Run a real example. Keep the rule's unit, the expected unit and the
// measured value independent, as they are in a compiled rule.
fn exact_example(unit: &str, value: Value, tolerance: Value, measured: f64) -> String {
  let mut schema = on();
  schema["quantities"]["Length"]["tick"] = json!(1.1);
  let schema = signed(schema);
  let mut section = section();
  section["schema"] = schema["digest"].clone();
  section["rule"]["limit"] = json!({
    "name":format!("min_width_{unit}"),"value":{"of":"Length","unit":unit,"count":2000},
    "stricter":-1,"why":"width","exact":true
  });
  section["rule"]["exceptions"] = json!([]);
  let line = json!({"kind":"line","id":"l","values":{"plan":[[0,0,null],[3,0,null]]}});
  section["examples"] = json!([{"name":"width","things":[line,{"kind":"thing","id":"a"}],
    "expect":[{"on":"a","value":value,"tolerance":tolerance,"at":[0,0]}]}]);
  let rule = open_rule(&schema.to_string(), &section.to_string(), "", "").unwrap();
  let map = example_open(rule, 0).unwrap();
  assert_eq!((judge_begin(rule, 1), judge_at(rule, 1, 0)), (1, -1));
  assert_eq!(judge_measured(rule, measured, place_on(0, 0)), 1);
  let result = example_differs(rule, 0).unwrap();
  // The same drawing can also be inspected as an ordinary map.
  assert_eq!((judge_begin(rule, 1), judge_at(rule, 1, 0)), (1, -1));
  assert_eq!(judge_measured(rule, measured, place_on(0, 0)), 1);
  let report = judge_said(rule).unwrap();
  let finding = &report["findings"][0];
  assert!(finding.get("base").is_none());
  if unit == "tick" && measured == 33. {
    assert_eq!(finding["measured"], 30);
  }
  drop_rule(rule);
  crate::session::drop_map(map);
  result
}

#[test]
fn exact_example_includes_both_tolerance_endpoints_and_no_more() {
  let mm = |count: f64| json!({"of":"Length","unit":"mm","count":count});
  for sign in [-1., 1.] {
    let check = |value| exact_example("mm", mm(sign * 1500.1), mm(0.2), sign * value);
    assert_eq!(check(1_500_300.), "");
    assert_eq!(check(1_499_900.), "");
    assert!(check(1_500_300_f64.next_up()).contains("mm measured"));
    assert!(check(1_499_900_f64.next_down()).contains("mm measured"));
  }
}

#[test]
fn exact_example_checks_the_original_value_in_a_fractional_unit() {
  for (unit, count) in [("tick", 30), ("um", 33)] {
    let value = json!({"of":"Length","unit":unit,"count":count});
    let check = |base| exact_example("tick", value.clone(), Value::Null, base);
    assert_eq!(check(33.), "");
    for next in [33_f64.next_down(), 33_f64.next_up()] {
      assert!(check(next).contains("30 expected"));
    }
  }
}

#[test]
fn exact_example_accepts_the_endpoint_of_a_fractional_base_interval() {
  let ticks = |count: i32| json!({"of":"Length","unit":"tick","count":count});
  let check = |base| exact_example("tick", ticks(30), ticks(1), base);
  // One tick is 1.1 base units. Subtracting 33 from 34.1 gives a
  // slightly larger number, even at the upper end of the interval.
  assert_eq!(check(34.1), "");
  assert_eq!(check(31.9), "");
  assert!(check(34.1_f64.next_up()).contains("30 expected"));
  assert!(check(31.9_f64.next_down()).contains("30 expected"));
}

#[test]
fn adjacent_settings_keep_each_compiled_comparison_until_explicitly_changed() {
  let mut declared = numbered();
  declared["rule"]["numbers"][0]["stricter"] = json!(1);
  let fill = |rule: &Value, file: &str| {
    let section = crate::settings::fill(&on().to_string(), &rule.to_string(), file).unwrap();
    serde_json::from_str::<Value>(&section).unwrap()
  };
  let old = fill(&declared, NUMBERS);
  let changed = NUMBERS.replace("min_width_mm=100", "min_width_mm=120");
  assert!(fill(&old, &changed)["rule"].get("comparison").is_none());
  let file = format!("{NUMBERS}\n[comparison]\nahead_mm='exact'");
  let mixed = fill(&declared, &file);
  let replaced = fill(&mixed, &changed);
  assert_eq!(replaced["rule"]["limit"]["value"]["count"], 120);
  assert_eq!(replaced["rule"]["comparison"], json!({"ahead_mm":"exact"}));
  let both = fill(&mixed, &format!("{changed}\n[comparison]\nmin_width_mm='exact'"));
  assert_eq!(
    both["rule"]["comparison"],
    json!({"ahead_mm":"exact","min_width_mm":"exact"})
  );
  let rounded = fill(&mixed, &format!("{changed}\n[comparison]\nahead_mm='rounded'"));
  assert!(rounded["rule"].get("comparison").is_none());
}

#[test]
fn whole_decimals_in_examples_and_settings() {
  let mut said = section();
  let line = json!({"kind":"line","id":"L","values":{"plan":[[0,0,0.0],[10,0,2000.0]]}});
  said["examples"][0]["things"].as_array_mut().unwrap().push(line);
  example_open(open(&said).unwrap(), 0).unwrap();
  let mut layout = on();
  layout["quantities"]["Length"]["m"] = json!(1_000_000);
  let layout = signed(layout);
  said["schema"] = layout["digest"].clone();
  let layout = layout.to_string();
  let file = "severity='warning'
min_width_mm=100
why='space'";
  let source = |said: &Value| crate::settings::from_source(&layout, &said.to_string(), file);
  let saved = |said: &Value| example_open(open_rule(&layout, &said.to_string(), file, "")?, 0);
  said["examples"][0]["things"][1]["values"]["plan"][1][2] = json!({"count":1.001,"unit":"m","of":"Length"});
  source(&said).unwrap();
  saved(&said).unwrap();
  // Only quantities in a module round to whole micrometres first.
  for (height, accepted_before) in [
    (json!(2000.5), false),
    (json!(2000.0000001), false),
    (json!({"count":2000.5,"unit":"mm","of":"Length"}), false),
    (json!({"count":2000.0000001,"unit":"mm","of":"Length"}), true),
    (json!({"count":2000000.25,"unit":"um","of":"Length"}), true),
    (json!({"count":2000000.5,"unit":"um","of":"Length"}), false),
  ] {
    said["examples"][0]["things"][1]["values"]["plan"][1][2] = height;
    let why = source(&said).unwrap_err();
    assert!(why.contains("whole millimetres") && why.contains("round"), "{why}");
    assert_eq!(saved(&said).is_ok(), accepted_before);
  }

  let file = NUMBERS
    .replace("=100", "=1e2")
    .replace("[1,200]", "[1.0,200.0]")
    .replace("=2,", "=2.0,");
  let fill = |file: &str| crate::settings::fill(&on().to_string(), &numbered().to_string(), file);
  assert_eq!(fill(&file).unwrap(), fill(NUMBERS).unwrap());
  let profile = r#"
    ["thing.wide"]
    version = 7.0
    why = "crowd"
    max_posts = 4.0
    ahead_mm = 60.0
    min_width_mm = 80.0
    [["thing.wide".except]]
    where = {sort = "x"}
    min_width_mm = 45.0
  "#;
  let filled = serde_json::from_str(&fill(&file).unwrap()).unwrap();
  laid(&filled, "", profile).unwrap();
  for bad in [
    "4.5",
    "4.0000000000000001",
    "inf",
    "nan",
    "9007199254740992.0",
    "true",
    "'4.0'",
  ] {
    assert!(laid(&filled, "", &profile.replace("4.0", bad)).is_err(), "{bad}");
  }
}

#[test]
fn revision_three_keeps_old_reads_and_pins() {
  use crate::session::{
    begin, drop_map, geometry_of, near_error, near_place, near_place_drawn, near_place_if_covered, place_at,
    position_count, read_status, set_optional_drawings,
  };

  let mut layout = schema();
  layout["kinds"][8]["properties"][0]["required"] = json!(false);
  let layout = signed(layout);
  let mut section = json!({"format":3,"words_of_core":3,"schema":layout["digest"],
    "rule":{"numbers":[],"id":"right.count","version":1,"kind":"right","text":"Count seats.",
      "limit":{"name":"max_count","value":0,"stricter":1,"why":"Keep clear"}}});
  let mut map = Map::new(Schema::read(&layout.to_string()).unwrap()).unwrap();
  edit(
    &mut map,
    r#"{"crs":"OGC:CRS84","right":[{"id":"Z"},{"id":"A","plan":null}]}"#,
  )
  .unwrap();
  let handle = with(|s| s.hold_map(map));
  for marked in [false, true] {
    for search in [near_place, near_place_drawn, near_place_if_covered] {
      begin(0, -1);
      let old = place_at(0., 0., 0., 0., 0.);
      assert!(old >= 0);
      begin(0, -1);
      set_optional_drawings(i32::from(marked));
      let centre = place_on(1, 0);
      assert_eq!(search(centre, list_new(), 1e6), -1);
      assert!(near_error().is_none() && why() >= 0);
      assert_eq!(search(old, list_new(), 1e6), -1);
      assert!(near_error().unwrap().contains("outside this judgement"));
    }
    if marked {
      section["requires_optional_drawings"] = json!(true);
    }
    let rule = open_rule(&layout.to_string(), &section.to_string(), "", "").unwrap();
    judge(rule, &[4], |thing, _| {
      assert_eq!(geometry_of(thing, 9, 3), -1);
      assert_eq!(
        read_status(),
        i32::from(marked && with(|s| s.map().unwrap().id(thing as u32) == "Z"))
      );
      if !marked {
        assert_eq!(place_on(thing, 0), -1);
      }
      assert_eq!(position_count(thing), 0);
      assert_eq!(read_status(), i32::from(marked));
      Some(0.)
    });
    judge_said(rule).unwrap();
    judge(rule, &[4], |_, _| {
      judge_measured(rule, 1., -1);
      None
    });
    let result = judge_said(rule);
    if marked {
      assert_eq!(result.unwrap()["gaps"][0]["reason"], "missing_value");
    } else {
      assert!(result.unwrap_err().contains("has no place"));
    }
    drop_rule(rule);
  }
  drop_map(handle);
}

fn decision() -> Value {
  let mut s = section();
  s["format"] = json!(4);
  s["texts"] = json!(["survey missing", "another survey"]);
  s["rule"].as_object_mut().unwrap().remove("limit");
  s["rule"]["exceptions"] = json!([{"where":{"sort":"x"},"severity":"error"}]);
  s["examples"] = json!([]);
  s
}

#[test]
fn a_decision_has_a_reason_instead_of_a_reading() {
  use crate::judge::{judge_decided, judge_emitted, judge_passes, judge_remember, judge_reuse};
  use crate::session::emit_decided;
  let s = decision();
  let rule = open(&s).unwrap();
  map(&json!({"thing":[{"id":"A","sort":"x"},{"id":"B","sort":null}]}));
  judge_passes(rule, 1);
  judge_remember(rule, 1);
  let begin = |r, i| assert_eq!((judge_begin(r, i), judge_at(r, i, 0)), (1, -1));
  begin(rule, 0);
  assert_eq!(judge_decided(rule, 4, 0, -1), 1);
  begin(rule, 1);
  assert_eq!(emit_decided(0, 4, 1, -1), 0);
  assert_eq!(emit_decided(1, 3, -1, -1), 0);
  assert_eq!(judge_emitted(rule), 1);
  let report = judge_said(rule).unwrap();
  assert_eq!(report["passed"], json!(["thing.wide/B@B"]));
  assert_eq!(
    report["findings"][0],
    json!({"key":"thing.wide/A","rule":"thing.wide","version":7,
    "subjects":["A"],"at":null,"no_place":true,"severity":"error","shown":{},"reason":"survey missing"})
  );
  assert_eq!(report["findings"][1]["reason"], "another survey");
  let changed = laid(
    &s,
    "severity='info'\ntrial=true\nexcept=[{where={sort='x'},off=true}]",
    "",
  )
  .unwrap();
  assert_eq!(judge_reuse(rule, changed), 1);
  assert_eq!(rule_facts(changed).unwrap()["trial"], true);
  for i in 0..2 {
    assert_eq!(judge_begin(changed, i), 1);
    assert_eq!(judge_at(changed, i, 0), -2);
  }
  let report = judge_said(changed).unwrap();
  assert_eq!(report["findings"].as_array().unwrap().len(), 1);
  assert_eq!(report["findings"][0]["severity"], "info");
  assert_eq!(report["findings"][0]["reason"], "another survey");
  for reason in [-1, 2, i32::MAX] {
    begin(rule, 0);
    judge_decided(rule, 4, reason, -1);
    assert!(judge_said(rule).is_err());
  }
}

#[test]
fn decisions_refuse_thresholds_and_respect_an_unknown_switch() {
  use crate::judge::judge_decided;
  let s = decision();
  for line in ["max_count=1", "range=[0,1]", "except=[{where={sort='x'},max_count=1}]"] {
    assert!(laid(&s, &format!("severity='error'\n{line}"), "").is_err());
    assert!(laid(&s, "", &format!("['thing.wide']\nwhy='review'\nversion=7\n{line}")).is_err());
  }
  let r = laid(
    &s,
    "",
    "['thing.wide']\nwhy='review'\nexcept=[{where={sort='x'},off=true}]",
  )
  .unwrap();
  map(&json!({"thing":[{"id":"A"},{"id":"B","sort":"x"}]}));
  assert_eq!((judge_begin(r, 0), judge_at(r, 0, 0)), (1, -1));
  assert_eq!(judge_decided(r, 4, 0, -1), 2);
  assert_eq!(judge_said(r).unwrap()["gaps"][0]["reason"], "missing_value");
}

#[test]
fn skip_reasons_are_optional_and_survive_reuse() {
  use crate::judge::{judge_decided, judge_passes, judge_remember, judge_skips};
  let rule = open(&decision()).unwrap();
  map(&json!({"thing":[{"id":"A","sort":"x"}]}));
  judge_remember(rule, 1);
  judge_passes(rule, 1);
  assert_eq!((judge_begin(rule, 0), judge_at(rule, 0, 0)), (1, -1));
  assert_eq!(judge_decided(rule, 5, 0, -1), 0);
  let silent = judge_said(rule).unwrap();
  assert!(silent.get("skipped").is_none());
  assert_eq!(silent["passed"], json!([]));
  judge_skips(rule, 1);
  assert_eq!((judge_begin(rule, 0), judge_at(rule, 0, 0)), (1, -2));
  let told = judge_said(rule).unwrap();
  assert_eq!(
    told["skipped"],
    json!([{"key":"thing.wide/A","rule":"thing.wide","subjects":["A"],"reason":"survey missing"}])
  );
  assert_eq!(told["passed"], json!([]));
}

#[test]
fn the_rule_header_distinguishes_both_formats_and_verdicts() {
  let mut s = section();
  let old = open(&s).unwrap();
  s["format"] = json!(4);
  let fresh = open(&s).unwrap();
  s["rule"]["limit"] = Value::Null;
  assert!(open(&s).is_err());
  s = decision();
  s["format"] = json!(3);
  assert!(open(&s).is_err());
  map(&json!({"thing":[{"id":"A","sort":"x","likes":[]}]}));
  let report = |r| {
    judge_begin(r, 0);
    judge_at(r, 0, 0);
    judge_measured(r, 0., -1);
    judge_said(r).unwrap().to_string()
  };
  assert_eq!(report(old), report(fresh));
}

#[test]
fn each_module_reason_has_a_permanent_report_code() {
  use loxodrome_digest::codes::Code;
  for reason in crate::judge::REASONS.into_iter().filter(|r| !r.is_empty()) {
    let code = Code::gap(reason).expect("add help before introducing a gap reason");
    assert!(code.entry().contains(reason));
  }
  for reason in [
    "missing_piece",
    "missing_rows",
    "missing_reply",
    "input_budget",
    "unplanned_read",
    "bad_row",
    "unchecked_reads",
    "stopped",
  ] {
    let gaps = crate::judge::source_gaps("mower.clear", "mower", &[], reason, &[]);
    assert_eq!(gaps[0]["code"], Code::gap(reason).unwrap().id());
  }
}

#[test]
fn example_codes_ignore_names_and_drawing_order() {
  let mut declaration = section();
  declaration["examples"][0]["name"] = json!("unexpected gap on the mower");
  declaration["examples"][0]["expect"] =
    json!([{"on": "a", "value": {"count": 1, "unit": "mm", "of": "Length"}, "at": [0, 0]}]);
  declaration["examples"][1]["expect"] = json!([]);
  let rule = open(&declaration).unwrap();
  for at in 0..example_count(rule).unwrap() {
    let map = example_open(rule, at).unwrap();
    judge(rule, &[2], width);
    let error = crate::example::difference(rule, at).unwrap().unwrap();
    assert_eq!(error.code.id(), if at < 4 { "E007" } else { "E014" });
    crate::session::drop_map(map);
  }
  drop_rule(rule);
}

#[test]
fn incompatible_builds_keep_their_codes_and_original_sentences() {
  for (field, replacement, code) in [
    ("format", json!(99), "M003"),
    ("words_of_core", json!(99), "M004"),
    ("schema", json!("old"), "M005"),
    ("words", json!({"words.rs":"old"}), "M006"),
    ("measures", json!({"shed":"old"}), "M007"),
  ] {
    let mut decl = section();
    decl["rule"]["id"] = json!("mower.requires other core words");
    decl[field] = replacement;
    let error = crate::judge::open_diagnostic(&on().to_string(), &decl.to_string(), "", "").unwrap_err();
    assert_eq!(error.code.id(), code);
    assert_eq!(error.message, open(&decl).unwrap_err());
  }
}

#[test]
fn a_suite_refusal_is_the_same_for_every_host() {
  let mut declaration = section();
  for example in declaration["examples"].as_array_mut().unwrap() {
    example["expect"] = json!([]);
  }
  for id in ["E003", "E002"] {
    let rule = open(&declaration).unwrap();
    let error = crate::example::suite(rule).unwrap_err();
    assert_eq!(error.code.id(), id);
    assert_eq!(error.message, example_count(rule).unwrap_err());
    drop_rule(rule);
    declaration["examples"] = json!([]);
  }
}

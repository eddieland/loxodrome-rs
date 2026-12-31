//! The names and fields of what a host gets: of a finding, a gap, a pass, a
//! broken promise of the data, and a map that is kept.

use super::*;
use crate::judge::{judge_gap, judge_passes, judge_reads, judge_said, result_key};

/// The names in an object, sorted.
fn names(value: &Value) -> Vec<&str> {
  let mut all: Vec<_> = value.as_object().unwrap().keys().map(String::as_str).collect();
  all.sort_unstable();
  all
}

#[test]
fn a_finding_has_the_fields_that_reports_are_read_by() {
  let rule = open(&rule()).unwrap();
  yard();
  assert_eq!(room(rule, "S"), 1);
  let said = judge_said(rule).unwrap();
  assert_eq!(names(&said), ["findings", "gaps", "not_in_data"]);
  let mut one = said["findings"][0].clone();
  // Two seats on 2 m, within a millimeter.
  let measured = one["measured"].take().as_f64().unwrap();
  assert!((measured - 1000.0).abs() <= 1.0, "{measured}");
  assert_eq!(
    one,
    json!({
      "rule": "swing.room", "key": "swing.room/S", "subjects": ["S"], "version": 1, "severity": "error",
      "at": {"lat_ndeg": 0, "lon_ndeg": 0}, "measured": null, "unit": "mm", "shown": {},
      "limit": {"name": "min_room_mm", "value": 1200, "where": {}, "certain": true, "alternatives": []},
    })
  );
}

#[test]
fn a_gap_has_the_fields_that_reports_are_read_by() {
  let rule = open(&rule()).unwrap();
  yard();
  let first = thing("U");
  judge_begin(rule, first);
  judge_at(rule, first, 0);
  judge_gap(rule, 0, 2, first, SEATS);
  let said = judge_said(rule).unwrap();
  let gap = json!({
    "rule": "swing.room", "key": "swing.room/U", "subjects": ["U"], "reason": "missing_value", "about": "seats",
  });
  assert_eq!(said["gaps"], json!([gap]));
}

#[test]
fn passing_keys_are_told_only_if_somebody_asks() {
  let rule = open(&rule()).unwrap();
  yard();
  room(rule, "T");
  assert_eq!(judge_said(rule).unwrap().get("passed"), None);
  assert_eq!(judge_passes(rule, 1), 0);
  room(rule, "S");
  room(rule, "T");
  room(rule, "T");
  // Sorted, with each repeat, and only once.
  assert_eq!(
    judge_said(rule).unwrap()["passed"],
    json!(["swing.room/T", "swing.room/T"])
  );
  assert_eq!(judge_said(rule).unwrap()["passed"], json!([]));
}

#[test]
fn what_was_read_is_told_only_if_somebody_asks() {
  let rule = open(&rule()).unwrap();
  yard();
  assert_eq!(judge_reads(rule, 1), 0);
  room(rule, "S");
  assert_eq!(judge_said(rule).unwrap()["reads"], json!([thing("S")]));
}

#[test]
fn a_key_escapes_four_signs_and_keeps_an_empty_part() {
  for (judged, targets, key) in [
    (&["S"][..], &[][..], "a.b/S"),
    (&["S", "P"], &[], "a.b/S/P"),
    (&["S"], &["P"], "a.b/S@P"),
    (&["S"], &["P", "Q"], "a.b/S@P/Q"),
    (&["S"], &[""], "a.b/S@"),
    (&[""], &[], "a.b/"),
    (&["a/b@c#d%e"], &["%2F"], "a.b/a%2Fb%40c%23d%25e@%252F"),
    (&["é :?"], &[], "a.b/é :?"),
  ] {
    let made = result_key("a.b", judged.iter().copied(), targets.iter().copied());
    assert_eq!(made, key);
  }
}

#[test]
fn findings_come_by_key_and_gaps_by_key_reason_and_about() {
  let rule = open(&rule()).unwrap();
  let swing = |id: &str| json!({"id": id, "geometry": [[0, 0], [17_966, 0]], "age_group": "all", "seats": 2});
  let swings = ["b", "B", "a/", "a"].map(swing);
  map(&json!({"post": [], "swing": swings})).unwrap();
  for id in ["b", "B", "a/", "a"] {
    room(rule, id);
    let first = thing(id);
    judge_begin(rule, first);
    judge_at(rule, first, 0);
    judge_gap(rule, if id == "a" { 4 } else { 0 }, 1, first, 0);
  }
  let said = judge_said(rule).unwrap();
  let keys = |list: &str| {
    said[list]
      .as_array()
      .unwrap()
      .iter()
      .map(|one| one["key"].clone())
      .collect::<Vec<_>>()
  };
  let wanted = json!(["swing.room/B", "swing.room/a", "swing.room/a%2F", "swing.room/b"]);
  assert_eq!(json!(keys("findings")), wanted);
  assert_eq!(json!(keys("gaps")), wanted);
}

#[test]
fn a_broken_promise_of_the_data_says_what_and_where() {
  let mut map = Map::new(Schema::read(LAYOUT).unwrap()).unwrap();
  let rows = json!({"crs": "OGC:CRS84", "post": [{"id": "P", "geometry": [0, 0]}, {"id": "Q", "geometry": null}],
  "swing": [
    {"id": "S", "geometry": [[0, 0], [9, 0]], "age_group": "cats"},
    {"id": "T", "geometry": [[0, 0], [9, 0]], "posts": ["P", "lost"]},
  ]});
  edit(&mut map, &rows.to_string()).unwrap();
  let findings = map.validation("").unwrap().findings;
  let found: Vec<_> = findings
    .iter()
    .map(|one| json!([one["key"], one["row"], one["property"]]))
    .collect();
  assert_eq!(
    json!(found),
    json!([
      ["schema.geometry/Q@geometry", 2, "geometry"],
      ["schema.invalid_choice/S@age_group", 1, "age_group"],
      ["schema.missing_target/T@posts", 2, "posts"],
    ])
  );
  for one in &findings {
    for name in [
      "rule", "key", "subjects", "property", "found", "expected", "severity", "detail", "row",
    ] {
      assert!(one.get(name).is_some(), "{name} in {one}");
    }
  }
}

#[test]
fn a_kept_map_has_the_names_that_are_read_again() {
  yard();
  let kept = with(|session| session.map().unwrap().snapshot()).unwrap();
  let said = read(&kept);
  assert_eq!(
    names(&said),
    [
      "absent",
      "covers",
      "failures",
      "omitted",
      "ordinals",
      "rows",
      "sources",
      "table_columns"
    ]
  );
  // In base units, with each link and without what nobody knows.
  assert_eq!(
    said["rows"]["swing"],
    json!([
      {"id": "S", "geometry": [[0, 0], [17_966, 0]], "posts": ["P", "Q", "P"], "age_group": "all", "seats": 2, "load": 150_000},
      {"id": "T", "geometry": [[0, 0], [17_966, 0]], "posts": ["Q"], "age_group": "toddlers", "seats": 2, "load": null},
      {"id": "U", "geometry": [[0, 0], [17_966, 0]]},
    ])
  );
  let again = Map::from_snapshot(Schema::read(LAYOUT).unwrap(), &kept).unwrap();
  assert_eq!(read(&again.snapshot().unwrap()), said);
}

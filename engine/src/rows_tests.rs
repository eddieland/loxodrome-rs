//! Tests of what a report says about a map that is refused, and how to mend a
//! value.

use serde_json::{Value, json};

use crate::rows::{advice, edit, fatal, preserve_diagnostic_integers, refused};
use crate::schema::Schema;
use crate::tests::{open, schema, signed};

/// What the report says about this map, once the reader has refused it.
fn problem(data: &str) -> Value {
  let text = edit(&mut open(), data).expect_err(data);
  let report = refused(&schema().to_string(), data, &text);
  assert_eq!(report["findings"], json!([]));
  let problem = report["problems"][0].clone();
  assert_eq!((&problem["fatal"], &problem["text"]), (&json!(true), &json!(text)));
  problem
}

#[test]
fn a_refused_map_says_which_part_of_it_is_wrong() {
  for (data, code, kind, found) in [
    (r#"{"crs": "OGC:CRS84", "thing": ["#, "invalid_json", Value::Null, None),
    ("[]", "invalid_map", Value::Null, Some(json!([]))),
    (r#"{"thing": []}"#, "crs", Value::Null, Some(Value::Null)),
    (
      r#"{"crs": "EPSG:4326", "thing": []}"#,
      "crs",
      Value::Null,
      Some(json!("EPSG:4326")),
    ),
    (
      r#"{"crs": "OGC:CRS84", "thong": []}"#,
      "unknown_kind",
      json!("thong"),
      Some(json!("thong")),
    ),
    (
      r#"{"crs": "OGC:CRS84", "units": {"thong": {}}}"#,
      "unknown_kind",
      json!("thong"),
      Some(json!("thong")),
    ),
    (
      r#"{"crs": "OGC:CRS84", "thing": {"id": "a"}}"#,
      "invalid_table",
      json!("thing"),
      Some(json!({"id": "a"})),
    ),
    (
      r#"{"crs": "OGC:CRS84", "removed": 3}"#,
      "invalid_header",
      Value::Null,
      None,
    ),
  ] {
    let problem = problem(data);
    assert_eq!((&problem["code"], &problem["kind"]), (&json!(code), &kind), "{data}");
    if let Some(found) = found {
      assert_eq!(problem["found"], found, "{data}");
    }
  }
}

#[test]
fn a_refused_map_has_no_answers() {
  let report = fatal("no such file");
  assert_eq!(report["problems"][0]["code"], "unreadable_map");
  assert_eq!(report["problems"][0]["key"], "schema.unreadable_map");
  for part in ["findings", "gaps", "stopped"] {
    assert_eq!((&report[part], &report["tried"][part]), (&json!([]), &json!([])));
  }
}

#[test]
fn a_mistake_in_the_syntax_says_how_to_go_on() {
  let refused = |data: &str| edit(&mut open(), data).unwrap_err();
  for (data, words) in [
    ("  ", "The map is empty. Supply a JSON object with a crs"),
    (
      r#"{"crs": "OGC:CRS84", "thing": [{"size": -Infinity}]}"#,
      "outside the JSON reader's range. Check thing.size. Give a finite number",
    ),
    (
      r#"{"crs": "OGC:CRS84", "thing": [{"size": 1e999}]}"#,
      "outside the JSON reader's range. Check thing.size.",
    ),
    (
      r#"{"crs": NaN}"#,
      "NaN is invalid JSON. Supply a value of the declared type.",
    ),
    (
      r#"{"crs": "OGC:CRS84", "thing": [{"size": 1,}]}"#,
      "Supply a JSON object of tables and correct the syntax here.",
    ),
    (
      r#"{"crs": "OGC:CRS84", "thing": ["#,
      "Finish writing the JSON file before reading it again.",
    ),
  ] {
    let text = refused(data);
    assert!(text.contains(words), "`{data}`: {text}");
  }
}

#[test]
fn advice_fits_the_type_that_the_schema_declares() {
  let mut layout = schema();
  layout["kinds"][2]["properties"][5]["type"] = json!("bool");
  let schema = Schema::read(&signed(layout).to_string()).unwrap();
  for (kind, name, words) in [
    (
      "thing",
      "id",
      "Give the row a unique id of 1 to 64 printable ASCII characters",
    ),
    (
      "thing",
      "likes",
      "Give a list of existing thing ids as a JSON array of strings.",
    ),
    (
      "thing",
      "liked_by",
      "Omit liked_by. The map supplies this reverse link.",
    ),
    ("thing", "count", "Give true or false without quotes."),
    ("thing", "sort", "Choose a text value from [\"x\",\"y\"]."),
    ("left", "use", "Write the text in double quotes."),
    (
      "thing",
      "size",
      "Give a finite number without quotes and with magnitude below 2^53.",
    ),
    ("thing", "width", "Declare the unit under \"units\""),
    ("ring", "plan", "Give integer nanodegrees, longitude first"),
    (
      "line",
      "plan",
      "whole millimetres (mm). Choose a finer unit in the schema or round before importing. For an unknown height",
    ),
    ("thing", "colour", "Use a field declared by the current schema."),
  ] {
    let text = advice(&schema, kind, name);
    assert!(text.contains(words), "{kind}.{name}: {text}");
  }
}

#[test]
fn a_unit_belongs_to_a_property_that_has_one() {
  let units = |units: Value| {
    let data = json!({"crs": "OGC:CRS84", "units": units, "thing": []});
    edit(&mut open(), &data.to_string())
  };
  assert!(units(json!({"thing": {"width": "in"}})).is_ok());
  for (said, words) in [
    (
      json!({"thing": "mm"}),
      "thing: `units` has the unit of each property by its name",
    ),
    (
      json!({"thing": {"sort": "mm"}}),
      "thing.sort has no unit, and the data says \"mm\"",
    ),
    (json!({"thing": {"likes": "mm"}}), "thing.likes has no unit"),
    (
      json!({"line": {"plan": "mm"}}),
      "line.plan takes its height unit from the schema",
    ),
  ] {
    let text = units(said.clone()).unwrap_err();
    assert!(text.contains(words), "{said}: {text}");
  }
}

#[test]
fn a_whole_number_too_large_for_a_browser_is_told_as_text() {
  let mut told = json!([9007199254740991_i64, {"at": [9007199254740992_i64, -9007199254740992_i64]}, u64::MAX, 1e300]);
  preserve_diagnostic_integers(&mut told);
  let text =
    json!([9007199254740991_i64, {"at": ["9007199254740992", "-9007199254740992"]}, "18446744073709551615", 1e300]);
  assert_eq!(told, text);
}

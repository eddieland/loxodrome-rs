//! A refused map has no subject, measurements or trial verdicts.
use serde_json::{Value, json};

use crate::judge::result_key;
use crate::schema::Schema;

fn report(
  text: &str,
  code: &str,
  kind: Option<&str>,
  property: Option<&str>,
  mut found: Value,
  expected: &str,
) -> Value {
  super::preserve_diagnostic_integers(&mut found);
  let empty = json!({"findings":[], "gaps":[], "not_in_data":{}, "stopped":[]});
  let mut report = empty.clone();
  report["builds"] = json!({});
  report["tried"] = empty;
  report["notes"] = Value::Array(Vec::new());
  let key = result_key(&format!("schema.{code}"), [], kind.into_iter().chain(property));
  report["problems"] = json!([{
    "fatal":true, "code":code, "key":key, "kind":kind, "id":null, "property":property,
    "at":null, "found":found, "expected":expected, "text":text
  }]);
  report
}

/// A map that could not be read at all.
pub fn fatal(text: &str) -> Value {
  report(text, "unreadable_map", None, None, json!(text), "a readable UTF-8 map")
}

/// Classify a refusal at the report boundary. The ordinary edit interface
/// still returns its original error. No second read on a successful open.
pub fn refused(layout: &str, data: &str, text: &str) -> Value {
  let Ok(mut value) = serde_json::from_str::<Value>(data) else {
    return report(text, "invalid_json", None, None, json!(text), "a JSON object of rows");
  };
  value.sort_all_objects();
  let Some(tables) = value.as_object() else {
    return report(text, "invalid_map", None, None, value, "an object of tables by kind");
  };
  if let Ok(schema) = Schema::read(layout) {
    if value["crs"] != "OGC:CRS84" {
      return report(
        text,
        "crs",
        None,
        Some("crs"),
        value["crs"].clone(),
        "OGC:CRS84 (longitude then latitude)",
      );
    }
    if text.starts_with("covers:") {
      return report(
        text,
        "invalid_coverage",
        None,
        Some("covers"),
        value["covers"].clone(),
        "one simple shell and valid kind and incoming link declarations",
      );
    }
    let units = value["units"].as_object().into_iter().flat_map(|table| table.keys());
    for name in tables
      .keys()
      .filter(|k| !matches!(k.as_str(), "removed" | "units"))
      .chain(units)
    {
      if schema.kind(name).err().as_deref() == Some(text) {
        return report(
          text,
          "unknown_kind",
          Some(name),
          None,
          json!(name),
          "a kind declared by the schema",
        );
      }
    }
    for (kind, rows) in tables {
      if kind == "crs" || kind == "covers" {
        continue;
      }
      if !matches!(kind.as_str(), "removed" | "units") && !rows.is_array() {
        return report(
          text,
          "invalid_table",
          Some(kind),
          None,
          rows.clone(),
          "an array of rows",
        );
      }
    }
  }
  report(
    text,
    "invalid_header",
    None,
    None,
    json!(text),
    "a valid units and removal header",
  )
}

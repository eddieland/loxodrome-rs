//! A refused map has no subject, measurements or trial verdicts.
use serde_json::{Value, json};

use crate::judge::result_key;
use crate::schema::Schema;

pub(super) fn report(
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

/// Only retrace malformed JSON. A successful read never visits a row twice.
pub(super) fn invalid_json(data: &str, error: &serde_json::Error) -> String {
  use serde::Deserializer;

  if data.trim().is_empty() {
    return "The map is empty. Supply a JSON object with a crs and the tables you know.".into();
  }
  let mut location = Location::default();
  let _ = serde_json::Deserializer::from_str(data).deserialize_map(&mut location);
  let token = data
    .lines()
    .nth(error.line().saturating_sub(1))
    .and_then(|line| line.get(error.column().saturating_sub(1)..))
    .unwrap_or_default();
  let remedy = if error.is_eof() {
    "Finish writing the JSON file before reading it again."
  } else if token.starts_with("NaN") {
    "NaN is invalid JSON. Give a finite number. For an unknown optional height, write null in its place."
  } else if error.to_string().starts_with("number out of range") {
    "Give a finite number within range."
  } else {
    "Supply a JSON object of tables and correct the syntax here."
  };
  let place = location
    .row
    .map_or(String::new(), |row| format!("{} row {row}, ", location.table));
  format!("these are no rows: {place}{error}. {remedy}")
}

// Let serde handle escaping and nested arrays. The last attempted row
// identifies the broken input even when the file is all on one line.
#[derive(Default)]
struct Location {
  table: String,
  row: Option<usize>,
}

impl<'de> serde::de::DeserializeSeed<'de> for &mut Location {
  type Value = ();

  fn deserialize<D: serde::Deserializer<'de>>(self, reader: D) -> Result<(), D::Error> {
    reader.deserialize_seq(self)
  }
}

impl<'de> serde::de::Visitor<'de> for &mut Location {
  type Value = ();

  fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
    f.write_str("a map or a table")
  }

  fn visit_map<M: serde::de::MapAccess<'de>>(self, mut map: M) -> Result<(), M::Error> {
    while let Some(name) = map.next_key::<String>()? {
      if matches!(name.as_str(), "crs" | "units" | "removed" | "covers") {
        map.next_value::<Value>()?;
      } else {
        self.table = name;
        map.next_value_seed(&mut *self)?;
      }
    }
    Ok(())
  }

  fn visit_seq<S: serde::de::SeqAccess<'de>>(self, mut rows: S) -> Result<(), S::Error> {
    // Only count a row once its first token is present. A missing closing
    // bracket after a complete row does not start another one.
    let mut next = 1;
    while rows.next_element_seed(Row(&mut self.row, next))?.is_some() {
      next += 1;
    }
    Ok(())
  }
}

struct Row<'a>(&'a mut Option<usize>, usize);

impl<'de> serde::de::DeserializeSeed<'de> for Row<'_> {
  type Value = ();

  fn deserialize<D: serde::Deserializer<'de>>(self, reader: D) -> Result<(), D::Error> {
    *self.0 = Some(self.1);
    // IgnoredAny skips conversion, so it can pass an overflowing number
    // and blame a later syntax error. Match the original row decoder.
    <Value as serde::Deserialize>::deserialize(reader)?;
    *self.0 = None;
    Ok(())
  }
}

#[cfg(test)]
mod tests {
  use crate::rows::edit;
  use crate::tests::open;

  #[test]
  fn syntax_errors_locate_the_broken_row_without_accepting_part_of_a_map() {
    let mut map = open();
    for (text, hint) in [
      (r#"{"crs":"OGC:CRS84","thing":[{"id":"[a]"},{"size":NaN}]}"#, "NaN"),
      ("{\n\"line\": [{}, {\"plan\":[[1,", "writing"),
    ] {
      let error = edit(&mut map, text).unwrap_err();
      assert!(
        error.contains(hint) && error.contains("row 2") && error.contains("column"),
        "{error}"
      );
      assert_eq!(map.ids.count(), 0);
    }
    let error = edit(&mut map, r#"{"thing":[{}"#).unwrap_err();
    assert!(!error.contains("row 2"), "{error}");
  }
}

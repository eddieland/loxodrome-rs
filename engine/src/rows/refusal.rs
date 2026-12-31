//! A refused map has no subject, measurements or trial verdicts.
use loxodrome_digest::codes::Code;
use loxodrome_digest::json::Part;
use serde_json::{Value, json};

use crate::judge::result_key;
use crate::schema::Schema;

pub(super) fn report(
  text: &str,
  code: Code,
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
  let code = code.id();
  let key = result_key(&format!("schema.{code}"), [], kind.into_iter().chain(property));
  report["problems"] = json!([{
    "fatal":true, "code":code, "key":key, "kind":kind, "id":null, "property":property,
    "at":null, "found":found, "expected":expected, "text":text
  }]);
  report
}

/// A map that could not be read at all.
pub fn fatal(text: &str) -> Value {
  report(text, Code::Unreadable, None, None, json!(text), "a readable UTF-8 map")
}

/// Classify a refusal at the report boundary. The ordinary edit interface
/// still returns its original error. No second read on a successful open.
pub fn refused(layout: &str, data: &str, text: &str) -> Value {
  let Ok(mut value) = loxodrome_digest::json::read(data) else {
    return report(
      text,
      Code::InvalidJson,
      None,
      None,
      json!(text),
      "a JSON object of rows",
    );
  };
  value.sort_all_objects();
  let Some(tables) = value.as_object() else {
    return report(text, Code::InvalidMap, None, None, value, "an object of tables by kind");
  };
  if let Ok(schema) = Schema::read(layout) {
    if value["crs"] != "OGC:CRS84" {
      return report(
        text,
        Code::Crs,
        None,
        Some("crs"),
        value["crs"].clone(),
        "OGC:CRS84 (longitude then latitude)",
      );
    }
    if text.starts_with("covers:") {
      return report(
        text,
        Code::InvalidCoverage,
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
          Code::UnknownKind,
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
          Code::InvalidTable,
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
    Code::InvalidHeader,
    None,
    None,
    json!(text),
    "a valid units and removal header",
  )
}

/// The reader records the path as it unwinds the first failure.
pub(super) fn invalid_json(schema: &Schema, data: &str, error: &serde_json::Error, path: &[Part]) -> String {
  if data.trim().is_empty() {
    return "The map is empty. Supply a JSON object with a crs and the tables you know.".into();
  }
  let place = match path {
    [Part::Name(table), Part::Index(row), ..] => format!("{table} row {}, ", row + 1),
    _ => String::new(),
  };
  if error.is_data() {
    return format!("{place}{error}.");
  }
  let token = data
    .lines()
    .nth(error.line().saturating_sub(1))
    .and_then(|line| line.get(error.column().saturating_sub(1)..))
    .unwrap_or_default();
  let remedy = if error.is_eof() {
    "Finish writing the JSON file before reading it again.".into()
  } else if token.starts_with("NaN")
    || token.starts_with("Infinity")
    || token.starts_with("-Infinity")
    || error.to_string().starts_with("number out of range")
  {
    let why = if token.starts_with("NaN") {
      "NaN is invalid JSON."
    } else {
      "This number is outside the JSON reader's range."
    };
    match path {
      [Part::Name(table), Part::Index(_), Part::Name(property), ..] => {
        format!(
          "{why} Check {table}.{property}. {}",
          super::advice(schema, table, property)
        )
      }
      _ => format!("{why} Supply a value of the declared type."),
    }
  } else {
    "Supply a JSON object of tables and correct the syntax here.".into()
  };
  format!("these are no rows: {place}{error}. {remedy}")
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
      (
        r#"{"crs":"OGC:CRS84","left":null,"thing":[{},{"size":NaN}]}"#,
        "thing row 2",
      ),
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

//! Advice for map files in the two text commands.
use loxodrome_engine::map::Map;
use serde_json::Value;

// Keep paths and advice out of machine reports. A gap need not refer to
// the subject itself, so identify the row being judged, not a guessed owner.
pub(crate) fn advise(file: &str, findings: &[Value], report: &Value) {
  for one in findings {
    let Some(code) = one["rule"].as_str().and_then(|s| s.strip_prefix("schema.")) else {
      continue;
    };
    let (Some(kind), Some(row), Some(property)) = (one["kind"].as_str(), one["row"].as_u64(), one["property"].as_str())
    else {
      continue;
    };
    let remedy = match code {
      "invalid_number" => "Give a finite number without quotes.",
      "required" => "Supply the required whole number without quotes.",
      "duplicate_id" => "Give each row a unique id across all tables and update its links.",
      "invalid_id" => "Give the row a unique id of 1 to 64 printable ASCII characters without spaces.",
      "invalid_unit" if unitless(kind, property) => {
        eprintln!("{file}: {kind} row {row}, {property}. Remove units.{kind}.{property}. This property has no unit.");
        continue;
      }
      "invalid_unit" | "missing_unit" => "Declare the unit under \"units\" and convert the values to match.",
      "unknown_property" => "Convert the row to the current schema or use the matching schema and rules.",
      "geometry" => "Supply the drawing in integer nanodegrees, longitude first.",
      "missing_target" | "wrong_link_kind" => "Link to an existing row of the expected kind.",
      _ => "Correct this field to match the schema.",
    };
    eprintln!("{file}: {kind} row {row}, {property}. {remedy}");
  }
  loxodrome_engine::session::with(|session| {
    if let Some(map) = session.map() {
      gaps(file, report, map);
    }
  });
}

fn unitless(kind: &str, property: &str) -> bool {
  loxodrome_engine::session::with(|session| {
    let schema = &session.map()?.schema;
    let field = schema.of(schema.kind(kind).ok()?).find(|p| p.name == property)?;
    Some(!schema.quantities.contains_key(&field.holds))
  }) == Some(true)
}

fn gaps(file: &str, report: &Value, map: &Map) {
  for said in [report, &report["tried"]] {
    for gap in said["gaps"].as_array().into_iter().flatten() {
      if gap["reason"] == "missing_value"
        && let (Some(id), Some(about)) = (gap["subjects"][0].as_str(), gap["about"].as_str())
        && let Some(thing) = map.ids.find(id)
        && let Some(row) = map.source_row(thing)
      {
        let kind = map.schema.table(map.kind(thing));
        eprintln!(
          "{file}: while judging {kind} row {row} (id {id:?}), check {about}. Supply the value only if it is known."
        );
      }
    }
    for (column, _) in said["not_in_data"].as_object().into_iter().flatten() {
      eprintln!("{file}: the column {column} is absent. Supply values only where known.");
    }
  }
}

pub(crate) fn refusal(file: &str, problem: &Value, packed: bool) -> String {
  let text = problem["text"].as_str().unwrap_or_default();
  let help = match problem["code"].as_str() {
    Some("invalid_json") => "",
    Some("unknown_kind") => " Convert the map to the current schema or use the matching schema and rules.",
    Some("invalid_table") => " Supply an array of rows, using [] for a known empty table.",
    Some("unreadable_map") if packed => "",
    Some("unreadable_map") => " Supply a readable UTF-8 JSON file.",
    Some("crs") => " Supply coordinates in OGC:CRS84, longitude first.",
    _ => " Check the map against the current schema.",
  };
  let prefix = if text.strip_prefix(file).is_some_and(|rest| rest.starts_with(": ")) {
    String::new()
  } else {
    format!("{file}: ")
  };
  let stop = if help.is_empty() || text.ends_with('.') {
    ""
  } else {
    "."
  };
  format!("{prefix}{text}{stop}{help}")
}

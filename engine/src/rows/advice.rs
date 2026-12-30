//! Choose a repair from the declaration. A rejected token alone cannot
//! distinguish a flag, a whole number and a measurement.

use crate::schema::{Property, Schema};

/// How to write a row field in JSON. Unknown columns have no declared type.
pub fn advice(schema: &Schema, table: &str, name: &str) -> String {
  if name == "id" {
    return "Give the row a unique id of 1 to 64 printable ASCII characters without spaces. Update every link to it."
      .into();
  }
  let property = schema
    .kind(table)
    .ok()
    .and_then(|k| schema.of(k).find(|p| p.name == name))
    .or_else(|| schema.properties.iter().find(|p| p.of == table && p.name == name));
  match property {
    Some(p) if p.reverse_of.is_some() => format!("Omit {name}. The map supplies this reverse link."),
    Some(p) => value(p, false),
    None => "Use a field declared by the current schema.".into(),
  }
}

pub(super) fn value(p: &Property, packed: bool) -> String {
  match (p.link.as_str(), p.holds.as_str()) {
    ("several", target) => format!("Give a list of existing {target} ids as a JSON array of strings."),
    ("one", target) => format!("Give one existing {target} id as a string."),
    (_, "bool") if packed => "Write 0 or 1 for this yes or no value.".into(),
    (_, "bool") => "Give true or false without quotes.".into(),
    (_, "int") if !packed => "Give a whole number from -9007199254740991 to 9007199254740991 without quotes. A decimal such as 2.0 is fine.".into(),
    (_, "str") => match &p.choices {
      Some(choices) => format!("Choose a text value from {}.", serde_json::json!(choices)),
      None => "Write the text in double quotes.".into(),
    },
    (_, "float") if packed => "Export a finite number with magnitude below 2^53.".into(),
    (_, "float") => "Give a finite number without quotes and with magnitude below 2^53.".into(),
    (_, _) if p.geometry() => {
      let mut message = "Give integer nanodegrees, longitude first, with latitude from -90 to 90 degrees.".to_string();
      if let Some(unit) = &p.unit {
        message.push_str(&format!(" {}", height(unit)));
        if p.survey() == 2 {
          message.push_str(" For an unknown height, write null in its place.");
        }
      }
      message
    }
    _ if packed => "Export a finite whole number in base units with magnitude below 2^53.".into(),
    _ => "Give a finite number without quotes. Declare the unit under \"units\" and convert values to match. Keep the magnitude below 2^53 in base units.".into(),
  }
}

pub(crate) fn height(unit: &str) -> String {
  let name = match unit {
    "m" => "metres",
    "mm" => "millimetres",
    "um" => "micrometres",
    other => other,
  };
  let repair = if unit == "um" {
    "Round before importing."
  } else {
    "Choose a finer unit in the schema or round before importing."
  };
  format!("Heights here must be whole {name} ({unit}). {repair}")
}

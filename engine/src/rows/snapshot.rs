//! For a large native snapshot, retain JSON values for just one batch.
//! Reuse the row reader's validation and unit conversions. If recovery needs
//! the original submission (e.g. duplicate ids), retry with the edit reader.

use std::collections::HashSet;
use std::sync::Arc;

use loxodrome_digest::json::Unique;
use serde::Deserializer;
use serde::de::{DeserializeSeed, Error, MapAccess, SeqAccess, Visitor};
use serde_json::Value;

use super::{Drawn, Map, Row, table};

const BATCH: usize = 2048;

/// Try a snapshot on an empty map. On failure the caller discards the map.
pub(super) fn read(map: &mut Map, text: &str) -> Option<()> {
  let mut input = serde_json::Deserializer::from_str(text);
  input.deserialize_map(Tables(map)).ok()?;
  input.end().ok()
}

struct Tables<'a>(&'a mut Map);

impl<'de> Visitor<'de> for Tables<'_> {
  type Value = ();

  fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
    f.write_str("a snapshot")
  }

  fn visit_map<A: MapAccess<'de>>(self, mut input: A) -> Result<(), A::Error> {
    let mut units = Row::new();
    let mut seen = HashSet::new();
    let mut started = false;
    let empty = Row::new();
    while let Some(name) = input.next_key::<String>()? {
      if !seen.insert(name.clone()) {
        return Err(A::Error::custom("duplicate header or table"));
      }
      match name.as_str() {
        "crs" => {
          if input.next_value::<String>()? != "OGC:CRS84" {
            return Err(A::Error::custom("wrong crs"));
          }
        }
        "units" if !started => {
          let Unique(Value::Object(fields)) = input.next_value()? else {
            return Err(A::Error::custom("bad units"));
          };
          units = fields;
          super::check_units(&self.0.schema, &units).map_err(A::Error::custom)?;
        }
        _ => {
          started = true;
          let kind = self.0.schema.kind(&name).map_err(A::Error::custom)?;
          let units = units.get(&name).and_then(Value::as_object).unwrap_or(&empty);
          input.next_value_seed(Rows {
            map: self.0,
            kind,
            units,
          })?;
        }
      }
    }
    if !seen.contains("crs") {
      return Err(A::Error::custom("missing crs"));
    }
    Ok(())
  }
}

struct Rows<'a> {
  map: &'a mut Map,
  kind: u8,
  units: &'a Row,
}

impl<'de> DeserializeSeed<'de> for Rows<'_> {
  type Value = ();

  fn deserialize<D: Deserializer<'de>>(self, input: D) -> Result<(), D::Error> {
    input.deserialize_seq(self)
  }
}

impl<'de> Visitor<'de> for Rows<'_> {
  type Value = ();

  fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
    f.write_str("an array of rows")
  }

  fn visit_seq<A: SeqAccess<'de>>(self, mut input: A) -> Result<(), A::Error> {
    let schema = Arc::clone(&self.map.schema);
    let mut rows = Vec::new();
    let mut offset = 0;
    loop {
      while rows.len() < BATCH {
        let Some(Unique(row)) = input.next_element()? else {
          break;
        };
        let Value::Object(mut values) = row else {
          return Err(A::Error::custom("expected a row"));
        };
        rows.push(Drawn {
          id: values.remove("id").unwrap_or_default(),
          values,
          ..Drawn::default()
        });
      }
      let (batch, bad) = table(&schema, self.kind, &rows, self.units, false);
      if !bad.rows.is_empty() || !bad.units.is_empty() || !batch.survey.failures.is_empty() {
        return Err(A::Error::custom("row needs recovery"));
      }
      self.map.append(&batch, offset).map_err(A::Error::custom)?;
      if !self.map.omitted.is_empty() {
        return Err(A::Error::custom("row needs recovery"));
      }
      offset += rows.len();
      if rows.len() < BATCH {
        return Ok(());
      }
      rows.clear();
    }
  }
}

#[cfg(test)]
mod tests {
  use super::{BATCH, read};
  use crate::tests::open;

  #[test]
  fn a_missing_table_does_not_hide_a_unit_on_a_link() {
    let text = r#"{"crs":"OGC:CRS84","units":{"thing":{"likes":"kg"}}}"#;
    assert!(read(&mut open(), text).is_none());
  }

  #[test]
  fn a_link_to_the_next_batch_and_a_diagnostic_in_it() {
    let mut rows = (0..BATCH)
      .map(|i| format!(r#"{{"id":"x{i}","likes":["last"]}}"#))
      .collect::<Vec<_>>();
    rows.push(r#"{"id":"last","likes":["gone"]}"#.into());
    let text = format!(r#"{{"crs":"OGC:CRS84","thing":[{}]}}"#, rows.join(","));
    let mut map = open();
    read(&mut map, &text).unwrap();
    map.connect();
    let mut reference = open();
    crate::rows::edit(&mut reference, &text).unwrap();
    assert_eq!(
      map.validation("").unwrap().findings,
      reference.validation("").unwrap().findings
    );
    assert_eq!(map.links(map.ids.find("last").unwrap(), 3).unwrap().len(), BATCH);
    for bad in [
      text.replace("last\",\"likes", "x1\",\"likes"),
      text.replace("CRS84", "CRS85"),
      text.replace(r#""x1""#, r#""bad","id":"x1""#),
      text.replace(
        r#""thing":["#,
        r#""units":{"thing":{"width":"mm","width":"in"}},"thing":["#,
      ),
      text + " !",
    ] {
      assert!(read(&mut open(), &bad).is_none());
    }
  }
}

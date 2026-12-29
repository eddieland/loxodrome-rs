//! Read the same JSON names in maps, settings and rule modules. A normal
//! object decoder silently keeps the last definition of a repeated name.

use serde::de::{Deserialize, DeserializeSeed, Deserializer, Error, MapAccess, SeqAccess, Visitor};
use serde_json::map::Entry;
use serde_json::{Map, Value};

/// A JSON value with unique names in each object. Arrays retain repeats.
pub struct Unique(pub Value);

impl<'de> Deserialize<'de> for Unique {
  fn deserialize<D: Deserializer<'de>>(reader: D) -> Result<Self, D::Error> {
    Read(&mut Vec::new()).deserialize(reader).map(Self)
  }
}

/// Read one complete JSON value.
///
/// # Errors
/// Invalid JSON or two definitions of the same name in an object.
pub fn read(text: &str) -> serde_json::Result<Value> {
  serde_json::from_str::<Unique>(text).map(|v| v.0)
}

/// One step from the root to the offending value.
#[derive(Debug)]
pub enum Part {
  /// A decoded field name.
  Name(String),
  /// A zero-based array index.
  Index(usize),
}

/// As [`read`], recording the path only as errors unwind.
///
/// # Errors
/// As [`read`]. The path may be incomplete for broken syntax.
pub fn located(text: &str) -> Result<Value, (serde_json::Error, Vec<Part>)> {
  let mut path = Vec::new();
  let mut input = serde_json::Deserializer::from_str(text);
  Read(&mut path)
    .deserialize(&mut input)
    .and_then(|value| input.end().map(|()| value))
    .map_err(|error| {
      path.reverse();
      (error, path)
    })
}

struct Read<'a>(&'a mut Vec<Part>);

impl<'de> DeserializeSeed<'de> for Read<'_> {
  type Value = Value;

  fn deserialize<D: Deserializer<'de>>(self, reader: D) -> Result<Value, D::Error> {
    reader.deserialize_any(self)
  }
}

// An unfinished list after a complete element does not start another row.
// Record the index only if the deserializer actually started its value.
struct Item<'a>(&'a mut Vec<Part>, usize);

impl<'de> DeserializeSeed<'de> for Item<'_> {
  type Value = Value;

  fn deserialize<D: Deserializer<'de>>(self, reader: D) -> Result<Value, D::Error> {
    Read(self.0)
      .deserialize(reader)
      .inspect_err(|_| self.0.push(Part::Index(self.1)))
  }
}

impl<'de> Visitor<'de> for Read<'_> {
  type Value = Value;

  fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
    f.write_str("one JSON value")
  }

  fn visit_unit<E>(self) -> Result<Value, E> {
    Ok(Value::Null)
  }
  fn visit_bool<E>(self, v: bool) -> Result<Value, E> {
    Ok(v.into())
  }
  fn visit_i64<E>(self, v: i64) -> Result<Value, E> {
    Ok(v.into())
  }
  fn visit_u64<E>(self, v: u64) -> Result<Value, E> {
    Ok(v.into())
  }
  fn visit_f64<E>(self, v: f64) -> Result<Value, E> {
    Ok(v.into())
  }
  fn visit_str<E>(self, v: &str) -> Result<Value, E> {
    Ok(v.into())
  }

  fn visit_seq<S: SeqAccess<'de>>(self, mut seq: S) -> Result<Value, S::Error> {
    let mut values = Vec::new();
    while let Some(item) = seq.next_element_seed(Item(self.0, values.len()))? {
      values.push(item);
    }
    Ok(Value::Array(values))
  }

  fn visit_map<M: MapAccess<'de>>(self, mut map: M) -> Result<Value, M::Error> {
    let mut values = Map::new();
    while let Some(name) = map.next_key::<String>()? {
      match values.entry(name) {
        Entry::Occupied(entry) => {
          self.0.push(Part::Name(entry.key().clone()));
          return Err(M::Error::custom(format!(
            "Repeated name {:?}. Give each name only once",
            entry.key()
          )));
        }
        Entry::Vacant(entry) => {
          let value = map.next_value_seed(Read(self.0)).inspect_err(|_| {
            self.0.push(Part::Name(entry.key().clone()));
          })?;
          entry.insert(value);
        }
      }
    }
    Ok(Value::Object(values))
  }
}

#[cfg(test)]
mod tests {
  use super::{Part, located, read};

  #[test]
  fn compare_decoded_names_but_keep_array_entries_and_number_types() {
    let (why, path) = located(r#"{"post":[{"id":"a","\u0069d":"b"}]}"#).unwrap_err();
    assert!(why.to_string().contains("once"));
    assert!(matches!(&path[..], [Part::Name(k),Part::Index(0),Part::Name(p)] if k=="post" && p=="id"));
    let text = r#"{"post":[{"id":"b","parts":[true,"a","a",null,2,2.5,-3,-0,18446744073709551615]}]}"#;
    assert_eq!(
      read(text).unwrap(),
      serde_json::from_str::<serde_json::Value>(text).unwrap()
    );
  }
}

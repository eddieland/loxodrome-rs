//! Recover a small in-place edit from two complete JSON snapshots.
//! Keep only borrowed spans while comparing. Unchanged spans have already
//! been checked by the ordinary reader. Feed changed rows back to it.

use std::collections::BTreeMap;
use std::fmt::Formatter;

use serde::Deserializer;
use serde::de::{Error, MapAccess, Visitor};
use serde_json::Value;
use serde_json::value::RawValue;

use super::{Map, Row, Thing, edit};

// None means discard the map, including any edits made before validation.
pub(crate) fn replace(map: &mut Map, previous: &str, next: &str) -> Option<Vec<Thing>> {
  let count = map.ids.count();
  if count < 16 || !map.validation("").ok()?.findings.is_empty() {
    return None;
  }
  let (patch, bytes) = changes(map, previous, next)?;
  if bytes == 0 {
    return Some(Vec::new());
  }
  // The ordinary edit path appends replacement vertices and link targets.
  // Periodically reopen, including when a very large drawing gets smaller.
  let total = map.replaced_bytes.checked_add(bytes)?;
  if total > previous.len().min(next.len()) / 3 {
    return None;
  }
  let (changed, _) = edit(map, &patch).ok()?;
  if map.ids.count() != count || !map.validation("").ok()?.findings.is_empty() {
    return None;
  }
  map.replaced_bytes = total;
  Some(changed)
}

fn changes(map: &Map, previous: &str, next: &str) -> Option<(String, usize)> {
  let before = tables(previous)?;
  let after = tables(next)?;
  if !before.keys().eq(after.keys()) || !after.contains_key("crs") {
    return None;
  }
  let mut output = String::from("{");
  let mut bytes = 0;
  let mut count = 0;
  for (name, &new) in &after {
    let old = before[name];
    match name.as_str() {
      "covers" | "removed" => return None,
      "crs" | "units" => {
        if old.get() != new.get() {
          return None;
        }
        output.push_str(&serde_json::to_string(name).ok()?);
        output.push(':');
        output.push_str(new.get());
        output.push(',');
      }
      _ if old.get() == new.get() => {}
      _ => {
        let kind = map.schema.kind(name).ok()?;
        let old: Vec<&RawValue> = serde_json::from_str(old.get()).ok()?;
        let new: Vec<&RawValue> = serde_json::from_str(new.get()).ok()?;
        if old.len() != new.len() {
          return None;
        }
        let mut rows = Vec::new();
        for (old, new) in old.into_iter().zip(new) {
          if old.get() == new.get() {
            continue;
          }
          count += 1;
          if count > map.ids.count() / 5 || !same_handles(map, kind, old, new)? {
            return None;
          }
          bytes += old.get().len().max(new.get().len());
          rows.push(new);
        }
        if !rows.is_empty() {
          output.push_str(&serde_json::to_string(name).ok()?);
          output.push(':');
          output.push_str(&serde_json::to_string(&rows).ok()?);
          output.push(',');
        }
      }
    }
  }
  output.pop();
  output.push('}');
  Some((output, bytes))
}

// Even a later rule can observe the map's numbering. Texts are interned
// in order. A forward link to a later table can allocate an id before
// its own row does, so patch only links to already numbered rows.
// The watch loader gives each table to store_rows in one batch. Even
// its last id is known before add_cells starts numbering link targets.
fn same_handles(map: &Map, kind: u8, old: &RawValue, new: &RawValue) -> Option<bool> {
  let old: Row = serde_json::from_str(old.get()).ok()?;
  let new: Row = serde_json::from_str(new.get()).ok()?;
  if old.get("id")? != new.get("id")? {
    return Some(false);
  }
  let earlier = |target: &Value| {
    let id = map.ids.find(target.as_str()?)?;
    let table = map.schema.table(map.kind(id));
    (!table.is_empty() && table <= map.schema.table(kind)).then_some(())
  };
  for property in map.schema.of(kind) {
    let (a, b) = (old.get(&property.name), new.get(&property.name));
    if a == b {
      continue;
    }
    if !property.link.is_empty() {
      for value in [a, b].into_iter().flatten() {
        match value {
          Value::Array(ids) => ids.iter().try_for_each(earlier)?,
          Value::Null => {}
          id => earlier(id)?,
        }
      }
    } else if property.holds == "str" {
      return Some(false);
    }
  }
  Some(true)
}

struct Tables;

fn tables(text: &str) -> Option<BTreeMap<String, &RawValue>> {
  let mut input = serde_json::Deserializer::from_str(text);
  let result = input.deserialize_map(Tables).ok()?;
  input.end().ok()?;
  Some(result)
}

impl<'de> Visitor<'de> for Tables {
  type Value = BTreeMap<String, &'de RawValue>;

  fn expecting(&self, f: &mut Formatter<'_>) -> std::fmt::Result {
    f.write_str("a map")
  }

  fn visit_map<A: MapAccess<'de>>(self, mut input: A) -> Result<Self::Value, A::Error> {
    let mut tables = BTreeMap::new();
    while let Some((name, value)) = input.next_entry()? {
      if tables.insert(name, value).is_some() {
        return Err(A::Error::custom("repeated table"));
      }
    }
    Ok(tables)
  }
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::{edit, replace};
  use crate::map::Map;
  use crate::schema::Schema;
  use crate::tests::{open, schema, signed};

  fn park() -> String {
    let rows: Vec<_> = (0..50)
      .map(|i| json!({"id":i.to_string(),"likes":["1"],"width":i}))
      .collect();
    json!({"crs":"OGC:CRS84","units":{"thing":{"width":"in"}},"thing":rows}).to_string()
  }

  #[test]
  fn units_and_both_ends_of_a_rewire() {
    let mut map = open();
    let before = park();
    edit(&mut map, &before).unwrap();
    let after = before
      .replacen(r#"["1"]"#, r#"["2","2"]"#, 1)
      .replace(r#""width":0"#, r#""width":4"#);
    assert_eq!(replace(&mut map, &before, &after).unwrap(), vec![0, 1, 2]);
    assert_eq!(map.links(0, 2), Some([2, 2].as_slice()));
    assert_eq!(map.links(2, 3), Some([0].as_slice()));
    assert_eq!(map.number(0, 4), 101600.);
  }

  #[test]
  fn reordering_links_to_later_rows_in_the_same_table_preserves_handles() {
    let before = park().replacen(r#"["1"]"#, r#"["49","22","49"]"#, 1);
    let after = before.replacen(r#"["49","22","49"]"#, r#"["22","49","22"]"#, 1);
    let (mut patched, mut fresh) = (open(), open());
    edit(&mut patched, &before).unwrap();
    edit(&mut fresh, &after).unwrap();
    // The distinct sources are unchanged, but incoming counts both repeats.
    assert_eq!(replace(&mut patched, &before, &after), Some(vec![0, 22, 49]));
    for id in 0..50 {
      assert_eq!(patched.ids.name(id), fresh.ids.name(id));
      assert_eq!(patched.links(id, 2), fresh.links(id, 2));
      assert_eq!(patched.links(id, 3), fresh.links(id, 3));
      assert_eq!(patched.incoming_entries(id, 3), fresh.incoming_entries(id, 3));
    }
  }

  #[test]
  fn a_forward_reference_can_renumber_even_the_unchanged_rows() {
    let mut layout = schema();
    layout["kinds"][4]["is"] = json!(["both", "has_point", "linked"]);
    layout["kinds"].as_array_mut().unwrap().push(json!({
      "name":"linked", "class":"linked", "is":[], "properties":[
        {"name":"next","number":10,"type":"right","link":"one","optional":false,"at_least":0}
      ]
    }));
    let layout = signed(layout).to_string();
    let rows: Vec<_> = (0..20)
      .map(|i| json!({"id":format!("L{i}"),"plan":[i,0],"next":"a"}))
      .collect();
    let mut data = json!({"crs":"OGC:CRS84","left":rows});
    for present in [false, true] {
      if present {
        data["right"] = json!([{"id":"a","plan":[10,10]},{"id":"b","plan":[20,20]}]);
      }
      let before = data.to_string();
      let mut map = Map::new(Schema::read(&layout).unwrap()).unwrap();
      edit(&mut map, &before).unwrap();
      assert!(map.validation("").unwrap().findings.is_empty());
      assert!(replace(&mut map, &before, &before.replacen(r#""a""#, r#""b""#, 1)).is_none());
    }
  }

  #[test]
  fn cumulative_replacements_are_bounded() {
    let mut map = open();
    let before = park();
    let after = before.replace(r#""width":0"#, r#""width":4"#);
    edit(&mut map, &before).unwrap();
    for _ in 0..50 {
      if replace(&mut map, &before, &after).is_none() || replace(&mut map, &after, &before).is_none() {
        return;
      }
    }
    panic!("old vertex and link storage can grow indefinitely");
  }

  #[test]
  fn reopen_if_an_edit_cannot_account_for_the_whole_snapshot() {
    let before = park();
    for after in [
      before.replacen(r#""0""#, r#""1""#, 1),
      before.replacen(r#""0""#, r#""new""#, 1),
      before.replace(r#""in""#, r#""mm""#),
      before.replace(r#""width":0"#, r#""width":"bad""#),
      before.replacen('{', r#"{"thing":[],"#, 1),
      before.replacen('{', r#"{"removed":[],"#, 1),
      before.replacen('{', r#"{"covers":null,"#, 1),
      before.replacen('{', r#"{"left":[],"#, 1),
      before.clone() + "!",
    ] {
      let mut map = open();
      edit(&mut map, &before).unwrap();
      assert!(replace(&mut map, &before, &after).is_none(), "{after}");
    }
  }
}

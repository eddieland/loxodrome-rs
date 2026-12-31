//! For a large native snapshot, retain JSON values for just one batch.
//! Reuse the row reader's validation and unit conversions, and keep its
//! defects under the original row numbers. The edit reader is only left for
//! what no batch can explain, such as broken JSON or a bad header.

use std::borrow::Cow;
use std::collections::HashSet;
use std::hash::{DefaultHasher, Hash, Hasher};
use std::sync::Arc;

use loxodrome_digest::json::Unique;
use serde::Deserializer;
use serde::de::{DeserializeSeed, Error, IgnoredAny, MapAccess, SeqAccess, Visitor};
use serde_json::Value;

use super::{Drawn, Map, Row, Schema, refuse_repeated, table};

// A table spans several of them in a small test too.
const BATCH: usize = if cfg!(test) { 4 } else { 2048 };

/// What the first row can depend on although the text says it later.
struct Known<'de> {
  units: Row,
  /// Ids of more than one row.
  repeated: HashSet<Cow<'de, str>>,
}

/// Without links and at edit 0. `None` if the edit reader has to say why not.
pub(super) fn open(schema: &Schema, text: &str) -> Option<Map> {
  // Nearly every map gives its units first and each id once.
  read(schema, text, None).or_else(|| read(schema, text, Some(&scan(text)?)))
}

fn read(schema: &Schema, text: &str, known: Option<&Known<'_>>) -> Option<Map> {
  let mut map = Map::new(schema.clone()).ok()?;
  let mut input = serde_json::Deserializer::from_str(text);
  input.deserialize_map(Tables { map: &mut map, known }).ok()?;
  input.end().ok()?;
  // A reason can name one of several claimants of an id. The edit reader
  // takes tables by name.
  let schema = Arc::clone(&map.schema);
  map.omitted.sort_by_key(|row| schema.table(row.kind));
  Some(map)
}

struct Tables<'a> {
  map: &'a mut Map,
  known: Option<&'a Known<'a>>,
}

impl<'de> Visitor<'de> for Tables<'_> {
  type Value = ();

  fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
    f.write_str("a snapshot")
  }

  fn visit_map<A: MapAccess<'de>>(self, mut input: A) -> Result<(), A::Error> {
    let mut units = Cow::Owned(Row::new());
    if let Some(known) = self.known {
      units = Cow::Borrowed(&known.units);
    }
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
        "units" => {
          let Unique(Value::Object(fields)) = input.next_value()? else {
            return Err(A::Error::custom("bad units"));
          };
          super::check_units(&self.map.schema, &fields).map_err(A::Error::custom)?;
          if self.known.is_none() {
            if started {
              return Err(A::Error::custom("units after a table"));
            }
            units = Cow::Owned(fields);
          }
        }
        "covers" => {
          let Unique(mut claim) = input.next_value()?;
          claim.sort_all_objects();
          self.map.window = super::window(self.map, &claim).map_err(A::Error::custom)?;
        }
        _ => {
          started = true;
          let kind = self.map.schema.kind(&name).map_err(A::Error::custom)?;
          let units = units.get(&name).and_then(Value::as_object).unwrap_or(&empty);
          input.next_value_seed(Rows {
            map: self.map,
            kind,
            units,
            repeated: self.known.map(|known| &known.repeated),
            // They can still come. Rejecting every row until then would cost
            // more memory than the map.
            awaits_units: self.known.is_none() && !seen.contains("units"),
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
  /// If nobody looked for them yet, the first one ends the attempt.
  repeated: Option<&'a HashSet<Cow<'a, str>>>,
  awaits_units: bool,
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
        rows.push(Drawn::from(row));
      }
      let (mut batch, mut bad) = table(&schema, self.kind, &rows, self.units, false);
      if let Some(repeated) = self.repeated {
        refuse_repeated(&batch, &mut bad, |id| repeated.contains(id));
      } else {
        let mut ids = HashSet::with_capacity(rows.len());
        let mut named = batch.ids.iter().filter(|id| !id.is_empty());
        if named.any(|id| !ids.insert(id) || !self.map.new_row_id(id)) {
          return Err(A::Error::custom("repeated id"));
        }
      }
      if self.awaits_units && bad.rows.values().any(|one| one.code == "missing_unit") {
        return Err(A::Error::custom("no units yet"));
      }
      batch.survey.move_rows(offset);
      self.map.append_found(&batch, bad, offset).map_err(A::Error::custom)?;
      offset += rows.len();
      if rows.len() < BATCH {
        return Ok(());
      }
      rows.clear();
    }
  }
}

/// Look through the whole text for units and ids, and keep nothing else.
/// The next attempt still checks all of it.
fn scan(text: &str) -> Option<Known<'_>> {
  let mut input = serde_json::Deserializer::from_str(text);
  let known = input.deserialize_map(Scan).ok()?;
  input.end().ok()?;
  Some(known)
}

struct Scan;

impl<'de> Visitor<'de> for Scan {
  type Value = Known<'de>;

  fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
    f.write_str("a snapshot")
  }

  fn visit_map<A: MapAccess<'de>>(self, mut input: A) -> Result<Self::Value, A::Error> {
    let mut known = Known {
      units: Row::new(),
      repeated: HashSet::new(),
    };
    let mut ids = Vec::new();
    while let Some(name) = input.next_key::<String>()? {
      match name.as_str() {
        "crs" | "covers" => {
          input.next_value::<IgnoredAny>()?;
        }
        "units" => {
          let Unique(Value::Object(fields)) = input.next_value()? else {
            return Err(A::Error::custom("bad units"));
          };
          known.units = fields;
        }
        _ => input.next_value_seed(Ids(&mut ids))?,
      }
    }
    // Sorted by hash, equal ids are neighbours. Unlike a set of a million ids
    // this never jumps through the text, which may be on a disk.
    ids.sort_unstable_by_key(|(hash, _)| *hash);
    for same in ids.chunk_by(|a, b| a.0 == b.0).filter(|same| same.len() > 1) {
      let mut seen = HashSet::new();
      let again = same.iter().map(|(_, id)| id).filter(|id| !seen.insert(*id));
      known.repeated.extend(again.cloned());
    }
    Ok(known)
  }
}

struct Ids<'a, 'de>(&'a mut Vec<(u64, Cow<'de, str>)>);

impl<'de> DeserializeSeed<'de> for Ids<'_, 'de> {
  type Value = ();

  fn deserialize<D: Deserializer<'de>>(self, input: D) -> Result<(), D::Error> {
    input.deserialize_seq(self)
  }
}

impl<'de> Visitor<'de> for Ids<'_, 'de> {
  type Value = ();

  fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
    f.write_str("an array of rows")
  }

  fn visit_seq<A: SeqAccess<'de>>(self, mut input: A) -> Result<(), A::Error> {
    while let Some(id) = input.next_element_seed(Look { in_row: true })? {
      if let Some(id) = id {
        let mut hash = DefaultHasher::new();
        id.hash(&mut hash);
        self.0.push((hash.finish(), id));
      }
    }
    Ok(())
  }
}

/// The text here, or the text id of the row here. Anything else is `None`,
/// for the reader of rows to explain.
struct Look {
  in_row: bool,
}

impl<'de> DeserializeSeed<'de> for Look {
  type Value = Option<Cow<'de, str>>;

  fn deserialize<D: Deserializer<'de>>(self, input: D) -> Result<Self::Value, D::Error> {
    input.deserialize_any(self)
  }
}

impl<'de> Visitor<'de> for Look {
  type Value = Option<Cow<'de, str>>;

  fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
    f.write_str("one JSON value")
  }

  fn visit_borrowed_str<E>(self, text: &'de str) -> Result<Self::Value, E> {
    Ok((!self.in_row).then_some(Cow::Borrowed(text)))
  }
  fn visit_str<E>(self, text: &str) -> Result<Self::Value, E> {
    Ok((!self.in_row).then(|| Cow::Owned(text.to_owned())))
  }
  fn visit_unit<E>(self) -> Result<Self::Value, E> {
    Ok(None)
  }
  fn visit_bool<E>(self, _: bool) -> Result<Self::Value, E> {
    Ok(None)
  }
  fn visit_i64<E>(self, _: i64) -> Result<Self::Value, E> {
    Ok(None)
  }
  fn visit_u64<E>(self, _: u64) -> Result<Self::Value, E> {
    Ok(None)
  }
  fn visit_f64<E>(self, _: f64) -> Result<Self::Value, E> {
    Ok(None)
  }

  fn visit_seq<A: SeqAccess<'de>>(self, mut input: A) -> Result<Self::Value, A::Error> {
    while input.next_element::<IgnoredAny>()?.is_some() {}
    Ok(None)
  }

  fn visit_map<A: MapAccess<'de>>(self, mut input: A) -> Result<Self::Value, A::Error> {
    let mut id = None;
    while let Some(name) = input.next_key_seed(Self { in_row: false })? {
      if self.in_row && name.as_deref() == Some("id") {
        id = input.next_value_seed(Self { in_row: false })?;
      } else {
        input.next_value::<IgnoredAny>()?;
      }
    }
    Ok(id)
  }
}

#[cfg(test)]
mod tests {
  use super::{BATCH, open, read};
  use crate::map::Map;
  use crate::rows::edit;
  use crate::schema::Schema;

  fn schema() -> Schema {
    Schema::read(&crate::tests::schema().to_string()).unwrap()
  }

  /// The batches and the edit reader keep the same map, or both refuse it.
  fn compare(text: &str) -> Option<Map> {
    let mut whole = crate::tests::open();
    let edited = edit(&mut whole, text);
    let Some(mut map) = open(&schema(), text) else {
      assert!(edited.is_err() || text.contains("removed"), "gave up on {text}");
      return None;
    };
    edited.unwrap_or_else(|why| panic!("{why} in {text}"));
    map.edit = 1;
    map.connect();
    assert_eq!(map.snapshot().unwrap(), whole.snapshot().unwrap(), "{text}");
    let findings = |map: &Map| map.validation("").unwrap().findings;
    assert_eq!(findings(&map), findings(&whole), "{text}");
    // Reasons and reverse lists that a rule meets, by name.
    for id in (0..whole.ids.count()).map(|t| whole.ids.name(t as u32)) {
      let look = |map: &Map| {
        let thing = map.ids.find(id).unwrap();
        let name = |t: &u32| map.ids.name(*t).to_owned();
        let lists = (0..map.schema.properties.len()).map(|p| {
          let list = map.links(thing, p).map(|all| all.iter().map(name).collect::<Vec<_>>());
          (list, map.blocked_link(thing, p))
        });
        let omission = map.omission(thing).map(|row| row.finding.clone());
        (lists.collect::<Vec<_>>(), omission, map.source_row(thing))
      };
      assert_eq!(look(&map), look(&whole), "{id} in {text}");
    }
    Some(map)
  }

  #[test]
  fn damaged_maps_read_the_same_in_batches() {
    let mut state = 7_u64;
    let mut any = |n: usize| {
      // Good enough to choose among a few.
      state = state.wrapping_mul(6_364_136_223_846_793_005).wrapping_add(1);
      (state >> 33) as usize % n
    };
    let (mut kept, mut damaged, mut failed) = (0, 0, 0);
    for _ in 0..300 {
      let faults = [0, 1, 4][any(3)];
      let mut parts = Vec::new();
      for table in ["left", "line", "ring", "thing"] {
        if any(6) == 0 {
          continue;
        }
        let rows: Vec<_> = (0..any(3 * BATCH))
          .map(|i| {
            let mut id = format!("\"{table}{i}\"");
            let x = i * 90;
            let mut plan = match table {
              "left" => format!("[{x},5]"),
              "ring" => format!(r#"{{"shell":[[{x},5],[{},5],[{x},900]]}}"#, x + 900),
              _ => format!("[[{x},5,1],[{},9,{}]]", x + 7, ["2", "null"][any(2)]),
            };
            let mut cells = String::new();
            if table == "thing" {
              cells = format!(
                r#","size":{i},"sort":"x","likes":["thing{}","thing{}"]"#,
                any(4),
                any(3 * BATCH)
              );
            }
            if any(12) < faults {
              match any(20) {
                0 => id = r#""thing1""#.into(),
                1 => id = r#""th\u0069ng1""#.into(),
                2 => id = "17".into(),
                3 => id = r#""""#.into(),
                4 => id = r#""a b""#.into(),
                5 => plan = "[[1,5]]".into(),
                6 => plan = "[[1,5],[1,5]]".into(),
                7 => plan = "[[1,5,1],[9e18,5,1]]".into(),
                8 => plan = "null".into(),
                9 => plan = "[2.5,5]".into(),
                // Evidence on a live row: a height that nobody can read.
                10 | 11 => plan = "[[1,5,1],[7,5,0.5]]".into(),
                12 => cells += r#","width":3"#,
                13 => cells = r#","size":"wide""#.into(),
                14 => cells = r#","sort":"z","likes":["left1"]"#.into(),
                15 => cells = r#","likes":7"#.into(),
                16 => cells = r#","likes":["left1"]"#.into(),
                17 => cells = r#","colour":"red""#.into(),
                18 => cells = r#","likes":["gone",null]"#.into(),
                _ => return ["7", "null", "[[1]]", r#""thing1""#, "{}"][any(5)].into(),
              }
            }
            let plan = if table == "thing" {
              String::new()
            } else {
              format!(r#","plan":{plan}"#)
            };
            format!(r#"{{"id":{id}{plan}{cells}}}"#)
          })
          .collect();
        parts.push(format!(r#""{table}":[{}]"#, rows.join(",")));
      }
      parts.push(r#""crs":"OGC:CRS84""#.into());
      if any(3) == 0 {
        parts.push(
          [
            r#""units":{"thing":{"width":"mm"}}"#,
            r#""units":{"thing":{"width":"ell"}}"#,
            r#""units":{}"#,
          ][any(3)]
          .into(),
        );
      }
      if any(3) == 0 {
        let covers = [r#"{"shell":[[-9,-9],[9999,-9],[9999,9999]]}"#, "null", "3"][any(3)];
        parts.push(format!(r#""covers":{covers}"#));
      }
      for i in (1..parts.len()).rev() {
        parts.swap(i, any(i + 1));
      }
      if let Some(map) = compare(&format!("{{{}}}", parts.join(","))) {
        kept += 1;
        damaged += usize::from(!map.omitted.is_empty());
        let findings = map.validation("").unwrap().findings;
        failed += usize::from(findings.iter().any(|one| one["rule"] == "schema.height"));
      }
    }
    assert!(kept > 200 && damaged > 100 && failed > 10, "{kept} {damaged} {failed}");
  }

  #[test]
  fn a_large_table_of_plain_lines_keeps_its_sound_rows_too() {
    let mut layout = crate::tests::schema();
    layout["kinds"][2]["properties"] = serde_json::json!([]);
    layout["kinds"][3]["properties"] = serde_json::json!([]);
    for one in layout["kinds"].as_array_mut().unwrap() {
      if one["name"].as_str().unwrap().starts_with("has_") {
        let number = one["properties"][0]["number"].as_u64().unwrap() - 7;
        one["properties"][0]["number"] = number.into();
      }
    }
    let schema = Schema::read(&crate::tests::signed(layout).to_string()).unwrap();
    let row = |i: usize| format!(r#"{{"id":"line{i}","plan":[[{i},5,1],[{i},9,2],[{i},900,3],[{i},9000,4]]}}"#);
    let sound = (0..20_000).map(row).collect::<Vec<_>>().join(",");
    for text in [
      format!(r#"{{"crs":"OGC:CRS84","line":[{sound}]}}"#),
      format!(r#"{{"crs":"OGC:CRS84","line":[{sound},{{"id":"short","plan":[]}}]}}"#),
    ] {
      assert!(text.len() >= 1 << 20);
      let (mut before, mut after) = (0, 0);
      let map = crate::rows::open(schema.clone(), &text, || {
        before += 1;
        || after += 1
      });
      let mut whole = Map::new(schema.clone()).unwrap();
      edit(&mut whole, &text).unwrap();
      assert!(map.unwrap().snapshot().unwrap() == whole.snapshot().unwrap());
      assert_eq!((before, after), (1, 1));
    }
  }

  #[test]
  fn a_missing_table_does_not_hide_a_unit_on_a_link() {
    assert!(compare(r#"{"crs":"OGC:CRS84","units":{"thing":{"likes":"kg"}}}"#).is_none());
  }

  #[test]
  fn a_link_to_the_next_batch_and_a_diagnostic_in_it() {
    let mut rows = (0..BATCH)
      .map(|i| format!(r#"{{"id":"x{i}","likes":["last"]}}"#))
      .collect::<Vec<_>>();
    rows.push(r#"{"id":"last","likes":["gone"]}"#.into());
    let text = format!(r#"{{"crs":"OGC:CRS84","thing":[{}]}}"#, rows.join(","));
    let map = compare(&text).unwrap();
    assert_eq!(map.links(map.ids.find("last").unwrap(), 3).unwrap().len(), BATCH);
    // One attempt is enough without a repeated id. Without units it ends early.
    let wide = text.replace(r#""likes":["gone"]"#, r#""width":3"#);
    assert!(read(&schema(), &wide, None).is_none());
    assert_eq!(compare(&wide).unwrap().omitted.len(), 1);
    assert!(read(&schema(), &text, None).is_some());
    let repeated = text.replace("last\",\"likes", "x1\",\"likes");
    assert!(read(&schema(), &repeated, None).is_none());
    assert_eq!(compare(&repeated).unwrap().omitted.len(), 2);
    for bad in [
      text.replace("CRS84", "CRS85"),
      text.replace(r#""x1""#, r#""bad","id":"x1""#),
      text.replace(
        r#""thing":["#,
        r#""units":{"thing":{"width":"mm","width":"in"}},"thing":["#,
      ),
      text + " !",
    ] {
      assert!(compare(&bad).is_none());
    }
  }
}

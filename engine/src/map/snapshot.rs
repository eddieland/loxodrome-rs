//! A judgement reads live rows and evidence about rows that did not fit.
//! Store both by id. Handles, derived columns and spatial indexes stay here.

use std::collections::{BTreeMap, HashSet};

use loxodrome_digest::json::Unique;
use serde::de::{Error, MapAccess, Visitor};
use serde::{Deserialize, Deserializer, Serialize, Serializer};
use serde_json::value::RawValue;
use serde_json::{Map as Row, Value, json};

use super::lines::Failure;
use super::{EMPTY, Holds, Map, NOT_HERE, Omitted, Shape, TEXT_EMPTY, TEXT_UNKNOWN, TableId, Thing, Window};
use crate::schema::Schema;

const BATCH_ROWS: usize = 8192;

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Snapshot<T> {
  #[serde(deserialize_with = "distinct", bound(deserialize = "T: Deserialize<'de>"))]
  rows: BTreeMap<String, T>,
  #[serde(default, deserialize_with = "read_covers")]
  covers: Option<Value>,
  absent: Vec<(u8, usize)>,
  // A rejected row or a later edit can change the original ordinal.
  #[serde(deserialize_with = "distinct")]
  ordinals: BTreeMap<String, usize>,
  sources: Option<Sources>,
  #[serde(deserialize_with = "distinct")]
  table_columns: BTreeMap<String, Vec<String>>,
  omitted: Vec<Omitted>,
  #[serde(deserialize_with = "distinct")]
  failures: BTreeMap<String, Vec<Failure>>,
}

#[derive(Serialize, Deserialize)]
struct Sources(#[serde(deserialize_with = "distinct")] BTreeMap<String, TableId>);

// Keep borrowing raw rows. Decoding the whole snapshot to a JSON tree
// here would defeat the row and cell limits below.
pub(super) fn distinct<'de, D, K, V>(reader: D) -> Result<BTreeMap<K, V>, D::Error>
where
  D: Deserializer<'de>,
  K: Deserialize<'de> + Ord + std::fmt::Debug,
  V: Deserialize<'de>,
{
  struct Names<K, V>(std::marker::PhantomData<(K, V)>);

  impl<'de, K: Deserialize<'de> + Ord + std::fmt::Debug, V: Deserialize<'de>> Visitor<'de> for Names<K, V> {
    type Value = BTreeMap<K, V>;

    fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
      f.write_str("a table of distinct names")
    }

    fn visit_map<M: MapAccess<'de>>(self, mut input: M) -> Result<Self::Value, M::Error> {
      let mut result = BTreeMap::new();
      while let Some(key) = input.next_key()? {
        if result.contains_key(&key) {
          return Err(M::Error::custom(format!("Give {key:?} only once in the kept map")));
        }
        result.insert(key, input.next_value()?);
      }
      Ok(result)
    }
  }

  reader.deserialize_map(Names(std::marker::PhantomData))
}

fn read_covers<'de, D: Deserializer<'de>>(reader: D) -> Result<Option<Value>, D::Error> {
  Ok(Option::<Unique>::deserialize(reader)?.map(|v| v.0))
}

pub(super) fn finding<'de, D: Deserializer<'de>>(reader: D) -> Result<Value, D::Error> {
  Ok(Unique::deserialize(reader)?.0)
}

// Serialize each row directly into the snapshot instead of keeping a
// second map of JSON objects alive alongside the engine columns.
struct LiveRows<'a>(&'a Map, u8);

impl Serialize for LiveRows<'_> {
  fn serialize<S: Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
    let Self(map, kind) = *self;
    serializer.collect_seq(map.things(kind).map(|t| map.saved_row(t)))
  }
}

// Bound the dense columns we will build even for a sparse set of rows.
// Apply the same limits when writing so we never keep an unreadable map.
fn check_size(schema: &Schema, tables: impl Iterator<Item = (u8, usize)>) -> Result<(), String> {
  let (mut rows, mut cells) = (0usize, 0usize);
  for (kind, count) in tables {
    rows = rows.saturating_add(count);
    cells = cells.saturating_add(count.saturating_mul(schema.of(kind).count().max(1)));
    if rows > 2_000_000 || cells > 32_000_000 {
      return Err("Too many rows or cells in the kept map.".into());
    }
  }
  Ok(())
}

fn valid_finding(item: &Value) -> bool {
  item["key"].is_string()
    && item["rule"].as_str().is_some_and(|name| name.starts_with("schema."))
    && item["row"].as_u64().is_some_and(|row| row > 0)
    && item["subjects"]
      .as_array()
      .is_some_and(|ids| ids.iter().all(Value::is_string))
    && item["limit"]["alternatives"].is_array()
    && item.get("sources").is_none()
}

impl Map {
  /// Serialize a whole map as JSON. Keep ids, original row numbers,
  /// rejected rows and coverage. Rebuild handles when loading.
  ///
  /// # Errors
  /// Reject a checked piece, a serialization failure or more than
  /// 2,000,000 live rows or 32,000,000 cells. Count all properties
  /// of each row's kind, including inherited ones, with a minimum of one.
  /// See `enforce_the_same_limits_before_writing_or_rebuilding_columns`
  /// in the [snapshot tests](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/map/snapshot.rs).
  pub fn snapshot(&self) -> Result<String, String> {
    if !self.piece_columns.is_empty() {
      return Err("Keep the source map before cutting it into pieces.".into());
    }
    check_size(
      &self.schema,
      (0..self.tables.len() as u8).map(|k| (k, self.things(k).count())),
    )?;
    let mut rows = BTreeMap::new();
    let mut ordinals = BTreeMap::new();
    let mut absent = Vec::new();
    for (k, table) in self.tables.iter().enumerate().filter(|(_, t)| t.is_told) {
      for p in &self.layout[k].properties {
        if !matches!(p.holds, Holds::Reverse(_))
          && !self.schema.properties[p.number].geometry()
          && !table.columns.get(p.number).is_some_and(Option::is_some)
        {
          absent.push((k as u8, p.number));
        }
      }
      for (i, thing) in self.things(k as u8).enumerate() {
        if let Some(row) = self.source_row(thing)
          && row != i + 1
        {
          ordinals.insert(self.id(thing).to_owned(), row);
        }
      }
      rows.insert(self.layout[k].name.clone(), LiveRows(self, k as u8));
    }
    let sources = (!self.table_ids.is_empty()).then(|| {
      self
        .table_ids
        .iter()
        .enumerate()
        .filter_map(|(t, meta)| {
          let t = t as Thing;
          meta
            .filter(|m| self.kind(t) == m.kind || self.omission(t).is_some())
            .map(|m| (self.id(t).to_owned(), m))
        })
        .collect()
    });
    let mut failures = BTreeMap::new();
    for (&t, items) in &self.lines.failures {
      let mut saved = items.clone();
      // A wrong-kind link hides a live row. Its survey still has a pin.
      if self.kind(t) == NOT_HERE {
        for item in &mut saved {
          if item.finding["at"].is_null() {
            item.finding["at"] = json!(self.diagnostic_pin(t));
          }
        }
      }
      failures.insert(self.id(t).to_owned(), saved);
    }
    serde_json::to_string(&Snapshot {
      rows,
      absent,
      ordinals,
      sources: sources.map(Sources),
      table_columns: self.table_columns.clone(),
      failures,
      covers: self.window.as_ref().map(|w| w.claim.clone()),
      omitted: self.omitted.clone(),
    })
    .map_err(|e| e.to_string())
  }

  fn saved_row(&self, t: Thing) -> Row<String, Value> {
    let kind = &self.layout[self.kind(t) as usize];
    let mut row = Row::new();
    row.insert("id".into(), json!(self.id(t)));
    for p in &kind.properties {
      let n = p.number;
      let property = &self.schema.properties[n];
      let value = match &p.holds {
        _ if property.geometry() && self.null_plan(t) => Value::Null,
        _ if property.geometry() => {
          let Some(line) = self.geometry(t, n) else { continue };
          let mut points = Vec::new();
          for (i, at) in self.range(t).enumerate() {
            let point = self.positions[at].grid();
            let (x, y) = (point.lon_ndeg, point.lat_ndeg);
            points.push(if property.survey() == 0 {
              json!([x, y])
            } else {
              json!([x, y, line.height(i)])
            });
          }
          match kind.shape {
            Shape::Point => points.remove(0),
            Shape::Area => json!({"shell":points}),
            _ => Value::Array(points),
          }
        }
        Holds::Reverse(_) => continue,
        Holds::Links(_) => {
          let Some(ids) = self.recorded_links(t, n) else { continue };
          if property.link == "one" && (property.optional || !ids.is_empty()) {
            ids.first().map_or(Value::Null, |&id| json!(self.id(id)))
          } else {
            ids.iter().map(|&id| json!(self.id(id))).collect()
          }
        }
        Holds::Text(_) => match self.text(t, n) {
          TEXT_UNKNOWN => continue,
          TEXT_EMPTY => Value::Null,
          text => json!(self.texts.name(text)),
        },
        Holds::Number => {
          let value = self.number(t, n);
          if value.is_nan() {
            continue;
          }
          if value == EMPTY {
            Value::Null
          } else {
            match property.holds.as_str() {
              "bool" => json!(value != 0.0),
              "float" => json!(value),
              _ => json!(value as i64),
            }
          }
        }
      };
      row.insert(p.name.clone(), value);
    }
    row
  }

  /// Use the original schema. Rows load in batches of 8,192. Even an
  /// empty table counts as supplied. Resolve ids again before reusing a
  /// saved judgement. The old row handles may now refer to other things.
  ///
  /// The text has no values for a row that was left out, for example for a
  /// link to the wrong kind. Such a map can be judged and kept again, but
  /// [`rows::edit`](crate::rows::edit) and [`Self::add`] refuse it. Edit
  /// the original map instead.
  ///
  /// # Errors
  /// Invalid JSON, rows, coverage, references or schema. The row and cell
  /// limits of [`Self::snapshot`] also apply on input.
  pub fn from_snapshot(schema: Schema, text: &str) -> Result<Self, String> {
    let saved: Snapshot<Vec<&RawValue>> = serde_json::from_str(text).map_err(|e| format!("Invalid kept map: {e}"))?;
    for (table, columns) in &saved.table_columns {
      let mut seen = HashSet::new();
      for column in columns {
        if !seen.insert(column) {
          return Err(format!("Supply the column {table}.{column} only once."));
        }
      }
    }
    let counts = saved
      .rows
      .iter()
      .map(|(name, rows)| Ok((schema.kind(name)?, rows.len())))
      .collect::<Result<Vec<_>, String>>()?;
    check_size(&schema, counts.into_iter())?;
    let mut map = Self::new(schema)?;
    if let Some(claim) = saved.covers {
      map.window = Some(Window::read(&map, &claim)?);
    }
    for (name, rows) in saved.rows {
      let kind = map.schema.kind(&name)?;
      // Even an empty batch declares a supplied table. Batch-local row
      // numbers give way to the original ordinals below.
      for batch in rows.chunks(BATCH_ROWS).chain(rows.is_empty().then_some(&[][..])) {
        crate::rows::restore(&mut map, kind, batch)?;
        map.source_rows.clear();
      }
    }
    for (k, n) in saved.absent {
      let column = map.tables.get_mut(k as usize).and_then(|t| t.columns.get_mut(n));
      *column.ok_or("Unknown column in the kept map.")? = None;
    }
    for (id, index) in saved.ordinals {
      let t = map.ids.find(&id).ok_or("Unknown row in the kept map.")?;
      if map.kind(t) == NOT_HERE || !(1..=u32::MAX as usize).contains(&index) {
        return Err("Invalid row number in the kept map.".into());
      }
      map.source_rows.insert(t, index - 1);
    }
    for row in &saved.omitted {
      let kind = map
        .layout
        .get(row.kind as usize)
        .ok_or("Unknown rejected table in the kept map.")?;
      if map.missing_table(row.kind).is_some()
        || map.ids.find(&row.id).is_some_and(|t| map.kind(t) != NOT_HERE)
        || !valid_finding(&row.finding)
        || row.source.is_some_and(|source| {
          source.kind != row.kind
            || row.finding["subjects"][0]
              .as_str()
              .is_some_and(|id| source.original(id).is_none())
        })
        || row.links.keys().any(|&n| {
          !kind
            .properties
            .iter()
            .any(|p| p.number == n && matches!(p.holds, Holds::Links(_)))
        })
      {
        return Err("Invalid rejected row in the kept map.".into());
      }
      map.thing(&row.id);
    }
    map.reopened_without = saved.omitted.first().map(|row| row.id.clone());
    map.omitted = saved.omitted;
    map.lines.failures.clear();
    for (id, failures) in saved.failures {
      let t = map.ids.find(&id).ok_or("Unknown row for a kept finding.")?;
      if (map.kind(t) == NOT_HERE && map.omission(t).is_none())
        || failures
          .iter()
          .any(|f| f.property >= map.schema.properties.len() || !valid_finding(&f.finding))
      {
        return Err("Invalid finding in the kept map.".into());
      }
      map.lines.failures.insert(t, failures);
    }
    map.connect();
    map.table_columns = saved.table_columns;
    if let Some(Sources(sources)) = saved.sources {
      let count = map.ids.count();
      map.table_ids.resize(count, None);
      for (id, meta) in sources {
        let t = map.ids.find(&id).ok_or("Unknown table id in the kept map.")?;
        if meta.kind as usize >= map.layout.len() || meta.original(&id).is_none() {
          return Err("Invalid source in the kept map.".into());
        }
        map.table_ids[t as usize] = Some(meta);
      }
    }
    Ok(map)
  }
}

#[cfg(test)]
mod tests {
  use serde_json::{Value, json};

  use super::Map;
  use crate::map::{ABSENT, Batch, TableId};
  use crate::rows::edit;
  use crate::tests::open;

  fn round_trip(map: &Map) -> Map {
    let text = map.snapshot().unwrap();
    let again = Map::from_snapshot((*map.schema).clone(), &text).unwrap();
    assert_eq!(again.snapshot().unwrap(), text);
    assert_eq!(
      again.validation("").unwrap().findings,
      map.validation("").unwrap().findings
    );
    for p in &map.schema.properties {
      assert_eq!(again.has_column(p.number), map.has_column(p.number));
    }
    again
  }

  /// What a caller can see of a map.
  fn seen(map: &Map) -> (String, Vec<Value>) {
    (map.snapshot().unwrap(), map.validation("").unwrap().findings)
  }

  fn reopen(rows: &str) -> (Map, Map) {
    let mut map = open();
    edit(&mut map, rows).unwrap();
    let again = round_trip(&map);
    (map, again)
  }

  #[test]
  fn an_edit_cannot_clean_a_reopened_map_that_left_out_a_row() {
    // A post cannot be liked. The row without an id, the unknown sort and
    // the flat line are left out for reasons of their own.
    for (rows, first) in [
      (
        r#"{"crs":"OGC:CRS84","thing":[{"id":"A","size":3,"likes":["P"]}],"left":[{"id":"P","plan":[0,0]}]}"#,
        "A",
      ),
      (
        r#"{"crs":"OGC:CRS84","thing":[{"size":3},{"id":"A","sort":"z"}]}"#,
        "thing row 1",
      ),
      (
        r#"{"crs":"OGC:CRS84","thing":[],"line":[{"id":"L","plan":[[0,0,null],[0,0,null]]}]}"#,
        "L",
      ),
    ] {
      let (_, mut again) = reopen(rows);
      let before = seen(&again);
      assert!(!before.1.is_empty());
      let why = format!(
        "Cannot edit this reopened map. It left out {first:?} and has no values for it. Open the original map and edit that."
      );
      for change in [
        r#"{"crs":"OGC:CRS84"}"#,
        r#"{"crs":"OGC:CRS84","right":[{"id":"far","plan":[9000,9000]}]}"#,
        r#"{"crs":"OGC:CRS84","thing":[{"id":"A","size":3}]}"#,
        r#"{"crs":"OGC:CRS84","removed":["A","P","L"]}"#,
        r#"{"crs":"OGC:CRS84","thing":null}"#,
        r#"{"crs":"OGC:CRS84","covers":null}"#,
      ] {
        assert_eq!(edit(&mut again, change).unwrap_err(), why, "{change}");
        assert_eq!(seen(&again), before, "{change}");
      }
      let typed = Batch {
        kind: 2,
        ids: vec!["far"],
        starts: vec![0, 0],
        ..Batch::default()
      };
      assert_eq!(again.add(&typed).unwrap_err(), why);
      assert_eq!(seen(&again), before);

      // Hosts edit the selected map of a session.
      let mut session = crate::session::Session::default();
      session.hold_map(again);
      assert_eq!(session.edit(r#"{"crs":"OGC:CRS84"}"#).unwrap_err(), why);
      assert!(session.load_tables(&[typed]).is_err());
      assert_eq!(seen(session.map().unwrap()), before);
    }
  }

  #[test]
  fn removing_from_a_reopened_map_revives_no_row() {
    let (mut map, mut again) = reopen(
      r#"{"crs":"OGC:CRS84","thing":[{"id":"A","size":3,"likes":["P"]},{"id":"B"}],"left":[{"id":"P","plan":[0,0]}]}"#,
    );
    for id in ["A", "B", "P"] {
      for one in [&mut map, &mut again] {
        one.remove(&[id]);
        one.connect();
      }
      assert_eq!(seen(&again), seen(&map));
      let findings = seen(&again).1;
      assert!(findings.iter().any(|f| f["key"] == "schema.wrong_link_kind/A@likes"));
    }
  }

  #[test]
  fn a_reopened_map_with_all_its_rows_takes_the_same_edits() {
    let (mut map, mut again) = reopen(
      r#"{"crs":"OGC:CRS84","thing":[{"id":"A","size":3,"likes":["B"]},{"id":"B","likes":[]}],"left":[{"id":"P","plan":[0,0]}]}"#,
    );
    // The edit hides A for a while. Its values are still in the map.
    for (change, findings) in [
      (r#"{"crs":"OGC:CRS84","removed":["B"]}"#, 1),
      (r#"{"crs":"OGC:CRS84","right":[{"id":"B","plan":[1000,0]}]}"#, 1),
      (r#"{"crs":"OGC:CRS84","left":null}"#, 1),
      (r#"{"crs":"OGC:CRS84","thing":[{"id":"B","likes":["A"]}]}"#, 0),
    ] {
      edit(&mut map, change).unwrap();
      edit(&mut again, change).unwrap();
      assert_eq!(seen(&again), seen(&map), "{change}");
      assert_eq!(seen(&again).1.len(), findings, "{change}");
    }
    let a = again.ids.find("A").unwrap();
    assert!((again.number(a, 0) - 3.0).abs() < f64::EPSILON);
  }

  #[test]
  fn a_null_plan_stays_known_across_edits_and_snapshots() {
    let mut layout = crate::tests::schema();
    layout["kinds"][6]["properties"][0]["required"] = json!(false);
    let schema = crate::schema::Schema::read(&crate::tests::signed(layout).to_string()).unwrap();
    let mut map = Map::new(schema).unwrap();
    for (a, b) in [("A", "B"), ("B", "A")] {
      let rows = json!({"crs":"OGC:CRS84","line":[{"id":a},{"id":b,"plan":null}]});
      edit(&mut map, &rows.to_string()).unwrap();
      let saved = round_trip(&map);
      assert!(saved.null_plan(saved.ids.find(b).unwrap()));
      assert_eq!(saved.tree().unknown[&0], saved.ids.find("A").unwrap());
      assert!(!saved.null_plan(saved.ids.find(a).unwrap()));
    }
  }

  #[test]
  fn a_kept_omission_needs_a_usable_grid_too() {
    let mut map = open();
    edit(
      &mut map,
      r#"{"crs":"OGC:CRS84","left":[{"id":"A","plan":[0,0],"use":42}]}"#,
    )
    .unwrap();
    let mut saved: Value = serde_json::from_str(&map.snapshot().unwrap()).unwrap();
    saved["omitted"][0]["plan"][0][1] = json!(i64::MIN);
    assert!(
      Map::from_snapshot((*map.schema).clone(), &saved.to_string())
        .unwrap_err()
        .contains("latitude")
    );
    round_trip(&map);
  }

  #[test]
  fn a_kept_table_must_have_one_definition() {
    let mut map = open();
    edit(&mut map, r#"{"crs":"OGC:CRS84","thing":[{"id":"A"}]}"#).unwrap();
    let saved = map.snapshot().unwrap();
    for repeated in [
      saved.replacen(r#""rows":{"#, r#""rows":{"thing":[],"#, 1),
      saved.replacen(r#""id":"A""#, r#""id":"B","id":"A""#, 1),
      saved.replace(r#""ordinals":{}"#, r#""ordinals":{"A":4,"A":2}"#),
      saved.replace(r#""table_columns":{}"#, r#""table_columns":{"thing":["size","size"]}"#),
    ] {
      let why = Map::from_snapshot((*map.schema).clone(), &repeated).unwrap_err();
      assert!(why.contains("once"), "{why}");
    }
    round_trip(&map);
  }

  #[test]
  fn a_row_hidden_for_a_wrong_link_keeps_its_first_missing_target() {
    let found = |rows: Value| {
      let mut map = open();
      edit(&mut map, &rows.to_string()).unwrap();
      round_trip(&map).validation("").unwrap().findings
    };
    let gate = json!({"id":"gate","plan":[7,8]});
    let bench = json!({"id":"bench","likes":["gone","bench","gate","lost","gone"]});
    let all = found(json!({"crs":"OGC:CRS84","left":[gate],"thing":[null,bench]}));
    let missing = all.iter().find(|f| f["rule"] == "schema.missing_target").unwrap();
    assert_eq!(missing["key"], "schema.missing_target/bench@likes");
    assert_eq!(missing["found"]["id"], "gone");
    assert_eq!((&missing["row"], &missing["severity"]), (&json!(2), &json!("error")));
    assert!(all.iter().any(|f| f["key"] == "schema.wrong_link_kind/bench@likes"));
    // Neither a repeated wrong target nor an unsurveyed area is a missing one.
    for covers in [Value::Null, json!({"shell":[[-9,-9],[9,-9],[9,9],[-9,9]]})] {
      let likes = if covers.is_null() {
        json!(["gate", "gate"])
      } else {
        bench["likes"].clone()
      };
      let rows = json!({"crs":"OGC:CRS84","covers":covers,"left":[gate],"thing":[{"id":"bench","likes":likes}]});
      assert!(found(rows).iter().all(|f| f["rule"] != "schema.missing_target"));
    }
  }

  #[test]
  fn keep_row_numbers_and_check_ids_across_batches() {
    let mut map = open();
    let mut rows: Vec<_> = (0..super::BATCH_ROWS).map(|i| json!({"id":format!("P{i}")})).collect();
    rows[0]["likes"] = json!(["Last", "Last"]);
    rows.push(Value::Null);
    rows.push(json!({"id":"Last","likes":["P0"]}));
    rows.push(json!({"id":"End","likes":["Missing"]}));
    edit(&mut map, &json!({"crs":"OGC:CRS84","thing":rows,"left":[]}).to_string()).unwrap();
    let again = round_trip(&map);
    let mut saved: Value = serde_json::from_str(&again.snapshot().unwrap()).unwrap();
    assert_eq!(saved["ordinals"]["Last"], super::BATCH_ROWS + 2);
    saved["rows"]["thing"][super::BATCH_ROWS]["id"] = json!("P0");
    assert!(
      Map::from_snapshot((*map.schema).clone(), &saved.to_string())
        .err()
        .unwrap()
        .contains("Repeated live id")
    );
  }

  #[test]
  fn enforce_the_same_limits_before_writing_or_rebuilding_columns() {
    let map = open();
    assert!(super::check_size(&map.schema, [(0, 2_000_000)].into_iter()).is_ok());
    assert!(super::check_size(&map.schema, [(0, 2_000_000), (1, 1)].into_iter()).is_err());
    assert!(super::check_size(&map.schema, [(2, usize::MAX)].into_iter()).is_err());
  }

  #[test]
  fn refuse_invalid_evidence_and_fractional_base_units() {
    let mut map = open();
    let rows = json!({"crs":"OGC:CRS84","units":{"thing":{"width":"in"}},
      "thing":[{"id":"A","width":1.5},null],
      "line":[{"id":"L","plan":[[1,2,55],[401,402,0]]}]});
    edit(&mut map, &rows.to_string()).unwrap();
    let data: Value = serde_json::from_str(&map.snapshot().unwrap()).unwrap();
    let mut decimal = data.clone();
    decimal["rows"]["thing"][0]["width"] = json!(38100.0);
    decimal["rows"]["line"][0]["plan"][0] = json!([1.0, 2.0, 55000.0]);
    let again = Map::from_snapshot((*map.schema).clone(), &decimal.to_string()).unwrap();
    assert_eq!(again.snapshot().unwrap(), map.snapshot().unwrap());
    for (path, value) in [
      ("/rows/thing/0/width", json!(0.5)),
      ("/rows/line/0/plan/0/2", json!(0.5)),
      ("/omitted/0/finding/subjects", json!(true)),
      ("/sources", json!({"A":{"kind":2,"prefix_bytes":0,"integer":true}})),
    ] {
      let mut bad = data.clone();
      *bad.pointer_mut(path).unwrap() = value;
      assert!(
        Map::from_snapshot((*map.schema).clone(), &bad.to_string()).is_err(),
        "{path}"
      );
    }
  }

  #[test]
  fn evidence_and_sources_survive_an_edit() {
    let mut map = open();
    let rows = json!({
      "crs":"OGC:CRS84", "units":{"thing":{"width":"in"}},
      "covers":{"shell":[[-200000,-200000],[200000,-200000],[200000,200000],[-200000,200000]],
        "kinds":{"thing":"world"},"incoming_m":{"thing.likes":1.125}},
      "thing":[{"id":"D","likes":["A"]},{"id":"D"},{"id":"A","sort":null,"size":0.25,"width":1.5,
        "likes":["B","B","C"]},{"id":"B","size":null,"likes":[]},{"id":"E","likes":["L"]}],
      "line":[{"id":"L","plan":[[1,2,55],[401,402,"invalid"]]},null],
      "left":[], "ring":[{"id":"R","plan":{"shell":[[0,0],[5000,0],[0,5000]]}}]
    });
    edit(&mut map, &rows.to_string()).unwrap();
    map.remember_rejected(2, 0, &[false, false, false, false, false]);
    let again = round_trip(&map);
    let data: Value = serde_json::from_str(&again.snapshot().unwrap()).unwrap();
    let a = &data["rows"]["thing"][0];
    assert_eq!(a["likes"], json!(["B", "B", "C"]));
    assert_eq!(a["width"], 38100);
    assert_eq!(a.get("sort"), Some(&Value::Null));
    assert_eq!(data["rows"]["thing"][1].get("sort"), None);
    assert_eq!(data["rows"]["line"][0]["plan"][0][2], 55000);
    assert_eq!(data["rows"]["left"], json!([]));
    assert!(data["rows"].get("right").is_none());
    assert_eq!(data["covers"], rows["covers"]);
    assert_eq!(again.rejected_sources().count(), 3);
    edit(
      &mut map,
      r#"{"crs":"OGC:CRS84","thing":[{"id":"A","likes":["missing"]}],"left":null}"#,
    )
    .unwrap();
    round_trip(&map);
  }

  #[test]
  fn keep_the_actual_column_and_survey_even_when_the_declared_unit_differs() {
    let mut map = open();
    let mut batch = Batch {
      ids: vec!["L:7000000000000000000000000"],
      starts: vec![0, 3],
      lat_ndeg: vec![0, 1, 0],
      lon_ndeg: vec![120000000001, 120000000002, 120000000003],
      ..Batch::default()
    };
    batch.survey.heights = vec![0, ABSENT, -1234567];
    map.add(&batch).unwrap();
    map.table_ids.push(Some(TableId {
      kind: 0,
      prefix_bytes: 2,
      integer: true,
    }));
    map
      .add(&Batch {
        kind: 2,
        ids: vec!["T"],
        starts: vec![0, 0],
        ..Batch::default()
      })
      .unwrap();
    map.connect();
    let restored = round_trip(&map);
    assert_eq!(restored.height_um(0, 0), Some(0));
    assert_eq!(restored.height_um(0, 1), None);
    assert_eq!(restored.height_um(0, 2), Some(-1234567));
    assert_eq!(restored.position(0, 0).unwrap().lon_ndeg, 120000000001);
    assert!(restored.table_ids[0].unwrap().integer);
    assert!(!restored.has_column(0));
  }
}

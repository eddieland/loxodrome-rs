//! A judgement reads live rows and evidence about rows that did not fit.
//! Store both by id. Handles, derived columns and spatial indexes stay here.

use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};
use serde_json::{Map as Row, Value, json};

use super::lines::Failure;
use super::{EMPTY, Holds, Map, NOT_HERE, Omitted, Shape, TEXT_EMPTY, TEXT_UNKNOWN, TableId, Thing, Window};
use crate::schema::Schema;

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Snapshot {
  rows: BTreeMap<String, Vec<Row<String, Value>>>,
  covers: Option<Value>,
  absent: Vec<(u8, usize)>,
  // A rejected row or a later edit can change the original ordinal.
  ordinals: BTreeMap<String, usize>,
  sources: Option<BTreeMap<String, TableId>>,
  table_columns: BTreeMap<String, Vec<String>>,
  omitted: Vec<Omitted>,
  failures: BTreeMap<String, Vec<Failure>>,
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

fn valid_source(id: &str, source: TableId) -> bool {
  let Some(value) = id.get(usize::from(source.prefix_bytes)..) else {
    return false;
  };
  let digits = value.strip_prefix('-').unwrap_or(value);
  !source.integer || (!digits.is_empty() && digits.bytes().all(|b| b.is_ascii_digit()))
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
  /// The complete input to a whole-map judgement, in engine units.
  ///
  /// # Errors
  /// Refuses partial evidence from a checked piece or a serialization error.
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
      let mut live = Vec::new();
      for thing in self.things(k as u8) {
        let index = self
          .source_rows
          .get(&thing)
          .copied()
          .unwrap_or(self.rows[thing as usize] as usize);
        if index != live.len() {
          ordinals.insert(self.id(thing).to_owned(), index + 1);
        }
        live.push(self.saved_row(thing));
      }
      rows.insert(self.layout[k].name.clone(), live);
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
      if self.kind(t) == NOT_HERE && !self.ecef(t).is_empty() {
        for item in &mut saved {
          if item.finding["at"].is_null() {
            item.finding["at"] = json!(self.position(t, 0));
          }
        }
      }
      failures.insert(self.id(t).to_owned(), saved);
    }
    serde_json::to_string(&Snapshot {
      rows,
      absent,
      ordinals,
      sources,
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
        _ if property.geometry() => {
          let Some(line) = self.geometry(t, n) else { continue };
          let mut points = Vec::new();
          for (i, at) in self.range(t).enumerate() {
            let (x, y) = (self.lon_ndeg[at], self.lat_ndeg[at]);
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

  /// Restore a snapshot with the same schema. Rebuild derived data only
  /// after the survey boundary and evidence for all tables are present.
  ///
  /// # Errors
  /// Invalid rows, coverage, references or schema.
  pub fn from_snapshot(schema: Schema, text: &str) -> Result<Self, String> {
    let saved: Snapshot = serde_json::from_str(text).map_err(|e| format!("Invalid kept map: {e}"))?;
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
    crate::rows::restore(&mut map, saved.rows)?;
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
              .is_some_and(|id| !valid_source(id, source))
        })
        || row.links.keys().any(|&n| {
          !kind
            .properties
            .iter()
            .any(|p| p.number == n && matches!(p.holds, Holds::Links(_)))
        })
        || row.plan.iter().any(|&[x, y]| {
          !(-180_000_000_000..180_000_000_000).contains(&x) || !(-90_000_000_000..=90_000_000_000).contains(&y)
        })
      {
        return Err("Invalid rejected row in the kept map.".into());
      }
      map.thing(&row.id);
    }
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
    if let Some(sources) = saved.sources {
      map.table_ids.resize(map.ids.count(), None);
      for (id, meta) in sources {
        let t = map.ids.find(&id).ok_or("Unknown table id in the kept map.")?;
        if meta.kind as usize >= map.layout.len() || !valid_source(&id, meta) {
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
    assert_eq!(restored.position(0, 0).lon_ndeg, 120000000001);
    assert!(restored.table_ids[0].unwrap().integer);
    assert!(!restored.has_column(0));
  }
}

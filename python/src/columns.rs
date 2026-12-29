//! The boundary between checked Python columns and the engine's existing Batch.
//! No Arrow ABI, borrowed arrays or Python objects survive the call.

use std::collections::{BTreeMap, HashSet};

use loxodrome_engine::map::{ABSENT, Batch, Cells, Map, TableId, Text};
use pyo3::buffer::PyBuffer;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

#[derive(FromPyObject)]
struct Positions {
  starts: PyBuffer<u32>,
  lat: PyBuffer<i64>,
  lon: PyBuffer<i64>,
  heights: Option<PyBuffer<f64>>,
}

type TextColumn = (usize, Vec<Option<String>>, HashSet<usize>);
type LinkColumn = (usize, Vec<Option<Vec<String>>>);

#[derive(FromPyObject)]
pub(crate) struct Columns {
  number: u8,
  ids: Vec<String>,
  names: BTreeMap<String, String>,
  prefix_bytes: u8,
  integer_ids: Vec<bool>,
  positions: Option<Positions>,
  numbers: Vec<(usize, Vec<f64>)>,
  texts: Vec<TextColumn>,
  links: Vec<LinkColumn>,
}

// Map::add is an upsert. In a whole import a second batch must never
// replace an earlier row or its source metadata.
pub(crate) fn check_names(map: &Map, tables: &[Columns]) -> PyResult<()> {
  let mut seen = HashSet::new();
  let mut ids = HashSet::new();
  for table in tables {
    let name = map.schema.table(table.number);
    if !seen.insert(table.number) {
      return Err(PyValueError::new_err(format!("Supply the {name} table only once.")));
    }
    for (row, id) in table.ids.iter().enumerate() {
      if !ids.insert(id) {
        return Err(PyValueError::new_err(format!(
          "{name} row {} repeats id {id:?}. Give each row a unique id and update links to it.",
          row + 1
        )));
      }
    }
  }
  Ok(())
}

impl Columns {
  pub(crate) fn remember(&self, map: &mut Map) -> Result<(), String> {
    if self.integer_ids.len() != self.ids.len() {
      return Err("one source type per table id".into());
    }
    let fields = map
      .schema
      .of(self.number)
      .filter(|p| p.geometry() || self.names.contains_key(&p.name))
      .map(|p| p.name.clone())
      .collect();
    let table = map.schema.table(self.number).to_owned();
    map.table_columns.insert(table, fields);
    map.remember_rejected(self.number, self.prefix_bytes, &self.integer_ids);
    let count = map.ids.count();
    map.table_ids.resize(count, None);
    for (id, &integer) in self.ids.iter().zip(&self.integer_ids) {
      if let Some(thing) = map.ids.find(id) {
        map.table_ids[thing as usize] = Some(TableId {
          kind: self.number,
          prefix_bytes: self.prefix_bytes,
          integer,
        });
      }
    }
    Ok(())
  }

  pub(crate) fn batch(&mut self, py: Python<'_>) -> PyResult<Batch<'_>> {
    let n = self.ids.len();
    let mut batch = Batch {
      kind: self.number,
      ids: self.ids.iter().map(String::as_str).collect(),
      ..Batch::default()
    };
    if let Some(p) = &self.positions {
      batch.starts = p.starts.to_vec(py)?;
      batch.lat_ndeg = p.lat.to_vec(py)?;
      batch.lon_ndeg = p.lon.to_vec(py)?;
      if let Some(z) = &p.heights {
        // Keep all signed 32-bit millimeters available for measurements.
        batch.survey.heights = z
          .to_vec(py)?
          .into_iter()
          .map(|mm| {
            if mm.is_nan() {
              ABSENT
            } else {
              (mm.round() * 1000.0) as i64
            }
          })
          .collect();
      }
    } else {
      batch.starts = vec![0; n + 1];
    }
    for (number, values) in self.numbers.drain(..) {
      batch.cells.push((number, Cells::Numbers(values)));
    }
    for (number, values, empty) in &self.texts {
      let text = |(row, value)| match value {
        Some(s) => Text::Is(s),
        None if empty.contains(&row) => Text::Empty,
        None => Text::Unknown,
      };
      batch.cells.push((
        *number,
        Cells::Texts(values.iter().map(Option::as_deref).enumerate().map(text).collect()),
      ));
    }
    for (number, rows) in &self.links {
      let mut targets = Vec::new();
      let mut ranges = Vec::with_capacity(n);
      for row in rows {
        ranges.push(row.as_ref().map(|ids| {
          let first = targets.len();
          targets.extend(ids.iter().map(String::as_str));
          (first as u32, ids.len() as u32)
        }));
      }
      if targets.len() > u32::MAX as usize {
        return Err(PyValueError::new_err("too many links"));
      }
      batch.cells.push((*number, Cells::Links(ranges, targets)));
    }
    // The order of the link columns determines the numbers of their targets.
    batch.cells.sort_by_key(|(number, _)| *number);
    Ok(batch)
  }
}

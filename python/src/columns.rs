//! The boundary between checked Python columns and the engine's existing Batch.
//! No Arrow ABI, borrowed arrays or Python objects survive the call.

use std::collections::HashSet;

use loxodrome_engine::map::{Batch, Cells, Map, TableId, Text};
use pyo3::buffer::PyBuffer;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use serde_json::{Value, json};

#[derive(FromPyObject)]
struct Positions {
  starts: PyBuffer<u32>,
  lat: PyBuffer<i64>,
  lon: PyBuffer<i64>,
  heights: Option<PyBuffer<i32>>,
}

type TextColumn = (usize, Vec<Option<String>>, HashSet<usize>);
type LinkColumn = (usize, Vec<Option<Vec<String>>>);

#[derive(FromPyObject)]
pub(crate) struct Columns {
  number: u8,
  ids: Vec<String>,
  prefix_bytes: u8,
  integer_ids: Vec<bool>,
  positions: Option<Positions>,
  numbers: Vec<(usize, Vec<f64>)>,
  texts: Vec<TextColumn>,
  links: Vec<LinkColumn>,
}

impl Columns {
  pub(crate) fn remember(&self, map: &mut Map) -> Result<(), String> {
    if self.integer_ids.len() != self.ids.len() {
      return Err("one source type per table id".into());
    }
    map.table_ids.resize(map.ids.count(), None);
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
        batch.survey.heights = z.to_vec(py)?.into_iter().map(|mm| i64::from(mm) * 1000).collect();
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

/// Resolve each occurrence while the map is open. Added rows can lack a source.
pub(crate) fn sources(map: &Map, said: &mut Value) {
  if map.table_ids.is_empty() {
    return;
  }
  let source = |subject: &Value| -> Option<Value> {
    let id = subject.as_str()?;
    let thing = map.ids.find(id)?;
    let meta = map.table_ids.get(thing as usize)?.as_ref()?;
    if meta.kind != map.kind(thing) {
      return None;
    }
    let original = id.get(usize::from(meta.prefix_bytes)..)?;
    Some(json!({"kind":map.schema.table(meta.kind), "id":original, "integer":meta.integer}))
  };
  for field in ["findings", "gaps"] {
    for item in said[field].as_array_mut().into_iter().flatten() {
      let sources: Vec<_> = item["subjects"].as_array().into_iter().flatten().map(source).collect();
      item["sources"] = json!(sources);
    }
  }
}

//! The boundary between checked Python columns and the engine's existing Batch.
//! No Arrow ABI, borrowed arrays or Python objects survive the call.

use std::collections::{BTreeMap, HashSet};

use loxodrome_engine::map::{ABSENT, Batch, Cells, Map, Survey, TableId, TablePositions, Text};
use loxodrome_engine::schema::Schema;
use pyo3::buffer::PyBuffer;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::pybacked::PyBackedStr;

#[derive(FromPyObject)]
pub(crate) struct Positions {
  starts: PyBuffer<u32>,
  lat: PyBuffer<i64>,
  lon: PyBuffer<i64>,
  heights: Option<PyBuffer<f64>>,
}

type TextColumn = (usize, Vec<Option<String>>, HashSet<usize>);
type LinkColumn = (usize, Vec<Option<Vec<String>>>);

// The table adapter has already checked the CRS and planar edges.
// Raw native columns can arrive without the adapter's source declaration.
#[derive(FromPyObject, PartialEq, Eq)]
struct Source {
  id: String,
  prefix: String,
  geometry: String,
  z: Option<String>,
  nulls: BTreeMap<String, String>,
}

#[derive(FromPyObject)]
pub(crate) struct Columns {
  #[pyo3(default)]
  table: Option<Source>,
  number: u8,
  ids: Vec<PyBackedStr>,
  names: BTreeMap<String, String>,
  #[pyo3(default)]
  units: BTreeMap<String, String>,
  prefix_bytes: u8,
  integer_ids: Vec<bool>,
  positions: Option<Positions>,
  numbers: Vec<(usize, Vec<f64>)>,
  texts: Vec<TextColumn>,
  links: Vec<LinkColumn>,
}

// Check cheap, local shape errors before extracting even the ids of
// the next table. The engine checks the combined input against the layout.
pub(crate) fn extract(input: &Bound<'_, PyAny>, schema: &Schema) -> PyResult<Vec<Columns>> {
  let mut tables = Vec::new();
  for item in input.try_iter()? {
    let table: Columns = item?.extract()?;
    let name = schema.table(table.number);
    if name.is_empty() {
      return Err(PyValueError::new_err("there is no such kind"));
    }
    check_sources(std::slice::from_ref(&table))?;
    let sizes = table
      .numbers
      .iter()
      .map(|(p, v)| (p, v.len()))
      .chain(table.texts.iter().map(|(p, v, _)| (p, v.len())))
      .chain(table.links.iter().map(|(p, v)| (p, v.len())));
    for (&p, size) in sizes {
      if size != table.ids.len() {
        let column = schema.properties.get(p).map_or("?", |field| field.name.as_str());
        return Err(PyValueError::new_err(format!(
          "{name}.{column}: the column differs in length"
        )));
      }
    }
    tables.push(table);
  }
  Ok(tables)
}

pub(crate) fn check_sources(tables: &[Columns]) -> PyResult<()> {
  for table in tables {
    if table.integer_ids.len() != table.ids.len() {
      return Err(PyValueError::new_err("one source type per table id"));
    }
  }
  Ok(())
}

// Name the row as the engine does, across all batches of its table.
pub(crate) fn check_source_ids(schema: &Schema, tables: &[Columns]) -> Result<(), String> {
  let mut rows = BTreeMap::new();
  for table in tables {
    let row = rows.entry(table.number).or_insert(0_usize);
    for (id, &integer) in table.ids.iter().zip(&table.integer_ids) {
      *row += 1;
      // Recovery leaves a blank slot for an unreadable id.
      if id.is_empty() && !integer {
        continue;
      }
      let source = TableId {
        kind: table.number,
        prefix_bytes: table.prefix_bytes,
        integer,
      };
      source
        .check(id)
        .map_err(|why| format!("{} row {row}: {why}", schema.table(table.number)))?;
    }
  }
  Ok(())
}

// Borrow ids and cell values while checking the table headers. Only the
// current table needs a native copy of its coordinate buffers. `blocks` holds
// the most rows to draw at once, for the tables that can be cut.
pub(crate) fn load(
  py: Python<'_>,
  map: Map,
  tables: &mut [Columns],
  blocks: &BTreeMap<usize, usize>,
  mut draw: impl FnMut(usize, Option<std::ops::Range<usize>>) -> Result<Option<Positions>, String>,
) -> Result<Map, String> {
  // Several batches can declare the same table. Its source columns
  // and units must have one meaning before any drawing is read.
  let mut groups = BTreeMap::<u8, Vec<usize>>::new();
  for (i, table) in tables.iter().enumerate() {
    let group = groups.entry(table.number).or_default();
    if let Some(&index) = group.first() {
      let first = &tables[index];
      let name = map.schema.table(table.number);
      if first.names != table.names || first.prefix_bytes != table.prefix_bytes || first.table != table.table {
        return Err(format!(
          "{name}: use the same column names, id prefix, height unit and null policies in every batch."
        ));
      }
      if first.units != table.units {
        return Err(format!("{name}: use the same units in every batch."));
      }
    }
    group.push(i);
  }
  check_source_ids(&map.schema, tables)?;
  let mut buffers = Vec::with_capacity(tables.len());
  let mut headers = Vec::with_capacity(tables.len());
  for table in tables.iter_mut() {
    for name in table.names.keys() {
      if !map.schema.of(table.number).any(|p| p.name == *name) {
        return Err(format!("{} has no column {name}.", map.schema.table(table.number)));
      }
    }
    let (batch, positions) = table.header()?;
    buffers.push((batch.ids.len(), positions));
    headers.push(batch);
  }
  let mut map = map.with_table_chunks(
    headers,
    |index| blocks.get(&index).copied().unwrap_or(usize::MAX),
    |index, rows| {
      let (count, positions) = buffers[index];
      let length = rows.len();
      let current = draw(index, (length != count).then_some(rows))?;
      match current.as_ref().or(positions) {
        None => Ok((vec![0; length + 1], Vec::new(), Vec::new(), Survey::default())),
        Some(p) => p.read(py).map_err(|e| e.to_string()),
      }
    },
  )?;
  for group in groups.values() {
    let first = &tables[group[0]];
    // Raw native batches can distinguish absent columns from unknown ones.
    if first.table.is_some() {
      map.fill_unknown_columns(first.number);
    }
    // Rejected rows are numbered through the whole table. Gather their
    // source types in that order, leaving each batch's ids in place.
    if group.len() == 1 {
      first.remember(&mut map);
    } else {
      let mut types = Vec::new();
      for &i in group {
        tables[i].remember_ids(&mut map);
        types.append(&mut tables[i].integer_ids);
      }
      tables[group[0]].remember_table(&mut map, &types);
    }
  }
  Ok(map)
}

impl Positions {
  fn read(&self, py: Python<'_>) -> PyResult<TablePositions> {
    let mut survey = Survey::default();
    if let Some(z) = &self.heights {
      // Keep all signed 32-bit millimeters available for measurements.
      survey.heights = z
        .to_vec(py)?
        .into_iter()
        .map(|mm| {
          if mm.is_nan() {
            return Ok(ABSENT);
          }
          // A micrometre survey can have a fractional millimetre.
          let um = (mm * 1000.0).round() as i64;
          if um as f64 / 1000.0 != mm || um == ABSENT {
            return Err(PyValueError::new_err("expected a height in whole micrometres"));
          }
          Ok(um)
        })
        .collect::<PyResult<_>>()?;
    }
    Ok((
      self.starts.to_vec(py)?,
      self.lat.to_vec(py)?,
      self.lon.to_vec(py)?,
      survey,
    ))
  }
}

impl Columns {
  pub(crate) fn remember(&self, map: &mut Map) {
    self.remember_table(map, &self.integer_ids);
    self.remember_ids(map);
  }

  fn remember_table(&self, map: &mut Map, integer_ids: &[bool]) {
    let fields = map
      .schema
      .of(self.number)
      .filter(|p| self.names.contains_key(&p.name))
      .map(|p| p.name.clone())
      .collect();
    let table = map.schema.table(self.number).to_owned();
    map.table_columns.insert(table, fields);
    map.remember_rejected(self.number, self.prefix_bytes, integer_ids);
  }

  fn remember_ids(&self, map: &mut Map) {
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
  }

  fn header(&mut self) -> Result<(Batch<'_>, Option<&Positions>), String> {
    let n = self.ids.len();
    let mut batch = Batch {
      kind: self.number,
      ids: self.ids.iter().map(PyBackedStr::as_str).collect(),
      ..Batch::default()
    };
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
        return Err("too many links".into());
      }
      batch.cells.push((*number, Cells::Links(ranges, targets)));
    }
    // The order of the link columns determines the numbers of their targets.
    batch.cells.sort_by_key(|(number, _)| *number);
    Ok((batch, self.positions.as_ref()))
  }
}

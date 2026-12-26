//! What a map holds: things of numbered kinds, their positions, columns and
//! links.

mod lines;
mod omitted;
use std::cell::{OnceCell, RefCell};
use std::collections::{HashMap, HashSet};
use std::sync::Arc;

pub(crate) use lines::ABSENT;
pub use lines::{Line, Survey};
pub(crate) use omitted::{Defect, Defects, Omitted};
use serde::Deserialize;

use crate::frame::{Ecef, chord_m, ecef};
use crate::grid::{GridPosition, MAX_EXTENT_M, NDEG};
use crate::made::{self, Made};
use crate::measure::Projected;
use crate::nearby::Tree;
use crate::schema::Schema;

/// A thing. An id has its number even if the thing is not on the map, so a link
/// that leads nowhere is a number without a kind.
pub type Thing = u32;

/// Kind of a thing that is not on the map.
pub const NOT_HERE: u8 = u8::MAX;
/// A number that the data does not have.
pub const UNKNOWN: f64 = f64::NAN;
/// A number that the data says is empty.
pub const EMPTY: f64 = f64::INFINITY;
/// A text that the data does not have.
pub const TEXT_UNKNOWN: u32 = u32::MAX;
/// A text that the data says is empty.
pub const TEXT_EMPTY: u32 = u32::MAX - 1;
/// Number of links that the data does not have.
const LINKS_UNKNOWN: u32 = u32::MAX;
/// Whole numbers from here on are not kept exactly.
const TOO_LARGE: f64 = 9_007_199_254_740_992.0;
/// Below this, starting threads costs more than it saves.
const MANY: usize = 100_000;

/// How many positions the things of a kind have.
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Shape {
  #[default]
  /// It has no position, such as a maker.
  None,
  Point,
  Line,
  /// A ring. Its first position closes it.
  Area,
}

/// What a property holds.
#[derive(Debug, Clone, PartialEq, Eq)]
pub(crate) enum Holds {
  Number,
  /// A text, and if only some are allowed, which.
  Text(Option<Vec<String>>),
  /// Links to things of these kinds.
  Links(Vec<u8>),
  /// The things that link here with another property.
  Reverse(usize),
}

/// Something that things of a kind have.
#[derive(Debug, Clone)]
pub(crate) struct Property {
  /// Its number in the whole schema. A property that several kinds share has
  /// one number.
  pub number: usize,
  pub name: String,
  pub holds: Holds,
}

/// A sort of thing. Its number is its place among them.
#[derive(Debug, Clone)]
pub(crate) struct Kind {
  pub name: String,
  pub shape: Shape,
  pub properties: Vec<Property>,
}

/// Some links for each thing of one kind.
#[derive(Debug, Default)]
struct Links {
  first: Vec<u32>,
  count: Vec<u32>,
  /// Of all rows. A changed row gets new ones at the end.
  targets: Vec<Thing>,
}

impl Links {
  /// `None` if the data does not say.
  fn of(&self, row: usize) -> Option<&[Thing]> {
    let (first, count) = (*self.first.get(row)? as usize, self.count[row]);
    (count != LINKS_UNKNOWN).then(|| &self.targets[first..first + count as usize])
  }
}

#[derive(Debug)]
enum Column {
  Numbers(Vec<f64>),
  Texts(Vec<u32>),
  Links(Links),
}

/// Columns of one kind, by number of the property.
#[derive(Debug, Default)]
struct Table {
  things: Vec<Thing>,
  /// Rows of this kind came, or a list of them with nothing in it: then what is
  /// not here is not there either, and nobody has to wonder.
  is_told: bool,
  columns: Vec<Option<Column>>,
}

/// Texts or ids, each once.
#[derive(Debug, Default)]
pub struct Names {
  all: Vec<Arc<str>>,
  numbers: HashMap<Arc<str>, u32>,
}

impl Names {
  /// Number of a name. A new one gets the next.
  pub fn number(&mut self, name: &str) -> u32 {
    if let Some(&known) = self.numbers.get(name) {
      return known;
    }
    let number = self.all.len() as u32;
    let name: Arc<str> = name.into();
    self.all.push(Arc::clone(&name));
    self.numbers.insert(name, number);
    number
  }
  /// How many there are.
  pub fn count(&self) -> usize {
    self.all.len()
  }
  /// Number of a name that came before.
  pub fn find(&self, name: &str) -> Option<u32> {
    self.numbers.get(name).copied()
  }
  /// The name with a number, empty if there is none.
  pub fn name(&self, number: u32) -> &str {
    self.get(number).unwrap_or_default()
  }
  pub(crate) fn get(&self, number: u32) -> Option<&str> {
    self.all.get(number as usize).map(AsRef::as_ref)
  }
}

/// Rows of one kind, column by column.
#[derive(Debug, Default)]
pub struct Batch<'a> {
  pub kind: u8,
  pub ids: Vec<&'a str>,
  pub survey: Survey,
  /// Where the positions of each thing begin, and where the last ones end.
  pub starts: Vec<u32>,
  pub lat_ndeg: Vec<i64>,
  pub lon_ndeg: Vec<i64>,
  /// Number of a property, and a cell for each thing.
  pub cells: Vec<(usize, Cells<'a>)>,
}

/// One column.
#[derive(Debug)]
pub enum Cells<'a> {
  /// With [`UNKNOWN`] and [`EMPTY`].
  Numbers(Vec<f64>),
  Texts(Vec<Text<'a>>),
  /// For each thing where its links begin and how many there are, `None` if the
  /// data does not say.
  Links(Vec<Option<(u32, u32)>>, Vec<&'a str>),
}

/// A cell with a text.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Text<'a> {
  Is(&'a str),
  Empty,
  Unknown,
}

/// Everything on one map.
#[derive(Debug, Default)]
pub struct Map {
  pub schema: Arc<Schema>,
  /// Ids of things, on the map or only linked to. The number is the [`Thing`].
  pub ids: Names,
  /// Texts of all columns.
  pub texts: Names,
  /// Source answers to map-wide column queries, for a checked piece.
  pub(crate) piece_columns: Vec<bool>,
  layout: Vec<Kind>,
  /// For each thing its kind, and its row among those of its kind.
  kinds: Vec<u8>,
  rows: Vec<u32>,
  /// Only when a skipped row or an edit made the source and storage rows
  /// differ.
  source_rows: HashMap<Thing, usize>,
  /// For each thing where its positions are, and how many.
  first: Vec<u32>,
  count: Vec<u32>,

  lat_ndeg: Vec<i64>,
  lon_ndeg: Vec<i64>,

  lines: lines::Lines,
  ecef: Vec<Ecef>,
  tables: Vec<Table>,
  /// Enough information to withhold a verdict wherever a row is missing.
  pub(crate) omitted: Vec<Omitted>,
  /// Where everything lies, once somebody asks.
  tree: OnceCell<Tree>,
  /// The last long line searched for a nearest place.
  pub(crate) projected: RefCell<Option<Projected>>,
  /// Lines that are not on it.
  pub(crate) made: Made,
}

impl Map {
  /// A map with nothing on it.
  ///
  /// # Errors
  /// Says what in the schema leads nowhere.
  pub fn new(schema: Schema) -> Result<Self, String> {
    let layout = schema.columns()?;
    Ok(Self {
      tables: layout.iter().map(|_| Table::default()).collect(),
      layout,
      schema: Arc::new(schema),
      ..Self::default()
    })
  }

  /// A successfully opened map has no fatal diagnostics.
  pub fn problems(&self) -> Vec<&serde_json::Value> {
    Vec::new()
  }

  /// Where everything lies. The first call after a change makes it.
  pub fn tree(&self) -> &Tree {
    self.tree.get_or_init(|| Tree::new(self))
  }

  /// Kind of a thing, [`NOT_HERE`] if it is not on the map.
  pub fn kind(&self, thing: Thing) -> u8 {
    self.kinds.get(thing as usize).copied().unwrap_or(NOT_HERE)
  }

  /// Whether its last position is joined to the first.
  pub fn is_area(&self, thing: Thing) -> bool {
    let kind = self.layout.get(usize::from(self.kind(thing)));
    kind.is_some_and(|kind| kind.shape == Shape::Area)
  }

  /// Everything of one kind, in the order in which it came.
  pub fn things(&self, kind: u8) -> impl Iterator<Item = Thing> + '_ {
    let table = self.tables.get(usize::from(kind));
    let all = table.map_or(&[][..], |table| &table.things[..]);
    // Something that left and came back has a new row, and the old one stays.
    let there =
      move |&(row, thing): &(usize, Thing)| self.kind(thing) == kind && self.rows[thing as usize] as usize == row;
    all.iter().copied().enumerate().filter(there).map(|(_, thing)| thing)
  }

  fn range(&self, thing: Thing) -> std::ops::Range<usize> {
    let at = thing as usize;
    let first = self.first.get(at).map_or(0, |&first| first as usize);
    first..first + self.count.get(at).map_or(0, |&count| count as usize)
  }

  /// Positions of a thing in space, in meters. None if it is not on the map.
  pub fn ecef(&self, thing: Thing) -> &[Ecef] {
    if thing >= made::FIRST {
      return self.made.get(thing).map_or(&[], |line| &line.ecef);
    }
    &self.ecef[self.range(thing)]
  }

  /// One position of a thing.
  ///
  /// # Panics
  /// If it does not have so many: see [`Map::ecef`].
  pub fn position(&self, thing: Thing, index: usize) -> GridPosition {
    if let Some(line) = self.made.get(thing) {
      return line.positions[index];
    }
    let at = self.range(thing).start + index;
    GridPosition {
      lat_ndeg: self.lat_ndeg[at],
      lon_ndeg: self.lon_ndeg[at],
    }
  }

  /// Survey reading at this vertex, if available, in whole micrometers.
  pub fn height_um(&self, thing: Thing, index: usize) -> Option<i64> {
    if let Some(line) = self.made.get(thing) {
      return line.height_um(index);
    }
    let property = self.geometry_property(thing)?;
    self.geometry(thing, property)?.height(index)
  }

  fn column(&self, thing: Thing, property: usize) -> Option<(&Column, usize)> {
    let table = self.tables.get(usize::from(self.kind(thing)))?;
    let column = table.columns.get(property)?.as_ref()?;
    Some((column, self.rows[thing as usize] as usize))
  }

  /// How many links lead to things that are not on the map, and the first of
  /// them: the property, whose it is, and where it leads. On a part of a map
  /// that is as it should be; on a whole one an id is mistyped, and the thing
  /// at the other end does not know of it.
  pub fn lost_links(&self) -> (usize, Option<(String, &str, &str)>) {
    let (mut count, mut first) = (0, None);
    for (number, kind) in (0..).zip(&self.layout) {
      for property in kind
        .properties
        .iter()
        .filter(|one| matches!(one.holds, Holds::Links(_)))
      {
        for thing in self.things(number) {
          let to = self.links(thing, property.number).unwrap_or_default();
          for &to in to.iter().filter(|&&to| self.kind(to) == NOT_HERE) {
            count += 1;
            first.get_or_insert_with(|| {
              let column = format!("{}.{}", kind.name, property.name);
              (column, self.ids.name(thing), self.ids.name(to))
            });
          }
        }
      }
    }
    // Dangling links hide their source. The diagnostic for `try` still
    // counts them, without putting those rows back in a live table.
    for o in &self.omitted {
      let kind = &self.layout[o.kind as usize];
      for (number, targets) in &o.links {
        for target in targets {
          if o.missing.contains(target) && self.ids.find(target).is_some_and(|t| self.kind(t) == NOT_HERE) {
            count += 1;
            first.get_or_insert_with(|| {
              let column = format!("{}.{}", kind.name, self.schema.properties[*number].name);
              (column, o.id.as_str(), target.as_str())
            });
          }
        }
      }
    }
    (count, first)
  }

  /// Whether something on the map has this column at all.
  pub fn has_column(&self, property: usize) -> bool {
    let mut tables = (0..).zip(&self.tables);
    tables.any(|(kind, table)| {
      table.columns.get(property).is_some_and(Option::is_some) && self.things(kind).next().is_some()
    })
  }

  /// Whether each kind with this property came, even if nothing is left of it.
  /// Then nothing links with it, which is not the same as that nobody knows. Of
  /// a row that was left out and does not say where it leads, nobody does.
  fn is_told_of(&self, property: usize, layout: &[Kind]) -> bool {
    let has = |kind: &Kind| kind.properties.iter().any(|one| one.number == property);
    let mut tables = layout.iter().zip(&self.tables);
    tables.all(|(kind, table)| table.is_told || !has(kind))
  }

  // Counting links reads the whole set, even if the rule never follows
  // one. A reverse list can also be incomplete at a perfectly sound post.
  pub(crate) fn blocked_link(&self, t: Thing, p: usize) -> Option<(&'static str, Thing)> {
    if self.omitted.is_empty() {
      return None;
    }
    if let Some(&missing) = self
      .links(t, p)
      .unwrap_or_default()
      .iter()
      .find(|&&target| self.kind(target) == NOT_HERE)
    {
      return Some(("missing_thing", missing));
    }
    self.unknown_incoming(t, p).map(|from| ("missing_link", from))
  }

  pub(crate) fn unknown_incoming(&self, t: Thing, p: usize) -> Option<Thing> {
    if self.omitted.is_empty() {
      return None;
    }
    let property = self
      .layout
      .get(self.kind(t) as usize)?
      .properties
      .iter()
      .find(|one| one.number == p)?;
    let Holds::Reverse(of) = property.holds else {
      return None;
    };
    let o = self
      .omitted
      .iter()
      .filter(|o| self.schema.of(o.kind).any(|one| one.number == of))
      .filter(|o| !o.links.contains_key(&of) || !o.missing.is_empty())
      .min_by_key(|o| &o.id)?;
    self.ids.find(&o.id)
  }

  pub(crate) fn area_kind(&self, kind: u8) -> bool {
    self.layout.get(kind as usize).is_some_and(|k| k.shape == Shape::Area)
  }

  /// A number, [`UNKNOWN`] or [`EMPTY`].
  pub fn number(&self, thing: Thing, property: usize) -> f64 {
    match self.column(thing, property) {
      Some((Column::Numbers(all), row)) => all[row],
      _ => UNKNOWN,
    }
  }

  /// Number of a text, [`TEXT_UNKNOWN`] or [`TEXT_EMPTY`].
  pub fn text(&self, thing: Thing, property: usize) -> u32 {
    match self.column(thing, property) {
      Some((Column::Texts(all), row)) => all[row],
      _ => TEXT_UNKNOWN,
    }
  }

  /// Things that a property links to. `None` if the data does not say.
  pub fn links(&self, thing: Thing, property: usize) -> Option<&[Thing]> {
    match self.column(thing, property) {
      Some((Column::Links(links), row)) => links.of(row),
      _ => None,
    }
  }

  fn thing(&mut self, id: &str) -> Thing {
    let thing = self.ids.number(id);
    let all = thing as usize + 1;
    if self.kinds.len() < all {
      self.kinds.resize(all, NOT_HERE);
      self.rows.resize(all, 0);
      self.first.resize(all, 0);
      self.count.resize(all, 0);
    }
    thing
  }

  /// Add rows. A row with wrong positions, or without any, is left out and
  /// listed in `problems`. They replace what is there with the same ids. A
  /// row that is left out takes the thing of before off the map, so an edited
  /// map says the same as one that is read anew.
  ///
  /// Returns the things that came, changed or left.
  ///
  /// # Errors
  /// Says which id appears twice, or which columns do not fit together. Then
  /// the map is as it was.
  pub fn add(&mut self, batch: &Batch<'_>) -> Result<Vec<Thing>, String> {
    self.fits(batch)?;
    let mut bad = Defects::new();
    for (p, cells) in &batch.cells {
      if let Cells::Texts(values) = cells
        && let Some(allowed) = &self.schema.properties[*p].choices
      {
        for (i, text) in values.iter().enumerate() {
          if let Text::Is(value) = text
            && !allowed.iter().any(|s| s == value)
          {
            bad.entry(i).or_insert_with(|| {
              Defect::new(
                "invalid_choice",
                &self.schema.properties[*p].name,
                *value,
                format!("one of {}", allowed.join(", ")),
              )
            });
          }
        }
      }
    }
    Ok(self.add_rows(batch, bad))
  }

  // JSON batches have aligned, typed columns by construction. Their ids
  // have already been checked across all tables of the edit.
  pub(crate) fn add_rows(&mut self, batch: &Batch<'_>, mut defects: Defects) -> Vec<Thing> {
    self.tree.take();
    self.projected.take();
    let kind = self.layout[usize::from(batch.kind)].clone();

    let schema = Arc::clone(&self.schema);
    let line = schema.of(batch.kind).find(|p| p.geometry());
    let projected = project(&batch.lat_ndeg, &batch.lon_ndeg);
    self.lat_ndeg.reserve(projected.len());
    self.lon_ndeg.reserve(projected.len());
    self.ecef.reserve(projected.len());
    let mut changed = Vec::with_capacity(batch.ids.len());
    // Where each row went, `None` if it was left out.
    let mut placed: Vec<Option<usize>> = Vec::with_capacity(batch.ids.len());
    for (row, id) in batch.ids.iter().enumerate() {
      let range = batch.starts[row] as usize..batch.starts[row + 1] as usize;
      let shape = (&batch.lat_ndeg[range.clone()], &batch.lon_ndeg[range.clone()]);
      let geometry = if let Some(p) = line {
        if range.is_empty() && !p.required {
          Ok(())
        } else if kind.shape == Shape::Line
          && !shape
            .0
            .iter()
            .zip(shape.1)
            .any(|(&y, &x)| (y, x) != (shape.0[0], shape.1[0]))
        {
          Err("a line needs two distinct positions".to_string())
        } else {
          check_shape(kind.shape, shape, &projected[range.clone()])
        }
      } else {
        check_shape(kind.shape, shape, &projected[range.clone()])
      };
      let located = geometry.is_ok();
      let defect = defects
        .remove(&row)
        .or_else(|| {
          geometry.err().map(|why| {
            if let Some(p) = line {
              let points: Vec<_> = shape.1.iter().zip(shape.0).map(|(x, y)| [x, y]).collect();
              return Defect::new("geometry", &p.name, serde_json::json!(points), why);
            }
            let points: Vec<_> = shape.0.iter().zip(shape.1).map(|(lat, lon)| [lat, lon]).collect();
            Defect::new("invalid_position", "at", serde_json::json!(points), why)
          })
        })
        .or_else(|| check_id(id).err().map(|why| Defect::new("invalid_id", "id", *id, why)));
      if let Some(defect) = defect {
        let omission = Omitted::from_batch(batch, row, located, defect, &kind);
        let thing = self.thing(&omission.id);
        self.omitted.push(omission);
        self.take_away(thing);
        placed.push(None);
        changed.push(thing);
        continue;
      }
      let thing = self.thing(id);
      {
        self.lines.failures.remove(&thing);
        if let Some(failures) = batch.survey.failures.get(&row) {
          self.lines.failures.insert(thing, failures.clone());
        }
        if let Some(p) = line {
          let heights = batch.survey.heights.get(range.clone()).unwrap_or_default();
          self.lines.store(thing, p, &projected[range.clone()], heights);
        }
      }
      let at = thing as usize;
      let table = &mut self.tables[usize::from(batch.kind)];
      if self.kinds[at] != batch.kind {
        self.rows[at] = table.things.len() as u32;
        table.things.push(thing);
        self.kinds[at] = batch.kind;
      }
      if self.rows[at] as usize != row {
        self.source_rows.insert(thing, row);
      } else if !self.source_rows.is_empty() {
        self.source_rows.remove(&thing);
      }
      self.first[at] = self.lat_ndeg.len() as u32;
      self.count[at] = range.len() as u32;

      self.lat_ndeg.extend_from_slice(shape.0);
      self.lon_ndeg.extend_from_slice(shape.1);
      self.ecef.extend_from_slice(&projected[range.clone()]);
      placed.push(Some(self.rows[at] as usize));
      changed.push(thing);
    }
    self.tables[usize::from(batch.kind)].is_told = true;
    for (property, cells) in &batch.cells {
      self.add_cells(batch, *property, cells, &placed);
    }
    // What a changed row does not say any more is not known.
    let given: HashSet<usize> = batch.cells.iter().map(|cells| cells.0).collect();
    let table = &mut self.tables[usize::from(batch.kind)];
    for (property, column) in table.columns.iter_mut().enumerate() {
      let Some(column) = column.as_mut().filter(|_| !given.contains(&property)) else {
        continue;
      };
      column.reach(table.things.len());
      for &row in placed.iter().flatten() {
        column.forget(row);
      }
    }
    changed
  }

  /// Whether everything in a batch fits together and to the layout.
  ///
  /// # Errors
  /// As [`Map::add`], which takes a batch exactly if this is well.
  pub fn fits(&self, batch: &Batch<'_>) -> Result<(), String> {
    let kind = self.layout.get(usize::from(batch.kind));
    let kind = kind.ok_or("there is no such kind")?;
    let count = batch.ids.len();
    let positions = batch.lat_ndeg.len();
    let heights_fit = batch.survey.heights.is_empty() || batch.survey.heights.len() == positions;
    let starts = &batch.starts;
    if starts.len() != count + 1
      || starts[0] != 0
      || !starts.is_sorted()
      || starts[count] as usize != positions
      || batch.lon_ndeg.len() != positions
      || !heights_fit
    {
      return Err(format!("{}: the position columns differ in length", kind.name));
    }
    let mut new = HashSet::with_capacity(count);
    for id in &batch.ids {
      if !new.insert(id) {
        return Err(format!("{}: {id} appears twice", kind.name));
      }
    }
    for (number, cells) in &batch.cells {
      let property = kind.properties.iter().find(|one| one.number == *number);
      let property = property.ok_or_else(|| format!("{} has no property {number}", kind.name))?;
      let name = format!("{}.{}", kind.name, property.name);
      let length = match (cells, &property.holds) {
        (Cells::Numbers(all), Holds::Number) => {
          if let Some(wrong) = all.iter().find(|&&value| value != EMPTY && value.abs() >= TOO_LARGE) {
            return Err(format!("{name}: {wrong} is too large"));
          }
          all.len()
        }
        (Cells::Texts(all), Holds::Text(_)) => all.len(),
        (Cells::Links(all, ids), Holds::Links(_)) => {
          let mut ranges = all.iter().flatten();
          if !ranges.all(|&(first, count)| first as usize + count as usize <= ids.len()) {
            return Err(format!("{name}: there are fewer links than it says"));
          }
          all.len()
        }
        _ => return Err(format!("{name} has cells of another type")),
      };
      if length != count {
        return Err(format!("{name}: the column differs in length"));
      }
    }
    Ok(())
  }

  /// Fill a column that [`Map::fits`] looked at.
  fn add_cells(&mut self, batch: &Batch<'_>, property: usize, cells: &Cells<'_>, placed: &[Option<usize>]) {
    let table = &mut self.tables[usize::from(batch.kind)];
    if table.columns.len() <= property {
      table.columns.resize_with(property + 1, || None);
    }
    let mut column = table.columns[property].take().unwrap_or_else(|| match cells {
      Cells::Numbers(_) => Column::Numbers(Vec::new()),
      Cells::Texts(_) => Column::Texts(Vec::new()),
      Cells::Links(..) => Column::Links(Links::default()),
    });
    column.reach(table.things.len());
    match (&mut column, cells) {
      (Column::Numbers(all), Cells::Numbers(new)) => {
        for (row, &value) in placed.iter().zip(new) {
          if let Some(row) = *row {
            all[row] = value;
          }
        }
      }
      (Column::Texts(all), Cells::Texts(new)) => {
        for (row, value) in placed.iter().zip(new) {
          let Some(row) = *row else { continue };
          all[row] = match value {
            Text::Empty => TEXT_EMPTY,
            Text::Unknown => TEXT_UNKNOWN,
            Text::Is(text) => self.texts.number(text),
          };
        }
      }
      (Column::Links(links), Cells::Links(new, ids)) => {
        for (row, range) in placed.iter().zip(new) {
          let Some(row) = *row else { continue };
          let (first, count) = range.unwrap_or_default();
          let ids = &ids[first as usize..(first + count) as usize];
          links.first[row] = links.targets.len() as u32;
          links.count[row] = range.map_or(LINKS_UNKNOWN, |_| count);
          for id in ids {
            links.targets.push(self.thing(id));
          }
        }
      }
      // `fits` lets through only cells that fit.
      _ => {}
    }
    self.tables[usize::from(batch.kind)].columns[property] = Some(column);
  }

  /// Whether it was there.
  fn take_away(&mut self, thing: Thing) -> bool {
    let at = thing as usize;
    let there = self.kinds[at] != NOT_HERE;
    self.lines.failures.remove(&thing);
    self.kinds[at] = NOT_HERE;
    self.count[at] = 0;

    there
  }

  /// Take things off the map. Links to them stay, and lead nowhere.
  ///
  /// Returns those that were there.
  pub fn remove(&mut self, ids: &[&str]) -> Vec<Thing> {
    self.tree.take();
    self.projected.take();
    let mut gone: Vec<Thing> = ids.iter().filter_map(|id| self.ids.find(id)).collect();
    gone.retain(|&thing| self.take_away(thing));
    gone
  }

  /// Compare links with the kinds that they may lead to, and turn them around
  /// for the properties that are the reverse of another. Call it once
  /// everything is in, and after each change.
  ///
  /// Returns the things whose reverse links changed.
  pub fn connect(&mut self) -> Vec<Thing> {
    self.connect_rows(false)
  }

  pub(crate) fn connect_rows(&mut self, partial: bool) -> Vec<Thing> {
    let mut changed = Vec::new();
    let layout = std::mem::take(&mut self.layout);
    self.check_targets(&layout, partial);
    let omitted = std::mem::take(&mut self.omitted);
    for o in &omitted {
      self.thing(&o.id);
      for id in o.links.values().flatten() {
        self.thing(id);
      }
    }
    self.omitted = omitted;
    for (number, kind) in layout.iter().enumerate() {
      for property in &kind.properties {
        if let Holds::Reverse(of) = property.holds {
          changed.extend(self.turn_around(number as u8, property.number, of, &layout));
        }
      }
    }
    self.layout = layout;
    changed
  }

  fn turn_around(&mut self, kind: u8, property: usize, of: usize, layout: &[Kind]) -> Vec<Thing> {
    let mut pairs: Vec<(Thing, Thing)> = Vec::new();
    for from in 0..self.tables.len() as u8 {
      for thing in self.things(from) {
        for &target in self.links(thing, of).unwrap_or_default() {
          if self.kind(target) == kind {
            pairs.push((target, thing));
          }
        }
      }
    }
    for o in &self.omitted {
      let Some(from) = self.ids.find(&o.id) else { continue };
      for id in o.links.get(&of).into_iter().flatten() {
        if let Some(to) = self.ids.find(id)
          && self.kind(to) == kind
        {
          pairs.push((to, from));
        }
      }
    }
    pairs.sort_unstable_by(|a, b| (a.0, self.ids.name(a.1)).cmp(&(b.0, self.ids.name(b.1))));
    pairs.dedup();
    let known = self.has_column(of) || self.is_told_of(of, layout);
    let rows = self.tables[usize::from(kind)].things.len();
    let mut links = Links {
      first: vec![0; rows],
      count: vec![if known { 0 } else { LINKS_UNKNOWN }; rows],
      targets: pairs.iter().map(|pair| pair.1).collect(),
    };
    for (index, &(target, _)) in pairs.iter().enumerate() {
      let row = self.rows[target as usize] as usize;
      // Without the column of anything on the map, only rows that were left out
      // link here.
      if links.count[row] == 0 || links.count[row] == LINKS_UNKNOWN {
        links.first[row] = index as u32;
        links.count[row] = 0;
      }
      links.count[row] += 1;
    }
    let columns = &mut self.tables[usize::from(kind)].columns;
    if columns.len() <= property {
      columns.resize_with(property + 1, || None);
    }
    let Some(Column::Links(old)) = columns[property].replace(Column::Links(links)) else {
      return Vec::new();
    };
    let differs = |&thing: &Thing| {
      let row = self.rows[thing as usize] as usize;
      row >= old.first.len() || old.of(row) != self.links(thing, property)
    };
    self.things(kind).filter(differs).collect()
  }
}

impl Column {
  /// Make room for so many rows. New ones are not known.
  fn reach(&mut self, rows: usize) {
    match self {
      Self::Numbers(all) if all.len() < rows => all.resize(rows, UNKNOWN),
      Self::Texts(all) if all.len() < rows => all.resize(rows, TEXT_UNKNOWN),
      Self::Links(links) if links.first.len() < rows => {
        links.first.resize(rows, 0);
        links.count.resize(rows, LINKS_UNKNOWN);
      }
      _ => {}
    }
  }
  fn forget(&mut self, row: usize) {
    match self {
      Self::Numbers(all) => all[row] = UNKNOWN,
      Self::Texts(all) => all[row] = TEXT_UNKNOWN,
      Self::Links(links) => links.count[row] = LINKS_UNKNOWN,
    }
  }
}

fn project(lat: &[i64], lon: &[i64]) -> Vec<Ecef> {
  let some =
    |lat: &[i64], lon: &[i64]| -> Vec<Ecef> { lat.iter().zip(lon).map(|(&lat, &lon)| ecef(lat, lon)).collect() };
  if lat.len() < MANY || cfg!(target_arch = "wasm32") {
    return some(lat, lon);
  }
  let cores = std::thread::available_parallelism().map_or(1, std::num::NonZero::get);
  let part = lat.len().div_ceil(cores);
  std::thread::scope(|scope| {
    let parts = lat.chunks(part).zip(lon.chunks(part));
    let running: Vec<_> = parts.map(|(lat, lon)| scope.spawn(move || some(lat, lon))).collect();
    let mut all = Vec::with_capacity(lat.len());
    for (thread, at) in running.into_iter().zip(0..) {
      // A thread can only fail for lack of memory: then do its part here.
      let part_of = at * part..((at + 1) * part).min(lat.len());
      let done = thread.join();
      all.extend(done.unwrap_or_else(|_panic| some(&lat[part_of.clone()], &lon[part_of])));
    }
    all
  })
}

fn check_id(id: &str) -> Result<(), String> {
  let fits = !id.is_empty() && id.len() <= 64 && id.bytes().all(|byte| byte.is_ascii_graphic());
  if fits {
    Ok(())
  } else {
    Err("an id has 1 to 64 letters, digits or signs, and no spaces".into())
  }
}

fn check_shape(shape: Shape, (lat, lon): (&[i64], &[i64]), ecef: &[Ecef]) -> Result<(), String> {
  let (fits, needs) = match shape {
    Shape::None => (lat.is_empty(), "no position"),
    Shape::Point => (lat.len() == 1, "one position"),
    Shape::Line => (lat.len() >= 2, "two positions or more"),
    Shape::Area => (lat.len() >= 3, "three positions or more"),
  };
  if !fits {
    return Err(format!("it has {} positions and needs {needs}", lat.len()));
  }
  for (&lat, &lon) in lat.iter().zip(lon) {
    if !(-90 * NDEG..=90 * NDEG).contains(&lat) {
      return Err(format!("latitude {lat} is outside [-90e9, 90e9]"));
    }
    if !(-180 * NDEG..180 * NDEG).contains(&lon) {
      return Err(format!("longitude {lon} is outside [-180e9, 180e9)"));
    }
    if lat.abs() == 90 * NDEG && lon != 0 {
      return Err("longitude at a pole must be 0".into());
    }
  }
  if ecef.iter().any(|&point| chord_m(ecef[0], point) > MAX_EXTENT_M) {
    return Err(format!("it reaches more than {MAX_EXTENT_M} m from its first position"));
  }
  Ok(())
}

#![doc = "What a map holds: things of numbered kinds, their positions, columns and\nlinks."]

#[cfg(all(test, feature = "flat-maps"))]
mod flat_tests;
mod lines;
mod names;
mod omitted;
mod snapshot;
mod window;
use std::cell::RefCell;
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};
use std::sync::{Arc, OnceLock};

pub use lines::{ABSENT, Line, Survey};
pub use names::Names;
pub(crate) use omitted::{Defect, Defects, Omitted};
use serde::Deserialize;
pub(crate) use window::Window;

use crate::frame::Ecef;
use crate::grid::GridPosition;
use crate::made::{self, Made};
use crate::measure::Projected;
use crate::nearby::Tree;
use crate::pin;
use crate::rows::TOO_LARGE;
use crate::schema::Schema;
use crate::space::Space;

/// Map-local number, stable across edits of an id. A link may allocate it
/// before its row arrives. Check [`Map::kind`] for [`NOT_HERE`].
/// Numbers from [`crate::made::FIRST`] identify temporary lines.
pub type Thing = u32;

/// Kind of a thing that is not on the map.
pub const NOT_HERE: u8 = u8::MAX;
/// Missing numeric evidence. Test with `is_nan()`, never equality.
pub const UNKNOWN: f64 = f64::NAN;
/// Positive infinity encodes known absence, distinct from [`UNKNOWN`].
pub const EMPTY: f64 = f64::INFINITY;
/// Omitted text. There is no entry to look up in the string pool.
pub const TEXT_UNKNOWN: u32 = u32::MAX;
/// Explicit absence. The literal empty string has its own pool index.
pub const TEXT_EMPTY: u32 = u32::MAX - 1;
/// An id mentioned only in links. Even a rejected or removed row has
/// already used its id and cannot identify a second anonymous occurrence.
const NO_ROW: u32 = u32::MAX;
/// Number of links that the data does not have.
const LINKS_UNKNOWN: u32 = u32::MAX;
/// Below this, starting threads costs more than it saves.
const MANY: usize = 100_000;

/// How many positions the things of a kind have.
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Shape {
  #[default]
  /// It has no position, such as a maker.
  None,
  /// One position, with zero plan length.
  Point,
  /// An open path in survey order. Heights are a separate column.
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
  #[doc = "Its number in the whole schema. A property that several kinds share has\none number."]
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
#[derive(Clone, Debug, Default)]
struct Links {
  first: Vec<u32>,
  count: Vec<u32>,
  /// Of all rows. A changed row gets new ones at the end.
  targets: Vec<Thing>,
}

impl Links {
  // Group without sorting. The input visits source tables in layout order,
  // live rows in insertion order and entries in forward list order.
  fn by_target(pairs: &[(Thing, Thing)], rows: &[u32], size: usize, known: bool) -> Self {
    let mut links = Self {
      first: vec![0; size],
      count: vec![if known { 0 } else { LINKS_UNKNOWN }; size],
      targets: vec![0; pairs.len()],
    };
    if known {
      let row = |t: Thing| rows[t as usize] as usize;
      for &(target, _) in pairs {
        links.first[row(target)] += 1;
      }
      let mut next = 0;
      for start in &mut links.first {
        let length = *start;
        *start = next;
        next += length;
      }
      for &(target, source) in pairs {
        let r = row(target);
        links.targets[(links.first[r] + links.count[r]) as usize] = source;
        links.count[r] += 1;
      }
    }
    links
  }

  /// `None` if the data does not say.
  fn of(&self, row: usize) -> Option<&[Thing]> {
    let (first, count) = (*self.first.get(row)? as usize, self.count[row]);
    (count != LINKS_UNKNOWN).then(|| &self.targets[first..first + count as usize])
  }
}

#[derive(Clone, Debug)]
enum Column {
  Numbers(Vec<f64>),
  Texts(Vec<u32>),
  Links(Links),
  Reverse {
    sources: Links,
    entries: Links,
    source_kinds: Vec<u8>,
  },
}

/// Columns of one kind, by number of the property.
#[derive(Clone, Debug, Default)]
struct Table {
  things: Vec<Thing>,
  plans: lines::Plans,
  #[doc = "The host supplied this table, possibly empty. A window can\nfurther limit where that answer is complete."]
  is_told: bool,
  columns: Vec<Option<Column>>,
}

/// Evidence about all possible sources of a reverse link. The first
/// unknown source suffices, even when the worker never sees its row.
#[derive(Clone, Debug, serde::Serialize, Deserialize, PartialEq, Eq)]
pub(crate) enum Incomplete {
  Table(String),
  Incoming(String),
}

pub(crate) type Coverage = BTreeMap<usize, Incomplete>;
/// Vertex offsets, latitudes, longitudes and survey for one table.
/// Coordinates use integer nanodegrees in the order of [`Batch::ids`].
#[cfg(not(target_arch = "wasm32"))]
pub type TablePositions = (Vec<u32>, Vec<i64>, Vec<i64>, Survey);

/// Parallel input columns for one table. Use [`Map::fits`] to check lengths
/// and types before [`Map::add`]. Geometry defects can still reject a row.
#[derive(Debug, Default)]
pub struct Batch<'a> {
  /// Concrete table number from [`Schema::kind`].
  pub kind: u8,
  /// One unique id per row. Reusing an existing id edits that thing.
  pub ids: Vec<&'a str>,
  /// Optional flat height column in micrometres, in vertex order.
  pub survey: Survey,
  #[doc = "Nondecreasing vertex offsets. Start at zero and append the total.\nAn empty batch still needs `[0]`."]
  pub starts: Vec<u32>,
  /// Latitudes in nanodegrees, inclusive from −90° to 90°.
  pub lat_ndeg: Vec<i64>,
  /// East longitudes in nanodegrees in [−180°, 180°). Zero at the poles.
  pub lon_ndeg: Vec<i64>,
  /// Number of a property, and a cell for each thing.
  pub cells: Vec<(usize, Cells<'a>)>,
}

#[cfg(not(target_arch = "wasm32"))]
impl Batch<'_> {
  // Only after checking all column lengths and link ranges. Rows can share
  // targets, and the ranges need not be in order.
  fn chunk(&self, rows: std::ops::Range<usize>) -> Self {
    let mut chunk = Self {
      kind: self.kind,
      ids: self.ids[rows.clone()].to_vec(),
      ..Self::default()
    };
    for (number, column) in &self.cells {
      let cells = match column {
        Cells::Numbers(values) => Cells::Numbers(values[rows.clone()].to_vec()),
        Cells::Texts(values) => Cells::Texts(values[rows.clone()].to_vec()),
        Cells::Links(ranges, ids) => {
          let mut ranges = ranges[rows.clone()].to_vec();
          let mut targets = Vec::new();
          for (first, count) in ranges.iter_mut().flatten() {
            let start = *first as usize;
            *first = targets.len() as u32;
            targets.extend_from_slice(&ids[start..start + *count as usize]);
          }
          Cells::Links(ranges, targets)
        }
      };
      chunk.cells.push((*number, cells));
    }
    chunk
  }
}

/// Values of one non-geometry property in [`Batch::ids`] order.
#[derive(Debug)]
pub enum Cells<'a> {
  /// Engine counts with magnitude below 2⁵³, [`UNKNOWN`] or [`EMPTY`].
  /// Integers, quantities in base units and yes or no cells must be whole.
  /// Give 1 for yes and 0 for no.
  Numbers(Vec<f64>),
  /// One borrowed string or explicit state per row. Interned on insertion.
  Texts(Vec<Text<'a>>),
  #[doc = "For each thing where its links begin and how many there are, `None` if the\ndata does not say."]
  Links(Vec<Option<(u32, u32)>>, Vec<&'a str>),
}
/// Keep the difference between missing evidence and a known absence on import.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Text<'a> {
  /// Literal text. The empty string still gets a number.
  Is(&'a str),
  /// Known absence, stored as [`TEXT_EMPTY`].
  Empty,
  /// No evidence, stored as [`TEXT_UNKNOWN`].
  Unknown,
}
/// Recover a table id without keeping a second copy of its text.
#[derive(Debug, Clone, Copy, Deserialize, serde::Serialize)]
pub struct TableId {
  /// Source table number, retained for report references.
  pub kind: u8,
  /// UTF-8 bytes to skip in the map id to recover the source id.
  pub prefix_bytes: u8,
  /// Restore an integer in the report instead of quoting the suffix.
  pub integer: bool,
}

impl TableId {
  /// The source spelling, if the prefix fits and an integer id has decimal
  /// digits.
  pub fn original(self, id: &str) -> Option<&str> {
    let value = id.get(usize::from(self.prefix_bytes)..)?;
    if self.integer {
      let digits = value.strip_prefix('-').unwrap_or(value);
      if digits.is_empty() || !digits.bytes().all(|b| b.is_ascii_digit()) {
        return None;
      }
    }
    Some(value)
  }

  /// Check that [`Self::original`] can give the source id back.
  ///
  /// # Errors
  /// Says what to mend in an unreadable id, its prefix or its type. Put the
  /// table and the row before it.
  pub fn check(self, id: &str) -> Result<(), String> {
    if self.original(id).is_some() {
      return Ok(());
    }
    check_id(id).map_err(|why| format!("give {why}."))?;
    let prefix = self.prefix_bytes;
    match id.get(usize::from(prefix)..).filter(|rest| !rest.is_empty()) {
      None => Err(format!(
        "{id:?} has nothing after its {prefix}-byte prefix. Check the length of the id prefix."
      )),
      Some(_) if prefix == 0 => Err(format!(
        "{id:?} is marked as an integer and has no prefix. Give a decimal integer or the length of its prefix, or mark the id as text."
      )),
      Some(rest) => Err(format!(
        "{id:?} is marked as an integer, but {rest:?} after its {prefix}-byte prefix is none. Check the length of the id prefix, or mark the id as text."
      )),
    }
  }
}

/// A forward id without a row. Only a complete survey can establish a fault.
#[derive(Clone, Debug, PartialEq)]
enum MissingTarget {
  Table(u8),
  Outside(u8),
  Fault(serde_json::Value),
}
// A checked longitude fits in 39 signed bits and a latitude in 38.
// Store the low five bytes of each. Projection still uses the original i64s.
#[derive(Debug, Clone, Copy)]
struct PackedPosition([[u8; 5]; 2]);

impl PackedPosition {
  fn new(lat: i64, lon: i64) -> Self {
    Self([lat, lon].map(|n| {
      let [a, b, c, d, e, ..] = n.to_le_bytes();
      [a, b, c, d, e]
    }))
  }

  fn grid(self) -> GridPosition {
    let [lat_ndeg, lon_ndeg] = self
      .0
      .map(|[a, b, c, d, e]| i64::from_le_bytes([0, 0, 0, a, b, c, d, e]) >> 24);
    GridPosition { lat_ndeg, lon_ndeg }
  }
}
/// The same columns and tree for every reader. Only the session may
#[doc = "lend them to other threads. Scratch lines and nearest projections\nalways belong to a single reader."]
#[derive(Debug, Default)]
pub struct Map {
  data: Arc<Columns>,
  pub(crate) projected: RefCell<Option<Projected>>,
  pub(crate) made: Made,
  /// Lost rows of a piece that this reader asked for.
  pub(crate) lost_reads: RefCell<BTreeSet<String>>,
}
/// Shared map storage. Row numbers must match the id and kind indices.
#[derive(Clone, Debug, Default)]
pub struct Columns {
  /// Numbering used by all columns. Reopen the map to change it.
  pub schema: Arc<Schema>,
  /// Ids of things, on the map or only linked to. The number is the [`Thing`].
  pub ids: Names,
  /// Indexed by thing for a map imported from tables. Empty for row maps.
  pub table_ids: Vec<Option<TableId>>,
  #[doc = "Supplied fields before the table loader filled omitted columns with\nunknowns."]
  pub table_columns: BTreeMap<String, Vec<String>>,
  /// String pool shared by columns. Its numbers are local to this map.
  pub texts: Names,
  /// Source answers to map-wide column queries, for a checked piece.
  pub(crate) piece_columns: Vec<bool>,
  /// Rows of a piece that got lost on the way. Every copy has to know them.
  pub(crate) delivery: Option<Arc<crate::pieces::Delivery>>,
  pub(crate) incomplete: Coverage,
  pub(crate) window: Option<Window>,
  // What the positions lie on. The schema admits only one so far.
  space: Space,
  layout: Vec<Kind>,
  /// For each thing its kind, and its row among those of its kind.
  kinds: Vec<u8>,
  rows: Vec<u32>,
  #[doc = "Only when a skipped row or an edit made the source and storage rows\ndiffer."]
  source_rows: HashMap<Thing, usize>,
  /// For each thing where its positions are, and how many.
  first: Vec<u32>,
  count: Vec<u32>,

  positions: Vec<PackedPosition>,

  lines: lines::Lines,
  ecef: Vec<Ecef>,
  tables: Vec<Table>,
  /// Enough information to withhold a verdict wherever a row is missing.
  pub(crate) omitted: Vec<Omitted>,
  #[doc = "One diagnosis per forward property with absent targets. Rebuilt on\nconnect."]
  missing_targets: BTreeMap<(Thing, usize), MissingTarget>,
  /// Distinguish anonymous occurrences from different submissions.
  pub(crate) edit: usize,
  /// A kept map has no values for a row that was left out. Without them an
  /// edit could revive an empty row, or clear a finding.
  reopened_without: Option<String>,
  /// Where everything lies, once somebody asks.
  tree: OnceLock<Tree>,
}

impl std::ops::Deref for Map {
  type Target = Columns;
  fn deref(&self) -> &Columns {
    &self.data
  }
}

impl std::ops::DerefMut for Map {
  fn deref_mut(&mut self) -> &mut Columns {
    // Shared readers can only get mutable access to their local scratch
    // through the session. Session::map_mut checks uniqueness first.
    Arc::get_mut(&mut self.data).expect("exclusive map")
  }
}

/// An immutable loan of the selected map. Install with
/// [Session::hold_shared](crate::session::Session::hold_shared).
#[cfg(not(target_arch = "wasm32"))]
pub struct Shared(pub(crate) Arc<Columns>);

impl Map {
  pub(crate) fn exclusive(&self) -> bool {
    Arc::strong_count(&self.data) == 1
  }

  #[cfg(not(target_arch = "wasm32"))]
  pub(crate) fn share(&self) -> Shared {
    Shared(Arc::clone(&self.data))
  }

  #[cfg(not(target_arch = "wasm32"))]
  pub(crate) fn reader(shared: &Shared) -> Self {
    Self {
      data: Arc::clone(&shared.0),
      ..Self::default()
    }
  }

  #[doc = "Allocate empty tables.\n\n# Errors\nUnresolved reverse link in the layout."]
  pub fn new(schema: Schema) -> Result<Self, String> {
    let layout = schema.columns()?;
    Ok(Self {
      data: Arc::new(Columns {
        tables: layout.iter().map(|_| Table::default()).collect(),
        layout,
        schema: Arc::new(schema),
        ..Columns::default()
      }),
      ..Self::default()
    })
  }

  /// What the positions of this map lie on.
  pub fn space(&self) -> Space {
    self.space
  }

  /// Build the spatial index lazily on the first query after an edit.
  /// Further calls borrow it without copying the positions.
  pub fn tree(&self) -> &Tree {
    self.tree.get_or_init(|| Tree::new(self))
  }

  /// Kind of a thing, [`NOT_HERE`] if it is not on the map.
  pub fn kind(&self, thing: Thing) -> u8 {
    self.kinds.get(thing as usize).copied().unwrap_or(NOT_HERE)
  }

  /// One-based row in the input table for a live thing. Rejected rows
  /// carry their own source row in the diagnostic.
  pub fn source_row(&self, thing: Thing) -> Option<usize> {
    (self.kind(thing) != NOT_HERE).then(|| {
      self
        .source_rows
        .get(&thing)
        .copied()
        .unwrap_or(self.rows[thing as usize] as usize)
        + 1
    })
  }

  /// Only a live row whose concrete kind declares no drawing, even by
  /// inheritance.
  pub(crate) fn without_geometry(&self, thing: Thing) -> bool {
    self
      .layout
      .get(usize::from(self.kind(thing)))
      .is_some_and(|k| k.shape == Shape::None)
  }

  /// True for area kinds only. A closed line remains a line.
  pub fn is_area(&self, thing: Thing) -> bool {
    let kind = self.layout.get(usize::from(self.kind(thing)));
    kind.is_some_and(|kind| kind.shape == Shape::Area)
  }

  /// Everything of one kind, in the order in which it came.
  /// An unknown kind yields nothing. Scans the table, including obsolete rows.
  /// For rule jobs that include rejected subjects use [`Map::subjects`].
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
  /// Plan vertices in Cartesian metres, without survey height.
  /// Absent and rejected rows have no vertices. Their diagnostics keep
  /// the original pin where available.
  pub fn ecef(&self, thing: Thing) -> &[Ecef] {
    if thing >= made::FIRST {
      return self.made.get(thing).map_or(&[], |line| &line.ecef);
    }
    if self.kind(thing) == NOT_HERE {
      return &[];
    }
    &self.ecef[self.range(thing)]
  }

  /// Return a zero-based vertex of a live drawing, without height.
  ///
  /// # Errors
  /// The thing is unavailable or the index is outside its own drawing.
  pub fn position(&self, thing: Thing, index: usize) -> Result<GridPosition, String> {
    self.check_vertex(thing, index)?;
    Ok(self.vertex(thing, index))
  }

  pub(crate) fn check_vertex(&self, thing: Thing, index: usize) -> Result<(), String> {
    let count = self.ecef(thing).len();
    if index < count {
      return Ok(());
    }
    let name = self
      .ids
      .get(thing)
      .map_or_else(|| format!("thing {thing}"), |id| format!("id {id:?}"));
    if count == 0 {
      return Err(format!(
        "Cannot read vertex {index} of {name}. Choose a live drawing with vertices."
      ));
    }
    Err(format!(
      "No vertex {index} on {name}. Use a zero-based index below {count}."
    ))
  }

  // The caller has selected an index from this drawing's vertices.
  pub(crate) fn vertex(&self, thing: Thing, index: usize) -> GridPosition {
    if let Some(line) = self.made.get(thing) {
      return line.positions[index];
    }
    self.positions[self.range(thing)][index].grid()
  }

  pub(crate) fn edge_lengths(&self, line: Thing) -> impl DoubleEndedIterator<Item = f64> {
    self.space.edge_lengths(self.ecef(line), move |i| self.vertex(line, i))
  }

  // A wrong-kind link can be repaired by editing the target. Until then
  // only validation and snapshotting may see the stored pin.
  fn diagnostic_pin(&self, thing: Thing) -> Option<serde_json::Value> {
    let first = self.positions[self.range(thing)].first()?;
    Some(pin::write(self.space, first.grid()))
  }

  /// Survey reading at this vertex, if available, in whole micrometers.
  /// Missing sample, invalid survey, unknown thing or bad index gives `None`.
  pub fn height_um(&self, thing: Thing, index: usize) -> Option<i64> {
    if let Some(line) = self.made.get(thing) {
      return line.height_um(index);
    }
    let property = self.geometry_property(thing)?;
    self.geometry(thing, property)?.height_um(index)
  }

  fn column(&self, thing: Thing, property: usize) -> Option<(&Column, usize)> {
    let table = self.tables.get(usize::from(self.kind(thing)))?;
    let column = table.columns.get(property)?.as_ref()?;
    Some((column, self.rows[thing as usize] as usize))
  }

  /// Search for a table with this column and at least one live row.
  /// The value in a particular row may still be unknown.
  pub fn has_column(&self, property: usize) -> bool {
    let mut tables = (0..).zip(&self.tables);
    tables.any(|(kind, table)| {
      table.columns.get(property).is_some_and(Option::is_some) && self.things(kind).next().is_some()
    })
  }

  /// Name of an unsupplied table, even if coverage was declared for it.
  pub fn missing_table(&self, kind: u8) -> Option<&str> {
    let index = usize::from(kind);
    (!self.tables.get(index)?.is_told).then(|| self.schema.table(kind))
  }

  /// Rule ids by absent starting table. A base kind can cover several
  /// concrete tables, even when some of the others supplied subjects.
  pub fn missing_tables<'a>(
    &self,
    rules: impl IntoIterator<Item = (&'a str, &'a [u8])>,
  ) -> BTreeMap<String, Vec<String>> {
    let mut missing = BTreeMap::<String, Vec<String>>::new();
    for (id, kinds) in rules {
      for &kind in kinds {
        if let Some(table) = self.missing_table(kind) {
          missing.entry(table.to_owned()).or_default().push(id.to_owned());
        }
      }
    }
    for ids in missing.values_mut() {
      ids.sort_unstable();
      ids.dedup();
    }
    missing
  }
  /// Give an actual rejection priority over a possible absence elsewhere
  /// in the same list. Each occurrence can have a different cause.
  pub(crate) fn link_failure(
    &self,
    source: Thing,
    property: usize,
    target: Thing,
  ) -> (&'static str, String, Option<String>) {
    let problem = match self.omitted_target(target, &self.schema.properties[property].to) {
      Some(row) => Some(&row.finding),
      None => match self.missing_targets.get(&(source, property)) {
        Some(MissingTarget::Table(k)) => return ("missing_table", self.schema.table(*k).into(), None),
        Some(MissingTarget::Outside(k)) => return ("outside_coverage", self.schema.table(*k).into(), None),
        Some(MissingTarget::Fault(finding)) => Some(finding),
        None => None,
      },
    };
    let cause = problem.and_then(|p| p["key"].as_str()).map(str::to_owned);
    ("missing_thing", self.id(target).into(), cause)
  }

  // Membership needs evidence about incoming links even if it can
  // ignore the state of individual targets.
  pub(crate) fn blocked_incoming(&self, t: Thing, p: usize) -> Option<(&'static str, String)> {
    if let Some(why) = self.incomplete.get(&p) {
      return Some(match why {
        Incomplete::Table(name) => ("missing_table", name.clone()),
        Incomplete::Incoming(id) => ("unknown_incoming", id.clone()),
      });
    }
    let kind = self.window.as_ref()?.incoming(self, t, p)?;
    Some(("outside_coverage", self.schema.table(kind).to_owned()))
  }

  // Resolving the list needs every target, unlike counting written entries.
  pub(crate) fn blocked_link(&self, t: Thing, p: usize) -> Option<(&'static str, String)> {
    if let Some(gap) = self.blocked_incoming(t, p) {
      return Some(gap);
    }
    if self.omitted.is_empty() && !self.missing_targets.contains_key(&(t, p)) {
      return None;
    }
    let missing = self
      .recorded_links(t, p)?
      .iter()
      .find(|&&target| self.kind(target) == NOT_HERE)?;
    Some(("missing_thing", self.id(*missing).into()))
  }

  pub(crate) fn area_kind(&self, kind: u8) -> bool {
    self.layout.get(kind as usize).is_some_and(|k| k.shape == Shape::Area)
  }
  /// Raw engine count, [`UNKNOWN`] for a missing row or wrong column,
  /// [`EMPTY`] for known absence. No conversion or rounding on read.
  pub fn number(&self, thing: Thing, property: usize) -> f64 {
    match self.column(thing, property) {
      Some((Column::Numbers(all), row)) => all[row],
      _ => UNKNOWN,
    }
  }

  /// An interned index, [`TEXT_UNKNOWN`] for omission or [`TEXT_EMPTY`].
  pub fn text(&self, thing: Thing, property: usize) -> u32 {
    match self.column(thing, property) {
      Some((Column::Texts(all), row)) => all[row],
      _ => TEXT_UNKNOWN,
    }
  }
  /// Things that a property links to. `None` if the data does not say.
  /// A known empty list gives `Some(&[])`. An incomplete reverse lookup
  /// can give `None`. A returned id may itself have no live row.
  pub fn links(&self, thing: Thing, property: usize) -> Option<&[Thing]> {
    if self.blocked_incoming(thing, property).is_some() {
      return None;
    }
    self.recorded_links(thing, property)
  }
  // Internal storage, also used after checking the evidence for a read.
  pub(crate) fn recorded_links(&self, thing: Thing, property: usize) -> Option<&[Thing]> {
    match self.column(thing, property) {
      Some((Column::Links(links) | Column::Reverse { sources: links, .. }, row)) => links.of(row),
      _ => None,
    }
  }

  // The session checks coverage and rejected sources through read_links first.
  pub(crate) fn incoming_entries(&self, thing: Thing, property: usize) -> Option<&[Thing]> {
    match self.column(thing, property) {
      Some((Column::Reverse { entries, .. }, row)) => entries.of(row),
      _ => None,
    }
  }

  pub(crate) fn new_row_id(&self, id: &str) -> bool {
    self
      .ids
      .find(id)
      .is_none_or(|thing| self.rows[thing as usize] == NO_ROW)
  }
}

impl Columns {
  fn thing(&mut self, id: &str) -> Thing {
    let thing = self.ids.number(id);
    let all = thing as usize + 1;
    if self.kinds.len() < all {
      self.kinds.resize(all, NOT_HERE);
      self.rows.resize(all, NO_ROW);
      self.first.resize(all, 0);
      self.count.resize(all, 0);
    }
    thing
  }
}

impl Map {
  /// Insert or replace rows by id. A rejected drawing can remove an earlier
  /// live row. The returned numbers include removals. Finish a group of edits
  #[doc = "with [`Map::connect`]. Use [`Map::validation`] for evidence about defects.\n"]
  /// An empty batch can still mark a table as supplied. Omitted cells
  /// on a replacement row become unknown. The check scans all rows and
  /// builds a set of ids.
  ///
  /// # Errors
  /// Rejects duplicate input ids, incompatible columns and invalid offsets
  /// before changing the map. Refuses a map from [`Self::from_snapshot`]
  /// that left out a row, and a piece of a map.
  pub fn add(&mut self, batch: &Batch<'_>) -> Result<Vec<Thing>, String> {
    self.check_editable()?;
    let replaced = self.checked_ids(batch)?;
    // As in a JSON edit, recheck wrong-kind links against the new targets.
    // Retire all earlier claims on each replaced id only after validation.
    if !self.omitted.is_empty() {
      self.restore_sources();
      self.omitted.retain(|row| {
        row.finding["subjects"][0]
          .as_str()
          .is_none_or(|id| !replaced.contains(&id))
      });
    }
    drop(replaced);
    Ok(self.add_checked(batch, 0))
  }

  // Every way to add or replace rows asks this before it changes anything.
  pub(crate) fn check_editable(&self) -> Result<(), String> {
    // A piece holds evidence about rows outside it, which no edit can renew.
    if !self.piece_columns.is_empty() {
      return Err(
        "Cannot edit a piece of a map. Rows outside it are missing here. Edit the original map and cut it again."
          .into(),
      );
    }
    self.reopened_without.as_ref().map_or(Ok(()), |id| {
      Err(format!(
        "Cannot edit this reopened map. It left out {id:?} and has no values for it. Open the original map and edit that."
      ))
    })
  }

  // Whole table loads check every batch before changing any of them.
  pub(crate) fn add_checked(&mut self, batch: &Batch<'_>, offset: usize) -> Vec<Thing> {
    let mut bad = Defects::default();
    for (p, cells) in &batch.cells {
      if let Cells::Texts(values) = cells
        && let Some(allowed) = &self.schema.properties[*p].choices
      {
        for (i, text) in values.iter().enumerate() {
          if let Text::Is(value) = text
            && !allowed.iter().any(|s| s == value)
          {
            bad.rows.entry(i).or_insert_with(|| {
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
    self.insert_rows(batch, bad, offset)
  }

  // JSON batches have aligned, typed columns by construction. Their ids
  // have already been checked across all tables of the edit.
  pub(crate) fn add_rows(&mut self, batch: &Batch<'_>, defects: Defects) -> Vec<Thing> {
    self.insert_rows(batch, defects, 0)
  }

  /// Check ids against earlier batches of a fresh load. A link to a
  /// later row does not declare that row.
  ///
  /// # Errors
  /// An earlier batch supplied the same id. [`Self::fits`] checks
  /// repeats within this batch.
  pub fn check_new_ids(&self, batch: &Batch<'_>) -> Result<(), String> {
    if self.ids.count() != 0
      && let Some(id) = batch.ids.iter().find(|id| !self.new_row_id(id))
    {
      return Err(format!("{id} appears twice"));
    }
    Ok(())
  }

  // A batch in a fresh snapshot. Keep the table's original row numbers.
  // On error the reader must discard the entire unfinished map.
  #[cfg(not(target_arch = "wasm32"))]
  pub(crate) fn append(&mut self, batch: &Batch<'_>, offset: usize) -> Result<(), String> {
    self.fits(batch)?;
    self.check_new_ids(batch)?;
    if self.positions.len().saturating_add(batch.lat_ndeg.len()) > u32::MAX as usize {
      return Err("too many positions".into());
    }
    let before = self.omitted.len();
    self.insert_rows(batch, Defects::default(), offset);
    // An unknown or empty link is a well-formed cell. Keep the schema
    // evidence, but still refuse malformed drawings in strict snapshots.
    if let Some(row) = self.omitted[before..]
      .iter()
      .find(|row| row.finding["rule"] != "schema.required_link")
    {
      let key = row.finding["key"].as_str().unwrap_or_default();
      let detail = row.finding["detail"].as_str().unwrap_or("invalid packed row");
      return Err(format!("{key} {}", detail.trim_end_matches('.')));
    }
    Ok(())
  }

  /// A batch of a fresh JSON snapshot with its defects, under the original row
  /// numbers.
  #[cfg(not(target_arch = "wasm32"))]
  pub(crate) fn append_found(&mut self, batch: &Batch<'_>, defects: Defects, offset: usize) -> Result<(), String> {
    if self.positions.len().saturating_add(batch.lat_ndeg.len()) > u32::MAX as usize {
      return Err("too many positions".into());
    }
    self.insert_rows(batch, defects, offset);
    Ok(())
  }

  fn insert_rows(&mut self, batch: &Batch<'_>, defects: Defects, offset: usize) -> Vec<Thing> {
    self.projected.take();
    self.store_rows(batch, defects, offset)
  }
}

impl Columns {
  fn store_rows(&mut self, batch: &Batch<'_>, mut defects: Defects, offset: usize) -> Vec<Thing> {
    self.tree.take();
    let kind = self.layout[usize::from(batch.kind)].clone();

    let schema = Arc::clone(&self.schema);
    // Require written ids before admitting a row, even on a typed import
    // that leaves out the entire column. Resolve targets only after loading.
    let required_links: Vec<_> = schema
      .of(batch.kind)
      .filter(|p| p.required && !p.link.is_empty())
      .map(|p| {
        let ranges = batch.cells.iter().find_map(|(number, cells)| match cells {
          Cells::Links(ranges, _) if *number == p.number => Some(ranges),
          _ => None,
        });
        (&p.name, ranges)
      })
      .collect();
    let line = schema.of(batch.kind).find(|p| p.geometry());
    // Project sound batches together. Only retry row by row when the grid
    // is invalid, so a bad drawing cannot discard a sound neighbour.
    let projected = project(self.space, &batch.lat_ndeg, &batch.lon_ndeg).ok();
    self.positions.reserve(batch.lat_ndeg.len());
    self.ecef.reserve(batch.lat_ndeg.len());
    let mut changed = Vec::with_capacity(batch.ids.len());
    // Where each row went, `None` if it was left out.
    let mut placed: Vec<Option<usize>> = Vec::with_capacity(batch.ids.len());
    for (row, id) in batch.ids.iter().enumerate() {
      let range = batch.starts[row] as usize..batch.starts[row + 1] as usize;
      let shape = (&batch.lat_ndeg[range.clone()], &batch.lon_ndeg[range.clone()]);
      let single;
      let vertices = if let Some(all) = &projected {
        Ok(&all[range.clone()])
      } else {
        single = project(self.space, shape.0, shape.1);
        single.as_deref().map_err(Clone::clone)
      };
      let (points, geometry) = match vertices {
        Err(why) => (&[][..], Err(why)),
        Ok(points) if points.is_empty() && line.is_some_and(|p| !p.required) => (points, Ok(())),
        Ok(points)
          if line.is_some()
            && kind.shape == Shape::Line
            && !shape
              .0
              .iter()
              .zip(shape.1)
              .any(|(&y, &x)| (y, x) != (shape.0[0], shape.1[0])) =>
        {
          (points, Err("a line needs two distinct positions".to_string()))
        }
        Ok(points) => (points, check_shape(self.space, kind.shape, points, Space::MAX_EXTENT_M)),
      };
      let located = geometry.is_ok();
      let defect = defects
        .rows
        .remove(&row)
        .or_else(|| {
          geometry.err().map(|why| {
            if let Some(p) = line {
              // A zero count in a packed column encodes absence. The row
              // reader already supplied its own defect for an empty array.
              if shape.0.is_empty() {
                return Defect::new("geometry", &p.name, serde_json::Value::Null, "a required drawing");
              }
              let points: Vec<_> = shape.1.iter().zip(shape.0).map(|(x, y)| [x, y]).collect();
              return Defect::new("geometry", &p.name, serde_json::json!(points), why);
            }
            let points: Vec<_> = shape.0.iter().zip(shape.1).map(|(lat, lon)| [lat, lon]).collect();
            Defect::new("invalid_position", "at", serde_json::json!(points), why)
          })
        })
        .or_else(|| check_id(id).err().map(|why| Defect::new("invalid_id", "id", *id, why)))
        .or_else(|| {
          required_links.iter().find_map(|(name, ranges)| {
            let found = match ranges.and_then(|all| all[row]) {
              Some((_, 0)) => serde_json::json!([]),
              Some(_) => return None,
              None => serde_json::Value::Null,
            };
            Some(Defect::new("required_link", name, found, "at least one written id"))
          })
        });
      if let Some(defect) = defect {
        let mut omission = Omitted::from_batch(batch, row, offset, located, defect, &kind, self);
        if located {
          omission.repair = defects.repairs.remove(&row);
        }
        let thing = self.thing(&omission.id);
        self.rows[thing as usize] = row as u32;
        self.omitted.push(omission);
        self.take_away(thing);
        placed.push(None);
        changed.push(thing);
        continue;
      }
      let thing = self.thing(id);
      self.lines.failures.remove(&thing);
      if batch.survey.null_plans.contains(&row) {
        self.lines.null_plans.insert(thing);
      } else {
        self.lines.null_plans.remove(&thing);
      }
      if let Some(failures) = batch.survey.failures.get(&row) {
        let pinned = failures.iter().map(|one| one.pinned(self.space)).collect();
        self.lines.failures.insert(thing, pinned);
      }
      let at = thing as usize;
      let table = &mut self.tables[usize::from(batch.kind)];
      if self.kinds[at] != batch.kind {
        self.rows[at] = table.things.len() as u32;
        table.things.push(thing);
        self.kinds[at] = batch.kind;
      }
      if let Some(p) = line {
        let heights = batch.survey.heights.get(range.clone()).unwrap_or_default();
        let lengths = self.space.edge_lengths(points, |i| GridPosition {
          lat_ndeg: shape.0[i],
          lon_ndeg: shape.1[i],
        });
        let length_um = lengths.sum::<f64>() * self.space.edge_unit_um();
        table
          .plans
          .store(self.rows[at] as usize, p, length_um, heights, &mut self.lines);
      }
      if self.rows[at] as usize != row + offset {
        self.source_rows.insert(thing, row + offset);
      } else if !self.source_rows.is_empty() {
        self.source_rows.remove(&thing);
      }
      self.first[at] = self.positions.len() as u32;
      self.count[at] = range.len() as u32;

      self.positions.extend(
        shape
          .0
          .iter()
          .zip(shape.1)
          .map(|(&lat, &lon)| PackedPosition::new(lat, lon)),
      );
      self.ecef.extend_from_slice(points);
      placed.push(Some(self.rows[at] as usize));
      changed.push(thing);
    }
    for (row, property, defect) in defects.units {
      if placed[row].is_some() {
        let cell = Omitted::from_batch(batch, row, offset, true, defect, &kind, self);
        let mut finding = cell.finding;
        finding["severity"] = "error".into();
        self
          .lines
          .failures
          .entry(changed[row])
          .or_default()
          .push(lines::Failure::new(property, finding));
      }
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
}

impl Map {
  /// Check the table, ids, offsets, column types, numeric ranges and survey
  /// alignment without storing rows. Scans the input and indexes ids in memory.
  #[doc = "A successful check does not validate the shape of a drawing.\n\n# Errors"]
  /// Reports the first incompatible column, count, range or duplicate id.
  pub fn fits(&self, batch: &Batch<'_>) -> Result<(), String> {
    self.checked_ids(batch).map(drop)
  }

  fn checked_ids<'a>(&self, batch: &'a Batch<'a>) -> Result<HashSet<&'a &'a str>, String> {
    self.check_positions(batch)?;
    let mut ids = HashSet::with_capacity(batch.ids.len());
    self.check_columns::<false>(batch, 0, &mut ids)?;
    Ok(ids)
  }

  #[cfg(not(target_arch = "wasm32"))]
  pub(crate) fn check_tables(&self, batches: &[Batch<'_>]) -> Result<Vec<usize>, String> {
    if self.ids.count() != 0 {
      return Err("load_tables needs a fresh map".into());
    }
    self.check_editable()?;
    // Only a row claims an id. Count even rejected rows so later batches
    // of this table keep the same source numbers as one combined batch.
    let mut rows = BTreeMap::new();
    let mut offsets = Vec::with_capacity(batches.len());
    let mut ids = HashSet::with_capacity(batches.iter().map(|b| b.ids.len()).sum());
    for batch in batches {
      let offset = rows.entry(batch.kind).or_insert(0);
      self.check_columns::<true>(batch, *offset, &mut ids)?;
      offsets.push(*offset);
      *offset += batch.ids.len();
    }
    Ok(offsets)
  }

  /// Fill a private map with one buffer of coordinates at a time. Supply
  /// ids and cells first. For each batch in order, return its offsets,
  /// latitudes, longitudes and survey. Connect links after the last batch.
  ///
  /// # Errors
  /// Reject populated maps, invalid tables, duplicate ids or bad buffers.
  /// An error drops the entire unfinished map. For an open map use
  /// [`Session::try_load`](crate::session::Session::try_load).
  #[cfg(not(target_arch = "wasm32"))]
  pub fn with_tables(
    self,
    batches: Vec<Batch<'_>>,
    mut positions: impl FnMut(usize) -> Result<TablePositions, String>,
  ) -> Result<Self, String> {
    self.with_table_chunks(batches, |_| usize::MAX, |index, _| positions(index))
  }

  /// Like [`Self::with_tables`], but ask for at most `rows(index)` drawings at
  /// once. Ranges are relative to each batch. Start the vertex offsets at zero
  /// each time.
  ///
  /// # Errors
  /// As for [`Self::with_tables`]. A failure discards all earlier chunks too.
  #[cfg(not(target_arch = "wasm32"))]
  pub fn with_table_chunks(
    mut self,
    batches: Vec<Batch<'_>>,
    rows: impl Fn(usize) -> usize,
    mut positions: impl FnMut(usize, std::ops::Range<usize>) -> Result<TablePositions, String>,
  ) -> Result<Self, String> {
    let offsets = self.check_tables(&batches)?;
    for (index, (batch, offset)) in batches.into_iter().zip(offsets).enumerate() {
      let count = batch.ids.len();
      let size = rows(index).max(1);
      if count <= size {
        // Also read empty tables to check their drawing declarations.
        self.add_drawings(batch, offset, positions(index, 0..count)?)?;
        continue;
      }
      for start in (0..count).step_by(size) {
        let range = start..(start + size).min(count);
        let chunk = batch.chunk(range.clone());
        self.add_drawings(chunk, offset + start, positions(index, range)?)?;
      }
    }
    self.connect();
    Ok(self)
  }

  #[cfg(not(target_arch = "wasm32"))]
  fn add_drawings(&mut self, mut batch: Batch<'_>, offset: usize, positions: TablePositions) -> Result<(), String> {
    (batch.starts, batch.lat_ndeg, batch.lon_ndeg, batch.survey) = positions;
    self.check_positions(&batch)?;
    if self.positions.len().saturating_add(batch.lat_ndeg.len()) > u32::MAX as usize {
      return Err("too many positions".into());
    }
    self.add_checked(&batch, offset);
    Ok(())
  }

  // Only called before a first load. Copy all evidence, including
  // coverage and empty declarations. Scratch handles stay on the reader.
  #[cfg(not(target_arch = "wasm32"))]
  pub(crate) fn staged(&self) -> Self {
    Self {
      data: Arc::new((*self.data).clone()),
      ..Self::default()
    }
  }

  #[cfg(not(target_arch = "wasm32"))]
  pub(crate) fn publish(&mut self, loaded: Self) {
    self.data = loaded.data;
    self.projected.take();
  }

  pub(crate) fn check_positions(&self, batch: &Batch<'_>) -> Result<(), String> {
    let kind = self
      .layout
      .get(usize::from(batch.kind))
      .ok_or("there is no such kind")?;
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
    for p in self.schema.of(batch.kind) {
      let name = &p.name;
      if p.geometry() {
        let z = &batch.survey.heights;
        if (p.survey() == 0 && !z.is_empty())
          || (p.survey() == 1 && z.len() != positions)
          || z.iter().any(|&n| match n {
            ABSENT => p.survey() != 2,
            _ => !(-2_147_483_648_000..=2_147_483_647_000).contains(&n),
          })
        {
          return Err(format!("{name}: height column differs from {}", p.holds));
        }
      }
    }
    Ok(())
  }

  // Whole imports share one set of ids and check all non-spatial columns
  // before reading a potentially large coordinate buffer.
  // Borrow the id slots so each set entry is one pointer, even for long tables.
  fn check_columns<'a, const IMPORT: bool>(
    &self,
    batch: &'a Batch<'a>,
    offset: usize,
    ids: &mut HashSet<&'a &'a str>,
  ) -> Result<(), String> {
    let kind = self
      .layout
      .get(usize::from(batch.kind))
      .ok_or("there is no such kind")?;
    let count = batch.ids.len();
    for p in self.schema.of(batch.kind) {
      let name = &p.name;
      if !p.geometry()
        && p.required
        && p.link.is_empty()
        && count != 0
        && !batch.cells.iter().any(|(index, values)| {
          *index == p.number
            && matches!(values, Cells::Numbers(ns) if ns.iter().all(|&n| crate::rows::exact(n).is_some()))
        })
      {
        return Err(format!("{name}: requires a whole number in every row"));
      }
    }
    for (row, id) in batch.ids.iter().enumerate() {
      let number = offset + row + 1;
      if IMPORT {
        check_id(id).map_err(|why| format!("{} row {number}: give {why}.", kind.name))?;
      }
      if !ids.insert(id) {
        if !IMPORT {
          return Err(format!(
            "{} row {number} repeats id {id:?}. Give each row a unique id and update links to it.",
            kind.name
          ));
        }
        return Err(format!(
          "{} row {number}: {id} appears twice. Give each row a unique id and update links to it.",
          kind.name
        ));
      }
    }
    for (index, (number, cells)) in batch.cells.iter().enumerate() {
      let property = kind.properties.iter().find(|one| one.number == *number);
      let property = property.ok_or_else(|| format!("{} has no property {number}", kind.name))?;
      let name = format!("{}.{}", kind.name, property.name);
      if batch.cells[..index].iter().any(|(earlier, _)| earlier == number) {
        return Err(format!("Supply the column {name} only once."));
      }
      let length = match (cells, &property.holds) {
        (Cells::Numbers(all), Holds::Number) => {
          let field = &self.schema.properties[*number];
          let whole =
            matches!(field.holds.as_str(), "int" | "bool") || self.schema.quantities.contains_key(&field.holds);
          for (row, &value) in all.iter().enumerate() {
            if value.is_nan() || value == EMPTY {
              continue;
            }
            let row = offset + row + 1;
            if value.abs() >= TOO_LARGE {
              return Err(format!("{name} row {row}: {value} is too large"));
            }
            if whole && value.fract() != 0.0 {
              return Err(format!("{name} row {row}: expected a whole number, got {value}."));
            }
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
}

impl Columns {
  /// Match the row reader when a table omits entire properties. Those
  /// columns are present with unknown values, so rules can report gaps.
  /// Leave drawings and reverse links to their own readers.
  pub fn fill_unknown_columns(&mut self, kind: u8) {
    let Some(table) = self.tables.get_mut(usize::from(kind)) else {
      return;
    };
    for p in self.schema.of(kind) {
      if p.geometry() || p.reverse_of.is_some() {
        continue;
      }
      if table.columns.len() <= p.number {
        table.columns.resize_with(p.number + 1, || None);
      }
      let column = table.columns[p.number].get_or_insert_with(|| {
        if !p.link.is_empty() {
          Column::Links(Links::default())
        } else if p.holds == "str" {
          Column::Texts(Vec::new())
        } else {
          Column::Numbers(Vec::new())
        }
      });
      column.reach(table.things.len());
    }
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
    self.lines.null_plans.remove(&thing);
    self.kinds[at] = NOT_HERE;
    self.count[at] = 0;

    there
  }
}

impl Map {
  // Withdrawing a table removes its rows AND the evidence of completeness.
  // A row removal alone leaves a supplied, possibly empty table.
  pub(crate) fn withdraw(&mut self, kind: u8) {
    let rows: Vec<_> = self.things(kind).collect();
    for thing in rows {
      self.take_away(thing);
    }
    self.omitted.retain(|o| o.kind != kind);
    let columns = &mut **self;
    columns.table_columns.remove(columns.schema.table(kind));
    self.tables[usize::from(kind)] = Table::default();
  }

  /// Remove live rows once in the given order. Skip repeats and unknown
  /// ids. Return the removed handles. Incoming links remain. Call
  /// [`Self::connect`] before judging again.
  pub fn remove(&mut self, ids: &[&str]) -> Vec<Thing> {
    self.tree.take();
    self.projected.take();
    let mut gone: Vec<Thing> = ids.iter().filter_map(|id| self.ids.find(id)).collect();
    gone.retain(|&thing| self.take_away(thing));
    gone
  }

  /// Check targets and rebuild reverse links after loading or editing rows.
  /// A link to the wrong kind hides the source row from [`Self::things`].
  /// A missing target can leave a gap or a validation finding.
  ///
  /// Returns the handles whose reverse links changed, and those whose
  /// missing target did. A rule that stopped at one absent target has not
  /// read the others, so their ids alone do not lead back to it.
  pub fn connect(&mut self) -> Vec<Thing> {
    let layout = std::mem::take(&mut self.layout);
    let before = std::mem::take(&mut self.missing_targets);
    self.check_targets(&layout);
    let now = &self.missing_targets;
    let mut changed: Vec<Thing> = (before.iter().filter(|&(at, why)| now.get(at) != Some(why)))
      .chain(now.iter().filter(|&(at, _)| !before.contains_key(at)))
      .map(|(&(source, _), _)| source)
      .collect();
    let whole = std::mem::take(&mut self.incomplete);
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
    // A checked piece also knows about links from outside its own rows.
    if !self.piece_columns.is_empty() {
      self.incomplete.extend(whole);
    }
    self.layout = layout;
    changed
  }

  fn turn_around(&mut self, kind: u8, property: usize, of: usize, layout: &[Kind]) -> Vec<Thing> {
    let mut pairs: Vec<(Thing, Thing)> = Vec::new();
    let mut source_kinds = Vec::new();
    let mut missing = None;
    let mut unknown: Option<&str> = None;
    let mut doubt = |id| unknown = Some(unknown.map_or(id, |old| old.min(id)));
    for (from, source) in layout.iter().enumerate() {
      if !source.properties.iter().any(|p| p.number == of) {
        continue;
      }
      // A narrower declaration can resolve an inherited column. Coverage
      // needs every table scanned here, including ones with no local links.
      source_kinds.push(from as u8);
      if !self.tables[from].is_told {
        missing.get_or_insert(&source.name);
        continue;
      }
      for thing in self.things(from as u8) {
        let Some(links) = self.links(thing, of) else {
          doubt(self.id(thing));
          continue;
        };
        for &target in links {
          if self.kind(target) == kind {
            pairs.push((target, thing));
          }
        }
      }
    }
    for o in &self.omitted {
      if layout[o.kind as usize].properties.iter().any(|p| p.number == of)
        && (!o.links.contains_key(&of) || o.bad_targets.contains(&of))
      {
        doubt(&o.id);
      }
      let Some(from) = self.ids.find(&o.id) else { continue };
      for id in o.links.get(&of).into_iter().flatten() {
        if let Some(to) = self.ids.find(id)
          && self.kind(to) == kind
        {
          pairs.push((to, from));
        }
      }
    }
    if let Some(id) = unknown {
      let incoming = Incomplete::Incoming(id.into());
      self.incomplete.insert(property, incoming);
    } else if let Some(name) = missing {
      self.incomplete.insert(property, Incomplete::Table(name.clone()));
    }
    let known = !self.incomplete.contains_key(&property);
    // A known pair cannot make the rest of the list known. Keep the
    // evidence in incomplete, including for workers that see no such row.
    if !known {
      pairs.clear();
    }
    let size = self.tables[usize::from(kind)].things.len();
    let entries = Links::by_target(&pairs, &self.rows, size, known);
    pairs.sort_unstable_by(|a, b| by_target(&self.ids, *a, *b));
    pairs.dedup();
    let sources = Links::by_target(&pairs, &self.rows, size, known);
    let columns = &mut self.tables[usize::from(kind)].columns;
    if columns.len() <= property {
      columns.resize_with(property + 1, || None);
    }
    let Some(Column::Reverse {
      sources: old,
      entries: previous,
      ..
    }) = columns[property].replace(Column::Reverse {
      sources,
      entries,
      source_kinds,
    })
    else {
      return Vec::new();
    };
    let differs = |&thing: &Thing| {
      let row = self.rows[thing as usize] as usize;
      row >= old.first.len()
        || old.of(row) != self.recorded_links(thing, property)
        || previous.of(row) != self.incoming_entries(thing, property)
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
      // Rebuilt in connect. Keep the old lists to detect changes.
      Self::Reverse { .. } => {}
    }
  }
}

// Out of line, or the compiler may copy it into each step of a sort. That made
// one of 28 KB, which pushes the rest of an edit out of the instruction cache.
#[inline(never)]
fn by_target(ids: &Names, a: (Thing, Thing), b: (Thing, Thing)) -> std::cmp::Ordering {
  a.0.cmp(&b.0).then_with(|| ids.name(a.1).cmp(ids.name(b.1)))
}

// All untrusted map coordinates, including coverage shells, enter here.
fn project(space: Space, lat: &[i64], lon: &[i64]) -> Result<Vec<Ecef>, String> {
  for (&lat_ndeg, &lon_ndeg) in lat.iter().zip(lon) {
    space.check(GridPosition { lat_ndeg, lon_ndeg })?;
  }
  let some = |lat: &[i64], lon: &[i64]| -> Vec<Ecef> {
    let grid = lat
      .iter()
      .zip(lon)
      .map(|(&lat_ndeg, &lon_ndeg)| GridPosition { lat_ndeg, lon_ndeg });
    grid.map(|at| space.place(at)).collect()
  };
  if lat.len() < MANY || cfg!(target_arch = "wasm32") {
    return Ok(some(lat, lon));
  }
  let cores = std::thread::available_parallelism().map_or(1, std::num::NonZero::get);
  let part = lat.len().div_ceil(cores);
  Ok(std::thread::scope(|scope| {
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
  }))
}

pub(crate) fn check_id(id: &str) -> Result<(), String> {
  let fits = !id.is_empty() && id.len() <= 64 && id.bytes().all(|byte| byte.is_ascii_graphic());
  if fits {
    Ok(())
  } else {
    Err("an id of 1 to 64 printable ASCII characters without spaces".into())
  }
}

// A kept row is checked while it is read, before there is a map to ask.
fn check_grid(lat_ndeg: i64, lon_ndeg: i64) -> Result<(), String> {
  Space::WGS84.check(GridPosition { lat_ndeg, lon_ndeg })
}

fn check_shape(space: Space, shape: Shape, ecef: &[Ecef], limit_m: f64) -> Result<(), String> {
  let (fits, needs) = match shape {
    Shape::None => (ecef.is_empty(), "no position"),
    Shape::Point => (ecef.len() == 1, "one position"),
    Shape::Line => (ecef.len() >= 2, "two positions or more"),
    Shape::Area => (ecef.len() >= 3, "three positions or more"),
  };
  if !fits {
    return Err(needs.into());
  }
  if ecef.iter().any(|&point| space.is_beyond(ecef[0], point, limit_m)) {
    return Err(format!("every position within {limit_m} m of the first"));
  }
  Ok(())
}

/// In metres the second line is 20,000.00000000003 m long.
#[test]
fn a_flat_line_of_20_km_fits_wherever_the_origin_is() {
  let space = Space::Flat { resolution_um: 1 };
  for x in [0, 262_143_999_996] {
    let fits = |length: i64| {
      let ends = [x, x + length].map(|lon_ndeg| space.place(GridPosition { lat_ndeg: 0, lon_ndeg }));
      check_shape(space, Shape::Line, &ends, Space::MAX_EXTENT_M).is_ok()
    };
    assert!(fits(20_000_000_000), "{x}");
    assert!(!fits(20_000_000_001), "{x}");
  }
}

#[test]
fn stored_grid_round_trips_at_both_ends_and_across_zero() {
  use crate::grid::NDEG;
  assert_eq!(size_of::<PackedPosition>(), 10);
  for lat in [-90 * NDEG, -1, 0, 1, 90 * NDEG] {
    for lon in [-180 * NDEG, -1, 0, 1, 180 * NDEG - 1] {
      assert_eq!(
        PackedPosition::new(lat, lon).grid(),
        GridPosition {
          lat_ndeg: lat,
          lon_ndeg: lon
        }
      );
    }
  }
}

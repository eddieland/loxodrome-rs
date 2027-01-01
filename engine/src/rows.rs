//! Render a map edit as typed, aligned columns. Positions are longitude then
//! latitude in nanodegrees, with the optional third ordinate in the declared
//! unit.

mod advice;
pub(crate) use advice::height as height_advice;
mod named;
pub(crate) use named::scaled as scaled_height;
#[cfg(not(target_arch = "wasm32"))]
pub mod packed;
mod refusal;
#[cfg(not(target_arch = "wasm32"))]
mod snapshot;
use std::collections::{BTreeMap, HashSet};

pub use advice::advice;
pub use refusal::{fatal, refused};
use serde_json::value::RawValue;
use serde_json::{Map as Object, Value};

use crate::map::{Batch, Cells, Defect, Defects, EMPTY, Map, NOT_HERE, Text, Thing, UNKNOWN};
use crate::schema::{Property, Schema};

/// First magnitude at which two consecutive integers can give the same double.
pub(crate) const TOO_LARGE: f64 = 9_007_199_254_740_992.0;

/// Convert only after checking the value. At 2^53 neighbouring integers
/// can have the same double representation.
pub(crate) fn exact(count: f64) -> Option<i64> {
  if count.abs() < TOO_LARGE && count.fract() == 0.0 {
    Some(count as i64)
  } else {
    None
  }
}

fn integer(value: &Value) -> Option<i64> {
  exact(value.as_f64()?)
}

// Keep integer tokens intact for the grid and height range checks.
fn coordinate(n: &serde_json::Number) -> Option<i64> {
  n.as_i64().or_else(|| exact(n.as_f64()?))
}

/// Whole coordinates in a streamed drawing or a coverage outline.
#[derive(serde::Deserialize)]
#[serde(try_from = "serde_json::Number")]
pub(crate) struct Ordinate(pub i64);

impl TryFrom<serde_json::Number> for Ordinate {
  type Error = &'static str;

  fn try_from(n: serde_json::Number) -> Result<Self, Self::Error> {
    coordinate(&n)
      .map(Self)
      .ok_or("expected a whole coordinate with magnitude below 2^53")
  }
}

/// Keep the decimal digits of rejected integers that a browser cannot read as
/// numbers.
pub(crate) fn preserve_diagnostic_integers(value: &mut Value) {
  match value {
    Value::Number(n) => {
      let magnitude = n.as_i64().map(i64::unsigned_abs).or_else(|| n.as_u64());
      if magnitude.is_some_and(|n| n >= 1 << 53) {
        *value = Value::String(n.to_string());
      }
    }
    Value::Array(all) => all.iter_mut().for_each(preserve_diagnostic_integers),
    Value::Object(all) => all.values_mut().for_each(preserve_diagnostic_integers),
    _ => {}
  }
}

type Row = Object<String, Value>;

#[derive(Default)]
struct Drawn {
  id: Value,
  values: Row,
  malformed: Option<Box<Value>>,
}

impl From<Value> for Drawn {
  fn from(row: Value) -> Self {
    match row {
      Value::Object(mut values) => Self {
        id: values.remove("id").unwrap_or_default(),
        values,
        malformed: None,
      },
      other => Self {
        malformed: Some(Box::new(other)),
        ..Self::default()
      },
    }
  }
}

/// The original fields except the id. Keep the named drawing verbatim:
/// an invalid height and an unmeasured sample share a storage sentinel.
pub(crate) type Repair = Row;

#[derive(Default)]
struct Input {
  withdrawn: Vec<u8>,
  header: Row,
  // By name, so that the same things get the same numbers everywhere.
  tables: BTreeMap<String, Option<Vec<Drawn>>>,
}

/// Rows of a map, with the numbers of the schema.
struct Given<'a> {
  tables: Vec<(Batch<'a>, Defects)>,
  removed: Vec<&'a str>,
}

fn read<'a>(schema: &Schema, input: &'a Input) -> Result<Given<'a>, String> {
  let all = &input.header;
  let nothing = Row::new();
  let units = all.get("units").map_or(Some(&nothing), Value::as_object);
  let units = units.ok_or("`units` has the units of each kind by its name")?;
  let removed = all.get("removed").map_or(Some(Vec::new()), |some| {
    some.as_array()?.iter().map(Value::as_str).collect::<Option<Vec<_>>>()
  });
  let mut given = Given {
    tables: Vec::new(),
    removed: removed.ok_or("`removed` is a list of ids, and an id is a text")?,
  };
  if !given.removed.is_empty() {
    let mut seen = HashSet::new();
    for id in &given.removed {
      if !seen.insert(id) {
        return Err(format!("List {id:?} only once in removed."));
      }
    }
  }
  check_units(schema, units)?;
  for (name, data) in &input.tables {
    let kind = schema.kind(name)?;
    let rows = data
      .as_deref()
      .ok_or_else(|| format!("{name}: write a list of things, each with its `id`"))?;
    let of_kind = units.get(name).and_then(Value::as_object).unwrap_or(&nothing);
    given.tables.push(table(schema, kind, rows, of_kind, false));
  }
  Ok(given)
}

// A unit names a property of the declared table, even if the table is
// absent or the property is inherited. Bad quantity units stay row findings.
fn check_units(schema: &Schema, units: &Row) -> Result<(), String> {
  for (name, fields) in units {
    let kind = schema.kind(name)?;
    let fields = fields
      .as_object()
      .ok_or_else(|| format!("{name}: `units` has the unit of each property by its name"))?;
    for (key, unit) in fields {
      let one = property(schema, kind, key)?;
      if one.geometry() {
        return Err(format!("{name}.{key} takes its height unit from the schema"));
      }
      if one.required || !one.link.is_empty() {
        return Err(format!("{name}.{key} has no unit"));
      }
      if one.holds == "str" {
        return Err(format!("{name}.{key} has no unit, and the data says {unit}"));
      }
    }
  }
  Ok(())
}

fn table<'a>(schema: &Schema, kind: u8, rows: &'a [Drawn], units: &Row, base: bool) -> (Batch<'a>, Defects) {
  let mut batch = Batch {
    kind,
    starts: vec![0],
    ..Batch::default()
  };
  let mut bad = Defects::default();
  for (i, row) in rows.iter().enumerate() {
    batch.ids.push(row.id.as_str().unwrap_or_default());
    if !row.id.is_string() && row.malformed.as_ref().is_none_or(|raw| raw.is_object()) {
      bad
        .rows
        .insert(i, Defect::new("invalid_id", "id", row.id.clone(), "a text id"));
    } else if let Some(raw) = &row.malformed {
      bad.rows.insert(
        i,
        Defect::new("invalid_row", "row", raw.as_ref().clone(), "an object with an id"),
      );
    }
    named::plan(schema, row, i, &mut batch, &mut bad, base);
    if batch.ids[i].is_empty() && batch.starts[i] != batch.starts[i + 1] {
      bad.repairs.insert(i, Box::new(row.values.clone()));
    }
    let invalid = row.values.keys().filter_map(|key| {
      let (code, expected) = match property(schema, kind, key) {
        Err(_) => {
          let turned = schema
            .of(kind)
            .find(|p| p.name == *key)
            .and_then(|p| p.reverse_of.as_ref());
          if let Some(from) = turned {
            (
              "reverse_property",
              format!("{key} to be omitted because it follows from {from}"),
            )
          } else {
            let known: Vec<_> = schema
              .of(kind)
              .filter(|p| p.reverse_of.is_none())
              .map(|p| p.name.as_str())
              .collect();
            (
              "unknown_property",
              format!("one of the declared property names ({})", known.join(", ")),
            )
          }
        }
        _ => return None,
      };
      Some((key, code, expected))
    });
    if let Some((key, code, expected)) = invalid.min_by_key(|(key, _, _)| *key) {
      bad
        .rows
        .entry(i)
        .or_insert_with(|| Defect::new(code, key, row.values[key].clone(), expected));
    }
  }
  for one in schema.of(kind).filter(|one| one.reverse_of.is_none()) {
    if one.geometry() {
      continue;
    }
    let values: Vec<_> = rows.iter().map(|row| row.values.get(&one.name)).collect();
    let cells = if !one.link.is_empty() {
      links(one, &values, &mut bad)
    } else if one.required {
      named::required(&mut batch, one, &values)
    } else if one.holds == "str" {
      texts(one, &values, &mut bad)
    } else {
      numbers(schema, one, &values, units.get(&one.name), &mut bad, base)
    };
    batch.cells.push((one.number, cells));
  }
  (batch, bad)
}

/// The property that data has under this name.
fn property<'a>(schema: &'a Schema, kind: u8, key: &str) -> Result<&'a Property, String> {
  let name = schema.table(kind);
  let Some(one) = schema.of(kind).find(|one| one.name == key) else {
    let known = schema.of(kind).filter(|one| one.reverse_of.is_none());
    let known: Vec<&str> = known.map(|one| one.name.as_str()).collect();
    return Err(format!("{name} has no property {key:?} among {}.", known.join(", ")));
  };
  match &one.reverse_of {
    Some(turned) => Err(format!(
      "{} follows from {turned}, so data does not give it",
      one.column()
    )),
    None => Ok(one),
  }
}

fn links<'a>(one: &Property, values: &[Option<&'a Value>], bad: &mut Defects) -> Cells<'a> {
  let (mut ranges, mut ids) = (Vec::new(), Vec::new());
  for (i, value) in values.iter().enumerate() {
    let first = ids.len() as u32;
    match value {
      None => {}
      Some(Value::Null) if !one.optional && one.link == "one" => {}
      Some(value) => {
        let some = match value {
          Value::Null => Some(Vec::new()),
          Value::Array(some) => some.iter().map(Value::as_str).collect(),
          one => one.as_str().map(|id| vec![id]),
        };
        let some = some.filter(|some| one.link != "one" || some.len() < 2);
        let what = if one.link == "one" { "an id" } else { "a list of ids" };
        let Some(some) = some else {
          bad
            .rows
            .entry(i)
            .or_insert_with(|| Defect::new("invalid_link", &one.name, (*value).clone(), what));
          ranges.push(None);
          continue;
        };
        ids.extend(some);
        ranges.push(Some((first, ids.len() as u32 - first)));
        continue;
      }
    }
    ranges.push(None);
  }
  Cells::Links(ranges, ids)
}

fn texts<'a>(one: &Property, values: &[Option<&'a Value>], bad: &mut Defects) -> Cells<'a> {
  let text = |(i, value): (usize, &Option<&'a Value>)| match value {
    None => Text::Unknown,
    Some(Value::Null) if one.optional => Text::Empty,
    Some(Value::Null) => Text::Unknown,
    Some(Value::String(text)) if one.choices.as_ref().is_none_or(|allowed| allowed.contains(text)) => Text::Is(text),
    Some(value) => {
      bad.rows.entry(i).or_insert_with(|| {
        let expected = one
          .choices
          .as_ref()
          .map_or_else(|| "text".into(), |c| format!("one of {}", c.join(", ")));
        Defect::new(
          if one.choices.is_some() {
            "invalid_choice"
          } else {
            "invalid_text"
          },
          &one.name,
          (*value).clone(),
          expected,
        )
      });
      Text::Unknown
    }
  };
  Cells::Texts(values.iter().enumerate().map(text).collect())
}

fn numbers(
  schema: &Schema,
  one: &Property,
  values: &[Option<&Value>],
  unit: Option<&Value>,
  bad: &mut Defects,
  base: bool,
) -> Cells<'static> {
  let is_quantity = schema.quantities.contains_key(&one.holds);
  let factor = unit.map_or(Ok(1.0), |unit| factor(schema, one, unit));
  let number = |(i, value): (usize, &Option<&Value>)| {
    let Some(value) = *value else { return UNKNOWN };
    if value.is_null() {
      return if one.optional { EMPTY } else { UNKNOWN };
    }
    let factor = match &factor {
      Ok(factor) => *factor,
      Err(expected) => {
        bad.units.push((
          i,
          one.number,
          Defect::new(
            "invalid_unit",
            &one.name,
            unit.cloned().unwrap_or_default(),
            expected.clone(),
          ),
        ));
        return UNKNOWN;
      }
    };
    match value {
      Value::Bool(yes) if one.holds == "bool" => return f64::from(u8::from(*yes)),
      Value::Number(number) if one.holds != "bool" && (base || !is_quantity || unit.is_some()) => {
        let count = number.as_f64().unwrap_or(f64::NAN);
        let count = if is_quantity && !base {
          whole(count * factor)
        } else {
          count
        };
        let valid = if one.holds == "int" || is_quantity {
          exact(count).is_some()
        } else {
          count.abs() < TOO_LARGE
        };
        if valid {
          return count;
        }
      }
      _ => {}
    }
    bad.rows.entry(i).or_insert_with(|| {
      let expected = match one.holds.as_str() {
        "bool" => "true or false".into(),
        "int" => "a whole number with magnitude below 2^53".into(),
        "float" => "a number with magnitude below 2^53".into(),
        q if unit.is_none() => format!("a {q} with a declared unit under units.{}", one.column()),
        q => format!("a {q} number with magnitude below 2^53 in base units"),
      };
      let code = match one.holds.as_str() {
        "bool" => "invalid_boolean",
        _ if is_quantity && unit.is_none() => "missing_unit",
        _ => "invalid_number",
      };
      Defect::new(code, &one.name, value.clone(), expected)
    });
    UNKNOWN
  };
  Cells::Numbers(values.iter().enumerate().map(number).collect())
}

/// No claimant of an id is the right one, whichever comes first.
fn refuse_repeated(batch: &Batch<'_>, bad: &mut Defects, is_repeated: impl Fn(&str) -> bool) {
  for (i, &id) in batch.ids.iter().enumerate() {
    if !id.is_empty() && is_repeated(id) {
      bad
        .rows
        .insert(i, Defect::new("duplicate_id", "id", id, "a unique id across all kinds"));
    }
  }
}

/// How many of the smallest unit one declared unit represents.
fn factor(schema: &Schema, one: &Property, unit: &Value) -> Result<f64, String> {
  let known = |units: &std::collections::HashMap<String, f64>| {
    let mut known: Vec<(&String, &f64)> = units.iter().collect();
    known.sort_by(|a, b| a.1.total_cmp(b.1).then(a.0.cmp(b.0)));
    known
      .iter()
      .map(|(unit, _)| unit.as_str())
      .collect::<Vec<_>>()
      .join(", ")
  };
  match schema.quantities.get(&one.holds) {
    None => Err("no unit for this property".into()),
    Some(units) => {
      let factor = unit.as_str().and_then(|unit| units.get(unit).copied());
      factor.ok_or_else(|| format!("a unit of {} ({})", one.holds, known(units)))
    }
  }
}

/// The nearest whole number, half away from zero.
pub(crate) fn whole(count: f64) -> f64 {
  let near = count.trunc();
  near + f64::from(i8::from(count - near >= 0.5) - i8::from(count - near <= -0.5))
}

/// Things that changed, and those that rows came for.
pub type Changed = (Vec<Thing>, Vec<Thing>);

/// Open a native JSON snapshot. Of a large one, rows become JSON values only
/// a batch at a time, also next to defects. Observe link rebuilding as in
/// [edit_observed]. A failed attempt never becomes visible to a caller.
///
/// # Errors
/// As [Map::new] or [edit].
#[cfg(not(target_arch = "wasm32"))]
pub fn open<F: FnOnce()>(schema: Schema, text: &str, before_links: impl FnOnce() -> F) -> Result<Map, String> {
  let mut map = Map::new(schema)?;
  if text.len() >= 1 << 20 {
    // Tables of plain lines have a faster reader, which takes no defects.
    if map.schema.properties.iter().all(Property::geometry)
      && let Some(given) = named::simple(&map.schema, text)
    {
      apply(&mut map, &Input::default(), given, before_links)?;
      return Ok(map);
    }
    if let Some(mut map) = snapshot::open(&map.schema, text) {
      map.edit = 1;
      let after_links = before_links();
      map.connect();
      after_links();
      return Ok(map);
    }
  }
  edit_observed(&mut map, text, before_links)?;
  Ok(map)
}

/// Apply a JSON update by id, then rebuild links. Always give
/// `"crs":"OGC:CRS84"`. Rows replace earlier values. Omitting a cell
/// can make it unknown. A bad drawing can remove the old row while
/// the edit succeeds. Inspect [`Map::validation`] after editing.
/// An omitted `covers` leaves the window alone. `null` clears it.
///
/// ```
/// # fn main() -> Result<(), String> {
/// use loxodrome_engine::map::Map;
/// use loxodrome_engine::rows;
/// use loxodrome_engine::schema::Schema;
/// # use serde_json::json;
/// # let mut layout = json!({"format":3,"crs":"OGC:CRS84","name":"park",
/// #     "version":1,"limits_by":[],"quantities":{},"kinds":[{"name":"gate",
/// #     "number":0,"is":[],"properties":[{"number":0,"name":"geometry",
/// #     "type":"point","optional":false,"link":"","at_least":0,
/// #     "required":true,"severity":"error"}]}]});
/// # layout["digest"] = json!(loxodrome_digest::of_layout(&layout));
/// # let layout = layout.to_string();
/// let mut map = Map::new(Schema::read(&layout)?)?;
/// let gate = r#"{"crs":"OGC:CRS84","gate":[{"id":"hill","geometry":[3,4]}]}"#;
/// rows::edit(&mut map, gate)?;
/// let id = map.ids.find("hill").unwrap();
/// assert_eq!(map.position(id, 0)?.lon_ndeg, 3);
/// rows::edit(&mut map, r#"{"crs":"OGC:CRS84","removed":["hill"]}"#)?;
/// assert!(map.ecef(id).is_empty());
/// # Ok(())
/// # }
/// ```
///
/// # Errors
/// A fatal decoding, table or coverage error leaves the map unchanged.
/// So does a map from [`Map::from_snapshot`] that left out a row, or a
/// piece of a map.
/// Recoverable row defects are reported separately.
pub fn edit(map: &mut Map, text: &str) -> Result<Changed, String> {
  edit_observed(map, text, || || ())
}

/// As [edit]. Call the observer before rebuilding links and the function
/// it returns just afterwards. Neither has access to the map.
///
/// # Errors
/// As [edit].
pub fn edit_observed<F: FnOnce()>(
  map: &mut Map,
  text: &str,
  before_links: impl FnOnce() -> F,
) -> Result<Changed, String> {
  map.check_editable()?;
  // Only the general reader retains the original field values for
  // comparison with an earlier anonymous row.
  let pending = map.omitted.iter().any(|o| o.repair.is_some());
  let simple = if pending {
    None
  } else {
    named::simple(&map.schema, text)
  };
  let mut all = Input::default();
  let given = if let Some(batch) = simple {
    batch
  } else {
    all = named::decode(text, map)?;
    all.header.sort_keys();
    all.header.values_mut().for_each(Value::sort_all_objects);
    read(&map.schema, &all)?
  };
  apply(map, &all, given, before_links)
}

fn window(map: &Map, claim: &Value) -> Result<Option<crate::map::Window>, String> {
  if claim.is_null() {
    return Ok(None);
  }
  let window = crate::map::Window::read(map, claim).map_err(|why| format!("covers: {why}"))?;
  Ok(Some(window))
}

fn apply<F: FnOnce()>(
  map: &mut Map,
  all: &Input,
  given: Given<'_>,
  before_links: impl FnOnce() -> F,
) -> Result<Changed, String> {
  // An omitted header leaves a live window alone. Replace it atomically
  // with the edit, or explicitly return to a complete map with null.
  let window = all.header.get("covers").map(|claim| window(map, claim)).transpose()?;
  let Given { mut tables, removed } = given;
  let mut edited = HashSet::with_capacity(tables.iter().map(|(t, _)| t.ids.len()).sum());
  let mut repeated = HashSet::new();
  for (batch, _) in &tables {
    for &id in &batch.ids {
      if !edited.insert(id) {
        repeated.insert(id);
      }
    }
  }
  if !repeated.is_empty() {
    for (batch, bad) in &mut tables {
      refuse_repeated(batch, bad, |id| repeated.contains(id));
    }
  }
  // Nothing can fail after this point.
  let new_window = map.ids.count() > 0 && window.is_some();
  if let Some(window) = window {
    map.window = window;
  }
  let first_table = map.ids.count() > 0 && tables.iter().any(|(batch, _)| map.missing_table(batch.kind).is_some());
  let previous = std::mem::take(&mut map.incomplete);
  let was_incomplete = !map.omitted.is_empty();
  map.restore_sources();
  for &kind in &all.withdrawn {
    map.withdraw(kind);
  }
  edited.extend(&removed);
  // Edits are upserts by id. A row number has meaning only inside
  // its submission. A new id can account for one matching occurrence.
  let mut claimed = HashSet::new();
  let mut omitted = std::mem::take(&mut map.omitted);
  omitted.retain(|o| {
    if let Some(repair) = &o.repair {
      let name = map.schema.table(o.kind);
      return !all.tables.get(name).and_then(Option::as_ref).is_some_and(|rows| {
        rows.iter().any(|row| {
          let Some(id) = row.id.as_str() else { return false };
          row.values == **repair
            && row.malformed.is_none()
            && crate::map::check_id(id).is_ok()
            && !repeated.contains(id)
            && map.new_row_id(id)
            && claimed.insert(id)
        })
      });
    }
    o.finding["subjects"].as_array().is_some_and(Vec::is_empty) || !edited.contains(o.id.as_str())
  });
  map.omitted = omitted;
  let mut changed = map.remove(&removed);
  let mut came = Vec::new();
  for (batch, bad) in tables {
    came.extend(map.add_rows(&batch, bad));
  }
  changed.extend(&came);
  map.edit += 1;
  let after_links = before_links();
  changed.extend(map.connect());
  after_links();
  // New uncertainty can affect empty searches, absent links and lists
  // that nobody read before. Live hosts must reconsider them after repairs too.
  if new_window
    || first_table
    || !all.withdrawn.is_empty()
    || previous != map.incomplete
    || was_incomplete
    || !map.omitted.is_empty()
  {
    changed.extend(0..map.ids.count() as Thing);
    came.extend(0..map.ids.count() as Thing);
  }
  for some in [&mut changed, &mut came] {
    some.sort_unstable();
    some.dedup();
  }
  Ok((changed, came))
}

/// Restore live rows in base units. Missing required values and bad surveys
/// have their original diagnostics alongside them in the snapshot.
pub(crate) fn restore(map: &mut Map, kind: u8, values: &[&RawValue]) -> Result<(), String> {
  let mut rows = Vec::with_capacity(values.len());
  for raw in values {
    let value =
      loxodrome_digest::json::read(raw.get()).map_err(|e| format!("Invalid live row in the kept map: {e}"))?;
    let Value::Object(mut row) = value else {
      return Err("Invalid live row in the kept map.".into());
    };
    let id = row.remove("id").ok_or("Missing id in the kept map.")?;
    rows.push(Drawn {
      id,
      values: row,
      malformed: None,
    });
  }
  let (batch, bad) = table(&map.schema, kind, &rows, &Row::new(), true);
  if !bad.rows.is_empty() {
    return Err("Invalid live row in the kept map.".into());
  }
  let mut ids = HashSet::new();
  for &id in &batch.ids {
    if !ids.insert(id) || map.ids.find(id).is_some_and(|t| map.kind(t) != NOT_HERE) {
      return Err("Repeated live id in the kept map.".into());
    }
  }
  map.add_rows(&batch, bad);
  if !map.omitted.is_empty() {
    return Err("Invalid id or drawing in the kept map.".into());
  }
  Ok(())
}

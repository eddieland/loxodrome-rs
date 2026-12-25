//! Maps as rows, with names and units: what a person or another program writes.
//!
//! ```json
//! {"units": {"swing": {"height": "m"}},
//!  "swing": [{"id": "A", "at": [[10000000000, 20000000000], …], "heights_mm": [0, …], "height": 2.5}],
//!  "removed": ["B"]}
//! ```
//!
//! Positions are latitude and longitude in billionths of a degree. A quantity
//! has its unit under `units`. `null` says that a thing has none. What a row
//! does not name, nobody knows.

use std::collections::HashSet;

use serde_json::{Map as Object, Value};

use crate::map::{Batch, Cells, EMPTY, Map, Text, Thing, UNKNOWN};
use crate::schema::{Property, Schema};

/// Whole numbers from here on are not kept exactly.
pub(crate) const TOO_LARGE: f64 = 9_007_199_254_740_992.0;

type Row = Object<String, Value>;

/// Rows of a map, with the numbers of the schema.
struct Given<'a> {
  tables: Vec<Batch<'a>>,
  removed: Vec<&'a str>,
}

fn read<'a>(schema: &Schema, all: &'a Row) -> Result<Given<'a>, String> {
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
  // By name, so that the same things get the same numbers everywhere.
  let mut names: Vec<&String> = all
    .keys()
    .filter(|name| !["units", "removed"].contains(&name.as_str()))
    .collect();
  names.sort_unstable();
  for name in units.keys().filter(|name| !all.contains_key(*name)) {
    schema.kind(name)?;
  }
  for name in names {
    let kind = schema.kind(name)?;
    let rows: Option<Vec<&Row>> = all[name]
      .as_array()
      .and_then(|rows| rows.iter().map(Value::as_object).collect());
    let rows = rows.ok_or_else(|| format!("{name}: write a list of things, each with its `id`"))?;
    let of_kind = units.get(name).map_or(Some(&nothing), Value::as_object);
    let of_kind = of_kind.ok_or_else(|| format!("{name}: `units` has the unit of each property by its name"))?;
    given.tables.push(table(schema, kind, &rows, of_kind)?);
  }
  Ok(given)
}

fn table<'a>(schema: &Schema, kind: u8, rows: &[&'a Row], units: &Row) -> Result<Batch<'a>, String> {
  let name = schema.table(kind);
  let mut batch = Batch {
    kind,
    starts: vec![0],
    ..Batch::default()
  };
  for row in rows {
    let id = row.get("id").and_then(Value::as_str);
    let id = id.ok_or_else(|| format!("{name}: an id is a text, not {}", row.get("id").unwrap_or(&Value::Null)))?;
    batch.ids.push(id);
    positions(&mut batch, row).ok_or_else(|| {
      format!(
        "{name} {id}: `at` is a list of positions, also for a point, each `[latitude, longitude]` in billionths of a degree, and `heights_mm` has a whole number for each"
      )
    })?;
    for key in row
      .keys()
      .filter(|key| !["id", "at", "heights_mm"].contains(&key.as_str()))
    {
      let one = property(schema, kind, key)?;
      if row.keys().filter(|key| one.is_called(key)).count() > 1 {
        return Err(format!("{name} {id} has {} under two of its names", one.name));
      }
    }
  }
  for key in units.keys() {
    let one = property(schema, kind, key)?;
    if units.keys().filter(|key| one.is_called(key)).count() > 1 {
      return Err(format!("{} has a unit under two of its names", one.column()));
    }
  }
  for one in schema.of(kind).filter(|one| one.reverse_of.is_none()) {
    let values: Vec<Option<&Value>> = rows.iter().map(|row| named(row, one)).collect();
    let cells = if !one.link.is_empty() {
      links(one, &values)?
    } else if one.holds == "str" {
      if let Some(unit) = named(units, one) {
        return Err(format!("{} has no unit, and the data says {unit}", one.column()));
      }
      texts(one, &values)?
    } else {
      numbers(schema, one, &values, named(units, one))?
    };
    batch.cells.push((one.number, cells));
  }
  Ok(batch)
}

/// Take the positions of a row. Nothing if they do not fit together.
fn positions(batch: &mut Batch<'_>, row: &Row) -> Option<()> {
  if let Some(at) = row.get("at") {
    for at in at.as_array()? {
      let [lat, lon] = &at.as_array()?[..] else { return None };
      batch.lat_ndeg.push(lat.as_i64()?);
      batch.lon_ndeg.push(lon.as_i64()?);
    }
  }
  let count = batch.lat_ndeg.len();
  let heights = row.get("heights_mm").filter(|heights| !heights.is_null());
  batch.has_heights.push(heights.is_some());
  if let Some(heights) = heights {
    for height in heights.as_array()? {
      batch.heights_mm.push(i32::try_from(height.as_i64()?).ok()?);
    }
    if batch.heights_mm.len() != count {
      return None;
    }
  }
  batch.heights_mm.resize(count, 0);
  batch.starts.push(count as u32);
  Some(())
}

/// The property that data has under this name.
fn property<'a>(schema: &'a Schema, kind: u8, key: &str) -> Result<&'a Property, String> {
  let name = schema.table(kind);
  let Some(one) = schema.of(kind).find(|one| one.is_called(key)) else {
    let known = schema.of(kind).filter(|one| one.reverse_of.is_none());
    let known: Vec<&str> = known.map(|one| one.name.as_str()).collect();
    return Err(format!("{name} has no property {key:?}. It has: {}", known.join(", ")));
  };
  match &one.reverse_of {
    Some(turned) => Err(format!(
      "{} follows from {turned}, so data does not give it",
      one.column()
    )),
    None => Ok(one),
  }
}

/// What stands under the name of a property, or under an old one.
fn named<'a>(row: &'a Row, one: &Property) -> Option<&'a Value> {
  let mut old = one.old_names.iter();
  row.get(&one.name).or_else(|| old.find_map(|name| row.get(name)))
}

fn links<'a>(one: &Property, values: &[Option<&'a Value>]) -> Result<Cells<'a>, String> {
  let (mut ranges, mut ids) = (Vec::new(), Vec::new());
  for value in values {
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
        ids.extend(some.ok_or_else(|| format!("{} is {what}, not {value}", one.column()))?);
        ranges.push(Some((first, ids.len() as u32 - first)));
        continue;
      }
    }
    ranges.push(None);
  }
  Ok(Cells::Links(ranges, ids))
}

fn wrong(one: &Property, value: &Value) -> String {
  let holds = match one.holds.as_str() {
    "str" => "text",
    "int" => "whole number",
    "float" => "number",
    "bool" => "true or false",
    quantity => quantity,
  };
  format!("{} holds {holds:?}, and the data has {value}", one.column())
}

fn texts<'a>(one: &Property, values: &[Option<&'a Value>]) -> Result<Cells<'a>, String> {
  let text = |value: &Option<&'a Value>| match value {
    None => Ok(Text::Unknown),
    Some(Value::Null) if one.optional => Ok(Text::Empty),
    Some(Value::Null) => Ok(Text::Unknown),
    Some(Value::String(text)) => Ok(Text::Is(text)),
    Some(value) => Err(wrong(one, value)),
  };
  values.iter().map(text).collect::<Result<_, _>>().map(Cells::Texts)
}

fn numbers(
  schema: &Schema,
  one: &Property,
  values: &[Option<&Value>],
  unit: Option<&Value>,
) -> Result<Cells<'static>, String> {
  let some = values.iter().flatten().any(|value| !value.is_null());
  let factor = if some || unit.is_some() {
    factor(schema, one, unit)?
  } else {
    1.0
  };
  let is_quantity = schema.quantities.contains_key(&one.holds);
  let number = |value: &Option<&Value>| match value {
    None => Ok(UNKNOWN),
    Some(Value::Null) if one.optional => Ok(EMPTY),
    Some(Value::Null) => Ok(UNKNOWN),
    Some(Value::Bool(yes)) if one.holds == "bool" => Ok(f64::from(u8::from(*yes))),
    Some(Value::Number(number)) if one.holds != "bool" => {
      let count = number.as_f64().unwrap_or(f64::NAN);
      let count = if is_quantity { whole(count * factor) } else { count };
      if count.abs() < TOO_LARGE && (one.holds != "int" || count.fract() == 0.0) {
        Ok(count)
      } else {
        Err(wrong(one, &Value::Number(number.clone())))
      }
    }
    Some(value) => Err(wrong(one, value)),
  };
  values.iter().map(number).collect::<Result<_, _>>().map(Cells::Numbers)
}

/// What a value of the data counts in the smallest unit. Refuses a quantity
/// without its unit.
fn factor(schema: &Schema, one: &Property, unit: Option<&Value>) -> Result<f64, String> {
  let column = one.column();
  let known = |units: &std::collections::HashMap<String, f64>| {
    let mut known: Vec<(&String, &f64)> = units.iter().collect();
    known.sort_by(|a, b| a.1.total_cmp(b.1).then(a.0.cmp(b.0)));
    known
      .iter()
      .map(|(unit, _)| unit.as_str())
      .collect::<Vec<_>>()
      .join(", ")
  };
  match (schema.quantities.get(&one.holds), unit) {
    (None, None) => Ok(1.0),
    (None, Some(unit)) => Err(format!("{column} has no unit, and the data says {unit}")),
    (Some(_), None) => Err(format!(
      "{column} comes without a unit. Say under `units` which one the numbers are in, such as {:?}",
      one.unit.as_deref().unwrap_or_default()
    )),
    (Some(units), Some(unit)) => {
      let factor = unit.as_str().and_then(|unit| units.get(unit).copied());
      factor.ok_or_else(|| format!("{column} comes in {unit}. A {} can be in: {}", one.holds, known(units)))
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

/// Add, replace and take away things, and connect them. If it does not fit,
/// the map stays as it was.
///
/// # Errors
/// Says what does not fit.
pub fn edit(map: &mut Map, text: &str) -> Result<Changed, String> {
  let all: Row = serde_json::from_str(text).map_err(|error| format!("these are no rows: {error}"))?;
  let Given { tables, removed } = read(&map.schema, &all)?;
  let mut edited = HashSet::new();
  if let Some(twice) = tables
    .iter()
    .flat_map(|table| &table.ids)
    .find(|id| !edited.insert(**id))
  {
    return Err(format!("{twice} appears twice"));
  }
  for table in &tables {
    map.fits(table)?;
  }
  // From here on nothing is refused.
  edited.extend(&removed);
  let mut changed = map.remove(&removed);
  let mut came = Vec::new();
  let mut problems = std::mem::take(&mut map.problems);
  problems.retain(|(id, _)| !edited.contains(id.as_str()));
  for table in &tables {
    came.extend(map.add(table)?);
  }
  problems.append(&mut map.problems);
  changed.extend(&came);
  changed.extend(map.connect());
  // All links are looked at again each time.
  map.link_problems = std::mem::replace(&mut map.problems, problems);
  for some in [&mut changed, &mut came] {
    some.sort_unstable();
    some.dedup();
  }
  Ok((changed, came))
}

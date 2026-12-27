//! Maps as rows, with names and units: what a person or another program writes.
//!
//! ```json
//! {"units": {"swing": {"height": "m"}},
//!  "swing": [{"id": "A", "at": [[10000000000, 20000000000], …], "heights_mm": [0, …], "height": 2.5}],
//!  "removed": ["B"]}
//! ```
//!
//! Positions are latitude and longitude in units of 10⁻⁹ degrees. A quantity
//! has its unit under `units`. `null` says that a thing has none. What a row
//! does not name, nobody knows.

mod refusal;
use std::collections::{BTreeMap, HashSet};

pub use refusal::{fatal, refused};
use serde::de::{MapAccess, Visitor};
use serde::{Deserialize, Deserializer};
use serde_json::{Map as Object, Value};

use crate::map::{Batch, Cells, Defect, Defects, EMPTY, Map, Text, Thing, UNKNOWN};
use crate::schema::{Property, Schema};

/// Whole numbers from here on are not kept exactly.
pub(crate) const TOO_LARGE: f64 = 9_007_199_254_740_992.0;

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

/// Read each position as two integers, without a JSON array of its own.
#[derive(Default, Deserialize)]
struct Drawn {
  #[serde(default)]
  id: Value,
  #[serde(default)]
  at: Vec<[i64; 2]>,
  heights_mm: Option<Vec<i32>>,
  #[serde(flatten)]
  values: Row,
  #[serde(skip)]
  malformed: Option<Box<Value>>,
}

/// Keep the rest of an anonymous object only while it awaits an id.
/// The trusted outline and kind are already stored with the omission.
#[derive(Debug, Clone)]
pub(crate) struct Repair {
  values: Row,
  heights_mm: Option<Vec<i32>>,
}

#[derive(Default)]
struct Input {
  header: Row,
  // By name, so that the same things get the same numbers everywhere.
  tables: BTreeMap<String, Option<Vec<Drawn>>>,
}

// Only the two names in the header are known before we read the map.
impl<'de> Visitor<'de> for Input {
  type Value = Self;
  fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
    f.write_str("rows of each kind")
  }
  fn visit_map<A: MapAccess<'de>>(mut self, mut map: A) -> Result<Self, A::Error> {
    while let Some(name) = map.next_key::<String>()? {
      if matches!(name.as_str(), "units" | "removed") {
        self.header.insert(name, map.next_value()?);
      } else {
        self.tables.insert(name, Some(map.next_value()?));
      }
    }
    Ok(self)
  }
}

fn decode(text: &str) -> Result<Input, String> {
  let mut parser = serde_json::Deserializer::from_str(text);
  if let Ok(input) = parser.deserialize_map(Input::default())
    && parser.end().is_ok()
  {
    return Ok(input);
  }
  // Read malformed rows as ordinary JSON to report the same id and the
  // first problem in schema order. Repeated keys take their last value.
  let all: Row = serde_json::from_str(text).map_err(|error| format!("these are no rows: {error}"))?;
  let mut input = Input::default();
  for (name, value) in all {
    if matches!(name.as_str(), "units" | "removed") {
      input.header.insert(name, value);
      continue;
    }
    let row = |value: Value| {
      if value.is_object()
        && let Ok(row) = Drawn::deserialize(&value)
      {
        return row;
      }
      Drawn {
        id: value["id"].clone(),
        at: Vec::deserialize(&value["at"]).unwrap_or_default(),
        values: value.as_object().cloned().unwrap_or_default(),
        malformed: Some(Box::new(value)),
        ..Drawn::default()
      }
    };
    let table = match value {
      Value::Array(rows) => Some(rows.into_iter().map(row).collect()),
      _ => None,
    };
    input.tables.insert(name, table);
  }
  Ok(input)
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
  for name in units
    .keys()
    .filter(|name| !all.contains_key(*name) && !input.tables.contains_key(*name))
  {
    schema.kind(name)?;
  }
  for (name, data) in &input.tables {
    let kind = schema.kind(name)?;
    let rows = data
      .as_deref()
      .ok_or_else(|| format!("{name}: write a list of things, each with its `id`"))?;
    let of_kind = units.get(name).map_or(Some(&nothing), Value::as_object);
    let of_kind = of_kind.ok_or_else(|| format!("{name}: `units` has the unit of each property by its name"))?;
    given.tables.push(table(schema, kind, rows, of_kind)?);
  }
  Ok(given)
}

fn table<'a>(schema: &Schema, kind: u8, rows: &'a [Drawn], units: &Row) -> Result<(Batch<'a>, Defects), String> {
  let mut batch = Batch {
    kind,
    starts: vec![0],
    ..Batch::default()
  };
  let mut bad = Defects::default();
  for (i, row) in rows.iter().enumerate() {
    batch.ids.push(row.id.as_str().unwrap_or_default());
    if batch.ids[i].is_empty() && row.malformed.is_none() && !row.at.is_empty() {
      bad.repairs.insert(
        i,
        Box::new(Repair {
          values: row.values.clone(),
          heights_mm: row.heights_mm.clone(),
        }),
      );
    }
    if !row.id.is_string() && row.malformed.as_ref().is_none_or(|raw| raw.is_object()) {
      bad
        .rows
        .insert(i, Defect::new("invalid_id", "id", row.id.clone(), "a text id"));
    } else if let Some(raw) = &row.malformed {
      let defect = if !raw.is_object() {
        Defect::new("invalid_row", "row", raw.as_ref().clone(), "an object with an id")
      } else if let Some(given) = raw
        .get("heights_mm")
        .filter(|v| !v.is_null() && Vec::<i32>::deserialize(*v).is_err())
      {
        Defect::new(
          "invalid_height",
          "heights_mm",
          given.clone(),
          "one whole millimeter height per position",
        )
      } else {
        Defect::new(
          "invalid_position",
          "at",
          raw["at"].clone(),
          "a list of [latitude, longitude] integer pairs",
        )
      };
      bad.rows.insert(i, defect);
    }
    if positions(&mut batch, row).is_none() {
      bad.rows.entry(i).or_insert_with(|| {
        Defect::new(
          "height_count",
          "heights_mm",
          serde_json::json!(row.heights_mm),
          format!("{} heights, one per position", row.at.len()),
        )
      });
      batch.heights_mm.resize(batch.lat_ndeg.len(), 0);
      batch.starts.push(batch.lat_ndeg.len() as u32);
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
  for key in units.keys() {
    property(schema, kind, key)?;
  }
  for one in schema.of(kind).filter(|one| one.reverse_of.is_none()) {
    let values: Vec<Option<&Value>> = rows.iter().map(|row| row.values.get(&one.name)).collect();
    let cells = if !one.link.is_empty() {
      links(one, &values, &mut bad)
    } else if one.holds == "str" {
      if let Some(unit) = units.get(&one.name) {
        return Err(format!("{} has no unit, and the data says {unit}", one.column()));
      }
      texts(one, &values, &mut bad)
    } else {
      numbers(schema, one, &values, units.get(&one.name), &mut bad)
    };
    batch.cells.push((one.number, cells));
  }
  Ok((batch, bad))
}

/// Take the positions of a row. Nothing if they do not fit together.
fn positions(batch: &mut Batch<'_>, row: &Drawn) -> Option<()> {
  for &[lat, lon] in &row.at {
    batch.lat_ndeg.push(lat);
    batch.lon_ndeg.push(lon);
  }
  let count = batch.lat_ndeg.len();
  batch.has_heights.push(row.heights_mm.is_some());
  if let Some(heights) = &row.heights_mm {
    if heights.len() != row.at.len() {
      return None;
    }
    batch.heights_mm.extend_from_slice(heights);
  } else {
    batch.heights_mm.resize(count, 0);
  }
  batch.starts.push(count as u32);
  Some(())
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
      Value::Number(number) if one.holds != "bool" && (!is_quantity || unit.is_some()) => {
        let count = number.as_f64().unwrap_or(f64::NAN);
        let count = if is_quantity { whole(count * factor) } else { count };
        if count.abs() < TOO_LARGE && (one.holds != "int" || count.fract() == 0.0) {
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

/// Add, replace and take away things, and connect them. If it does not fit,
/// the map stays as it was.
///
/// # Errors
/// Says what does not fit.
pub fn edit(map: &mut Map, text: &str) -> Result<Changed, String> {
  apply(map, text, false)
}

// Examples deliberately test an absent end. Workers receive partial tables
// whose links have already been checked against the complete source.
pub(crate) fn partial(map: &mut Map, text: &str) -> Result<Changed, String> {
  apply(map, text, true)
}

fn apply(map: &mut Map, text: &str, partial: bool) -> Result<Changed, String> {
  let mut all = decode(text)?;
  all.header.sort_keys();
  all.header.values_mut().for_each(Value::sort_all_objects);
  let Given { mut tables, removed } = read(&map.schema, &all)?;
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
      for (i, &id) in batch.ids.iter().enumerate() {
        if repeated.contains(id) && !id.is_empty() {
          bad
            .rows
            .insert(i, Defect::new("duplicate_id", "id", id, "a unique id across all kinds"));
        }
      }
    }
  }
  // Nothing can fail after this point.
  let first_table = map.ids.count() > 0 && tables.iter().any(|(batch, _)| map.missing_table(batch.kind).is_some());
  let previous = std::mem::take(&mut map.incomplete);
  let was_incomplete = !map.omitted.is_empty();
  map.restore_sources();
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
          row.at == o.at
            && row.values == repair.values
            && row.heights_mm == repair.heights_mm
            && row.malformed.is_none()
            && crate::map::check_id(id).is_ok()
            && !repeated.contains(id)
            && map
              .ids
              .find(id)
              .is_none_or(|thing| map.kind(thing) == crate::map::NOT_HERE)
            && claimed.insert(id)
        })
      });
    }
    o.problem["id"].is_null() || !edited.contains(o.id.as_str())
  });
  map.omitted = omitted;
  map
    .bad_units
    .retain(|(thing, _), _| !edited.contains(map.ids.name(*thing)));
  let mut changed = map.remove(&removed);
  let mut came = Vec::new();
  for (batch, bad) in tables {
    came.extend(map.add_rows(&batch, bad));
  }
  changed.extend(&came);
  map.edit += 1;
  changed.extend(map.connect_rows(partial));
  // New uncertainty can affect empty searches, absent links and lists
  // that nobody read before. Live hosts must reconsider them after repairs too.
  if first_table || previous != map.incomplete || was_incomplete || !map.omitted.is_empty() {
    changed.extend(0..map.ids.count() as Thing);
    came.extend(0..map.ids.count() as Thing);
  }
  for some in [&mut changed, &mut came] {
    some.sort_unstable();
    some.dedup();
  }
  Ok((changed, came))
}

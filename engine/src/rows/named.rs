//! The frame belongs to the entire edit, including a removal.
//! A bad survey with a sound plan is evidence on a live row.
use serde::Deserializer;
use serde::de::{DeserializeSeed, Error, MapAccess, SeqAccess, Visitor};
use serde_json::{Value, json};

use super::{Batch, Cells, Defect, Defects, Drawn, Given, Input, Ordinate, Property, Schema, UNKNOWN, integer};
use crate::map::ABSENT;

const CRS: &str = "OGC:CRS84";

pub(super) fn decode(text: &str, map: &super::Map) -> Result<Input, String> {
  let Value::Object(mut all) = loxodrome_digest::json::located(text)
    .map_err(|(e, path)| super::refusal::invalid_json(&map.schema, text, &e, &path))?
  else {
    return Err("these are no rows. Supply a JSON object of tables with a crs.".into());
  };
  match all.remove("crs") {
    Some(Value::String(s)) if s == CRS => (),
    Some(Value::Object(_)) => return Err("Flat coordinate systems are not built yet.".into()),
    frame => {
      let given = match frame {
        Some(Value::String(s)) => format!("{s:?}"),
        _ => "no readable crs".into(),
      };
      return Err(format!(
        "The map gives {given} and the schema requires OGC:CRS84 (longitude then latitude)."
      ));
    }
  }
  let mut input = Input::default();
  for (key, v) in all {
    if matches!(key.as_str(), "units" | "removed" | "covers") {
      input.header.insert(key, v);
      continue;
    }
    // Only an edit can withdraw a table. Keep rejecting null tables in
    // snapshots.
    if v.is_null() {
      let kind = map.schema.kind(&key)?;
      if map.edit > 0 || map.missing_table(kind).is_none() {
        input.withdrawn.push(kind);
        continue;
      }
    }
    let table = if let Value::Array(rows) = v {
      Some(
        rows
          .into_iter()
          .map(|row| match row {
            Value::Object(mut values) => Drawn {
              id: values.remove("id").unwrap_or_default(),
              values,
              ..Drawn::default()
            },
            other => Drawn {
              malformed: Some(Box::new(other)),
              ..Drawn::default()
            },
          })
          .collect(),
      )
    } else {
      None
    };
    input.tables.insert(key, table);
  }
  Ok(input)
}

pub(super) fn required(batch: &mut Batch<'_>, p: &Property, values: &[Option<&Value>]) -> Cells<'static> {
  let numbers = values
    .iter()
    .enumerate()
    .map(|(i, v)| {
      if let Some(n) = v.and_then(integer) {
        return n as f64;
      }
      let why = if v.is_none_or(Value::is_null) {
        "required whole number is absent"
      } else {
        "invalid whole number or outside the exact range"
      };
      batch.survey.fail(i, batch.ids[i], p, None, why.into());
      UNKNOWN
    })
    .collect();
  Cells::Numbers(numbers)
}

fn scaled(p: &Property, z: i64) -> Option<i64> {
  let factor = match p.unit.as_deref()? {
    "m" => 1_000_000,
    "mm" => 1000,
    "um" => 1,
    _ => return None,
  };
  valid_height(z.checked_mul(factor)?)
}

fn valid_height(z: i64) -> Option<i64> {
  (-2_147_483_648_000..=2_147_483_647_000).contains(&z).then_some(z)
}

pub(super) fn plan(schema: &Schema, row: &Drawn, i: usize, batch: &mut Batch<'_>, bad: &mut Defects, base: bool) {
  if let Some(p) = schema.of(batch.kind).find(|p| p.geometry()) {
    let raw = row.values.get(&p.name).unwrap_or(&Value::Null);
    if !raw.is_null() || p.required {
      let first = batch.lat_ndeg.len();
      if let Err(why) = read_line(raw, p, batch, i, base) {
        batch.lon_ndeg.truncate(first);
        batch.lat_ndeg.truncate(first);
        batch.survey.heights.truncate(first);
        bad
          .rows
          .entry(i)
          .or_insert_with(|| Defect::new("geometry", &p.name, raw.clone(), why));
      }
    }
  }
  batch.starts.push(batch.lat_ndeg.len() as u32);
}

fn read_line(raw: &Value, p: &Property, batch: &mut Batch<'_>, row: usize, base: bool) -> Result<(), String> {
  let vertices: &[Value] = match p.holds.as_str() {
    "point" => std::slice::from_ref(raw),
    "polygon" => raw
      .as_object()
      .filter(|o| o.len() == 1)
      .and_then(|o| o.get("shell"))
      .and_then(Value::as_array)
      .filter(|v| v.len() >= 3)
      .ok_or("a polygon needs a shell with three corners and no holes")?,
    _ => raw
      .as_array()
      .filter(|v| v.len() >= 2)
      .ok_or("a line needs at least two vertices")?,
  };
  let mut invalid = 0;
  let mut first = None;
  for (i, vertex) in vertices.iter().enumerate() {
    let point = vertex
      .as_array()
      .filter(|v| v.len() == 2 || (v.len() == 3 && p.survey() != 0))
      .ok_or_else(|| format!("vertex {i} does not match {}", p.holds))?;
    let read = |value: &Value| value.as_number().and_then(super::coordinate);
    let (Some(x), Some(y)) = (read(&point[0]), read(&point[1])) else {
      return Err(format!("vertex {i} needs integer longitude then latitude in ndeg"));
    };
    batch.lon_ndeg.push(x);
    batch.lat_ndeg.push(y);
    if p.survey() != 0 {
      let z = point
        .get(2)
        .and_then(integer)
        .and_then(|n| if base { valid_height(n) } else { scaled(p, n) });
      if base && z.is_none() && point.get(2) != Some(&Value::Null) {
        return Err("expected a height in whole micrometres or null".into());
      }
      if z.is_none() && !(p.survey() == 2 && point.get(2) == Some(&Value::Null)) {
        invalid += 1;
        first.get_or_insert((i, x, y, point.get(2)));
      }
      batch.survey.heights.push(z.unwrap_or(ABSENT));
    }
  }
  if let Some((i, x, y, sample)) = first {
    let pin = json!({"lon_ndeg":x,"lat_ndeg":y});
    let unit = p.unit.as_deref().unwrap_or_default();
    let detail = match sample {
      None | Some(Value::Null) => format!("vertex {i} has an absent height in {unit}"),
      Some(value) if value.as_f64().is_some_and(|n| n.fract() != 0.0) => {
        format!("vertex {i} has height {value} {unit}. {}", super::advice::height(unit))
      }
      _ => format!("vertex {i} has an invalid height in {unit}"),
    };
    batch.survey.fail(
      row,
      batch.ids[row],
      p,
      Some((vertices.len() - invalid, vertices.len(), pin)),
      detail,
    );
  }
  Ok(())
}

// Borrow unescaped ids and stream the common line-only table straight into
// columns. On an irregular row, use the general reader for source diagnostics.
pub(super) fn simple<'a>(schema: &Schema, text: &'a str) -> Option<Given<'a>> {
  let mut d = serde_json::Deserializer::from_str(text);
  let input = d.deserialize_map(Tables(schema)).ok()?;
  d.end().ok()?;
  Some(input)
}

struct Tables<'s>(&'s Schema);
impl<'de> Visitor<'de> for Tables<'_> {
  type Value = Given<'de>;
  fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
    f.write_str("park tables")
  }
  fn visit_map<A: MapAccess<'de>>(self, mut map: A) -> Result<Self::Value, A::Error> {
    let mut frame = false;
    let mut tables = std::collections::BTreeMap::new();
    while let Some(name) = map.next_key::<&str>()? {
      if name == "crs" {
        if frame || map.next_value::<&str>()? != CRS {
          return Err(A::Error::custom("crs"));
        }
        frame = true;
        continue;
      }
      let k = self.0.kind(name).map_err(A::Error::custom)?;
      let mut columns = self.0.of(k);
      let p = columns
        .next()
        .filter(|p| p.geometry() && p.holds.starts_with("line") && columns.next().is_none())
        .ok_or_else(|| A::Error::custom("properties"))?;
      let mut batch = Batch {
        kind: k,
        starts: vec![0],
        ..Batch::default()
      };
      map.next_value_seed(Rows(p, &mut batch))?;
      if tables.insert(name, (batch, Defects::default())).is_some() {
        return Err(A::Error::custom("repeated table"));
      }
    }
    if !frame {
      return Err(A::Error::custom("crs"));
    }
    Ok(Given {
      tables: tables.into_values().collect(),
      removed: Vec::new(),
    })
  }
}

struct Rows<'a, 'de>(&'a Property, &'a mut Batch<'de>);
struct RowSeed<'a, 'de>(&'a Property, &'a mut Batch<'de>);
struct Vertices<'a, 'de>(&'a Property, &'a mut Batch<'de>);

macro_rules! seed {
  ($name:ident,$method:ident) => {
    impl<'de> DeserializeSeed<'de> for $name<'_, 'de> {
      type Value = ();
      fn deserialize<D: Deserializer<'de>>(self, d: D) -> Result<(), D::Error> {
        d.$method(self)
      }
    }
  };
}
seed!(Rows, deserialize_seq);
seed!(RowSeed, deserialize_map);
seed!(Vertices, deserialize_seq);

impl<'de> Visitor<'de> for Rows<'_, 'de> {
  type Value = ();
  fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
    f.write_str("rows")
  }
  fn visit_seq<A: SeqAccess<'de>>(self, mut rows: A) -> Result<(), A::Error> {
    while rows.next_element_seed(RowSeed(self.0, self.1))?.is_some() {}
    Ok(())
  }
}

impl<'de> Visitor<'de> for RowSeed<'_, 'de> {
  type Value = ();
  fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
    f.write_str("one line")
  }
  fn visit_map<A: MapAccess<'de>>(self, mut map: A) -> Result<(), A::Error> {
    let mut id = None;
    let mut plan = false;
    while let Some(name) = map.next_key::<&str>()? {
      if name == "id" && id.is_none() {
        id = Some(map.next_value::<&str>()?);
      } else if self.0.name == name && !plan {
        map.next_value_seed(Vertices(self.0, self.1))?;
        plan = true;
      } else {
        return Err(A::Error::custom("other field"));
      }
    }
    if !plan {
      return Err(A::Error::custom("absent line"));
    }
    self
      .1
      .ids
      .push(id.filter(|s| !s.is_empty()).ok_or_else(|| A::Error::custom("id"))?);
    self.1.starts.push(self.1.lat_ndeg.len() as u32);
    Ok(())
  }
}

impl<'de> Visitor<'de> for Vertices<'_, 'de> {
  type Value = ();
  fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
    f.write_str("vertices")
  }
  fn visit_seq<A: SeqAccess<'de>>(self, mut vertices: A) -> Result<(), A::Error> {
    let first = self.1.lat_ndeg.len();
    if self.0.survey() == 0 {
      while let Some([Ordinate(x), Ordinate(y)]) = vertices.next_element::<[Ordinate; 2]>()? {
        self.1.lon_ndeg.push(x);
        self.1.lat_ndeg.push(y);
      }
    } else {
      while let Some((Ordinate(x), Ordinate(y), z)) =
        vertices.next_element::<(Ordinate, Ordinate, Option<Ordinate>)>()?
      {
        let height = match z {
          None if self.0.survey() == 2 => ABSENT,
          _ => z
            .and_then(|Ordinate(v)| scaled(self.0, v))
            .ok_or_else(|| A::Error::custom("height"))?,
        };
        self.1.lon_ndeg.push(x);
        self.1.lat_ndeg.push(y);
        self.1.survey.heights.push(height);
      }
    }
    if self.1.lat_ndeg.len() - first < 2 {
      return Err(A::Error::custom("short line"));
    }
    Ok(())
  }
}

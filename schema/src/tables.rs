//! What a person writes: one TOML file, a table for each kind and each
//! property.

use std::collections::HashMap;

use loxodrome_engine::schema::Crs;
use toml::Spanned;
use toml::de::{DeTable, DeValue};

use crate::layout::{BUILT_IN, Held, Kind, Layout, Measure, PLAIN, Property, Units, built_in, list, table};

const TOP: [&str; 8] = [
  "shared",
  "crs",
  "name",
  "version",
  "limits_by",
  "quantity",
  "kind",
  "measure",
];
const OF_KIND: [&str; 2] = ["is", "about"];
const OF_PROPERTY: [&str; 13] = [
  "datum",
  "required",
  "severity",
  "height_severity",
  "holds",
  "unit",
  "choice",
  "link",
  "links",
  "reverse",
  "at_least",
  "may_be_none",
  "about",
];

type Table<'a> = DeTable<'a>;
type Value<'a> = Spanned<DeValue<'a>>;

/// Where each quantity, kind, property and `limits_by` begins, by the name that
/// a message has for it.
pub type Lines = HashMap<String, usize>;

struct File<'a> {
  name: &'a str,
  text: &'a str,
}

/// Read the file, without a look at whether it fits together.
///
/// # Errors
/// Names the file and the line.
pub fn read(name: &str, text: &str) -> Result<(Layout, Lines), String> {
  let file = File { name, text };
  let parsed = DeTable::parse(text).map_err(|error| {
    let span = error.span().unwrap_or_default();
    // The text for longitude and latitude beside the table of a flat frame.
    if error.message() == "duplicate key" && text.get(span.clone()) == Some("crs") {
      return file.at(
        span.start,
        "crs stands here twice. Keep crs = \"OGC:CRS84\" or the flat frame",
      );
    }
    file.at(span.start, &format!("this is no TOML: {}", error.message()))
  })?;
  let top = parsed.get_ref();
  file.known(top, &TOP, "a schema")?;
  let mut layout = Layout {
    crs: file.crs(
      top
        .get("crs")
        .ok_or("The schema requires crs = \"OGC:CRS84\" (longitude then latitude).")?,
    )?,
    name: file
      .text(top, "name")?
      .ok_or_else(|| format!("{name}: `name = \"…\"` is missing"))?,
    version: file
      .whole(top, "version")?
      .ok_or_else(|| format!("{name}: `version = 1` is missing"))?,
    limits_by: file.texts(top, "limits_by")?,
    ..Layout::default()
  };
  let mut lines = Lines::new();
  if let Some((key, _)) = top.get_key_value("limits_by") {
    lines.insert("limits_by".to_owned(), file.line(key.span().start));
  }
  for (name, start, said) in file.tables(top, "shared")? {
    lines.insert(format!("shared.{name}"), file.line(start));
    let shared = loxodrome_engine::settings::shared(&name, said).map_err(|e| file.at(start, &e))?;
    layout.shared.insert(name, shared);
  }
  for (quantity, start, said) in file.tables(top, "quantity")? {
    lines.insert(quantity.clone(), file.line(start));
    for (key, _) in said.iter() {
      lines.insert(format!("{quantity}.{}", key.get_ref()), file.line(key.span().start));
    }
    if built_in(&quantity).is_some() {
      return Err(file.at(start, &format!("{quantity} is there already, with its units")));
    }
    file.known(said, &["units", "about"], "a quantity")?;
    if quantity == "Angle" && said.get("units").is_none() {
      layout
        .quantities
        .insert(quantity, [("mdeg".into(), 1.), ("deg".into(), 1000.)].into());
      continue;
    }
    let units = said.get("units").and_then(|units| units.get_ref().as_table());
    let units = units.ok_or_else(|| file.at(start, &format!("{quantity} has no `units = {{ … }}`")))?;
    let units: Option<Units> = units
      .iter()
      .map(|(unit, count)| Some((unit.get_ref().to_string(), number(count)?)))
      .collect();
    let units = units.ok_or_else(|| {
      file.at(
        start,
        &format!("each unit of {quantity} counts a number of the smallest"),
      )
    })?;
    layout.quantities.insert(quantity, units);
  }
  // A rule can have a limit in it, also if no property holds it.
  for (name, units) in BUILT_IN.iter().filter_map(|name| Some((*name, built_in(name)?))) {
    layout.quantities.insert(name.to_owned(), units);
  }
  let kinds = file.tables(top, "kind")?;
  for (class, start, said) in kinds {
    lines.insert(class.clone(), file.line(start));
    for (key, value) in said.iter() {
      let path = format!("{class}.{}", key.get_ref());
      if let Some(property) = value.get_ref().as_table() {
        for (part, _) in property.iter() {
          lines.insert(format!("{path}.{}", part.get_ref()), file.line(part.span().start));
        }
      }
      lines.insert(path, file.line(key.span().start));
    }
    file.kind(&mut layout, &class, start, said)?;
  }
  for (name, start, said) in file.tables(top, "measure")? {
    lines.insert(format!("measure {name}"), file.line(start));
    for (key, _) in said.iter() {
      lines.insert(format!("measure {name}.{}", key.get_ref()), file.line(key.span().start));
    }
    let one = file.measure(said).map_err(|error| {
      if error.starts_with(file.name) {
        error
      } else {
        file.at(start, &format!("{name} {error}"))
      }
    })?;
    layout.measures.insert(name, one);
  }
  // Only materialize additional tables for measurement signatures. A column
  // cannot hold these kinds. Old layouts, including an opt-in Angle, must keep
  // their exact digests.
  let measures = layout
    .measures
    .values()
    .flat_map(|m| m.takes.values().chain([&m.gives]))
    .map(|h| &h.what);
  for name in measures {
    if !layout.quantities.contains_key(name)
      && !layout.kinds.values().any(|kind| kind.class == *name)
      && let Some(scales) = loxodrome_digest::units::scales(name)
    {
      layout.implicit.push(name.clone());
      layout
        .quantities
        .insert(name.clone(), scales.iter().map(|&(s, f)| (s.to_owned(), f)).collect());
    }
  }
  Ok((layout, lines))
}

impl File<'_> {
  /// `"OGC:CRS84"`, or `{ flat = "mower", resolution = "1 mm" }`.
  fn crs(&self, value: &Value<'_>) -> Result<Crs, String> {
    let wrong = |text: &str| self.at(value.span().start, &format!("crs: {text}"));
    let Some(table) = value.get_ref().as_table() else {
      return match value.get_ref().as_str() {
        Some("OGC:CRS84") => Ok(Crs::Wgs84),
        _ => Err(wrong("use OGC:CRS84 (longitude then latitude)")),
      };
    };
    self.known(table, &["flat", "resolution"], "a flat crs")?;
    let text = |key: &str| table.get(key).and_then(|one| one.get_ref().as_str());
    let flat = text("flat").ok_or_else(|| wrong("name the flat frame, such as flat = \"mower\""))?;
    let resolution = text("resolution").ok_or_else(|| {
      wrong("give the size of one count as text with a unit, such as resolution = \"1 mm\". There is no default")
    })?;
    let crs = Crs::Flat {
      flat: flat.to_owned(),
      resolution_um: micrometres(resolution).map_err(|error| wrong(&error))?,
    };
    crs.check().map_err(|error| wrong(&error))?;
    Ok(crs)
  }

  fn kind(&self, layout: &mut Layout, class: &str, start: usize, said: &Table<'_>) -> Result<(), String> {
    let name = table(class);
    let about = self.text(said, "about")?;
    if let Some(other) = layout.kinds.get(&name) {
      return Err(self.at(
        start,
        &format!("{class} and {} are both {name} in the data", other.class),
      ));
    }
    let mut kind = Kind {
      class: class.to_owned(),
      about: about.ok_or_else(|| self.at(start, &format!("{class} needs `about = \"…\"`: what it is")))?,
      ..Kind::default()
    };
    if let Some(is) = self.text(said, "is")? {
      let (base, of) = layout.kinds.get_key_value(&table(&is)).ok_or_else(|| {
        self.at(
          start,
          &format!("{class} needs an earlier kind for is, declare geometry as a property"),
        )
      })?;
      kind.is = [base].into_iter().chain(&of.is).cloned().collect();
      kind.properties.clone_from(&of.properties);
    }
    for (key, value) in said.iter() {
      let property = key.get_ref().as_ref();
      let DeValue::Table(one) = value.get_ref() else {
        if OF_KIND.contains(&property) {
          continue;
        }
        let text = format!(
          "a kind has {}, and its properties are tables: [kind.{class}.{property}]",
          list(OF_KIND)
        );
        return Err(self.at(key.span().start, &text));
      };
      if kind.properties.contains_key(property) {
        return Err(self.at(key.span().start, &format!("{class} has {property} already")));
      }
      let one = self.property(&name, one).map_err(|error| {
        if error.starts_with(self.name) {
          error
        } else {
          self.at(key.span().start, &format!("{class}.{property} {error}"))
        }
      })?;
      kind.properties.insert(property.to_owned(), one);
    }
    kind.shape = match kind
      .properties
      .values()
      .find(|p| p.geometry().is_some())
      .map(|p| p.holds.as_str())
    {
      Some("point") => "point",
      Some("polygon") => "area",
      Some(_) => "line",
      None => "none",
    }
    .into();
    layout.kinds.insert(name, kind);
    Ok(())
  }

  fn property(&self, of: &str, said: &Table<'_>) -> Result<Property, String> {
    self.known(said, &OF_PROPERTY, "a property")?;
    let mut one = Property {
      of: of.to_owned(),
      unit: self.text(said, "unit")?,
      datum: self.text(said, "datum")?,
      required: self.yes(said, "required")?,
      severity: self.text(said, "severity")?,
      height_severity: self.text(said, "height_severity")?,
      optional: self.yes(said, "may_be_none")?,
      at_least: self.whole(said, "at_least")?.unwrap_or(0),
      about: self
        .text(said, "about")?
        .ok_or("needs `about = \"…\"`: what it means")?,
      ..Property::default()
    };
    if said.contains_key("reverse") && !said.contains_key("links") {
      return Err("has `reverse`, which goes with `links` only".to_owned());
    }
    let choices = self.texts(said, "choice")?;
    match (
      self.text(said, "holds")?,
      self.text(said, "link")?,
      self.text(said, "links")?,
    ) {
      (Some(holds), None, None) if choices.is_empty() => {
        one.holds = PLAIN
          .iter()
          .find(|(said, _)| *said == holds)
          .map_or(holds, |(_, plain)| (*plain).to_owned());
      }
      (None, None, None) if !choices.is_empty() => {
        "str".clone_into(&mut one.holds);
        one.choices = Some(choices);
      }
      (None, Some(to), None) if choices.is_empty() => {
        one.holds = table(&to);
        "one".clone_into(&mut one.link);
      }
      (None, None, Some(to)) if choices.is_empty() => {
        one.holds = table(&to);
        "several".clone_into(&mut one.link);
        one.reverse_of = self.text(said, "reverse")?;
      }
      _ => return Err("needs one of these: `holds`, `choice`, `link` or `links`".to_owned()),
    }
    Ok(one)
  }

  fn measure(&self, said: &Table<'_>) -> Result<Measure, String> {
    self.known(said, &["about", "takes", "gives", "may_be_none"], "a measurement")?;
    let takes = said.get("takes").and_then(|takes| takes.get_ref().as_table());
    let takes = takes.ok_or("needs `takes = { rope = \"Rope\" }`: a name for each, and what it is")?;
    // They count by their order in the file, and a table has them by name.
    let mut takes: Vec<_> = takes.iter().collect();
    takes.sort_by_key(|(name, _)| name.span().start);
    Ok(Measure {
      about: self
        .text(said, "about")?
        .ok_or("needs `about = \"…\"`: what it measures")?,
      takes: takes
        .into_iter()
        .map(|(name, held)| Ok((name.get_ref().to_string(), self.held(name.get_ref(), held)?)))
        .collect::<Result<_, String>>()?,
      gives: self.held("gives", said.get("gives").ok_or("needs `gives = \"Length\"`")?)?,
      optional: self.yes(said, "may_be_none")?,
      edition: None,
    })
  }

  /// `"Rope"`, or `{ list = "Rope" }`.
  fn held(&self, key: &str, value: &Value<'_>) -> Result<Held, String> {
    let Some(table) = value.get_ref().as_table() else {
      return Ok(Held {
        what: self.one_text(key, value)?,
        list: false,
      });
    };
    self.known(table, &["list"], "what a measurement takes or gives")?;
    let what = self.text(table, "list")?;
    let what = what.ok_or_else(|| self.at(value.span().start, "write { list = \"Place\" }"))?;
    Ok(Held { what, list: true })
  }

  fn yes(&self, table: &Table<'_>, key: &str) -> Result<bool, String> {
    match table.get(key).map(|value| (value.get_ref(), value.span().start)) {
      None => Ok(false),
      Some((DeValue::Boolean(yes), _)) => Ok(*yes),
      Some((_, at)) => Err(self.at(at, &format!("{key} is true or false, without quotes"))),
    }
  }

  fn line(&self, offset: usize) -> usize {
    let before = &self.text.as_bytes()[..offset.min(self.text.len())];
    1 + before.iter().filter(|byte| **byte == b'\n').count()
  }

  fn at(&self, offset: usize, text: &str) -> String {
    format!("{}:{}: {text}", self.name, self.line(offset))
  }

  fn known(&self, table: &Table<'_>, names: &[&str], what: &str) -> Result<(), String> {
    match table.iter().find(|(key, _)| !names.contains(&key.get_ref().as_ref())) {
      Some((key, _)) => Err(self.at(
        key.span().start,
        &format!("{what} has no {:?} among {}.", key.get_ref(), list(names)),
      )),
      None => Ok(()),
    }
  }

  fn text(&self, table: &Table<'_>, key: &str) -> Result<Option<String>, String> {
    table.get(key).map(|value| self.one_text(key, value)).transpose()
  }

  fn one_text(&self, key: &str, value: &Value<'_>) -> Result<String, String> {
    let text = value
      .get_ref()
      .as_str()
      .ok_or_else(|| self.at(value.span().start, &format!("{key} is a text")))?;
    Ok(text.to_owned())
  }

  fn texts(&self, table: &Table<'_>, key: &str) -> Result<Vec<String>, String> {
    let Some(value) = table.get(key) else {
      return Ok(Vec::new());
    };
    let some = value.get_ref().as_array();
    let some = some.ok_or_else(|| self.at(value.span().start, &format!("{key} is a list: [\"…\"]")))?;
    some.iter().map(|one| self.one_text(key, one)).collect()
  }

  fn whole(&self, table: &Table<'_>, key: &str) -> Result<Option<u32>, String> {
    let Some(value) = table.get(key) else { return Ok(None) };
    let count = match value.get_ref() {
      DeValue::Integer(n) => i64::from_str_radix(&n.as_str().replace('_', ""), n.radix()).ok(),
      other => loxodrome_engine::settings::whole(other),
    }
    .and_then(|n| u32::try_from(n).ok());
    count.map(Some).ok_or_else(|| {
      self.at(
        value.span().start,
        &format!("{key} is a whole number, and not a very large one"),
      )
    })
  }

  /// The tables below a key with their names and where they begin, in the order
  /// in which they are written.
  fn tables<'a, 'b>(&self, top: &'a Table<'b>, key: &str) -> Result<Vec<(String, usize, &'a Table<'b>)>, String> {
    let Some(value) = top.get(key) else {
      return Ok(Vec::new());
    };
    let all = value
      .get_ref()
      .as_table()
      .ok_or_else(|| self.at(value.span().start, &format!("write [{key}.Name]")))?;
    let mut some = Vec::new();
    for (name, one) in all.iter() {
      let table = one.get_ref().as_table();
      let table = table.ok_or_else(|| self.at(name.span().start, &format!("write [{key}.{}]", name.get_ref())))?;
      some.push((name.get_ref().to_string(), name.span().start, table));
    }
    some.sort_by_key(|(_, start, _)| *start);
    Ok(some)
  }
}

/// The whole micrometres of a text such as `1 mm`. It never rounds: a sixteenth
/// of an inch is 1587.5 and is refused.
fn micrometres(text: &str) -> Result<u64, String> {
  let units = built_in("Length").unwrap_or_default();
  let (count, unit) = text.split_once(' ').unwrap_or((text, ""));
  let Some(&factor) = units.get(unit) else {
    return Err(format!(
      "resolution {text:?} needs a number, a space and one of the units {}, such as resolution = \"1 mm\"",
      list(units.keys())
    ));
  };
  let (whole, part) = count.split_once('.').unwrap_or((count, "0"));
  let digits = |text: &str| !text.is_empty() && text.bytes().all(|byte| byte.is_ascii_digit());
  let exact = || {
    let scale = 10_u128.checked_pow(part.len().try_into().ok()?)?;
    let count: u128 = format!("{whole}{part}").parse().ok()?;
    let micrometres = count.checked_mul(factor as u128)?;
    (micrometres % scale == 0).then(|| u64::try_from(micrometres / scale).ok())?
  };
  (digits(whole) && digits(part)).then(exact).flatten().ok_or_else(|| {
    format!("resolution {text:?} is no whole number of micrometres from 1 um to 20 km, such as resolution = \"1 mm\"")
  })
}

fn number(value: &Value<'_>) -> Option<f64> {
  match value.get_ref() {
    DeValue::Integer(count) => {
      let count = i64::from_str_radix(&count.as_str().replace('_', ""), count.radix()).ok()?;
      Some(count as f64)
    }
    DeValue::Float(count) => count.as_str().replace('_', "").parse().ok(),
    _ => None,
  }
}

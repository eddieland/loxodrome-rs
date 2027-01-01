#![doc = include_str!("docs/schema-overview.md")]

use std::collections::{BTreeMap, HashMap, HashSet};

use serde::{Deserialize, Serialize};
use serde_json::Value;

pub use crate::FORMAT;
use crate::map::{self, Holds, Shape};

const KINDS: usize = crate::map::NOT_HERE as usize;
#[doc = include_str!("docs/schema-Answer.md")]
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, serde::Serialize)]
#[serde(untagged)]
pub enum Answer {
  #[doc = "Literal selector, including an empty string. Booleans use `\"true\"` or\n`\"false\"`."]
  Text(String),
  /// Known absence. An unknown value instead leaves several choices open.
  None,
}
/// What the coordinates of a map count. The layout has the text `OGC:CRS84`
/// or `{"flat":"mower","resolution_um":1000}`.
///
/// ```
/// use loxodrome_engine::schema::Crs;
/// assert_eq!(
///   serde_json::to_string(&Crs::Wgs84).unwrap(),
///   r#""OGC:CRS84""#
/// );
/// ```
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize)]
pub enum Crs {
  /// Longitude, then latitude, in whole nanodegrees.
  #[default]
  #[serde(rename = "OGC:CRS84")]
  Wgs84,
  /// x, then y, on a plane that no place on Earth is known for.
  #[serde(untagged)]
  Flat {
    /// Name of the frame. Maps in another one are not for this schema.
    flat: String,
    /// Whole micrometres of one count.
    resolution_um: u64,
  },
}
// A derived reader takes `{"OGC:CRS84":null}` for the text too, and the digest
// leaves out what is null. It also names Rust types and enlarges the page.
impl<'de> Deserialize<'de> for Crs {
  fn deserialize<D: serde::Deserializer<'de>>(reader: D) -> Result<Self, D::Error> {
    let said = Value::deserialize(reader)?;
    if said == "OGC:CRS84" {
      return Ok(Self::Wgs84);
    }
    match (said["flat"].as_str(), said["resolution_um"].as_u64(), said.as_object()) {
      (Some(flat), Some(resolution_um), Some(all)) if all.len() == 2 => Ok(Self::Flat {
        flat: flat.to_owned(),
        resolution_um,
      }),
      _ => Err(serde::de::Error::custom(
        r#"for crs write "OGC:CRS84" or a flat frame such as {"flat":"mower","resolution_um":1000}"#,
      )),
    }
  }
}
impl Crs {
  /// Ends the refusal of each flat schema, until flat maps are built. No other
  /// build of the schema or a rule can help.
  pub const NOT_BUILT: &str = "Flat maps are not built yet. Use a schema with crs = \"OGC:CRS84\"";

  /// One count is no longer than a drawing may reach from its first vertex.
  const COARSEST_UM: u64 = crate::grid::MAX_EXTENT_M as u64 * 1_000_000;

  /// Whether a flat frame has a name and a resolution that maps can use.
  ///
  /// # Errors
  /// Says what to write in the schema.
  pub fn check(&self) -> Result<(), String> {
    let Self::Flat { flat, resolution_um } = self else {
      return Ok(());
    };
    let first = flat.starts_with(|c: char| c.is_ascii_alphanumeric());
    let rest = |c: char| c.is_ascii_alphanumeric() || "._-".contains(c);
    if !first || flat.len() > 64 || !flat.chars().all(rest) {
      return Err(format!(
        "{flat:?} is no name for a flat frame. Write 1 to 64 letters, digits, dots, _ or -, such as flat = \"mower\". \
         For longitude and latitude write crs = \"OGC:CRS84\""
      ));
    }
    if !(1..=Self::COARSEST_UM).contains(resolution_um) {
      return Err("write a resolution from 1 um to 20 km, such as resolution = \"1 mm\"".into());
    }
    Ok(())
  }
}
#[doc = include_str!("docs/schema-Schema.md")]
#[derive(Debug, Clone, Default, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Schema {
  #[doc = "Layout generation, checked against [`FORMAT`] independently of the park\nversion."]
  pub format: u32,
  /// Only [`Crs::Wgs84`] opens. Map positions put longitude first.
  pub crs: Crs,
  /// Identifies the park schema in diagnostics. Does not prove compatibility.
  pub name: String,
  /// Revision chosen by the schema author. Use the digest to match rules.
  pub version: u32,
  /// Stands for everything here that a rule can depend on.
  pub digest: String,
  /// Files with words that rules share, and what stands for the text of each.
  #[serde(default)]
  pub words: HashMap<String, String>,
  /// Measurements that modules of their own make.
  #[serde(default)]
  pub measures: HashMap<String, Measure>,
  #[doc = "Selectors that may change a limit by place. Empty means no local\nselectors."]
  pub limits_by: Vec<String>,
  /// Named defaults reviewed once for the folder.
  #[serde(default)]
  pub shared: BTreeMap<String, crate::settings::Shared>,
  /// Conversion factors by quantity and unit, relative to the base count.
  pub quantities: HashMap<String, HashMap<String, f64>>,
  #[doc = "Declaration order, including abstract bases. Use [`Schema::tables`] for\nrows."]
  pub kinds: Vec<Kind>,
  /// Of all kinds, by number.
  #[serde(skip)]
  pub properties: Vec<Property>,
  #[serde(skip)]
  tables: Vec<usize>,
  /// Kinds of units that only a rule of format 4 can use, as no table of the
  /// layout has them.
  #[serde(skip)]
  pub(crate) newer_units: Vec<&'static str>,
}
#[doc = "Check argument types and order with [`fits`](../../loxodrome_digest/module/fn.fits.html)."]
#[derive(Debug, Clone, Deserialize)]
pub struct Measure {
  /// The digest of the module that has it, if it was built.
  pub edition: Option<String>,
}
#[doc = "A row declaration or an abstract base. Inherited properties are\navailable through [`Schema::of`]."]
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Kind {
  #[serde(default, rename = "class")]
  _class: serde::de::IgnoredAny,
  #[serde(default, rename = "about")]
  _about: serde::de::IgnoredAny,
  /// Table name for a concrete kind, selector name for a base.
  pub name: String,
  #[doc = "Its number in the core. A kind that others are a sort of has none: things\nare of one of those."]
  pub number: Option<u8>,
  #[doc = "Drawing inherited or declared here. Defaults to [`Shape::None`] for a\nbase."]
  #[serde(skip)]
  pub shape: Shape,
  /// Kinds that it is a sort of, the nearest first.
  pub is: Vec<String>,
  properties: Vec<Property>,
}
/// One global column, possibly inherited by several tables.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Property {
  // Only the author's description is outside the layout digest.
  #[serde(default, rename = "about")]
  _about: serde::de::IgnoredAny,
  /// Zero-based index across all declarations. Inherited columns keep it.
  pub number: usize,
  /// Unqualified key in a row. [`Property::column`] adds the declaring kind.
  pub name: String,
  /// Name of the kind that declares it.
  #[serde(skip)]
  pub of: String,
  /// Storage type, or the target kind when `link` is nonempty.
  #[serde(rename = "type")]
  pub holds: String,
  #[doc = "Input scale, including `m`, `mm` or `um` for heights. Plain lines have\nnone."]
  pub unit: Option<String>,
  #[doc = "Allows known absence for a choice or single link. A missing value can\nstill be unknown."]
  pub optional: bool,
  #[doc = "An absent required drawing, integer or forward link gives schema evidence before rules\nrun."]
  #[serde(default)]
  pub required: bool,
  /// Common nonempty height reference for surveyed lines. No datum conversion.
  pub datum: Option<String>,
  pub(crate) severity: Option<crate::rule::Severity>,
  pub(crate) height_severity: Option<crate::rule::Severity>,
  /// Allowed spellings for a restricted text. `None` supplies no such list.
  pub choices: Option<Vec<String>>,
  /// Empty, `one` or `several`.
  pub link: String,
  /// Minimum count for a link list. Zero permits a known empty list.
  pub at_least: u32,
  #[doc = "Forward column from which to rebuild incoming links, if this is a reverse\nlink."]
  pub reverse_of: Option<String>,
  /// Numbers of the kinds that it links to.
  #[serde(skip)]
  pub to: Vec<u8>,
}
impl Property {
  pub(crate) fn can_be_none(&self) -> bool {
    self.optional && (self.choices.is_some() || self.link == "one")
  }
  /// True for a point, polygon or any line type, never for a link to that name.
  pub fn geometry(&self) -> bool {
    self.link.is_empty()
      && matches!(
        self.holds.as_str(),
        "point" | "polygon" | "line" | "line_z" | "line_maybe_z"
      )
  }

  pub(crate) fn survey(&self) -> i32 {
    match self.holds.as_str() {
      "line_z" => 1,
      "line_maybe_z" => 2,
      _ => 0,
    }
  }
  /// Kind and name, as in the data.
  pub fn column(&self) -> String {
    format!("{}.{}", self.of, self.name)
  }
}
impl Schema {
  #[doc = include_str!("docs/schema-read.md")]
  pub fn read(text: &str) -> Result<Self, String> {
    #[derive(Deserialize)]
    struct Form {
      format: u32,
    }
    let wrong = |error: serde_json::Error| format!("this is no schema: {error}");
    let Form { format } = serde_json::from_str(text).map_err(wrong)?;
    if format != FORMAT {
      return Err(format!(
        "Regenerate this schema in format {FORMAT} because the engine cannot read format {format}."
      ));
    }
    let mut schema: Self = serde_json::from_str(text).map_err(wrong)?;
    schema.crs.check()?;
    // The gate of docs/flat-maps.md. Only tests build with the feature.
    if let Crs::Flat { flat, .. } = &schema.crs
      && !cfg!(feature = "flat-maps")
    {
      return Err(format!(
        "The schema {} uses the flat frame {flat:?}. {}",
        schema.name,
        Crs::NOT_BUILT
      ));
    }
    if schema.digest != loxodrome_digest::of_layout(&loxodrome_digest::json::read(text).map_err(wrong)?) {
      return Err(format!(
        "the digest of the schema {} does not belong to what it says. Print it with `lox-schema layout`",
        schema.name
      ));
    }
    // Rule-only quantities need no extra tables in the serialized layout.
    // Keep the digest and the meaning of every existing table unchanged.
    for (name, scales) in &loxodrome_digest::units::QUANTITIES[1..] {
      if !schema.quantities.contains_key(*name) {
        let scales = scales.iter().map(|&(unit, factor)| (unit.to_owned(), factor)).collect();
        schema.quantities.insert((*name).to_owned(), scales);
        schema.newer_units.push(name);
      }
    }
    let mut names = HashSet::new();
    for (at, kind) in schema.kinds.iter().enumerate() {
      if !names.insert(&kind.name) {
        return Err(format!("Declare the kind {} only once.", kind.name));
      }
      if let Some(number) = kind.number {
        if usize::from(number) != schema.tables.len() || schema.tables.len() == KINDS {
          return Err(format!(
            "{}: kinds are numbered from 0 in their order, up to {KINDS}",
            kind.name
          ));
        }
        schema.tables.push(at);
      }
    }
    let mut properties = Vec::new();
    for kind in &schema.kinds {
      for one in &kind.properties {
        if one.number != properties.len() {
          return Err(format!(
            "{}.{}: properties are numbered from 0 in their order",
            kind.name, one.name
          ));
        }
        if one.link.is_empty()
          && schema.newer_units.contains(&one.holds.as_str())
          && let Some(text) =
            loxodrome_digest::units::no_column(&one.holds, one.unit.as_deref(), &format!("{}.{}", kind.name, one.name))
        {
          return Err(format!("{}.{} {text}", kind.name, one.name));
        }
        properties.push(Property {
          of: kind.name.clone(),
          to: if one.link.is_empty() {
            Vec::new()
          } else {
            schema.below(&one.holds)?
          },
          ..one.clone()
        });
      }
    }
    schema.properties = properties;
    schema.check_lines()?;
    for (name, number) in &schema.shared {
      number.check(&schema, name, number.value, false)?;
    }
    for (n, &index) in schema.tables.iter().enumerate() {
      let mut columns = HashSet::new();
      for p in schema.of(n as u8) {
        if !columns.insert(&p.name) {
          return Err(format!(
            "Declare the column {}.{} only once.",
            schema.kinds[index].name, p.name
          ));
        }
      }
      let shape = match schema.of(n as u8).find(|p| p.geometry()).map(|p| p.holds.as_str()) {
        Some("point") => Shape::Point,
        Some("polygon") => Shape::Area,
        Some(_) => Shape::Line,
        None => Shape::None,
      };
      schema.kinds[index].shape = shape;
    }
    Ok(schema)
  }

  fn check_lines(&self) -> Result<(), String> {
    let mut datum = None;
    for p in &self.properties {
      let z = p.geometry() && p.survey() != 0;
      if p.geometry() || p.required || p.datum.is_some() || p.severity.is_some() || p.height_severity.is_some() {
        let value = match p.link.as_str() {
          "" => p.holds == "int",
          "one" => p.reverse_of.is_none() && p.at_least == 0,
          "several" => p.reverse_of.is_none() && i32::try_from(p.at_least).is_ok(),
          _ => false,
        };
        if p.optional
          || p.severity.is_none()
          || !(p.geometry() || (p.required && value))
          || z != p.datum.is_some()
          || z != p.height_severity.is_some()
          || if z {
            !matches!(p.unit.as_deref(), Some("m" | "mm" | "um"))
          } else {
            p.unit.is_some()
          }
        {
          return Err(format!("invalid line or required value declaration for {}", p.column()));
        }
        if let Some(d) = &p.datum
          && (d.trim().is_empty() || datum.replace(d).is_some_and(|old| old != d))
        {
          return Err("use one nonempty vertical datum".into());
        }
      }
    }
    if self.kinds.iter().any(|k| {
      matches!(k.name.as_str(), "crs" | "covers")
        || k
          .number
          .is_some_and(|n| self.of(n).filter(|p| p.geometry()).count() > 1)
    }) {
      return Err("use at most one named line per kind and leave crs and covers for the map".into());
    }
    Ok(())
  }

  /// The kinds with things of their own, by number.
  pub fn tables(&self) -> impl Iterator<Item = &Kind> {
    self.tables.iter().map(|&at| &self.kinds[at])
  }

  /// Expand a base or concrete kind to table numbers in layout order.
  ///
  /// # Errors
  /// Says that there is no such kind.
  pub fn below(&self, name: &str) -> Result<Vec<u8>, String> {
    let is = |kind: &&Kind| kind.name == name || kind.is.iter().any(|base| base == name);
    let found: Vec<u8> = self.tables().filter(is).filter_map(|kind| kind.number).collect();
    if found.is_empty() {
      return Err(format!("the schema {} has no kind {name:?}", self.name));
    }
    Ok(found)
  }

  /// Scan the global property list in declaration order for this table and
  /// its bases. An unknown number yields no properties.
  pub fn of(&self, kind: u8) -> impl Iterator<Item = &Property> {
    let kind = self.tables.get(usize::from(kind)).map(|&at| &self.kinds[at]);
    let has = move |one: &&Property| kind.is_some_and(|kind| kind.name == one.of || kind.is.contains(&one.of));
    self.properties.iter().filter(has)
  }

  /// The selectors of an exception, with boolean values spelled as strings.
  ///
  /// # Errors
  /// Says what `limits_by` has not got, or which values there are.
  pub fn place(&self, said: &BTreeMap<String, Value>) -> Result<BTreeMap<String, Answer>, String> {
    let mut place = BTreeMap::new();
    for (name, value) in said {
      if !self.limits_by.contains(name) {
        return Err(format!(
          "an exception by {name}, and limits_by of the schema has not got it"
        ));
      }
      let flag = self
        .properties
        .iter()
        .any(|one| one.name == *name && one.holds == "bool");
      let value = match (flag, value) {
        (true, Value::Bool(b)) => b.to_string(),
        (false, Value::String(text)) => text.clone(),
        (false, Value::Bool(false)) => {
          if !self.properties.iter().any(|p| p.name == *name && p.can_be_none()) {
            return Err(format!(
              "Use false only for an optional choice or single link. {name} cannot select none"
            ));
          }
          place.insert(name.clone(), Answer::None);
          continue;
        }
        (true, _) => return Err(format!("{name} needs true or false, without quotes")),
        (false, _) => return Err(format!("{name} needs a text")),
      };
      let choices = self.properties.iter().filter(|one| one.name == *name);
      let choices: Option<Vec<&Vec<String>>> = choices.map(|one| one.choices.as_ref()).collect();
      if let Some(choices) = choices.filter(|choices| !choices.iter().any(|some| some.contains(&value))) {
        let known: Vec<&str> = choices.into_iter().flatten().map(String::as_str).collect();
        return Err(format!(
          "an exception for {name} {value:?}, which can only be: {}",
          known.join(", ")
        ));
      }
      place.insert(name.clone(), Answer::Text(value));
    }
    Ok(place)
  }

  /// The kind with this name in the data.
  ///
  /// # Errors
  /// Names the concrete kinds available for rows.
  pub fn kind(&self, name: &str) -> Result<u8, String> {
    if let Some(number) = self
      .tables()
      .find(|kind| kind.name == name)
      .and_then(|kind| kind.number)
    {
      return Ok(number);
    }
    if self.kinds.iter().any(|kind| kind.name == name) {
      let below = self.below(name)?;
      let options = below.iter().map(|&one| self.table(one)).collect::<Vec<_>>();
      return Err(format!(
        "Choose a concrete kind for {name:?} from {}.",
        options.join(", ")
      ));
    }
    let known: Vec<_> = self.tables().map(|kind| kind.name.as_str()).collect();
    Err(format!(
      "The schema {} has no kind {name:?} among {}.",
      self.name,
      known.join(", ")
    ))
  }

  /// A single link to a containing place of the same kind.
  pub(crate) fn parent_link(&self, kind: u8) -> Option<&Property> {
    self.of(kind).find(|p| p.link == "one" && p.to.contains(&kind))
  }

  /// Concrete table name, or the empty string for an unknown number.
  pub fn table(&self, kind: u8) -> &str {
    let at = self.tables.get(usize::from(kind));
    at.map_or("", |&at| self.kinds[at].name.as_str())
  }

  /// What the map keeps of it.
  pub(crate) fn columns(&self) -> Result<Vec<map::Kind>, String> {
    let holds = |one: &Property| {
      Ok::<Holds, String>(match (&one.reverse_of, one.link.as_str()) {
        (Some(turned), _) => {
          let other = self.properties.iter().find(|other| {
            other.name == *turned
              && one
                .to
                .iter()
                .any(|&kind| self.of(kind).any(|has| has.number == other.number))
          });
          Holds::Reverse(
            other
              .ok_or_else(|| format!("{} turns nothing around", one.column()))?
              .number,
          )
        }
        (None, "") if one.holds == "str" => Holds::Text(one.choices.clone()),
        (None, "") => Holds::Number,
        (None, _) => Holds::Links(one.to.clone()),
      })
    };
    let mut kinds = Vec::new();
    for kind in self.tables() {
      let mut properties = Vec::new();
      for one in self.of(kind.number.unwrap_or_default()) {
        properties.push(map::Property {
          number: one.number,
          name: one.name.clone(),
          holds: holds(one)?,
        });
      }
      kinds.push(map::Kind {
        name: kind.name.clone(),
        shape: kind.shape,
        properties,
      });
    }
    Ok(kinds)
  }
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::*;

  fn read(crs: Value) -> Result<Schema, String> {
    let mut layout = crate::tests::schema();
    layout["crs"] = crs;
    Schema::read(&crate::tests::signed(layout).to_string())
  }

  /// `make test-flat` runs this with the feature, and every other test without.
  #[test]
  fn only_the_test_opening_reads_a_flat_schema() {
    let opened = read(json!({"flat": "mower", "resolution_um": 1000}));
    if cfg!(feature = "flat-maps") {
      let flat = Crs::Flat {
        flat: "mower".into(),
        resolution_um: 1000,
      };
      assert_eq!(opened.unwrap().crs, flat);
    } else {
      let said = opened.unwrap_err();
      assert!(
        said.contains("the flat frame \"mower\". Flat maps are not built yet"),
        "{said}"
      );
    }
    assert_eq!(read(json!("OGC:CRS84")).unwrap().crs, Crs::Wgs84);
  }

  /// The digest leaves out what is null, so it does not cover the first one.
  #[test]
  fn another_crs_is_refused_with_what_to_write() {
    for crs in [
      json!({"OGC:CRS84": null}),
      json!({"Wgs84": null}),
      json!("EPSG:4326"),
      json!(null),
      json!(["OGC:CRS84"]),
      json!({}),
      json!({"flat": "mower"}),
      json!({"resolution_um": 1000}),
      json!({"flat": "mower", "resolution_um": "1 mm"}),
      json!({"flat": "mower", "resolution_um": 1000, "origin": null}),
    ] {
      let said = read(crs.clone()).unwrap_err();
      let example = r#"write "OGC:CRS84" or a flat frame such as {"flat":"mower","resolution_um":1000}"#;
      assert!(said.contains(example), "{crs}: {said}");
      assert!(!said.contains("Crs ") && !said.contains("variant"), "{crs}: {said}");
    }
  }

  #[test]
  fn a_flat_frame_that_no_map_can_use_is_refused_with_and_without_the_opening() {
    for crs in [
      json!({"flat": "mower"}),
      json!({"flat": "mower", "resolution_um": 0}),
      json!({"flat": "mower", "resolution_um": -1}),
      json!({"flat": "mower", "resolution_um": 1.5}),
      json!({"flat": "mower", "resolution_um": 20_000_000_001_u64}),
      json!({"flat": "", "resolution_um": 1000}),
      json!({"flat": "OGC:CRS84", "resolution_um": 1000}),
      json!({"flat": "mower", "resolution_um": 1000, "origin": "A"}),
      json!("EPSG:4326"),
      json!("mower"),
      json!(null),
    ] {
      let said = read(crs.clone()).unwrap_err();
      assert!(!said.contains("not built yet"), "{crs}: {said}");
    }
  }
}

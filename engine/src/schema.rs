//! The schema, as `lox-schema layout` prints it.
//!
//! It numbers kinds and properties, and everybody uses those numbers. Names
//! are for data, for limits by place, and for messages.

use std::collections::{BTreeMap, HashMap};

use serde::Deserialize;

use crate::map::{self, Holds, Shape};

/// The form of the text that this reads. Another one is refused.
pub const FORMAT: u32 = 1;
/// Experimental layout. Older readers must refuse these properties.
pub const SKETCH: u32 = 2026;

/// Most kinds with things of their own: one number is for what is not there.
const KINDS: usize = crate::map::NOT_HERE as usize;

/// A schema.
#[derive(Debug, Clone, Default, Deserialize)]
pub struct Schema {
  pub format: u32,
  pub crs: Option<String>,
  pub name: String,
  pub version: u32,
  /// Stands for everything here that a rule can depend on.
  pub digest: String,
  /// Files with words that rules share, and what stands for the text of each.
  #[serde(default)]
  pub words: HashMap<String, String>,
  /// Measurements that modules of their own make.
  #[serde(default)]
  pub measures: HashMap<String, Measure>,
  pub limits_by: Vec<String>,
  pub quantities: HashMap<String, HashMap<String, f64>>,
  pub kinds: Vec<Kind>,
  /// Of all kinds, by number.
  #[serde(skip)]
  pub properties: Vec<Property>,
  /// Place in `kinds` of each kind with a number.
  #[serde(skip)]
  tables: Vec<usize>,
}

/// A measurement. What it takes and gives is compared by
/// [`loxodrome_digest::module`].
#[derive(Debug, Clone, Deserialize)]
pub struct Measure {
  /// The digest of the module that has it, if it was built.
  pub edition: Option<String>,
}

/// A kind of thing.
#[derive(Debug, Clone, Deserialize)]
pub struct Kind {
  /// Its name in the data.
  pub name: String,
  /// Its number in the core. A kind that others are a sort of has none: things
  /// are of one of those.
  pub number: Option<u8>,
  pub shape: Shape,
  /// Kinds that it is a sort of, the nearest first.
  pub is: Vec<String>,
  /// In the data, and in code.
  pub old_names: HashMap<String, String>,
  /// Those that it declares itself.
  properties: Vec<Property>,
}

/// What is known about a thing.
#[derive(Debug, Clone, Deserialize)]
pub struct Property {
  pub number: usize,
  pub name: String,
  /// Name of the kind that declares it.
  #[serde(skip)]
  pub of: String,
  #[serde(rename = "type")]
  pub holds: String,
  pub unit: Option<String>,
  pub optional: bool,
  #[serde(default)]
  pub required: bool,
  #[serde(default)]
  pub primary: bool,
  pub severity: Option<String>,
  pub choices: Option<Vec<String>>,
  /// Empty, `one` or `several`.
  pub link: String,
  pub at_least: u32,
  pub reverse_of: Option<String>,
  pub old_names: Vec<String>,
  /// Numbers of the kinds that it links to.
  #[serde(skip)]
  pub to: Vec<u8>,
}

impl Property {
  pub(crate) fn geometry(&self) -> bool {
    self.link.is_empty()
      && matches!(
        self.holds.as_str(),
        "point" | "line" | "point_z" | "line_z" | "line_maybe_z" | "polygon" | "multi_line"
      )
  }

  /// Kind and name, as in the data.
  pub fn column(&self) -> String {
    format!("{}.{}", self.of, self.name)
  }

  pub fn is_called(&self, name: &str) -> bool {
    self.name == name || self.old_names.iter().any(|old| old == name)
  }
}

impl Schema {
  /// Read a schema.
  ///
  /// # Errors
  /// Says what does not fit. A text that `lox-schema` printed fits.
  pub fn read(text: &str) -> Result<Self, String> {
    #[derive(Deserialize)]
    struct Form {
      format: u32,
    }
    let wrong = |error: serde_json::Error| format!("this is no schema: {error}");
    let Form { format } = serde_json::from_str(text).map_err(wrong)?;
    if format != FORMAT && format != SKETCH {
      return Err(format!("this schema has the form {format}, and only {FORMAT} is known"));
    }
    let mut schema: Self = serde_json::from_str(text).map_err(wrong)?;
    if schema.digest != loxodrome_digest::of_layout(&serde_json::from_str(text).map_err(wrong)?) {
      return Err(format!(
        "the digest of the schema {} does not belong to what it says. Print it with `lox-schema layout`",
        schema.name
      ));
    }
    for (at, kind) in schema.kinds.iter().enumerate() {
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
    if properties.iter().any(|p| p.required || p.geometry()) != (format == SKETCH) {
      return Err("wrong layout format for required properties".into());
    }
    if format == SKETCH && schema.crs.as_deref() != Some("OGC:CRS84") {
      return Err("geometry sketch needs OGC:CRS84".into());
    }
    schema.properties = properties;
    Ok(schema)
  }

  /// The kinds with things of their own, by number.
  pub fn tables(&self) -> impl Iterator<Item = &Kind> {
    self.tables.iter().map(|&at| &self.kinds[at])
  }

  /// Numbers of the kinds that a kind covers: its own, or those that are a sort
  /// of it.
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

  /// The properties of a kind, those of the kinds that it is a sort of first.
  pub fn of(&self, kind: u8) -> impl Iterator<Item = &Property> {
    let kind = self.tables.get(usize::from(kind)).map(|&at| &self.kinds[at]);
    let has = move |one: &&Property| kind.is_some_and(|kind| kind.name == one.of || kind.is.contains(&one.of));
    self.properties.iter().filter(has)
  }

  /// The place of an exception, with the names that properties have now.
  ///
  /// # Errors
  /// Says what `limits_by` has not got, or which values there are.
  pub fn place(&self, said: &BTreeMap<String, String>) -> Result<BTreeMap<String, String>, String> {
    let mut place = BTreeMap::new();
    for (name, value) in said {
      let now = self.properties.iter().find(|one| one.name == *name);
      let now = now.or_else(|| self.properties.iter().find(|one| one.is_called(name)));
      let now = now.map_or(name, |one| &one.name);
      if !self.limits_by.contains(now) {
        return Err(format!(
          "an exception by {name}, and limits_by of the schema has not got it"
        ));
      }
      let choices = self.properties.iter().filter(|one| one.name == *now);
      let choices: Option<Vec<&Vec<String>>> = choices.map(|one| one.choices.as_ref()).collect();
      if let Some(choices) = choices.filter(|choices| !choices.iter().any(|some| some.contains(value))) {
        let known: Vec<&str> = choices.into_iter().flatten().map(String::as_str).collect();
        return Err(format!(
          "an exception for {name} {value:?}, which can only be: {}",
          known.join(", ")
        ));
      }
      place.insert(now.clone(), value.clone());
    }
    Ok(place)
  }

  /// The kind with this name in the data, also an old one.
  ///
  /// # Errors
  /// Says which there are, or that the name stands for several now.
  pub fn kind(&self, name: &str) -> Result<u8, String> {
    if let Some(number) = self
      .tables()
      .find(|kind| kind.name == name)
      .and_then(|kind| kind.number)
    {
      return Ok(number);
    }
    let called = |kind: &&Kind| kind.name == name || kind.old_names.contains_key(name);
    let names = |all: &[&str]| all.join(", ");
    let Some(kind) = self.kinds.iter().find(called) else {
      let known: Vec<&str> = self.tables().map(|kind| kind.name.as_str()).collect();
      return Err(format!(
        "the schema {} has no kind {name:?}. It has: {}",
        self.name,
        names(&known)
      ));
    };
    match self.below(&kind.name)?[..] {
      [one] => Ok(one),
      ref several => {
        let known: Vec<&str> = several.iter().map(|&one| self.table(one)).collect();
        Err(format!(
          "{name:?} is several kinds now. Say for each one which it is: {}",
          names(&known)
        ))
      }
    }
  }

  /// Name of a kind by its number.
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
        (None, "") if one.geometry() => Holds::Geometry,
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

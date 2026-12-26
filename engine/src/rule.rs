//! What a rule says about itself, as plain data: the same from every language.
//!
//! A module of WebAssembly has it as JSON in its section `rule`. A host that
//! judges without a module hands over the same text.
//!
//! ```json
//! {"format": 1, "words_of_core": 1,
//!  "schema": "81c1a52f5a0be8ad", "words": {"words.rs": "9d2f0a7b1c3e4f50"},
//!  "properties": [["swing", "seats"]], "kinds": [], "texts": [], "labels": [], "files": ["rules/swing_room.rs"],
//!  "rule": {"id": "swing.room", "version": 1, "text": "Seats hang far enough apart.", "kind": "swing", "link": null,
//!           "limit": {"name": "min_room_mm", "value": {"count": 1200, "unit": "mm", "of": "Length"}, "stricter": -1, "why": "…"},
//!           "reach": {"count": 5, "unit": "m", "of": "Length"},
//!           "exceptions": [{"where": {"age_group": "toddlers"}, "limit": {"count": 900, "unit": "mm", "of": "Length"}, "off": null}]},
//!  "examples": [{"name": "…", "things": [{"kind": "swing", "id": "A", "at": [[0, 0], [2, 0]], "values": {"seats": 2}}],
//!                "expect": [{"on": "A", "value": {"count": 1, "unit": "m", "of": "Length"}, "at": [0, 0], "shown": {}},
//!                           {"on": "B", "reason": "missing_value"}]}]}
//! ```

use std::collections::BTreeMap;

use serde::Deserialize;
use serde_json::Value;

use crate::example::Example;
use crate::grid::MAX_EXTENT_M;
use crate::rows::whole;
use crate::schema::Schema;

/// The form of the text that this reads. Another one is refused.
pub const FORMAT: u32 = 1;
/// Goes up when a word in [`each_word`](crate::each_word) goes or means
/// something else, but not for a new one.
pub const WORDS: u32 = 1;

/// Everything that a rule says. A name that is not here is refused, and not
/// passed over: it would change a verdict, or mean a newer engine.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Section {
  #[serde(rename = "format")]
  _format: u32,
  words_of_core: u32,
  /// `digest` of the schema that it was built for.
  schema: String,
  /// Files with words that are built into it, as the schema names them.
  #[serde(default)]
  words: BTreeMap<String, String>,
  /// The edition of each measurement that the module calls: see
  /// [`measures`](crate::measures).
  #[serde(default)]
  pub(crate) measures: BTreeMap<String, String>,
  /// Kind and name of each property that the module takes as a global.
  #[serde(default)]
  pub(crate) properties: Vec<(String, String)>,
  /// The same for kinds.
  #[serde(default)]
  pub(crate) kinds: Vec<String>,
  /// Texts that it compares with those of the map.
  #[serde(default)]
  pub(crate) texts: Vec<String>,
  /// Names of the places that a finding shows.
  #[serde(default)]
  pub(crate) labels: Vec<String>,
  /// The files that it was built from, for messages with a line.
  #[serde(default)]
  pub(crate) files: Vec<String>,
  pub(crate) rule: Declared,
  #[serde(default)]
  pub(crate) examples: Vec<Example>,
}

/// The rule itself.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct Declared {
  pub id: String,
  pub version: u32,
  /// What it measures, for people.
  pub text: String,
  /// Which things are judged.
  pub kind: String,
  /// A property of these. Then each of its links is judged, with both ends.
  pub link: Option<String>,
  /// Required values accessed by this rule on its subject. Absent means all.
  pub needs: Option<Vec<String>>,
  pub limit: Limit,
  #[serde(default)]
  exceptions: Vec<Except>,
  /// How far it looks for what is near, a length.
  reach: Option<Value>,
  pub severity: Option<Severity>,
  /// What others may set as the limit, in its unit.
  pub range: Option<[f64; 2]>,
  pub trial: Option<bool>,
  pub when: Option<String>,
}

/// How bad a finding is. The engine blocks nothing: that is up to whoever reads
/// the report.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, PartialOrd, Ord, Deserialize)]
#[serde(rename_all = "snake_case")]
pub(crate) enum Severity {
  Info,
  #[default]
  Warning,
  Error,
}

impl Severity {
  const ALL: [Self; 3] = [Self::Error, Self::Warning, Self::Info];

  pub fn name(self) -> &'static str {
    match self {
      Self::Info => "info",
      Self::Warning => "warning",
      Self::Error => "error",
    }
  }

  pub fn read(name: &str) -> Result<Self, String> {
    let found = Self::ALL.into_iter().find(|one| one.name() == name);
    found.ok_or_else(|| format!("`severity` is \"error\", \"warning\" or \"info\", not {name:?}"))
  }
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct Limit {
  /// Ends in its unit.
  pub name: String,
  pub value: Value,
  /// 1 if a smaller limit is stricter, -1 if a larger one is.
  pub stricter: i8,
  why: String,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
struct Except {
  #[serde(rename = "where")]
  place: BTreeMap<String, String>,
  limit: Option<Value>,
  off: Option<bool>,
  severity: Option<Severity>,
  /// For whoever reviews it.
  #[serde(rename = "why")]
  _why: Option<String>,
}

/// Another limit somewhere, in the unit of the limit.
#[derive(Debug, Clone)]
pub(crate) struct Exception {
  /// With the names that properties have now.
  pub place: BTreeMap<String, String>,
  pub limit: Option<f64>,
  pub off: Option<bool>,
  pub severity: Option<Severity>,
}

/// What a measured value is counted in.
#[derive(Debug, Clone, Default)]
pub(crate) struct Unit {
  /// Name of the quantity. Empty: it is a whole number.
  pub of: String,
  pub name: String,
  /// What it counts in the smallest unit.
  pub factor: f64,
}

/// A quantity as data: `{"count": 1200, "unit": "mm", "of": "Length"}`.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
struct Quantity {
  count: f64,
  unit: String,
  of: String,
}

/// A quantity in its smallest unit, and its name. Nothing if it is no quantity.
pub(crate) fn quantity(schema: &Schema, value: &Value) -> Result<Option<(f64, String)>, String> {
  if !value.is_object() {
    return Ok(None);
  }
  let one: Quantity = serde_json::from_value(value.clone())
    .map_err(|_| format!("a quantity has a `count`, a `unit` and the name that it is `of`, and this is {value}"))?;
  let factor = schema.quantities.get(&one.of).and_then(|units| units.get(&one.unit));
  let factor = factor.ok_or_else(|| format!("the schema has no {} in {:?}", one.of, one.unit))?;
  Ok(Some((whole(one.count * factor), one.of)))
}

impl Unit {
  /// The unit that the name of a limit ends in.
  fn of(schema: &Schema, limit: &Limit) -> Result<Self, String> {
    let of = quantity(schema, &limit.value)?.map(|(_, of)| of);
    Self::named(schema, &limit.name, &of.unwrap_or_default())
  }

  /// The same for a limit of a quantity, or of none.
  pub fn named(schema: &Schema, limit: &str, of: &str) -> Result<Self, String> {
    if of.is_empty() {
      return Ok(Self {
        factor: 1.0,
        ..Self::default()
      });
    }
    let end = |unit: &str| format!("_{}", unit.replace('/', "_per_").to_lowercase());
    let units = schema.quantities.get(of);
    let units = units.ok_or_else(|| format!("the schema has no quantity {of}"))?;
    let mut found = units.iter().filter(|(unit, _)| limit.ends_with(&end(unit)));
    match (found.next(), found.next()) {
      (Some((name, &factor)), None) => Ok(Self {
        name: name.clone(),
        factor,
        of: of.to_owned(),
      }),
      _ => {
        let mut ends: Vec<String> = units.keys().map(|unit| end(unit)).collect();
        ends.sort_unstable();
        Err(format!(
          "the name {limit:?} does not say its unit: end it in one of {}",
          ends.join(", ")
        ))
      }
    }
  }

  /// A value in this unit.
  pub fn count(&self, schema: &Schema, value: &Value) -> Result<f64, String> {
    let (base, of) = match quantity(schema, value)? {
      Some(quantity) => quantity,
      None => (value.as_f64().unwrap_or(f64::NAN), String::new()),
    };
    if of != self.of {
      let says = |of: &str| {
        if of.is_empty() {
          "whole number".to_owned()
        } else {
          of.to_owned()
        }
      };
      return Err(format!(
        "the limit is a {}, and this is a {}: {value}",
        says(&self.of),
        says(&of)
      ));
    }
    let count = whole(base / self.factor);
    if !(count.abs() < crate::rows::TOO_LARGE && (count * self.factor - base).abs() < 0.5)
      || (of.is_empty() && count != base)
    {
      return Err(match &*self.of {
        "" => format!("{value} is no whole number"),
        _ => format!("{value} is not a whole number of {}. Take a smaller unit", self.name),
      });
    }
    Ok(count)
  }
}

/// Both directions of an incompatible change need an actionable diagnosis.
pub(crate) fn mismatch(needed: u32, here: u32) -> &'static str {
  if needed > here {
    "Upgrade loxodrome to match the compiler, or build it again with this version"
  } else {
    "Build it again with this version, or use the older loxodrome that built it"
  }
}

impl Section {
  /// Read what a rule says, and see whether it was built for this schema.
  ///
  /// # Errors
  /// Says what does not fit.
  pub fn read(schema: &Schema, text: &str) -> Result<Self, String> {
    #[derive(Deserialize)]
    struct Form {
      format: u32,
    }
    let wrong = |error: serde_json::Error| format!("this does not say what a rule is: {error}");
    let Form { format } = serde_json::from_str(text).map_err(wrong)?;
    if format != FORMAT {
      return Err(format!(
        "this rule has the form {format}, and only {FORMAT} is known. {}",
        mismatch(format, FORMAT)
      ));
    }
    let section: Self = serde_json::from_str(text).map_err(wrong)?;
    let id = &section.rule.id;
    if schema.format == crate::schema::SKETCH {
      if id.starts_with("schema.") {
        return Err("schema.* is for built-in checks".into());
      }
      if let Some(names) = &section.rule.needs {
        for kind in schema.below(&section.rule.kind)? {
          for name in names {
            if !schema.of(kind).any(|p| p.required && p.need() == *name) {
              return Err(format!("{id}: unknown requirement {name}"));
            }
          }
        }
      }
    }
    if section.words_of_core != WORDS {
      return Err(format!(
        "{id} was built for a core with other words ({}, and here they are {WORDS}). {}",
        section.words_of_core,
        mismatch(section.words_of_core, WORDS)
      ));
    }
    if section.schema != schema.digest {
      return Err(format!(
        "{id} was built for another schema than {}, version {}, as it is now. Build it again",
        schema.name, schema.version
      ));
    }
    if let Some((file, _)) = section
      .words
      .iter()
      .find(|(file, was)| schema.words.get(*file) != Some(was))
    {
      return Err(format!(
        "{id} was built with other words than {file} has now. Build it again"
      ));
    }
    for (name, was) in &section.measures {
      let now = schema
        .measures
        .get(name)
        .ok_or_else(|| format!("{id} asks for {name}, which this schema does not measure"))?;
      if now.edition.as_ref() != Some(was) {
        return Err(format!(
          "{id} was built with another edition of the measurement {name}. Build it again"
        ));
      }
    }
    if section.rule.text.trim().is_empty() {
      return Err(format!(
        "{id} does not say what it measures: begin its file with a text"
      ));
    }
    if section.rule.limit.why.trim().is_empty() {
      return Err(format!("{id}: say with `why` where the limit comes from"));
    }
    if ![-1, 1].contains(&section.rule.limit.stricter) {
      return Err(format!("{id}: `stricter` is 1 or -1"));
    }
    Ok(section)
  }
}

impl Declared {
  /// How far it looks, in micrometers.
  ///
  /// # Errors
  /// Says that this is no such length.
  pub fn reach(&self, schema: &Schema) -> Result<Option<f64>, String> {
    let Some(reach) = &self.reach else { return Ok(None) };
    if schema.format == crate::schema::SKETCH {
      return Err("geometry sketch does not index named shapes yet".into());
    }
    match quantity(schema, reach)? {
      Some((um, of)) if of == "Length" && um > 0.0 && um <= MAX_EXTENT_M * 1e6 => Ok(Some(um)),
      _ => Err(format!(
        "`reach` is a length above 0 and up to {} km, not {reach}",
        MAX_EXTENT_M / 1e3
      )),
    }
  }

  /// The unit of the limit.
  pub fn unit(&self, schema: &Schema) -> Result<Unit, String> {
    Unit::of(schema, &self.limit)
  }

  pub fn exceptions(&self, schema: &Schema, unit: &Unit) -> Result<Vec<Exception>, String> {
    let some = self.exceptions.iter().map(|one| {
      Ok(Exception {
        place: schema.place(&one.place)?,
        limit: one.limit.as_ref().map(|value| unit.count(schema, value)).transpose()?,
        off: one.off,
        severity: one.severity,
      })
    });
    some.collect()
  }
}

//! A schema as plain data. Everything but the reader sees only this.

use indexmap::IndexMap;
use loxodrome_engine::FORMAT;
use serde_json::{Value, json};

/// Units of a quantity, and what each one counts in the smallest.
pub type Units = IndexMap<String, f64>;

/// Resolved declarations in numbering order. Load through [`crate::read`]
/// or [`crate::open`]. Manually edited fields bypass consistency checks.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Layout {
  /// Schema identity in diagnostics and generated headings. Part of the digest.
  pub name: String,
  /// Author's revision, independent of the layout format and excluded from the
  /// digest.
  pub version: u32,
  /// `OGC:CRS84` means longitude, then latitude in map rows.
  pub crs: String,
  /// Names allowed in local exceptions. Empty disables place selectors.
  pub limits_by: Vec<String>,
  /// Numbers that several limits may name.
  pub shared: IndexMap<String, loxodrome_engine::settings::Shared>,
  /// Factors from a named unit to its smallest count. For length, one
  /// millimetre is 1,000 micrometres.
  pub quantities: IndexMap<String, Units>,
  /// By the name in the data, such as `rope_net`.
  pub kinds: IndexMap<String, Kind>,
  /// Digests of adjacent `words.*` files, sorted by file name.
  /// Empty when loaded from TOML alone.
  pub words: IndexMap<String, String>,
  /// Custom measurements by name. A declaration alone cannot supply a
  /// module edition.
  pub measures: IndexMap<String, Measure>,
}

/// A signature checked against WebAssembly metadata. Argument order
/// matters even when the names change.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Measure {
  /// Explanation for authors. Excluded from the signature check.
  pub about: String,
  /// Up to eight named arguments in call order. A list counts as one.
  pub takes: IndexMap<String, Held>,
  /// One scalar or list result in the engine's base units.
  pub gives: Held,
  /// Allow an explicitly absent result. An unknown read still gives a gap.
  pub optional: bool,
  /// Digest of the module bytes found by [`Layout::take`]. `None` leaves
  /// callers unable to link this measurement. Even with a digest, the
  /// engine can reject the module's format or core revision.
  pub edition: Option<String>,
}

/// The scalar type of an argument or result, plus its cardinality.
/// A list travels through the host as one handle, even for numbers.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Held {
  /// Kind class or quantity name, `Thing`, `Point`, `Line`, `Area`, `Place`,
  /// `number`, `whole number` or `yes or no`.
  pub what: String,
  /// True for a list of this type, which can be empty. False for one value.
  pub list: bool,
}

/// A measurement as it is printed for rules.
pub(crate) struct Callable {
  /// The module that it is imported from: `core` for one of the engine.
  pub from: &'static str,
  pub name: String,
  pub one: Measure,
}

/// What every thing is, and every one with this shape.
pub const SHAPES: [&str; 4] = ["Thing", "Point", "Line", "Area"];
/// Numbers without a unit, as people write them.
pub const COUNTED: [&str; 3] = ["number", "whole number", "yes or no"];
/// So many things a measurement takes at most.
const MOST: usize = 8;

impl Held {
  /// Encode a scalar as a JSON string and a list as an object with a `list`
  /// key.
  ///
  /// ```
  /// use loxodrome_schema::Held;
  /// let gates = Held {
  ///   what: "Gate".into(),
  ///   list: true,
  /// };
  /// assert_eq!(gates.said()["list"], "Gate");
  /// ```
  pub fn said(&self) -> Value {
    if self.list {
      json!({ "list": self.what })
    } else {
      json!(self.what)
    }
  }
}

impl Measure {
  /// Return the ordered argument types, result type and `may_be_none` flag.
  /// Argument names, description and module edition are excluded.
  pub fn said(&self) -> Value {
    let takes: Vec<Value> = self.takes.values().map(Held::said).collect();
    json!({ "takes": takes, "gives": self.gives.said(), "may_be_none": self.optional })
  }
}

/// One class in the schema. A base kind with descendants has no rows
/// of its own. Concrete descendants inherit its properties.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Kind {
  /// Its name in code, such as `RopeNet`.
  pub class: String,
  /// `point`, `line`, `area` or `none`.
  pub shape: String,
  /// Description for generated kinds. Editing this leaves numbering intact.
  pub about: String,
  /// Kinds that it is too, the nearest first.
  pub is: Vec<String>,
  /// Columns in declaration order with inherited columns first. Look up by
  /// unqualified property name.
  pub properties: IndexMap<String, Property>,
}

impl Kind {
  /// Only expose owner-level plan methods when the kind guarantees a drawing
  /// and those names are free. Property access is always available.
  pub(crate) fn spatial_base(&self) -> &str {
    if self.properties.iter().any(|(name, p)| {
      (p.geometry().is_some() && !p.required)
        || matches!(
          name.as_str(),
          "place" | "length" | "start" | "end" | "places" | "nearest" | "distance_to" | "holds" | "square_meters"
        )
    }) {
      "none"
    } else {
      &self.shape
    }
  }
}

/// One row field or derived reverse link, with the declaration that
/// determines validation and the rule-facing type.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Property {
  /// The kind that declares it.
  pub of: String,
  /// Stored type, including `point`, `polygon`, `line`, `line_z` and
  /// `line_maybe_z`. For a link, the target kind.
  pub holds: String,
  /// Absence of this drawing or integer yields validation evidence.
  pub required: bool,
  /// Shared vertical reference on surveyed lines. Heights are never shifted.
  pub datum: Option<String>,
  /// Level for a bad drawing or missing required value, if declared.
  pub severity: Option<String>,
  /// Level for invalid height evidence, separate from the plan.
  pub height_severity: Option<String>,
  /// `m`, `mm` or `um` for surveyed heights. A plain line has no height unit.
  pub unit: Option<String>,
  /// A thing can have none. That is an answer, and not the same as unknown.
  pub optional: bool,
  /// Allowed spellings for restricted text. `None` leaves text unrestricted.
  pub choices: Option<Vec<String>>,
  /// Empty, `one` or `several`.
  pub link: String,
  /// Minimum number of links. Zero permits a known empty list.
  pub at_least: u32,
  /// Forward field that supplies these incoming links, if derived.
  pub reverse_of: Option<String>,
  /// Description for authors. Omitted from the layout digest.
  pub about: String,
}

impl Property {
  pub(crate) fn geometry(&self) -> Option<&'static str> {
    if !self.link.is_empty() {
      return None;
    }
    match self.holds.as_str() {
      "point" => Some("GeoPoint"),
      "polygon" => Some("GeoPolygon"),
      "line" => Some("GeoLine"),
      "line_z" => Some("GeoLineZ"),
      "line_maybe_z" => Some("GeoLineMaybeZ"),
      _ => None,
    }
  }
}

/// Quantities that every schema has. A schema adds its own.
pub const BUILT_IN: [&str; 1] = ["Length"];

/// The units of one of these.
pub fn built_in(name: &str) -> Option<Units> {
  let units: &[(&str, f64)] = match name {
    "Length" => &[
      ("um", 1.0),
      ("mm", 1e3),
      ("cm", 1e4),
      ("m", 1e6),
      ("km", 1e9),
      ("in", 25_400.0),
      ("ft", 304_800.0),
    ],
    _ => return None,
  };
  Some(units.iter().map(|&(unit, count)| (unit.to_owned(), count)).collect())
}

/// Names for what is no quantity: as people write it, and as the layout has it.
pub const PLAIN: [(&str, &str); 4] = [
  ("text", "str"),
  ("number", "float"),
  ("whole number", "int"),
  ("yes or no", "bool"),
];

/// Words of Python, TypeScript or Rust that are no names there.
const TAKEN: [&str; 74] = [
  "abstract", "become", "box", "var", "final", "gen", "macro", "override", "priv", "ref", "type", "typeof", "unsized",
  "use", "virtual", "where", "and", "as", "assert", "async", "await", "break", "case", "class", "const", "continue",
  "crate", "def", "default", "del", "delete", "do", "dyn", "elif", "else", "enum", "except", "extern", "false",
  "finally", "fn", "for", "from", "function", "global", "if", "impl", "import", "in", "is", "lambda", "let", "loop",
  "match", "mod", "move", "mut", "nonlocal", "not", "or", "pass", "pub", "raise", "return", "self", "static", "struct",
  "super", "trait", "true", "try", "unsafe", "while", "yield",
];

/// Names of what is printed beside the kinds, in one of the languages, or of
/// what each file there has already.
const PRINTED: [&str; 45] = [
  "Boolean",
  "Readonly",
  "LAYOUT",
  "DECLARED",
  "WORDS",
  "SCHEMA",
  "Area",
  "Box",
  "Cell",
  "Err",
  "False",
  "Fields",
  "Id",
  "Known",
  "Line",
  "Links",
  "Literal",
  "Map",
  "None",
  "Number",
  "Object",
  "Ok",
  "Option",
  "PhantomData",
  "Place",
  "Point",
  "Position",
  "Quantity",
  "Record",
  "Schema",
  "Self",
  "Some",
  "String",
  "Thing",
  "Things",
  "True",
  "Value",
  "Vec",
  "Array",
  "Math",
  "RangeError",
  "Default",
  "Clone",
  "Copy",
  "Debug",
];

/// What every property, or everything with a shape, has already in a language.
const THERE: [&str; 27] = [
  "has_own_property",
  "is_prototype_of",
  "property_is_enumerable",
  "table",
  "to_locale_string",
  "to_string",
  "value",
  "value_of",
  "bool",
  "constructor",
  "draw",
  "equals",
  "float",
  "id",
  "int",
  "knows",
  "link",
  "links_to",
  "precedes",
  "written",
  "name_in_finding",
  "not_known",
  "prototype",
  "reverse",
  "schema",
  "shape",
  "str",
];

/// Whether a kind or a quantity can be called that in each language.
fn class_name(name: &str) -> Result<(), String> {
  if !name.starts_with(|first: char| first.is_ascii_uppercase())
    || !name.chars().all(|letter| letter.is_ascii_alphanumeric())
  {
    return Err(format!(
      "{name} is no name for a kind or a quantity: write it as RopeNet"
    ));
  }
  if PRINTED.contains(&name) {
    return Err(format!(
      "{name} is the name of something else in code already. Choose another"
    ));
  }
  Ok(())
}

/// What stands beside the measurements in what is printed, and what each module
/// exports.
const PRINTED_BESIDE: [&str; 13] = [
  "memory",
  "loxodrome_rules",
  "link",
  "reverse",
  "value",
  "measurement",
  "engine_word",
  "make",
  "list",
  "bool",
  "f64",
  "i32",
  "i64",
];

/// Words of JavaScript that no function and nothing that it takes can be
/// called. For a property they are fine.
const RESERVED: [&str; 23] = [
  "arguments",
  "catch",
  "debugger",
  "eval",
  "export",
  "extends",
  "implements",
  "instanceof",
  "interface",
  "lox",
  "new",
  "null",
  "package",
  "private",
  "protected",
  "public",
  "switch",
  "this",
  "throw",
  "undefined",
  "void",
  "with",
  "print",
];

/// Whether a measurement, or something that it takes, can be called that.
fn function_name(name: &str) -> Result<(), String> {
  if RESERVED.contains(&name) {
    return Err("has a name that is taken in one of the languages. Choose another".to_owned());
  }
  property_name(name)
}

/// Whether a property can be called that in each language.
fn property_name(name: &str) -> Result<(), String> {
  let letters = |letter: char| letter.is_ascii_lowercase() || letter.is_ascii_digit() || letter == '_';
  if !name.starts_with(|first: char| first.is_ascii_lowercase()) || !name.chars().all(letters) {
    return Err("has a name that is no name: write small letters, digits and _".to_owned());
  }
  // `end_` too: TypeScript writes both as `end`.
  if THERE.iter().any(|there| camel(there) == camel(name)) || TAKEN.contains(&name) {
    return Err("has a name that is taken, here or in one of the languages. Choose another".to_owned());
  }
  Ok(())
}

/// What is wrong, after the name of what it is about: a quantity, `RopeNet`,
/// `RopeNet.posts` or `limits_by`.
pub(crate) type Wrong = (String, String);

/// So that a message is about something.
fn about<T>(name: &str, said: Result<T, String>) -> Result<T, Wrong> {
  said.map_err(|error| (name.to_owned(), error))
}

impl Layout {
  /// Texts on one line, and quantities by name: how they stand in the file says
  /// nothing.
  pub(crate) fn settle(&mut self) {
    let line = |text: &mut String| *text = text.split_whitespace().collect::<Vec<_>>().join(" ");
    line(&mut self.name);
    self.quantities.sort_keys();
    for kind in self.kinds.values_mut() {
      line(&mut kind.about);
      kind.properties.values_mut().for_each(|one| line(&mut one.about));
    }
    self.measures.values_mut().for_each(|one| line(&mut one.about));
  }

  /// Whether all of it fits together, and can be named in each language of
  /// rules.
  ///
  /// # Errors
  /// Names the property and says what it can be.
  pub(crate) fn check(&self) -> Result<(), Vec<Wrong>> {
    self.check_declarations().map_err(|one| vec![one])?;
    // Each inherited property has already been checked at its declaration.
    let mut errors = Vec::new();
    for (table, name, one) in self.all_properties() {
      if let Err((key, error)) = self.check_one(one) {
        let field = format!("{}.{name}", self.kinds[table].class);
        errors.push((format!("{field}.{key}"), format!("{field} {error}")));
      }
    }
    if !errors.is_empty() {
      return Err(errors);
    }
    self.check_interfaces().map_err(|one| vec![one])
  }

  fn check_declarations(&self) -> Result<(), Wrong> {
    {
      if self.crs != "OGC:CRS84" {
        return Err(("crs".into(), "use OGC:CRS84 (longitude then latitude)".into()));
      }
      let mut datum = None;
      for kind in self.kinds.values() {
        if kind.properties.values().filter(|p| p.geometry().is_some()).count() > 1 {
          return Err((kind.class.clone(), "only one geometry per kind is built yet".into()));
        }
        for one in kind.properties.values() {
          if let Some(d) = &one.datum
            && datum.replace(d).is_some_and(|old| old != d)
          {
            return Err((kind.class.clone(), "use one vertical datum across the map".into()));
          }
        }
      }
      for name in [
        "GeoPoint",
        "GeoPolygon",
        "GeoLine",
        "GeoLineZ",
        "GeoLineMaybeZ",
        "Ground",
        "Surveyed",
        "MaybeSurveyed",
      ] {
        if self.kinds.values().any(|k| k.class == name) || self.quantities.contains_key(name) {
          return Err((name.into(), format!("{name} already names a geometry type")));
        }
      }
    }
    // Names first: what comes after takes them for names.
    for kind in self.kinds.values() {
      about(&kind.class, self.check_names(kind))?;
      for name in kind.properties.keys() {
        let class = format!("{}.{name}", kind.class);
        about(&class, property_name(name).map_err(|error| format!("{class} {error}")))?;
      }
    }
    for (name, units) in &self.quantities {
      about(name, Self::check_units(name, units))?;
    }
    for kind in self.kinds.values() {
      about(&kind.class, self.check_kind(kind))?;
    }
    Ok(())
  }

  fn check_interfaces(&self) -> Result<(), Wrong> {
    self.check_printed()?;
    for (name, one) in &self.measures {
      about(
        &format!("measure {name}"),
        self.check_measure(name, one).map_err(|error| format!("{name} {error}")),
      )?;
    }
    about("limits_by", self.check_limits_by())
  }

  fn check_measure(&self, name: &str, one: &Measure) -> Result<(), String> {
    function_name(name)?;
    let same = |other: &&String| *other != name && camel(other) == camel(name);
    if PRINTED_BESIDE.contains(&name) || self.measures.keys().any(|other| same(&other)) {
      return Err("has a name that something else has in code. Choose another".to_owned());
    }
    if one.about.is_empty() {
      return Err("does not say what it measures".to_owned());
    }
    if one.takes.is_empty() || one.takes.len() > MOST {
      return Err(format!("takes {}: it can take 1 to {MOST}", one.takes.len()));
    }
    let mut names = Vec::new();
    for (own, held) in &one.takes {
      function_name(own).map_err(|error| format!("takes {own}, which {error}"))?;
      if names.contains(&camel(own)) {
        return Err(format!("takes two things that are one name in code: {own}"));
      }
      names.push(camel(own));
      self.check_held(held).map_err(|error| format!("takes {own}, {error}"))?;
    }
    if one.optional && one.gives.list {
      return Err("gives a list, which can be empty, so leave out `may_be_none`".to_owned());
    }
    self.check_held(&one.gives).map_err(|error| format!("gives {error}"))
  }

  fn check_held(&self, held: &Held) -> Result<(), String> {
    let what = held.what.as_str();
    let known = self.quantities.contains_key(what)
      || what == "Place"
      || SHAPES.contains(&what)
      || COUNTED.contains(&what)
      || self.kinds.values().any(|kind| kind.class == what);
    if known {
      return Ok(());
    }
    Err(format!(
      "{what:?}, and that can be: a kind, a quantity, Place, {}, {}",
      SHAPES.join(", "),
      COUNTED.join(", ")
    ))
  }

  /// Whether what is printed has each name once: `a_b` and `a__b` are both
  /// `aB`, and the choices of `Swing.load` are a type `SwingLoad`.
  fn check_printed(&self) -> Result<(), Wrong> {
    let mut types: Vec<_> = self.quantities.keys().cloned().collect();
    for (table, kind) in &self.kinds {
      let mut here = Vec::new();
      for (name, one) in &kind.properties {
        let of = format!("{}.{name}", kind.class);
        let taken = |all: &mut Vec<String>, name: String| {
          let is_taken = all.contains(&name);
          let error = format!("{of} has the name of something else in code: {name}. Choose another");
          all.push(name);
          about(&of, if is_taken { Err(error) } else { Ok(()) })
        };
        taken(&mut here, camel(name))?;
        if one.choices.is_some() && one.of == *table {
          taken(&mut types, format!("{}{}", kind.class, camel(name)))?;
        }
      }
    }
    Ok(())
  }

  fn check_limits_by(&self) -> Result<(), String> {
    for name in &self.limits_by {
      let mut there = self
        .kinds
        .values()
        .filter_map(|kind| kind.properties.get(name))
        .peekable();
      if there.peek().is_none() {
        return Err(format!("limits_by: no kind has a property {name}"));
      }
      let flag = there.peek().is_some_and(|one| one.holds == "bool");
      if there.any(|one| {
        one.link == "several"
          || (one.link.is_empty() && one.holds != "str" && one.holds != "bool")
          || (one.holds == "bool") != flag
      }) {
        return Err(format!(
          "limits_by: {name} is no text, flag or single link of consistent type"
        ));
      }
    }
    Ok(())
  }

  fn check_units(name: &str, units: &Units) -> Result<(), String> {
    class_name(name)?;
    if units.values().any(|count| !count.is_finite() || *count < 1.0) || !units.values().any(|count| *count == 1.0) {
      return Err(format!(
        "{name}: the smallest unit counts 1, and each other one how many of it"
      ));
    }
    if units.values().any(|count| *count >= loxodrome_digest::LARGEST) {
      return Err(format!("{name}: a unit counts less than 2^53 of the smallest one"));
    }
    let letters = |letter: char| letter.is_ascii_alphanumeric() || letter == '/' || letter == '_';
    if let Some(unit) = units
      .keys()
      .find(|unit| !unit.starts_with(|first: char| first.is_ascii_alphabetic()) || !unit.chars().all(letters))
    {
      return Err(format!(
        "{name} has a unit {unit:?}, and code cannot call it that: write letters, digits, _ and /"
      ));
    }
    Ok(())
  }

  /// The name of a kind.
  fn check_names(&self, kind: &Kind) -> Result<(), String> {
    let class = &kind.class;
    class_name(class)?;
    let name = table(class);
    if TAKEN.contains(&name.as_str()) || ["crs", "covers", "removed", "units", "format"].contains(&name.as_str()) {
      return Err(format!(
        "{class} is {name} in the data, which is a word of one of the languages or of a map. Choose another"
      ));
    }
    if self.quantities.contains_key(class) || built_in(class).is_some() {
      return Err(format!("{class} is the name of a quantity already. Choose another"));
    }
    Ok(())
  }

  fn check_kind(&self, kind: &Kind) -> Result<(), String> {
    let choice = |class: &String| {
      self.kinds.values().any(|one| {
        let mut choices = one.properties.iter().filter(|(_, one)| one.choices.is_some());
        choices.any(|(name, _)| *class == format!("{}{}", one.class, camel(name)))
      })
    };
    let class = &kind.class;
    if choice(class) {
      return Err(format!(
        "{class} is the name of something else in code already. Choose another"
      ));
    }
    if !["point", "line", "area", "none"].contains(&kind.shape.as_str()) {
      return Err(format!(
        "{} is a point, a line, an area or none, not {:?}",
        kind.class, kind.shape
      ));
    }
    if kind.about.is_empty() {
      return Err(format!("{} does not say what it is", kind.class));
    }
    Ok(())
  }

  fn check_one(&self, one: &Property) -> Result<(), (&'static str, String)> {
    let wrong = |key: &'static str, why: String| Err((key, why));
    if one.about.is_empty() {
      return wrong("about", "does not say what it means".to_owned());
    }
    if let Some(choices) = &one.choices {
      let said = |choice: &String| crate::rust::variant(choice).to_lowercase();
      if let Some(none) = choices.iter().find(|choice| said(choice).is_empty()) {
        return wrong(
          "choice",
          format!("has a choice that cannot be a name in code: {none:?}"),
        );
      }
      let twice = choices
        .iter()
        .enumerate()
        .find(|(at, one)| choices[..*at].iter().any(|other| said(other) == said(one)));
      if let Some((_, twice)) = twice {
        return wrong(
          "choice",
          format!("has two choices that are one name in code: {twice:?}"),
        );
      }
    }
    if i32::try_from(one.at_least).is_err() {
      return wrong(
        "at_least",
        format!("asks for {} links, which nothing has", one.at_least),
      );
    }
    if one.at_least > 0 && one.link != "several" {
      return wrong("at_least", "has `at_least`, which goes with `links` only".to_owned());
    }
    if one.link == "several" && one.optional {
      return wrong(
        "may_be_none",
        "is a list. Leave out `may_be_none`. Write [] for a known empty list".to_owned(),
      );
    }
    if one.geometry().is_some()
      || one.required
      || one.datum.is_some()
      || one.severity.is_some()
      || one.height_severity.is_some()
    {
      for (level_name, level) in [("severity", &one.severity), ("height_severity", &one.height_severity)] {
        let Some(level) = level else { continue };
        if !matches!(level.as_str(), "info" | "warning" | "error") {
          return wrong(level_name, format!("{level_name} is error, warning or info"));
        }
      }
      let z = one.geometry().is_some() && one.holds.ends_with("_z");
      if z != one.datum.is_some()
        || one.datum.as_ref().is_some_and(|d| d.trim().is_empty())
        || (!z && one.height_severity.is_some())
      {
        return wrong(
          if one.height_severity.is_some() && !z {
            "height_severity"
          } else {
            "datum"
          },
          "give a nonempty datum and optional height_severity only on a line with heights".into(),
        );
      }
      if one.optional {
        return wrong("may_be_none", "use required instead of may_be_none".into());
      }
      if one.geometry().is_some() {
        return match (z, one.unit.as_deref()) {
          (false, None) | (true, Some("m" | "mm" | "um")) => Ok(()),
          (false, _) => wrong("unit", "has no heights, leave out unit".into()),
          _ => wrong("unit", "needs a height unit of m, mm or um".into()),
        };
      }
      if !one.required || !one.link.is_empty() || one.holds != "int" {
        return wrong(
          if one.required { "required" } else { "severity" },
          "required and severity apply to geometry or a required whole number".into(),
        );
      }
    }
    if one.at_least > 0 && one.reverse_of.is_some() {
      return wrong(
        "at_least",
        "follows from what links here, so `at_least` cannot be asked of it".to_owned(),
      );
    }
    if !one.link.is_empty() {
      if one.unit.is_some() {
        return wrong("unit", "is a link, so it has no unit".to_owned());
      }
      let Some(target) = self.kinds.get(&one.holds) else {
        return wrong(
          if one.link == "one" { "link" } else { "links" },
          format!(
            "links to {:?}. The kinds are: {}",
            one.holds,
            list(self.kinds.values().map(|kind| &kind.class))
          ),
        );
      };
      if let Some(turned) = &one.reverse_of {
        let there = target.properties.get(turned);
        // A misspelt destination is reported on the forward link itself.
        if there.is_some_and(|p| !p.link.is_empty() && !self.kinds.contains_key(&p.holds)) {
          return Ok(());
        }
        if !there
          .is_some_and(|there| !there.link.is_empty() && there.reverse_of.is_none() && self.is(&one.of, &there.holds))
        {
          return wrong(
            "reverse",
            format!(
              "turns {}.{turned} around, which does not lead here. Set reverse to a forward link that leads here",
              target.class
            ),
          );
        }
      }
      return Ok(());
    }
    match (self.quantities.get(&one.holds), &one.unit) {
      (Some(units), None) => wrong("unit", format!("needs a unit: {}", list(units.keys()))),
      (Some(units), Some(unit)) if !units.contains_key(unit) => wrong(
        "unit",
        format!(
          "is a {}, which has no unit {unit:?}. It has: {}",
          one.holds,
          list(units.keys())
        ),
      ),
      (Some(_), Some(_)) => Ok(()),
      (None, _) if !PLAIN.iter().any(|(_, plain)| *plain == one.holds) => wrong(
        "holds",
        format!(
          "holds {:?}. It can hold: {}, Length {}",
          one.holds,
          list(PLAIN.iter().map(|(said, _)| *said)),
          "or a quantity of your own"
        ),
      ),
      (None, Some(unit)) => wrong("unit", format!("is no quantity, so it has no unit {unit:?}")),
      (None, None) if one.choices.as_ref().is_some_and(Vec::is_empty) => wrong("choice", "has no choices".to_owned()),
      (None, None) => Ok(()),
    }
  }

  /// Whether it goes from module to module as `f64`, and not as `i32`.
  pub(crate) fn is_wide(&self, held: &Held) -> bool {
    !held.list && (self.quantities.contains_key(&held.what) || COUNTED[..2].contains(&held.what.as_str()))
  }

  /// True if the declared kind is `other` or inherits from it.
  pub fn is(&self, kind: &str, other: &str) -> bool {
    self
      .kinds
      .get(kind)
      .is_some_and(|declared| kind == other || declared.is.iter().any(|base| base == other))
  }

  /// Fingerprint the numbered layout. Reordering kinds or properties
  /// can change column numbers and invalidates old modules. Changing
  /// `version` or a description alone leaves this value unchanged.
  /// Check [`Self::declared`] separately for custom measurements.
  pub fn digest(&self) -> String {
    loxodrome_digest::of_layout(&self.said())
  }

  /// Every measurement that a rule can call: those of the schema, and those of
  /// the engine that have no other of their name there.
  pub(crate) fn callable(&self) -> Vec<Callable> {
    let engine = crate::tables::read("engine.toml", include_str!("engine.toml"));
    let mut engine = engine.map_or_else(|_| Self::default(), |read| read.0);
    engine.settle();
    let own = self.measures.iter().map(|(name, one)| Callable {
      from: "measure",
      name: name.clone(),
      one: one.clone(),
    });
    let is_there = |name: &str| self.measures.keys().any(|own| camel(own) == camel(name));
    let engine = engine.measures.into_iter().filter(|(name, _)| !is_there(name));
    own
      .chain(engine.map(|(name, one)| Callable {
        from: "core",
        name,
        one,
      }))
      .collect()
  }

  /// Fingerprint custom measurement names and signatures in sorted
  /// name order. [`Measure::said`] preserves argument order. Changing
  /// a module body leaves this digest alone but changes its edition.
  pub fn declared(&self) -> String {
    let mut all: serde_json::Map<_, _> = self
      .measures
      .iter()
      .map(|(name, one)| (name.clone(), one.said()))
      .collect();
    all.sort_keys();
    loxodrome_digest::digest(Value::from(all).to_string())
  }

  /// Pretty layout JSON including digests and module editions, with a
  /// trailing newline. Builds the complete value and a string in memory.
  pub fn json(&self) -> String {
    serde_json::to_string_pretty(&self.whole()).unwrap_or_default() + "\n"
  }

  /// The same as data.
  pub(crate) fn whole(&self) -> Value {
    let mut said = self.said();
    said["digest"] = self.digest().into();
    said["words"] = json!(self.words);
    let measures = self.measures.iter().map(|(name, one)| {
      let mut said = one.said();
      let names: Vec<&String> = one.takes.keys().collect();
      (said["names"], said["about"]) = (json!(names), json!(one.about));
      said["edition"] = json!(one.edition);
      (name.clone(), said)
    });
    said["measures"] = measures.collect::<serde_json::Map<_, _>>().into();
    said
  }

  /// Lists of kinds and of properties, because their order gives the numbers.
  fn said(&self) -> Value {
    let mut count = 0..;
    let mut kinds = Vec::new();
    let mut tables = 0..;
    for (name, kind) in &self.kinds {
      let split = self.kinds.values().any(|other| other.is.contains(name));
      let own = kind.properties.iter().filter(|(_, one)| one.of == *name);
      let own: Vec<Value> = own
        .zip(&mut count)
        .map(|((name, one), number): (_, u32)| {
          let mut cell = json!({
            "number": number,
            "name": name,
            "type": one.holds,
            "unit": one.unit,
            "optional": one.optional,
            "choices": one.choices,
            "link": one.link,
            "at_least": one.at_least,
            "reverse_of": one.reverse_of,
            "about": one.about,
          });
          if one.geometry().is_some() || one.required {
            cell["required"] = one.required.into();
            cell["severity"] = one.severity.as_deref().unwrap_or("error").into();
            if let Some(datum) = &one.datum {
              cell["datum"] = datum.clone().into();
              cell["height_severity"] = one.height_severity.as_deref().unwrap_or("error").into();
            }
          }
          cell
        })
        .collect();
      let number: Option<u32> = if split { None } else { tables.next() };
      kinds.push(json!({
        "name": name,
        "class": kind.class,
        "number": number,
        "about": kind.about,
        "is": kind.is,
        "properties": own,
      }));
    }
    let layout = json!({
      "format": FORMAT,
      "crs": self.crs,
      "name": self.name,
      "version": self.version,
      "limits_by": self.limits_by,
      "shared":self.shared,
      "quantities": self.quantities,
      "kinds": kinds,
    });
    layout
  }

  /// Discover measurements from the first `measures` section. A missing
  /// section, unreadable JSON or a [declaration mismatch](../loxodrome_digest/module/fn.fits.html)
  /// returns `Ok(())` without updating any editions. The check covers
  /// the schema reference, argument and result types, optionality and
  /// unit factors. A module may declare a subset of the measurements.
  ///
  /// On a match, each listed name gets the digest of the complete module.
  /// Discovery checks `format` and `words_of_core` before recording editions.
  /// [`open_measures`](../loxodrome_engine/measures/fn.open_measures.html)
  /// checks both revisions again, the declarations and the recorded digest.
  /// The host then checks the functions when it loads the WebAssembly.
  ///
  /// Here a park counter has the right signature and an old revision.
  /// The test builds just the metadata needed for both checks.
  ///
  /// ```
  /// # use loxodrome_schema::read;
  /// # use loxodrome_engine::{FORMAT, rule::WORDS, measures::{open_measures, drop_measures}};
  /// # use serde_json::json;
  /// # fn main() -> Result<(), String> {
  /// # let park = read("park.toml", r#"
  /// # name = "park"
  /// # version = 1
  /// # crs = "OGC:CRS84"
  /// # [measure.pairs]
  /// # about = "Pairs of seats on a beam."
  /// # takes = { seats = "whole number" }
  /// # gives = "whole number"
  /// # "#)?;
  /// # let module = |format, words| {
  /// #     let section = json!({"schema":null, "format":format, "words_of_core":words,
  /// #         "measures":{"pairs":park.measures["pairs"].said()}});
  /// #     let body = format!("\x08measures{section}");
  /// #     let mut bytes = b"\0asm\x01\0\0\0\0".to_vec();
  /// #     let mut n = body.len();
  /// #     while n >= 128 {
  /// #         bytes.push((n as u8) | 128);
  /// #         n >>= 7;
  /// #     }
  /// #     bytes.push(n as u8);
  /// #     bytes.extend_from_slice(body.as_bytes());
  /// #     bytes
  /// # };
  /// # let mut layout = park.clone();
  /// # layout.take(b"no section")?;
  /// # assert!(layout.measures["pairs"].edition.is_none());
  /// # let current = module(FORMAT, WORDS);
  /// # layout.take(&current)?;
  /// # drop_measures(open_measures(&layout.json(), &current)?);
  /// for bytes in [module(FORMAT - 1, WORDS), module(FORMAT, WORDS - 1)] {
  ///   let mut layout = park.clone();
  ///   assert!(layout.take(&bytes).unwrap_err().contains("Rebuild"));
  ///   assert_eq!(layout, park);
  ///   assert!(
  ///     open_measures(&layout.json(), &bytes)
  ///       .unwrap_err()
  ///       .contains("Rebuild")
  ///   );
  /// }
  /// # Ok(())
  /// # }
  /// ```
  ///
  /// # Errors
  /// A matching module has an incompatible revision or a measurement
  /// already has an edition. An error leaves the layout unchanged.
  pub fn take(&mut self, module: &[u8]) -> Result<(), String> {
    let section = loxodrome_digest::module::section(module, "measures");
    let Some(text) = section else { return Ok(()) };
    let section = match serde_json::from_slice(text) {
      Ok(loxodrome_digest::json::Unique(value)) => value,
      Err(error) if error.is_data() => return Err(format!("Rebuild the measurements. {error}")),
      Err(_) => return Ok(()),
    };
    if loxodrome_digest::module::fits(&self.whole(), &section).is_err() {
      return Ok(());
    }
    for (key, expected) in [("format", FORMAT), ("words_of_core", loxodrome_engine::rule::WORDS)] {
      if section[key] != expected {
        return Err(format!(
          "Rebuild the measurements for {key} {expected}. The module declares {}.",
          section[key]
        ));
      }
    }
    let names = section["measures"].as_object().into_iter().flat_map(|all| all.keys());
    for name in names.clone() {
      if self.measures[name].edition.is_some() {
        return Err(format!("Two modules measure {name}. Keep only one beside the schema."));
      }
    }
    let edition = loxodrome_digest::digest(module);
    for name in names {
      self.measures[name].edition = Some(edition.clone());
    }
    Ok(())
  }

  /// The line on top of each printed file.
  pub(crate) fn head(&self) -> String {
    format!(
      "The schema {}, version {}. Printed from it, so change that and not this. Layout {}.",
      self.name,
      self.version,
      self.digest()
    )
  }
}

/// `AgeGroup` for `age_group`.
pub(crate) fn camel(name: &str) -> String {
  let up = |part: &str| part[..1].to_uppercase() + &part[1..];
  name.split('_').filter(|part| !part.is_empty()).map(up).collect()
}

/// Name of a kind in the data: `rope_net` for `RopeNet`.
pub fn table(class: &str) -> String {
  let mut name = String::new();
  let mut before = ' ';
  for letter in class.chars() {
    if letter.is_ascii_uppercase() && (before.is_ascii_lowercase() || before.is_ascii_digit()) {
      name.push('_');
    }
    name.push(letter.to_ascii_lowercase());
    before = letter;
  }
  name
}

pub(crate) fn list(names: impl IntoIterator<Item = impl AsRef<str>>) -> String {
  names
    .into_iter()
    .map(|name| name.as_ref().to_owned())
    .collect::<Vec<_>>()
    .join(", ")
}

#[cfg(test)]
mod tests {
  const OWN: &str = r#"
    name = "own"
    crs = "OGC:CRS84"
    version = 1
    [measure.turn_deg]
    about = "Another one."
    takes = { by = "number" }
    gives = "number"
  "#;

  #[test]
  fn what_the_engine_declares_can_be_printed() {
    let (engine, _) = crate::tables::read("engine.toml", include_str!("engine.toml")).unwrap();
    assert_eq!(engine.check(), Ok(()));
    let layout = crate::read("own.toml", OWN).unwrap();
    // One of the same name takes its place.
    assert_eq!(layout.callable().len(), engine.measures.len());
    let printed = crate::python::print(&layout);
    assert!(printed.contains("@measurement\ndef turn_deg(by: float)"), "{printed}");
    assert!(!printed.contains("@engine_word\ndef turn_deg"));
    assert!(printed.contains("@engine_word\ndef crossings("));
  }

  #[test]
  fn those_of_the_engine_are_no_part_of_a_schema() {
    let layout = crate::read("own.toml", OWN).unwrap();
    assert!(!layout.json().contains("crossings"));
  }
}

//! What a rule says about itself, as plain data: the same from every language.
//!
//! A module of WebAssembly has it as JSON in its section `rule`. A host that
//! judges without a module hands over the same text.
//!
//! ```json
//! {"format": 4, "words_of_core": 3,
//!  "schema": "81c1a52f5a0be8ad", "words": {"words.rs": "9d2f0a7b1c3e4f50"},
//!  "properties": [["swing", "seats"]], "kinds": [], "texts": [], "labels": [], "files": ["rules/swing_room.rs"],
//!  "rule": {"id": "swing.room", "version": 1, "text": "Seats hang far enough apart.", "kind": "swing", "link": null,
//!           "limit": {"name": "min_room_mm", "value": {"count": 1200, "unit": "mm", "of": "Length"}, "stricter": -1, "why": "…"},
//!           "numbers": [], "reach": {"count": 5, "unit": "m", "of": "Length"},
//!           "exceptions": [{"where": {"age_group": "toddlers"}, "limit": {"count": 900, "unit": "mm", "of": "Length"}, "off": null}]},
//!  "examples": [{"name": "Narrow", "things": [{"kind": "swing", "id": "A", "values": {"geometry": [[0, 0], [2, 0]], "seats": 2}},
//!                      {"kind":"swing","id":"B","values":{"geometry":[[0,1],[2,1]]}}],
//!    "expect":[{"on":"A","value":{"count":1,"unit":"m","of":"Length"},"at":[0,0],"shown":{}},{"on":"B","reason":"missing_value"}]}]}
//! ```

use std::collections::BTreeMap;

use loxodrome_digest::codes::{Code, Diagnostic};
use serde::{Deserialize, Serialize};
use serde_json::Value;

/// Current rule module format. Layouts and measurements version separately.
pub const FORMAT: u32 = 4;
use crate::example::Example;
use crate::grid::MAX_EXTENT_M;
use crate::rows::whole;
use crate::schema::Schema;
/// Goes up when a word in [`each_word`](crate::each_word) goes or means
/// something else, but not for a new one.
pub const WORDS: u32 = 3;

/// Everything that a rule says. A name that is not here is refused, and not
/// passed over: it would change a verdict, or mean a newer engine.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Section {
  #[serde(rename = "format")]
  pub(crate) format: u32,
  words_of_core: u32,
  #[serde(default)]
  pub(crate) requires_optional_drawings: bool,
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
  /// Core operations present in compiled code, independently checked by the
  /// host.
  #[serde(default)]
  pub(crate) reads: Option<Vec<String>>,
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
  pub limit: Option<Limit>,
  /// Choices from the rule file, separate from choices fixed in code.
  #[serde(default)]
  pub comparison: BTreeMap<String, Comparison>,
  pub numbers: Vec<Number>,
  /// Upper ends in declaration order. They have settings but no reading slot.
  #[serde(default)]
  pub ends: Vec<Number>,
  #[serde(default)]
  exceptions: Vec<Except>,
  /// How far it looks for what is near, a length.
  reach: Option<Value>,
  /// Plain limits compared directly with the distance between the two subjects.
  #[serde(default)]
  pub distance_limits: Vec<String>,
  /// Largest supported primary limit, in the measurement quantity.
  pub horizon: Option<Value>,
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

#[derive(Debug, Clone, Copy, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub(crate) enum Comparison {
  Exact,
  Rounded,
}

/// Format 4 records a reduced fraction in the named unit of the limit.
#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct Step {
  count: u64,
  #[serde(default = "Step::one", skip_serializing_if = "Step::whole")]
  denominator: u64,
  pub unit: String,
  ties: Ties,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
enum Ties {
  AwayFromZero,
}

impl Step {
  // Absence selects the default. An explicit null is not a step.
  fn read<'de, D: serde::Deserializer<'de>>(input: D) -> Result<Option<Self>, D::Error> {
    let step = Self::deserialize(input)?;
    let ratio = loxodrome_digest::module::step_ratio(step.count.into(), step.denominator.into());
    if ratio != Some((step.count, step.denominator)) {
      return Err(serde::de::Error::custom(
        "give the rounding step as a reduced positive fraction with both parts below 2^53",
      ));
    }
    Ok(Some(step))
  }

  fn one() -> u64 {
    1
  }

  fn whole(denominator: &u64) -> bool {
    *denominator == 1
  }

  pub fn size(step: Option<&Self>) -> f64 {
    step.map_or(1., |s| s.count as f64 / s.denominator as f64)
  }

  pub fn fits(&self, value: f64) -> bool {
    // Settings are whole and the fraction is reduced. Taking a remainder
    // against the decimal step itself would reject e.g. 3 as a multiple of 0.1.
    value % self.count as f64 == 0.
      && (value / self.count as f64 * self.denominator as f64).abs() < crate::rows::TOO_LARGE
  }

  pub fn rounded(step: Option<&Self>, raw: f64, factor: f64) -> f64 {
    let Some(step) = step else { return whole(raw / factor) };
    let (n, d) = (step.count as f64, step.denominator as f64);
    whole(raw * d / (factor * n)) * n / d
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
  pub upper: Option<String>,
  pub shared: Option<String>,
  #[serde(default)]
  pub break_at: bool,
  pub exact: Option<bool>,
  #[serde(default, deserialize_with = "Step::read", skip_serializing_if = "Option::is_none")]
  pub round_to: Option<Step>,
  why: String,
}

/// An input (0) or another limit (+1 or -1). Counts are in the named unit.
#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct Number {
  pub name: String,
  pub of: Option<String>,
  pub stricter: i8,
  pub upper: Option<String>,
  pub shared: Option<String>,
  #[serde(default)]
  pub break_at: bool,
  #[serde(skip_serializing_if = "Option::is_none")]
  pub exact: Option<bool>,
  #[serde(default, deserialize_with = "Step::read", skip_serializing_if = "Option::is_none")]
  pub round_to: Option<Step>,
  pub value: Option<i64>,
  pub why: Option<String>,
  pub range: Option<[i64; 2]>,
  #[serde(skip)]
  pub unit: Unit,
}

impl Number {
  pub fn check(&mut self, schema: &Schema) -> Result<(), String> {
    let name = &self.name;
    self.unit = Unit::named(schema, name, self.of.as_deref().unwrap_or_default())?;
    if self.exact.is_some() && self.stricter == 0 {
      return Err(format!("Choose exact on a limit, not input {name}"));
    }
    if self.round_to.is_some() && self.stricter == 0 {
      return Err(format!("Choose round_to on a limit, not input {name}"));
    }
    if self.break_at && (self.stricter == 0 || self.upper.is_some()) {
      return Err(format!("Use break_at on a single limit, not {name}"));
    }
    if !(-1..=1).contains(&self.stricter) {
      return Err(format!("{name}: stricter must be -1, 0 or 1"));
    }
    if self.why.as_deref().is_none_or(|why| why.trim().is_empty()) {
      return Err(format!("{name} needs why"));
    }
    let value = self.value.ok_or_else(|| format!("{name} needs a value"))?;
    self.check_value(value, false)
  }

  pub fn check_value(&self, value: i64, profile: bool) -> Result<(), String> {
    check_value(&self.name, &self.unit, self.range, value, profile)
  }
}

pub(crate) fn check_value(
  name: &str,
  unit: &Unit,
  range: Option<[i64; 2]>,
  value: i64,
  profile: bool,
) -> Result<(), String> {
  if (value as f64 * unit.factor).abs() >= crate::rows::TOO_LARGE {
    return Err(format!("{name} is too large in its smallest unit"));
  }
  match range {
    None if profile => Err(format!("nobody else may set {name}: its file has no range")),
    Some([low, high]) if low >= high || !(low..=high).contains(&value) => {
      Err(format!("{name} = {value}, and it can be {low} to {high}"))
    }
    _ => Ok(()),
  }
}

pub(crate) fn check_names<'a>(primary: &'a str, numbers: impl IntoIterator<Item = &'a Number>) -> Result<(), String> {
  let reserved = [
    "range", "severity", "trial", "when", "why", "version", "numbers", "except", "where", "any", "off",
  ];
  if reserved.contains(&primary) || !primary.is_empty() && primary.trim().is_empty() {
    return Err(format!(
      "Rename the primary limit `{primary}` because its name is empty or reserved."
    ));
  }
  let mut used = std::collections::BTreeSet::from([primary]);
  for number in numbers {
    let name = number.name.as_str();
    if name.trim().is_empty() {
      return Err("Give each number a name in the rule and in [numbers]".into());
    }
    if reserved.contains(&name) {
      return Err(format!(
        "Rename `{name}` in the rule and in [numbers] because it is reserved"
      ));
    }
    if !used.insert(name) {
      return Err(format!("Declare `{name}` only once in the rule"));
    }
  }
  Ok(())
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
struct Except {
  #[serde(rename = "where")]
  place: BTreeMap<String, Value>,
  limit: Option<Value>,
  #[serde(default)]
  numbers: BTreeMap<String, i64>,
  off: Option<bool>,
  severity: Option<Severity>,
  /// For whoever reviews it.
  #[serde(rename = "why")]
  _why: Option<String>,
}

/// Another limit somewhere, in the unit of the limit.
#[derive(Debug, Clone)]
pub(crate) struct Exception {
  /// The selectors named by this exception.
  pub place: BTreeMap<String, crate::schema::Answer>,
  pub limit: Option<f64>,
  pub numbers: BTreeMap<String, i64>,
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
  Ok(unrounded(schema, value)?.map(|(base, of)| (whole(base), of)))
}

fn unrounded(schema: &Schema, value: &Value) -> Result<Option<(f64, String)>, String> {
  if !value.is_object() {
    return Ok(None);
  }
  let (one, factor) = reading(schema, value)?;
  Ok(Some((one.count * factor, one.of)))
}

fn reading(schema: &Schema, value: &Value) -> Result<(Quantity, f64), String> {
  let one: Quantity = serde_json::from_value(value.clone())
    .map_err(|_| format!("a quantity has a `count`, a `unit` and the name that it is `of`, and this is {value}"))?;
  let factor = schema.quantities.get(&one.of).and_then(|units| units.get(&one.unit));
  let factor = factor.ok_or_else(|| format!("the schema has no {} in {:?}", one.of, one.unit))?;
  Ok((one, *factor))
}

/// An example height has to name an exact survey sample. A candidate
/// is valid only if converting back gives the original count.
pub(crate) fn height(schema: &Schema, value: &Value, unit: &str) -> Result<i64, String> {
  let (one, factor) = reading(schema, value)?;
  if one.of != "Length" {
    return Err("expected a Length".into());
  }
  let survey = schema.quantities["Length"][unit];
  let candidate = (one.count * factor / survey).round();
  crate::rows::exact(candidate)
    .filter(|_| candidate * survey / factor == one.count)
    .ok_or_else(|| crate::rows::height_advice(unit))
}

/// Display a reading without changing its side of a whole threshold.
pub(crate) fn named_count(value: f64, scale: f64) -> f64 {
  let count = value / scale;
  // A custom unit can itself have a fractional factor. Preserve equality
  // and the side of a whole threshold when converting back for display.
  let nearest = count.round();
  let edge = nearest * scale;
  if edge == value {
    nearest
  } else if count != nearest {
    count
  } else if value > edge {
    count.next_up()
  } else {
    count.next_down()
  }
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

  /// An example can expect a fraction of the smallest unit. Keep it
  /// in that unit, just like the measurement. Settings stay whole.
  pub fn expected_base(&self, schema: &Schema, value: &Value) -> Result<f64, String> {
    if let Some((base, of)) = unrounded(schema, value)?
      && of == self.of
      && base.is_finite()
    {
      return Ok(base);
    }
    self.count(schema, value)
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
      let hint = match (&*self.of, &*of) {
        // Python has a word of its own for these two. Any other unit is written
        // out.
        ("Length", "") if ["mm", "m"].contains(&&*self.name) => format!(". Give it the unit: {}({value})", self.name),
        (quantity, "") => format!(". Give it the unit: {quantity}({value}, \"{}\")", self.name),
        ("", _) => ". Write the number alone".to_owned(),
        _ => String::new(),
      };
      return Err(format!(
        "the limit is a {}, and this is a {}: {value}{hint}",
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

impl Section {
  fn pair_search(&self) -> bool {
    self
      .reads
      .as_ref()
      .is_some_and(|ops| ops.iter().any(|op| op == "near_pair"))
  }

  /// A pair's search stops at `within`. This supplies a horizon for a
  /// bound without imposing the primary limit check on unrelated readings.
  pub(crate) fn bound_horizon(&self) -> Option<&Value> {
    if self.pair_search() {
      self.rule.reach.as_ref()
    } else {
      self.rule.horizon.as_ref()
    }
  }

  /// Read a rule declaration before a layout is available. Use
  /// [`Self::read`] to check the schema, dependencies and numbers too.
  ///
  /// # Errors
  /// Malformed rule JSON, reserved id, incompatible revisions or a
  /// missing explanation of the rule or its limit.
  pub fn parse(text: &str) -> Result<Self, String> {
    Self::parsed(text).map_err(String::from)
  }

  fn parsed(text: &str) -> Result<Self, Diagnostic> {
    #[derive(Deserialize)]
    struct Form {
      format: u32,
    }
    let wrong = |error: serde_json::Error| {
      Code::Declaration.error(format!("Rebuild the rule. Its declaration is invalid: {error}"))
    };
    let mut raw = loxodrome_digest::json::read(text).map_err(wrong)?;
    let Form { format } = Form::deserialize(&raw).map_err(wrong)?;
    if format != FORMAT && format != 3 {
      return Err(Code::Format.error(format!(
        "Rule format {format} is unsupported, rebuild for format {FORMAT}."
      )));
    }
    if raw["rule"].get("limit").is_some_and(Value::is_null) {
      return Err(Code::Declaration.error("Omit limit for a decision or declare the numeric limit"));
    }
    if format == 3 {
      loxodrome_digest::module::check_format_three(&raw, false).map_err(|e| Code::Format.error(e))?;
    } else {
      // Serde's Option treats an explicit null like an absent field.
      for field in ["range", "horizon"] {
        if raw["rule"].get(field).is_some_and(Value::is_null) {
          return Err(Code::Declaration.error(format!("Omit {field} or give it a value")));
        }
      }
    }
    if format == FORMAT
      && let Some(texts) = raw.get_mut("texts").and_then(Value::as_array_mut)
    {
      for (i, entry) in texts.iter_mut().enumerate() {
        use loxodrome_digest::module::valid_reason;
        if entry.as_str().is_some_and(valid_reason) {
          continue;
        }
        if let Some(obj) = entry.as_object_mut()
          && obj.len() == 1
          && let Some(literal) = obj.get_mut("literal")
          && literal.as_str().is_some_and(|s| !valid_reason(s))
        {
          *entry = literal.take();
          continue;
        }
        return Err(Code::Declaration.error(format!(
          "texts[{i}] needs visible text on one line of at most 512 UTF-8 bytes without control characters"
        )));
      }
    }
    let section: Self = serde_json::from_value(raw).map_err(wrong)?;
    if format == FORMAT {
      for example in &section.examples {
        example
          .check_findings(section.rule.limit.as_ref())
          .map_err(|e| Code::Expectation.error(e))?;
      }
      let pair = section.pair_search();
      if pair && section.rule.reach.is_none() {
        return Err(Code::Declaration.error("A pair search needs reach"));
      }
      if !pair && !section.rule.distance_limits.is_empty() {
        return Err(Code::Declaration.error("distance_limits needs a pair search"));
      }
    }
    let id = &section.rule.id;
    if id == "shared" {
      return Err(Code::Declaration.error("Choose another rule id because [shared] holds folder settings"));
    }
    if id.starts_with("schema.") {
      return Err(Code::Declaration.error("Rule names beginning with schema. belong to the engine."));
    }
    if section.words_of_core != WORDS {
      return Err(Code::Core.error(format!("{id} requires other core words, rebuild for revision {WORDS}.")));
    }
    if section.rule.text.trim().is_empty() {
      return Err(Code::Declaration.error(format!(
        "{id} does not say what it measures: begin its file with a text"
      )));
    }
    let Some(limit) = &section.rule.limit else {
      let rule = &section.rule;
      if rule.horizon.is_some()
        || !rule.distance_limits.is_empty()
        || rule.range.is_some()
        || !rule.ends.is_empty()
        || !rule.comparison.is_empty()
        || rule.numbers.iter().any(|n| n.stricter != 0 || n.upper.is_some())
        || rule
          .exceptions
          .iter()
          .any(|e| e.limit.is_some() || !e.numbers.is_empty())
      {
        return Err(Code::Declaration.error(format!("{id}: a decision has no limits")));
      }
      return Ok(section);
    };
    if limit.name.is_empty() {
      return Err(Code::Declaration.error("Give the limit a name"));
    }
    if limit.why.trim().is_empty() {
      return Err(Code::Settings.error(format!("{id}: say with `why` where the limit comes from")));
    }
    if ![-1, 1].contains(&limit.stricter) {
      return Err(Code::Declaration.error(format!("{id}: `stricter` is 1 or -1")));
    }
    Ok(section)
  }

  /// Check rule section JSON against the layout. See [`crate::judge`].
  ///
  /// # Errors
  /// Bad JSON, reserved id, incompatible format, inputs or dependencies.
  pub fn read(schema: &Schema, text: &str) -> Result<Self, String> {
    Self::checked(schema, text).map_err(String::from)
  }

  pub(crate) fn checked(schema: &Schema, text: &str) -> Result<Self, Diagnostic> {
    let mut section = Self::parsed(text)?;
    let id = &section.rule.id;
    if section.schema != schema.digest {
      return Err(Code::Layout.error(format!(
        "{id} was built for another schema than {}, version {}, as it is now, so rebuild it.",
        schema.name, schema.version
      )));
    }
    if let Some((file, _)) = section
      .words
      .iter()
      .find(|(file, was)| schema.words.get(*file) != Some(was))
    {
      return Err(Code::Words.error(format!(
        "{id} was built with other words than {file} has now, so rebuild it."
      )));
    }
    for (name, was) in &section.measures {
      let now = schema
        .measures
        .get(name)
        .ok_or_else(|| Code::Edition.error(format!("{id} asks for {name}, which this schema does not measure")))?;
      if now.edition.as_ref() != Some(was) {
        return Err(Code::Edition.error(format!(
          "{id} was built with another edition of the measurement {name}, so rebuild it."
        )));
      }
    }
    if section.format == 3 {
      let limit = section.rule.limit.as_ref().and_then(|limit| limit.value["of"].as_str());
      let numbers = section.rule.numbers.iter().filter_map(|number| number.of.as_deref());
      if let Some(of) = limit
        .into_iter()
        .chain(numbers)
        .find(|of| schema.newer_units.contains(of))
      {
        return Err(Code::Format.error(format!("{of} is a new kind of unit and needs rule format 4")));
      }
    }
    section
      .rule
      .check_numbers(schema)
      .map_err(|e| Code::Settings.error(e))?;
    Ok(section)
  }
}

impl Declared {
  pub(crate) fn check_horizon(
    &self,
    schema: &Schema,
    unit: &Unit,
    number: Option<&Number>,
    limits: impl IntoIterator<Item = f64>,
  ) -> Result<(), String> {
    let (name, stricter, break_at, exact, step) = match number {
      Some(n) => (&n.name, n.stricter, n.break_at, n.exact, n.round_to.as_ref()),
      None => {
        let Some(limit) = &self.limit else { return Ok(()) };
        (
          &limit.name,
          limit.stricter,
          limit.break_at,
          limit.exact,
          limit.round_to.as_ref(),
        )
      }
    };
    if self.distance_limits.contains(name) {
      let radius = self.reach(schema)?.ok_or("pairs needs within")?;
      // For > and <=, readings up to half a step above the limit
      // still round to it. For >= and < the boundary is below it.
      let pad = match (exact, stricter, break_at) {
        (Some(false), -1, true) | (Some(false), 1, false) => Step::size(step) / 2.,
        _ => 0.,
      };
      if let Some(v) = limits.into_iter().find(|&v| (v + pad) * unit.factor > radius) {
        let rounding = if pad > 0. { " plus half a rounding step" } else { "" };
        return Err(format!(
          "{name} = {v} {}{rounding} is beyond the horizon set by within = {} mm. Increase within or lower {name}",
          unit.name,
          radius / 1000.
        ));
      }
      return Ok(());
    }
    let Some(value) = &self.horizon else { return Ok(()) };
    let end = unit.count(schema, value).map_err(|why| format!("horizon: {why}"))?;
    if end <= 0. {
      return Err("a horizon must be positive".into());
    }
    if unit.of == "Length" && self.reach(schema)?.is_some_and(|reach| end * unit.factor > reach) {
      return Err("the search horizon is beyond reach".into());
    }
    if let Some(value) = limits.into_iter().find(|&v| v > end) {
      return Err(format!("{name} = {value} is beyond the horizon of {end} {}", unit.name));
    }
    Ok(())
  }

  pub fn check_numbers(&mut self, schema: &Schema) -> Result<(), String> {
    let rule = self;
    check_names(rule.primary(), rule.numbers.iter().chain(&rule.ends))?;
    for number in rule.numbers.iter_mut().chain(&mut rule.ends) {
      number.check(schema)?;
    }
    let Some(limit) = &rule.limit else { return Ok(()) };
    let unit = rule.unit(schema)?;
    for (i, name) in rule.distance_limits.iter().enumerate() {
      let length = if name == &limit.name {
        unit.of == "Length"
      } else {
        rule
          .numbers
          .iter()
          .any(|n| &n.name == name && n.stricter != 0 && n.unit.of == "Length")
      };
      if !length || rule.distance_limits[..i].contains(name) {
        return Err(format!(
          "distance_limits must name each pair distance limit once: {name}"
        ));
      }
    }
    if limit.break_at && limit.upper.is_some() {
      return Err("Use break_at on a single limit".into());
    }
    let mut ends = rule.ends.iter();
    for (name, upper, direction, unit) in std::iter::once((&limit.name, &limit.upper, limit.stricter, &unit))
      .chain(rule.numbers.iter().map(|n| (&n.name, &n.upper, n.stricter, &n.unit)))
    {
      if let Some(upper) = upper {
        let end = ends
          .next()
          .ok_or_else(|| format!("Give the band {name} an upper end {upper}"))?;
        if direction != 1
          || end.stricter != -1
          || end.break_at
          || end.exact.is_some()
          || end.round_to.is_some()
          || end.upper.is_some()
          || end.name != *upper
          || unit.name != end.unit.name
          || unit.of != end.unit.of
        {
          return Err(format!("Declare {name} and {upper} as a band in the same unit"));
        }
      }
    }
    if ends.next().is_some() {
      return Err("Declare each upper end in a band".into());
    }
    Ok(())
  }

  /// How far it looks, in micrometers.
  ///
  /// # Errors
  /// Says that this is no such length.
  pub fn reach(&self, schema: &Schema) -> Result<Option<f64>, String> {
    let Some(reach) = &self.reach else { return Ok(None) };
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
    self
      .limit
      .as_ref()
      .map_or_else(|| Ok(Unit::default()), |l| Unit::of(schema, l))
  }

  pub fn primary(&self) -> &str {
    self.limit.as_ref().map_or("", |l| &l.name)
  }

  pub fn exceptions(&self, schema: &Schema, unit: &Unit) -> Result<Vec<Exception>, String> {
    let some = self.exceptions.iter().map(|one| {
      Ok(Exception {
        place: schema.place(&one.place)?,
        numbers: one.numbers.clone(),
        limit: one.limit.as_ref().map(|value| unit.count(schema, value)).transpose()?,
        off: one.off,
        severity: one.severity,
      })
    });
    some.collect()
  }
}

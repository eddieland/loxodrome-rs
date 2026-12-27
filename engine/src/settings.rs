//! What people decide about a rule and not its author's code: the limit, how
//! bad it is to break it, and where something else holds.
//!
//! It stands as TOML in a file beside the rule. A profile has the same for many
//! rules, by their ids, and lies on top. The form of both is in `contract.md`.

use std::collections::BTreeMap;

use serde_json::{Value, json};
use toml::de::{DeTable, DeValue};

use crate::rule::{Declared, Exception, Number, Section, Severity, Unit, check_names};
use crate::schema::Schema;

/// Times at which a rule can run, the earliest first.
pub const TIMES: [&str; 4] = ["instant", "debounced", "on demand", "batch"];

/// What holds for a rule, in the unit of its limit.
#[derive(Debug, Clone)]
pub(crate) struct Settings {
  pub severity: Severity,
  pub limit: f64,
  pub numbers: Vec<Number>,
  /// The first numbers have slots. Upper ends follow them.
  slots: usize,
  pub upper: Option<String>,
  /// Of two for the same place the later one holds.
  pub exceptions: Vec<Exception>,
  /// The properties that an exception names, as the schema orders them.
  pub limits_by: Vec<String>,
  /// What it says is seen and does not count.
  pub trial: bool,
  pub when: String,
  /// What others may set. Without it, nothing.
  range: Option<[f64; 2]>,
  /// What somebody should know who laid a profile on top.
  pub notes: Vec<String>,
  /// The number of the first exception that the profile has.
  pub laid: usize,
}

type Place = BTreeMap<String, String>;

/// One file, or what a profile has for one rule. Numbers are in the unit of the
/// limit.
#[derive(Debug, Default)]
struct Lines {
  version: Option<i64>,
  severity: Option<Severity>,
  limit: Option<i64>,
  range: Option<[i64; 2]>,
  why: Option<String>,
  trial: Option<bool>,
  when: Option<String>,
  except: Vec<Except>,
  numbers: BTreeMap<String, i64>,
}

#[derive(Debug, Clone)]
struct Except {
  place: BTreeMap<String, Value>,
  numbers: BTreeMap<String, i64>,
  limit: Option<i64>,
  off: Option<bool>,
  severity: Option<Severity>,
  why: Option<String>,
}

/// Put what a file beside a rule says into what the rule says about itself. If
/// something of it was there already, it is replaced.
///
/// # Errors
/// Says what to write instead.
pub fn fill(schema: &str, said: &str, file: &str) -> Result<String, String> {
  let schema = Schema::read(schema)?;
  let mut said: Value =
    serde_json::from_str(said).map_err(|error| format!("what the rule says is no JSON: {error}"))?;
  let rule = &mut said["rule"];
  let text = |value: &Value| value.as_str().unwrap_or_default().to_owned();
  let name = text(&rule["limit"]["name"]);
  let of = text(&rule["limit"]["value"]["of"]);
  let of = if of.is_empty() { text(&rule["limit"]["of"]) } else { of };
  let unit = Unit::named(&schema, &name, &of)?;
  let mut numbers: Vec<Number> = serde_json::from_value(rule["numbers"].clone())
    .map_err(|error| format!("Declare the rule's numbers as a list ({error})."))?;
  let slots = numbers.len();
  let ends = std::iter::once((rule["limit"]["upper"].as_str(), Some(of.as_str())))
    .chain(numbers.iter().map(|n| (n.upper.as_deref(), n.of.as_deref())))
    .filter_map(|(upper, of)| Some(json!({"name":upper?, "of":of,"stricter":-1})))
    .collect::<Vec<_>>();
  for end in ends {
    numbers.push(serde_json::from_value(end).map_err(|e| e.to_string())?);
  }
  check_names(&name, &numbers)?;
  let file = parsed(file)?;
  let lines = Lines::of(file.get_ref(), &name, &numbers, false)?;
  if !numbers.is_empty() {
    let table = file.get_ref().get("numbers").and_then(|all| all.get_ref().as_table());
    for number in &mut numbers {
      let name = &number.name;
      let entry = table
        .and_then(|all| all.get(name.as_str()))
        .and_then(|one| one.get_ref().as_table())
        .ok_or_else(|| format!("Add {name} = {{ value = …, why = … }} under [numbers]"))?;
      for key in entry.keys() {
        if !matches!(&**key.get_ref(), "why" | "value" | "range") {
          return Err(format!("{name} has no `{}`. Use value, why and range", key.get_ref()));
        }
      }
      let values = Lines::of(entry, "value", &[], false).map_err(|e| format!("{name}: {e}"))?;
      number.value = values.limit;
      number.why = values.why;
      number.range = values.range;
      number.check(&schema)?;
    }
    rule["numbers"] = json!(&numbers[..slots]);
    rule["ends"] = json!(&numbers[slots..]);
  }
  for one in &lines.except {
    schema.place(&one.place)?;
    check_exception(&numbers, &one.numbers, false)?;
  }
  let missing = |what: &str| format!("it needs `{what}`. The smallest file is\n{}", smallest(&name));
  let limit = lines.limit.ok_or_else(|| missing(&name))?;
  let severity = lines.severity.ok_or_else(|| missing("severity"))?;
  let why = lines.why.ok_or_else(|| missing("why"))?;
  let plain = |count: i64| {
    if of.is_empty() {
      json!(count)
    } else {
      json!({ "count": count, "unit": unit.name, "of": of })
    }
  };
  let limits = [limit]
    .into_iter()
    .chain(lines.except.iter().filter_map(|one| one.limit));
  if let Some([least, most]) = lines.range
    && let Some(beyond) = limits.into_iter().find(|limit| !(least..=most).contains(limit))
  {
    return Err(format!("{name} = {beyond} lies outside of its own range"));
  }
  rule["limit"] = json!({ "name": name, "value": plain(limit), "stricter": rule["limit"]["stricter"], "upper":rule["limit"]["upper"],"break_at":rule["limit"]["break_at"] == true, "why": why });
  let exceptions = lines.except.iter().map(|one| {
    let mut data = json!({
      "where": one.place, "limit": one.limit.map(plain), "off": one.off,
      "severity": one.severity.map(Severity::name), "why": one.why,
    });
    if !one.numbers.is_empty() {
      data["numbers"] = json!(one.numbers);
    }
    data
  });
  rule["exceptions"] = exceptions.collect();
  rule["severity"] = severity.name().into();
  let optional = [
    ("range", lines.range.map(|range| json!(range))),
    ("trial", lines.trial.map(Value::Bool)),
    ("when", lines.when.map(Value::from)),
  ];
  for (name, value) in optional {
    match value {
      Some(value) => rule[name] = value,
      None => {
        rule.as_object_mut().and_then(|rule| rule.remove(name));
      }
    }
  }
  if slots != numbers.len() {
    let mut declared: Declared = serde_json::from_value(rule.clone()).map_err(|e| e.to_string())?;
    declared.check_numbers(&schema)?;
    let kinds = schema.tables().filter_map(|k| k.number).collect::<Vec<_>>();
    Settings::of(&schema, &declared, &unit, &kinds)?;
  }
  Ok(said.to_string())
}

/// Rules that a profile names and that are not among these, each with what to
/// tell about it: a letter too much would undo its lines without a word.
///
/// # Errors
/// Says what is wrong with the file.
pub fn strangers(profile: &str, ids: &[String]) -> Result<Vec<(String, String)>, String> {
  let profile = many(profile)?;
  let named = profile.get_ref().keys().map(|id| id.get_ref().to_string());
  let strange = named.filter(|id| !ids.contains(id));
  Ok(
    strange
      .map(|id| {
        let text = format!("the profile names {id}, and no such rule is here");
        (id, text)
      })
      .collect(),
  )
}

/// What to write if there is no file.
pub fn smallest(limit: &str) -> String {
  format!("severity = \"warning\"\n{limit} = …\nwhy = \"where the number comes from\"")
}

fn check_exception(numbers: &[Number], overrides: &BTreeMap<String, i64>, profile: bool) -> Result<(), String> {
  for (name, &value) in overrides {
    let number = numbers
      .iter()
      .find(|n| n.name == *name && n.stricter != 0)
      .ok_or_else(|| format!("{name} is not a limit of this rule"))?;
    number.check_value(value, profile)?;
  }
  Ok(())
}

impl Settings {
  /// What a rule says about itself. `kinds` are those that it judges, on both
  /// ends of a link.
  pub fn of(schema: &Schema, rule: &Declared, unit: &Unit, kinds: &[u8]) -> Result<Self, String> {
    let exceptions = rule.exceptions(schema, unit)?;
    let numbers = rule.numbers.iter().chain(&rule.ends).cloned().collect::<Vec<_>>();
    for one in &exceptions {
      check_exception(&numbers, &one.numbers, false)?;
    }
    let mut all = Self {
      numbers,
      slots: rule.numbers.len(),
      upper: rule.limit.upper.clone(),
      severity: rule.severity.unwrap_or_default(),
      limit: unit.count(schema, &rule.limit.value)?,
      laid: exceptions.len(),
      exceptions,
      limits_by: Vec::new(),
      trial: rule.trial.unwrap_or(false),
      when: rule.when.clone().unwrap_or_else(|| TIMES[0].to_owned()),
      range: rule.range,
      notes: Vec::new(),
    };
    if !TIMES.contains(&&*all.when) {
      return Err(format!("`when` is one of {}", TIMES.join(", ")));
    }
    all.order(schema, kinds)?;
    all.check_bands(schema, &rule.limit.name)?;
    Ok(all)
  }

  pub fn slots(&self) -> &[Number] {
    &self.numbers[..self.slots]
  }

  pub fn end(&self, upper: &Option<String>) -> Option<&Number> {
    let name = upper.as_ref()?;
    self.numbers[self.slots..].iter().find(|n| n.name == *name)
  }

  /// A pair can come from two different exceptions. Check their intersection
  /// with the same precedence as the judge, including a more specific repair.
  fn check_bands(&self, schema: &Schema, primary: &str) -> Result<(), String> {
    let bands = std::iter::once((primary, self.limit, &self.upper)).chain(
      self
        .slots()
        .iter()
        .map(|n| (n.name.as_str(), n.value.unwrap_or_default() as f64, &n.upper)),
    );
    for (name, low, upper) in bands {
      let Some(end) = self.end(upper) else { continue };
      let high = end.value.unwrap_or_default() as f64;
      let lower = |one: &Exception| {
        if name == primary {
          one.limit
        } else {
          one.numbers.get(name).map(|&v| v as f64)
        }
      };
      let upper = |one: &Exception| one.numbers.get(&end.name).map(|&v| v as f64);
      let empty = Place::new();
      let places = |get: &dyn Fn(&Exception) -> Option<f64>| {
        std::iter::once(&empty)
          .chain(self.exceptions.iter().filter(|e| get(e).is_some()).map(|e| &e.place))
          .collect::<Vec<_>>()
      };
      let highs = places(&upper);
      for a in places(&lower) {
        for b in &highs {
          if a.iter().any(|(key, v)| b.get(key).is_some_and(|w| v != w)) {
            continue;
          }
          let both: Place = a.clone().into_iter().chain((*b).clone()).collect();
          let here = |get: &dyn Fn(&Exception) -> Option<f64>| {
            self
              .last(self.exceptions.len(), &both, |e| get(e).is_some())
              .and_then(|at| get(&self.exceptions[at]))
          };
          let (low, high) = (here(&lower).unwrap_or(low), here(&upper).unwrap_or(high));
          if high - low < 2.0 {
            return Err(format!(
              "Leave at least one whole value between {name} = {low} and {} = {high} for {}",
              end.name,
              told(schema, &both)
            ));
          }
        }
      }
    }
    Ok(())
  }

  /// Work out by what the exceptions go, and refuse those that hold nowhere.
  fn order(&mut self, schema: &Schema, kinds: &[u8]) -> Result<(), String> {
    for name in self.exceptions.iter().flat_map(|one| one.place.keys()) {
      if !kinds
        .iter()
        .any(|&kind| schema.of(kind).any(|property| property.name == *name))
      {
        return Err(format!(
          "an exception by {name}, and what this rule judges has none, so it would hold nowhere"
        ));
      }
    }
    self.limits_by.clone_from(&schema.limits_by);
    let exceptions = &self.exceptions;
    self
      .limits_by
      .retain(|name| exceptions.iter().any(|one| one.place.contains_key(name)));
    Ok(())
  }

  /// Lay a profile on top.
  ///
  /// # Errors
  /// Says what the profile may not set, or has to say as well.
  pub fn lay(
    &mut self,
    schema: &Schema,
    section: &Section,
    unit: &Unit,
    kinds: &[u8],
    profile: &str,
  ) -> Result<(), String> {
    let rule = &section.rule;
    let profile = many(profile)?;
    let Some((_, lines)) = profile.get_ref().iter().find(|(id, _)| *id.get_ref() == *rule.id) else {
      return Ok(());
    };
    let lines = lines.get_ref().as_table().ok_or("the profile has no table for it")?;
    let lines = Lines::of(lines, &rule.limit.name, &self.numbers, true)?;
    for number in &mut self.numbers {
      if let Some(&value) = lines.numbers.get(&number.name) {
        number.check_value(value, true)?;
        number.value = Some(value);
      }
    }
    for one in &lines.except {
      check_exception(&self.numbers, &one.numbers, true)?;
    }
    let name = &rule.limit.name;
    let mut limits = lines
      .limit
      .into_iter()
      .chain(lines.except.iter().filter_map(|one| one.limit));
    match self.range {
      None if limits.next().is_some() => {
        return Err(format!(
          "nobody else may set {name}: its file has no `range`, because no other number makes sense"
        ));
      }
      Some([least, most]) => {
        if let Some(beyond) = limits.find(|&limit| (limit as f64) < least || (limit as f64) > most) {
          return Err(format!("{name} = {beyond}, and it can be {least} to {most}"));
        }
      }
      None => {}
    }
    let sets = !lines.numbers.is_empty()
      || lines.limit.is_some()
      || lines
        .except
        .iter()
        .any(|one| one.limit.is_some() || !one.numbers.is_empty());
    match lines.version {
      None if sets => {
        return Err(format!(
          "a number is chosen for one version of a rule: add `version = {}`",
          rule.version
        ));
      }
      Some(version) if version != i64::from(rule.version) => {
        return Err(format!(
          "Update the profile for version {} of the rule because it specifies version {version}.",
          rule.version
        ));
      }
      _ => {}
    }
    if let Some(limit) = lines.limit {
      self.limit = limit as f64;
    }
    self.severity = lines.severity.unwrap_or(self.severity);
    self.trial = lines.trial.unwrap_or(self.trial);
    let more = lines.except.iter().map(|one| {
      Ok(Exception {
        place: schema.place(&one.place)?,
        numbers: one.numbers.clone(),
        limit: one.limit.map(|limit| limit as f64),
        off: one.off,
        severity: one.severity,
      })
    });
    let more = more.collect::<Result<Vec<_>, String>>()?;
    self.exceptions.extend(more);
    self.order(schema, kinds)?;
    self.check_bands(schema, &rule.limit.name)?;
    let everywhere = Exception {
      place: Place::new(),
      limit: lines.limit.map(|v| v as f64),
      numbers: lines.numbers,
      off: None,
      severity: lines.severity,
    };
    let mut notes = self.meets(schema, &everywhere, &rule.limit.name, rule.limit.stricter, unit, true)?;
    for number in self.numbers.iter().filter(|n| n.stricter != 0) {
      for note in self.meets(schema, &everywhere, &number.name, number.stricter, &number.unit, false)? {
        if !notes.contains(&note) {
          notes.push(note);
        }
      }
    }
    self.notes.extend(notes);
    Ok(())
  }

  /// Apply the same overlap check independently to each deciding number.
  /// The primary pass also checks the common severity and switch.
  fn meets(
    &self,
    schema: &Schema,
    everywhere: &Exception,
    limit: &str,
    stricter: i8,
    unit: &Unit,
    primary: bool,
  ) -> Result<Vec<String>, String> {
    let told = |place: &Place| told(schema, place);
    let value = |one: &Exception| {
      if primary {
        one.limit
      } else {
        one.numbers.get(limit).map(|&v| v as f64)
      }
    };
    let is_looser = |one: f64, other: f64| (one - other) * f64::from(stricter) > 0.0;
    let unit = unit.name.as_str();
    let number = |count: f64| format!("{limit} = {count}");
    let named = |severity: Severity| format!("severity = {:?}", severity.name());
    let refused = |what: String, here: &Place, there: &Place, has: String, both: &Place| {
      Err(format!(
        "{what} for {} would also hold for {}, where {has}. Say what is meant there, with an exception for {}",
        told(here),
        told(there),
        told(both)
      ))
    };
    let mut notes = Vec::new();
    for line in &self.exceptions[self.laid..] {
      let off = self.last(self.exceptions.len(), &line.place, |one| one.off.is_some());
      if let Some(off) = off.map(|at| &self.exceptions[at])
        && off.off == Some(true)
        && line.off.is_none()
      {
        return Err(format!(
          "the exception for {} does nothing, since the rule is off for {}. Add `off = false` to it, or leave it out",
          told(&line.place),
          told(&off.place)
        ));
      }
    }
    for line in [everywhere].into_iter().chain(&self.exceptions[self.laid..]) {
      for (at, own) in self.exceptions[..self.laid].iter().enumerate() {
        // It names that place, or both never hold at once.
        let differs = |(name, is): (&String, &String)| line.place.get(name).is_some_and(|other| other != is);
        if is_in(&own.place, &line.place) || own.place.iter().any(differs) {
          continue;
        }
        let both: Place = line.place.clone().into_iter().chain(own.place.clone()).collect();
        // What holds there of each kind, without the profile and with it.
        // Nothing to say if this exception did not hold there before.
        let of = |says: &dyn Fn(&Exception) -> bool| {
          let before = self.last(self.laid, &both, says) == Some(at);
          let now = self.last(self.exceptions.len(), &both, says).filter(|_| before)?;
          let other = &self.exceptions[now];
          Some((now == at, (!is_in(&own.place, &other.place)).then_some(other)))
        };
        // What the profile itself says for the place of the exception.
        let mut same = self.exceptions[self.laid..].iter().filter(|one| one.place == own.place);
        let (here, there) = (told(&line.place), told(&own.place));
        if own.off.is_some() && of(&|one| one.off.is_some()).is_some_and(|(stays, _)| stays) {
          if own.off == Some(true) {
            let what = value(line).map(number).or(line.severity.map(named));
            notes.extend(what.map(|what| format!("{what} for {here} leaves the rule off for {there}")));
          } else if line.off == Some(true) {
            notes.push(format!(
              "off = true for {here} leaves the rule on for {there}, as the rule has it"
            ));
          }
        }
        if own.off == Some(true) {
          continue;
        }
        if let (Some(count), Some(has), Some((stays, other))) =
          (value(line), value(own), of(&|one| value(one).is_some()))
        {
          if stays && is_looser(has, count) {
            notes.push(format!(
              "{} for {here} leaves {has} {unit} for {there}, as the rule has it",
              number(count)
            ));
          }
          let instead = same.clone().find_map(value);
          if let Some((other, count)) = other.and_then(|one| Some((one, value(one)?)))
            && is_looser(count, instead.unwrap_or(has))
          {
            let has = instead.map_or(format!("the rule has {has}"), |has| format!("the profile has {has}"));
            return refused(number(count), &other.place, &own.place, has, &both);
          }
        }
        if primary
          && let (Some(severity), Some(has), Some((stays, other))) =
            (line.severity, own.severity, of(&|one| one.severity.is_some()))
        {
          if stays && has < severity {
            notes.push(format!(
              "{} for {here} leaves {} for {there}, as the rule has it",
              named(severity),
              has.name()
            ));
          }
          let instead = same.find_map(|one| one.severity);
          if let Some((other, severity)) = other.and_then(|one| Some((one, one.severity?)))
            && severity < instead.unwrap_or(has)
          {
            let has = instead.map_or(format!("the rule has {}", has.name()), |has| {
              format!("the profile has {}", has.name())
            });
            return refused(named(severity), &other.place, &own.place, has, &both);
          }
        }
      }
    }
    Ok(notes)
  }

  /// The one of the first `count` exceptions that has the last word at a
  /// place, of those that `says` picks: as the judge has it, the property that
  /// comes first in `limits_by` goes before the others.
  fn last(&self, count: usize, place: &Place, says: impl Fn(&Exception) -> bool) -> Option<usize> {
    let weight =
      |one: &Exception| -> Vec<bool> { self.limits_by.iter().map(|name| one.place.contains_key(name)).collect() };
    let here = self.exceptions[..count].iter().enumerate();
    here
      .filter(|(_, one)| says(one) && is_in(&one.place, place))
      .max_by_key(|(at, one)| (weight(one), *at))
      .map(|(at, _)| at)
  }
}

/// Whether all that the first place asks for is said by the second.
fn is_in(one: &Place, other: &Place) -> bool {
  one.iter().all(|(name, is)| other.get(name) == Some(is))
}

/// A place for people: `corner = "old", age_group = "all"`.
pub(crate) fn told(schema: &Schema, place: &Place) -> String {
  if place.is_empty() {
    return "everywhere".to_owned();
  }
  // Keep a diagnostic usable as TOML, even for a text that happens to
  // spell "true". The finding still carries only strings in its place.
  let all: Vec<_> = place
    .iter()
    .map(|(name, is)| {
      if schema.properties.iter().any(|p| p.name == *name && p.holds == "bool") {
        format!("{name} = {is}")
      } else {
        format!("{name} = {is:?}")
      }
    })
    .collect();
  all.join(", ")
}

type Table<'a> = DeTable<'a>;

fn parsed(text: &str) -> Result<toml::Spanned<Table<'_>>, String> {
  DeTable::parse(text).map_err(|error| {
    let before = |start: usize| text.as_bytes()[..start.min(text.len())].iter();
    let line = error
      .span()
      .map(|span| before(span.start).filter(|byte| **byte == b'\n').count() + 1);
    let line = line.map_or(String::new(), |line| format!(", line {line}"));
    format!("this is no TOML{line}: {}", error.message())
  })
}

/// A profile: a table for each rule, by its id.
fn many(profile: &str) -> Result<toml::Spanned<Table<'_>>, String> {
  let read = parsed(profile).map_err(|error| format!("the profile: {error}"))?;
  for (name, value) in read.get_ref() {
    let mut path = name.get_ref().to_string();
    let mut inner = value.get_ref();
    if inner.as_table().is_none() {
      return Err(format!(
        "the profile: `{path}` stands outside of a table. There is one for each rule, such as [\"some.rule\"]"
      ));
    }
    // No value of a rule is a table, so this is an id without its quotes. The
    // two are what somebody can take for one.
    let nested = |value: &DeValue<'_>| {
      let mut all = value.as_table()?.iter();
      let is_id = |name: &str| name != "except" && name != "where";
      let (name, _) = all.find(|(name, value)| is_id(name.get_ref()) && value.get_ref().as_table().is_some())?;
      Some(name.get_ref().to_string())
    };
    while let Some(name) = nested(inner) {
      path = format!("{path}.{name}");
      inner = inner
        .as_table()
        .and_then(|table| table.get(name.as_str()))
        .map_or(inner, |value| value.get_ref());
    }
    if path != *name.get_ref() {
      return Err(format!(
        "the profile: write [{path:?}], with quotes. Without them no rule is meant"
      ));
    }
  }
  Ok(read)
}

fn whole(value: &DeValue<'_>) -> Option<i64> {
  match value {
    DeValue::Integer(whole) if whole.radix() == 10 => whole.as_str().parse().ok(),
    _ => None,
  }
}

fn is_yes(value: &DeValue<'_>) -> Option<bool> {
  match value {
    DeValue::Boolean(yes) => Some(*yes),
    _ => None,
  }
}

fn a_text(value: &DeValue<'_>) -> Option<String> {
  let text = value.as_str()?;
  (!text.trim().is_empty()).then(|| text.to_owned())
}

impl Lines {
  fn of(table: &Table<'_>, limit: &str, numbers: &[Number], is_profile: bool) -> Result<Self, String> {
    let mut all = Self::default();
    let own: &[&str] = if is_profile { &["version"] } else { &["range", "when"] };
    let mut known: Vec<&str> = [limit, "severity", "why", "trial", "except"]
      .into_iter()
      .chain(own.iter().copied())
      .collect();
    if is_profile {
      known.extend(numbers.iter().map(|n| n.name.as_str()));
    } else if !numbers.is_empty() {
      known.push("numbers");
    }
    for (name, value) in table {
      let (name, value) = (&**name.get_ref(), value.get_ref());
      let needs = |what: &str| format!("`{name}` is {what}");
      if !known.contains(&name) {
        return Err(format!("there is no `{name}` here. There are: {}", known.join(", ")));
      }
      match name {
        "severity" => all.severity = Some(Severity::read(value.as_str().unwrap_or_default())?),
        "why" => all.why = Some(a_text(value).ok_or_else(|| needs("a text, for whoever reviews it"))?),
        "trial" => all.trial = Some(is_yes(value).ok_or_else(|| needs("true or false"))?),
        "version" => all.version = Some(whole(value).ok_or_else(|| needs("a whole number"))?),
        "when" => {
          let when = value.as_str().filter(|when| TIMES.contains(when));
          all.when = Some(
            when
              .ok_or_else(|| needs(&format!("one of {}", TIMES.join(", "))))?
              .to_owned(),
          );
        }
        "range" => {
          let ends = value
            .as_array()
            .map(|all| all.iter().map(|one| whole(one.get_ref())).collect::<Vec<_>>());
          all.range = match ends.as_deref() {
            Some(&[Some(least), Some(most)]) if least < most => Some([least, most]),
            _ => {
              return Err(needs(
                "the smallest and the largest number that others may set, such as [10, 40]",
              ));
            }
          };
        }
        "numbers" => {
          let entries = value.as_table().ok_or_else(|| needs("a table of named numbers"))?;
          for key in entries.keys() {
            if !numbers.iter().any(|n| n.name == **key.get_ref()) {
              return Err(format!(
                "Remove `{}` from [numbers] or declare it in the rule",
                key.get_ref()
              ));
            }
          }
        }
        "except" => {
          let list = value.as_array().ok_or_else(|| needs("a list"))?;
          for one in list {
            let one = one
              .get_ref()
              .as_table()
              .ok_or_else(|| needs("a list of { where = … }"))?;
            for one in Except::of(one, limit, numbers)? {
              if all.except.iter().any(|other| other.place == one.place) {
                return Err(format!("two exceptions for {}: make one of them", describe(&one.place)));
              }
              all.except.push(one);
            }
          }
        }
        _ => {
          let value = whole(value).ok_or_else(|| format!("Use a whole number for `{name}` in its named unit"))?;
          if name == limit {
            all.limit = Some(value);
          } else {
            all.numbers.insert(name.to_owned(), value);
          }
        }
      }
    }
    if is_profile && all.why.is_none() {
      return Err("it needs `why`, for whoever reviews it".to_owned());
    }
    Ok(all)
  }
}

fn describe(place: &BTreeMap<String, Value>) -> String {
  place
    .iter()
    .map(|(name, value)| format!("{name} = {value}"))
    .collect::<Vec<_>>()
    .join(", ")
}

fn selector(value: &DeValue<'_>) -> Result<BTreeMap<String, Value>, String> {
  let table = value
    .as_table()
    .filter(|table| !table.is_empty())
    .ok_or("an exception needs a nonempty place, such as where = { region = \"AA\" }")?;
  table
    .iter()
    .map(|(key, value)| {
      let name = key.get_ref().to_string();
      let v = value.get_ref();
      let value = is_yes(v)
        .map(Value::Bool)
        .or_else(|| v.as_str().map(Value::from))
        .ok_or_else(|| format!("{name} needs a text or true or false"))?;
      Ok((name, value))
    })
    .collect()
}

impl Except {
  fn of(table: &Table<'_>, limit: &str, numbers: &[Number]) -> Result<Vec<Self>, String> {
    let mut places = Vec::new();
    let mut one = Self {
      place: BTreeMap::new(),
      numbers: BTreeMap::new(),
      limit: None,
      off: None,
      severity: None,
      why: None,
    };
    let mut known = vec!["where", "any", limit, "off", "severity", "why"];
    known.extend(numbers.iter().filter(|n| n.stricter != 0).map(|n| n.name.as_str()));
    for (name, value) in table {
      let (name, value) = (&**name.get_ref(), value.get_ref());
      let needs = |what: &str| format!("`{name}` of an exception is {what}");
      if !known.contains(&name) {
        return Err(format!("an exception has no `{name}`. There are: {}", known.join(", ")));
      }
      match name {
        "where" | "any" => {
          if !places.is_empty() {
            return Err("use either where or any, never both".into());
          }
          if name == "where" {
            places.push(selector(value)?);
          } else {
            let list = value
              .as_array()
              .filter(|list| !list.is_empty())
              .ok_or_else(|| needs("a nonempty list of places"))?;
            for item in list {
              places.push(selector(item.get_ref())?);
            }
          }
        }
        "severity" => one.severity = Some(Severity::read(value.as_str().unwrap_or_default())?),
        "why" => one.why = Some(a_text(value).ok_or_else(|| needs("a text"))?),
        "off" => one.off = Some(is_yes(value).ok_or_else(|| needs("true or false"))?),
        _ => {
          let value = whole(value).ok_or_else(|| needs("a whole number in the unit of its name"))?;
          if name == limit {
            one.limit = Some(value);
          } else {
            one.numbers.insert(name.to_owned(), value);
          }
        }
      }
    }
    if places.is_empty() {
      return Err("an exception needs a place, such as where = { region = \"AA\" }".to_owned());
    }
    if one.numbers.is_empty() && one.limit.is_none() && one.off.is_none() && one.severity.is_none() {
      return Err(format!(
        "the exception for {} changes nothing: give it {limit}, severity or off = true",
        describe(&places[0])
      ));
    }
    Ok(places.into_iter().map(|place| Self { place, ..one.clone() }).collect())
  }
}

/// Engine findings and profile notes are included once per report.
#[derive(Default, serde::Serialize)]
pub struct Validation {
  pub findings: Vec<Value>,
  pub notes: Vec<(String, String)>,
  pub ids: Vec<String>,
}

/// Apply the same profile to evidence from a map or the source of a partitioned
/// run.
///
/// # Errors
/// Returns a diagnostic for an invalid profile.
pub fn validation(profile: &str, mut findings: Vec<Value>) -> Result<Validation, String> {
  let profile = many(profile)?;
  let mut notes = Vec::new();
  let mut ids = Vec::new();
  for (key, entry) in profile.get_ref() {
    let id = key.get_ref().to_string();
    let Some(check) = id.strip_prefix("schema.") else {
      continue;
    };
    if !matches!(
      check,
      "height"
        | "geometry"
        | "required"
        | "invalid_id"
        | "invalid_row"
        | "duplicate_id"
        | "unknown_property"
        | "invalid_unit"
        | "reverse_property"
        | "invalid_link"
        | "invalid_choice"
        | "invalid_text"
        | "invalid_boolean"
        | "missing_unit"
        | "invalid_number"
        | "wrong_link_kind"
        | "missing_target"
    ) {
      continue;
    }
    let table = entry.get_ref().as_table().ok_or("expected a profile table")?;
    let lines = Lines::of(table, "required", &[], true).map_err(|e| format!("{id}: {e}"))?;
    if lines.version.is_some_and(|v| v != 1) || lines.trial.is_some() || lines.limit.is_some() {
      return Err(format!("{id}: only severity can change"));
    }
    let why = |value: Option<String>| {
      value
        .filter(|s| !s.trim().is_empty())
        .ok_or_else(|| format!("{id} needs why"))
    };
    let reason = why(lines.why)?;
    let mut changes = Vec::new();
    if let Some(level) = lines.severity {
      changes.push((BTreeMap::new(), level, reason));
    }
    for except in lines.except {
      if except.off.is_some()
        || except.limit.is_some()
        || except
          .place
          .iter()
          .any(|(key, v)| !matches!(key.as_str(), "id" | "property" | "kind") || !v.is_string())
      {
        return Err(format!("{id}: select by kind, property or id and change only severity"));
      }
      changes.push((
        except.place,
        except.severity.ok_or("give a severity")?,
        why(except.why)?,
      ));
    }
    for (place, level, reason) in changes {
      let mut met = false;
      for one in findings.iter_mut().filter(|f| f["rule"] == id) {
        if !place.iter().all(|(key, v)| {
          if key == "id" {
            one["subjects"][0] == *v
          } else {
            one[key] == *v
          }
        }) {
          continue;
        }
        met = true;
        if one["original_severity"].is_null() {
          one["original_severity"] = one["severity"].clone();
        }
        one["severity"] = level.name().into();
        one["why"] = reason.clone().into();
      }
      if !met && !place.is_empty() {
        notes.push((id.clone(), format!("no finding matches {}", describe(&place))));
      }
    }
    ids.push(id);
  }
  Ok(Validation { findings, notes, ids })
}

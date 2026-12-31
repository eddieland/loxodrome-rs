//! What people decide about a rule and not its author's code: the limit, how
//! bad it is to break it, and where something else holds.
//!
//! It stands as TOML in a file beside the rule. A profile has the same for many
//! rules, by their ids, and lies on top. The form of both is in `contract.md`.

use std::collections::BTreeMap;

use serde_json::{Value, json};
use toml::de::{DeTable, DeValue};

use crate::rule::{Comparison, Declared, Exception, Number, Section, Severity, Step, Unit, check_names};
use crate::schema::{Answer, Schema};

/// Times at which a rule can run, the earliest first.
pub const TIMES: [&str; 4] = ["instant", "debounced", "on demand", "batch"];

/// A number declared under `[shared]` in `schema.toml`.
#[derive(Clone, Debug, PartialEq, serde::Serialize, serde::Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Shared {
  of: Option<String>,
  pub(crate) value: i64,
  range: Option<[i64; 2]>,
  why: String,
}

/// Read one named number from the folder's schema.
///
/// # Errors
/// Rejects expressions, nested references and unreviewed values.
pub fn shared(name: &str, table: &DeTable<'_>) -> Result<Shared, String> {
  if name.is_empty()
    || !name.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_')
    || matches!(name, "version" | "why")
  {
    return Err(format!(
      "Give `{name}` a shared name with letters, digits and underscores"
    ));
  }
  let mut entry = table.clone();
  for key in table.keys() {
    if !matches!(&**key.get_ref(), "of" | "value" | "why" | "range") {
      return Err(format!("Use of, value, why and range for shared number {name}"));
    }
  }
  let of = entry
    .remove("of")
    .map(|v| a_text(v.get_ref()).ok_or_else(|| format!("Name a quantity for {name}")))
    .transpose()?;
  let lines = Lines::of(&entry, "value", &[], false).map_err(|e| format!("{name}: {e}"))?;
  Ok(Shared {
    of,
    value: lines.limit.ok_or_else(|| format!("{name} needs a whole value"))?,
    why: lines.why.ok_or_else(|| format!("{name} needs why"))?,
    range: lines.range,
  })
}

impl Shared {
  pub(crate) fn check(&self, schema: &Schema, name: &str, value: i64, profile: bool) -> Result<(), String> {
    let unit = Unit::named(schema, name, self.of.as_deref().unwrap_or_default())?;
    if self.why.trim().is_empty() {
      return Err(format!("{name} needs why"));
    }
    crate::rule::check_value(name, &unit, self.range, value, profile)
  }
}

fn reference<'a>(schema: &'a Schema, key: &str, name: &str, unit: &Unit) -> Result<&'a Shared, String> {
  let shared = schema
    .shared
    .get(key)
    .ok_or_else(|| format!("{name}: give a whole number or a name in [shared] of schema.toml, not {key:?}"))?;
  let from = Unit::named(schema, key, shared.of.as_deref().unwrap_or_default())?;
  if from.of != unit.of || from.name != unit.name {
    return Err(format!("{name} and {key} must have the same quantity and unit"));
  }
  Ok(shared)
}

/// What holds for a rule, in the unit of its limit.
#[derive(Debug, Clone)]
pub(crate) struct Settings {
  pub severity: Severity,
  pub limit: Option<f64>,
  pub exact: bool,
  pub numbers: Vec<Number>,
  /// The first numbers have slots. Upper ends follow them.
  slots: usize,
  pub upper: Option<String>,
  shared: Option<String>,
  /// Of two for the same place the later one holds.
  pub exceptions: Vec<Exception>,
  /// The properties that an exception names, as the schema orders them.
  pub limits_by: Vec<String>,
  /// What it says is seen and does not count.
  pub trial: bool,
  pub when: String,
  /// What others may set. Without it, nothing.
  range: Option<[f64; 2]>,
  pub notes: Vec<String>,
  /// The number of the first exception that the profile has.
  pub laid: usize,
}

type Place = BTreeMap<String, Answer>;

/// One file, or what a profile has for one rule. Numbers are in the unit of the
/// limit.
#[derive(Debug, Default)]
struct Lines {
  version: Option<i64>,
  severity: Option<Severity>,
  limit: Option<i64>,
  shared: Option<String>,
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

/// Replace the settings in rule section JSON with the side file's TOML.
/// Supply the layout JSON as `schema`. Profiles apply later.
/// Keep each saved comparison unless the file selects another one under
/// `[comparison]`. A choice in the rule's source must agree with the file.
#[doc = "\n# Errors\nInvalid layout, declaration, units, limits or exception settings.\n"]
/// The declaration and its `rule` member must both be JSON objects.
pub fn fill(schema: &str, said: &str, file: &str) -> Result<String, String> {
  fill_rule(schema, said, file, false)
}

/// Check heights in newly drawn examples before compiling or testing a rule.
/// Use [`fill`] to reapply settings to an existing module.
///
/// # Errors
/// As for [`fill`], or a height is not whole in its survey unit.
pub fn from_source(schema: &str, said: &str, file: &str) -> Result<String, String> {
  fill_rule(schema, said, file, true)
}

fn fill_rule(schema: &str, said: &str, file: &str, source: bool) -> Result<String, String> {
  let schema = Schema::read(schema)?;
  let mut said: Value =
    loxodrome_digest::json::read(said).map_err(|error| format!("what the rule says is no JSON: {error}"))?;
  let rule = said
    .get_mut("rule")
    .filter(|rule| rule.is_object())
    .ok_or("Supply a JSON object with a rule object. Regenerate the declaration from the rule source.")?;
  let text = |value: &Value| value.as_str().unwrap_or_default().to_owned();
  let decision = rule.get("limit").is_none();
  let name = text(&rule["limit"]["name"]);
  if !decision && name.is_empty() {
    return Err("Give the primary limit a name".into());
  }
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
  let mut table = file.get_ref().clone();
  // Unmarked source and old modules round to the named unit. An
  // adjacent file can replace a value without changing the comparison
  // already saved in a module. Kept runs also reapply this file.
  let mut comparison: BTreeMap<String, Comparison> = match rule.get("comparison") {
    Some(value) => serde_json::from_value(value.clone()).map_err(|e| e.to_string())?,
    None => BTreeMap::new(),
  };
  // A count could already be named comparison. Its value belongs to
  // the limit. Other limits in that rule can set their mode in code.
  if name != "comparison"
    && let Some(choices) = table.remove("comparison")
  {
    let choices = choices
      .get_ref()
      .as_table()
      .ok_or("Give each limit a choice under [comparison]")?;
    for (key, value) in choices {
      let mode = match value.get_ref().as_str() {
        Some("exact") => Comparison::Exact,
        Some("rounded") => Comparison::Rounded,
        _ => return Err(format!("Choose exact or rounded for {}", key.get_ref())),
      };
      comparison.insert(key.get_ref().to_string(), mode);
    }
  }
  if decision && (!comparison.is_empty() || table.contains_key("range") || numbers.iter().any(|n| n.stricter != 0)) {
    return Err("A decision has no limits, comparison or range".into());
  }
  let mut lines = Lines::of(&table, &name, &numbers, false)?;
  if let Some(key) = &lines.shared {
    let entry = reference(&schema, key, &name, &unit)?;
    if lines.range.is_some() || lines.why.is_some() {
      return Err(format!("Keep why and range with {key} in schema.toml"));
    }
    lines.limit = Some(entry.value);
    lines.why = Some(entry.why.clone());
    lines.range = entry.range;
  }
  if !numbers.is_empty() {
    let table = file.get_ref().get("numbers").and_then(|all| all.get_ref().as_table());
    for number in &mut numbers {
      let name = &number.name;
      let item = table.and_then(|all| all.get(name.as_str())).map(|one| one.get_ref());
      number.shared = None;
      if let Some(key) = item.and_then(DeValue::as_str) {
        if number.stricter == 0 {
          return Err(format!("Give input {name} its own value and why"));
        }
        let unit = Unit::named(&schema, name, number.of.as_deref().unwrap_or_default())?;
        let entry = reference(&schema, key, name, &unit)?;
        number.shared = Some(key.to_owned());
        number.value = Some(entry.value);
        number.why = Some(entry.why.clone());
        number.range = entry.range;
        number.check(&schema)?;
        continue;
      }
      let entry = item
        .and_then(DeValue::as_table)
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

  let plain = |count: i64| {
    if of.is_empty() {
      json!(count)
    } else {
      json!({ "count": count, "unit": unit.name, "of": of })
    }
  };
  if !decision {
    let limit = lines.limit.ok_or_else(|| missing(&name))?;
    let why = lines.why.ok_or_else(|| missing("why"))?;
    let limits = [limit]
      .into_iter()
      .chain(lines.except.iter().filter_map(|one| one.limit));
    if let Some([least, most]) = lines.range
      && let Some(beyond) = limits.into_iter().find(|limit| !(least..=most).contains(limit))
    {
      return Err(format!("{name} = {beyond} lies outside of its own range"));
    }
    let exact = rule["limit"].get("exact").cloned();
    let step = rule["limit"].get("round_to").cloned();
    rule["limit"] = json!({ "name": name, "value": plain(limit), "shared":lines.shared, "stricter": rule["limit"]["stricter"], "upper":rule["limit"]["upper"],"break_at":rule["limit"]["break_at"] == true, "why": why });
    if let Some(step) = step {
      rule["limit"]["round_to"] = step;
    }
    if let Some(exact) = exact {
      if !exact.is_boolean() {
        return Err(format!("Give exact as true or false for {name}"));
      }
      rule["limit"]["exact"] = exact;
    }
  }
  let severity = lines.severity.ok_or_else(|| {
    if decision {
      "Give the decision a severity".to_owned()
    } else {
      missing("severity")
    }
  })?;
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
  rule["comparison"] = json!(comparison);
  if !comparison.is_empty()
    || slots != numbers.len()
    || rule.get("horizon").is_some()
    || rule["limit"].get("round_to").is_some()
    || numbers.iter().any(|n| n.round_to.is_some())
    || rule.get("distance_limits").is_some()
  {
    let mut declared: Declared = serde_json::from_value(rule.clone()).map_err(|e| e.to_string())?;
    declared.check_numbers(&schema)?;
    let kinds = schema.tables().filter_map(|k| k.number).collect::<Vec<_>>();
    Settings::of(&schema, &declared, &unit, &kinds)?;
  }
  // After checking for conflicts we can keep the original representation
  // of rules which chose rounding throughout.
  if comparison.values().all(|mode| matches!(mode, Comparison::Rounded)) {
    rule.as_object_mut().unwrap().remove("comparison");
  }
  if source {
    crate::example::check_heights(&schema, &said["examples"])?;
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
  let strange = named.filter(|id| id != "shared" && !ids.contains(id));
  Ok(
    strange
      .map(|id| {
        let text = format!("the profile names {id}, and no such rule is here");
        (id, text)
      })
      .collect(),
  )
}

/// Return a template with warning severity. Replace the ellipsis
/// with a count before parsing the TOML.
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
  #[doc = "What a rule says about itself. `kinds` are those that it judges, on both\nends of a link."]
  pub fn of(schema: &Schema, rule: &Declared, unit: &Unit, kinds: &[u8]) -> Result<Self, String> {
    let exceptions = rule.exceptions(schema, unit)?;
    let mut numbers = rule.numbers.iter().chain(&rule.ends).cloned().collect::<Vec<_>>();
    let mut choices = rule.comparison.clone();
    let mut comparison = |name: &str, declared: Option<bool>| -> Result<bool, String> {
      let choice = choices.remove(name).map(|mode| matches!(mode, Comparison::Exact));
      if let (Some(one), Some(other)) = (declared, choice)
        && one != other
      {
        return Err(format!("The comparison for {name} disagrees with the rule"));
      }
      Ok(declared.or(choice).unwrap_or(false))
    };
    let exact = if let Some(limit) = &rule.limit {
      comparison(&limit.name, limit.exact)? && !unit.of.is_empty()
    } else {
      false
    };
    for n in &mut numbers[..rule.numbers.len()] {
      if n.stricter != 0 {
        n.exact = Some(comparison(&n.name, n.exact)? && !n.unit.of.is_empty());
      }
    }
    if let Some(name) = choices.keys().next() {
      return Err(format!(
        "Choose a limit or the first name of a band under [comparison], not {name}"
      ));
    }
    if let Some(key) = rule.limit.as_ref().and_then(|l| l.shared.as_ref()) {
      reference(schema, key, rule.primary(), unit)?;
    }
    for n in &numbers {
      if let Some(key) = &n.shared {
        if n.stricter == 0 {
          return Err(format!("Give input {} its own value and why", n.name));
        }
        reference(schema, key, &n.name, &n.unit)?;
      }
    }
    for one in &exceptions {
      check_exception(&numbers, &one.numbers, false)?;
    }
    let mut all = Self {
      numbers,
      exact,
      slots: rule.numbers.len(),
      upper: rule.limit.as_ref().and_then(|l| l.upper.clone()),
      shared: rule.limit.as_ref().and_then(|l| l.shared.clone()),
      severity: rule.severity.unwrap_or_default(),
      limit: rule.limit.as_ref().map(|l| unit.count(schema, &l.value)).transpose()?,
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
    rule.check_horizon(
      schema,
      unit,
      None,
      all
        .limit
        .into_iter()
        .chain(all.range.into_iter().flatten())
        .chain(all.exceptions.iter().filter_map(|e| e.limit)),
    )?;
    for n in all.guarded(rule) {
      rule.check_horizon(
        schema,
        &n.unit,
        Some(n),
        n.value
          .into_iter()
          .chain(n.range.into_iter().flatten())
          .chain(all.exceptions.iter().filter_map(|e| e.numbers.get(&n.name).copied()))
          .map(|value| value as f64),
      )?;
    }
    all.order(schema, kinds)?;
    all.check_steps_and_bands(schema, kinds, rule, unit)?;
    Ok(all)
  }

  /// Additional limits that share the primary horizon or use the pair radius.
  fn guarded(&self, rule: &Declared) -> impl Iterator<Item = &Number> {
    self
      .numbers
      .iter()
      .filter(|n| self.upper.as_ref() == Some(&n.name) || rule.distance_limits.contains(&n.name))
  }

  pub fn slots(&self) -> &[Number] {
    &self.numbers[..self.slots]
  }

  pub fn end(&self, upper: &Option<String>) -> Option<&Number> {
    let name = upper.as_ref()?;
    self.numbers[self.slots..].iter().find(|n| n.name == *name)
  }

  pub(crate) fn matching(&self, places: &[Vec<Option<Answer>>]) -> impl Iterator<Item = usize> {
    // Sort just the exceptions that match. Enumerating subsets of all the
    // known flags doubles the work with every flag in an `any` line. Earlier
    // selectors take precedence, then inner links, then later declarations.
    let mut matches = Vec::new();
    for (at, one) in self.exceptions.iter().enumerate() {
      let rank: Option<Vec<_>> = places
        .iter()
        .zip(&self.limits_by)
        .map(|(values, name)| {
          let wanted = one.place.get(name);
          values.iter().position(|value| value.as_ref() == wanted)
        })
        .collect();
      if let Some(rank) = rank {
        matches.push((rank, at));
      }
    }
    matches.sort_unstable();
    matches.into_iter().map(|(_, at)| at)
  }

  /// Two distinct link ids can both apply when one place is inside another.
  /// Test both orders. A choice, flag or explicit absence excludes other
  /// answers.
  fn intersections(&self, schema: &Schema, kinds: &[u8], a: &Place, b: &Place) -> Vec<Vec<Vec<Option<Answer>>>> {
    let mut cases: Vec<Vec<_>> = vec![Vec::new()];
    for key in &self.limits_by {
      let mut values = vec![None];
      values.extend(a.get(key).or_else(|| b.get(key)).cloned().map(Some));
      if let (Some(x), Some(y)) = (a.get(key), b.get(key))
        && x != y
      {
        let nested = kinds
          .iter()
          .flat_map(|&kind| schema.of(kind))
          .any(|p| p.name == *key && p.link == "one" && p.to.iter().any(|&to| schema.parent_link(to).is_some()));
        if !nested || *x == Answer::None || *y == Answer::None {
          return Vec::new();
        }
        values.push(Some(y.clone()));
        let mut reverse = cases.clone();
        for case in &mut reverse {
          case.push(vec![None, Some(y.clone()), Some(x.clone())]);
        }
        for case in &mut cases {
          case.push(values.clone());
        }
        cases.extend(reverse);
      } else {
        for case in &mut cases {
          case.push(values.clone());
        }
      }
    }
    cases
  }

  /// Both names of a band use the comparison of its first end.
  pub fn is_exact(&self, primary: &str, name: &str) -> bool {
    if name == primary || self.upper.as_deref() == Some(name) {
      self.exact
    } else {
      self
        .slots()
        .iter()
        .any(|n| n.exact == Some(true) && (n.name == name || n.upper.as_deref() == Some(name)))
    }
  }

  /// A rounded reading must be able to equal every permitted setting.
  fn check_multiples(&self, primary: &str, name: &str, upper: &Option<String>, step: &Step) -> Result<(), String> {
    let check = |key: &str, value: f64| {
      if step.fits(value) {
        Ok(())
      } else {
        Err(format!(
          "{key} = {value} is no multiple of its rounding step {}",
          Step::size(Some(step))
        ))
      }
    };
    if name == primary {
      for value in self
        .limit
        .into_iter()
        .chain(self.range.into_iter().flatten())
        .chain(self.exceptions.iter().filter_map(|e| e.limit))
      {
        check(name, value)?;
      }
    }
    for n in &self.numbers {
      if n.name == name || Some(&n.name) == upper.as_ref() {
        for value in n
          .value
          .into_iter()
          .chain(n.range.into_iter().flatten())
          .chain(self.exceptions.iter().filter_map(|e| e.numbers.get(&n.name).copied()))
        {
          check(&n.name, value as f64)?;
        }
      }
    }
    Ok(())
  }

  /// A pair can come from two different exceptions. Check their intersection
  /// with the same precedence as the judge, including a more specific repair.
  fn check_steps_and_bands(&self, schema: &Schema, kinds: &[u8], rule: &Declared, unit: &Unit) -> Result<(), String> {
    let primary = rule.primary();
    let limits = self
      .limit
      .into_iter()
      .map(|v| {
        (
          primary,
          v,
          &self.upper,
          unit,
          rule.limit.as_ref().and_then(|l| l.round_to.as_ref()),
        )
      })
      .chain(self.slots().iter().map(|n| {
        (
          n.name.as_str(),
          n.value.unwrap_or_default() as f64,
          &n.upper,
          &n.unit,
          n.round_to.as_ref(),
        )
      }));
    for (name, low, upper, unit, step) in limits {
      let exact = self.is_exact(primary, name);
      let size = Step::size(step);
      if let Some(step) = step {
        if exact || unit.of.is_empty() || step.unit != unit.name || size * unit.factor >= crate::rows::TOO_LARGE {
          return Err(format!(
            "Give {name} a positive rounding step in its own unit without exact comparison"
          ));
        }
        self.check_multiples(primary, name, upper, step)?;
      }
      let Some(end) = self.end(upper) else { continue };
      let high = end.value.unwrap_or_default() as f64;
      let width = if exact { 1.0 } else { 2.0 * size };
      let lower = |one: &Exception| {
        if name == primary {
          one.limit
        } else {
          one.numbers.get(name).map(|&v| v as f64)
        }
      };
      let upper = |one: &Exception| one.numbers.get(&end.name).map(|&v| v as f64);
      let empty = Place::new();
      let places = |default, get: &dyn Fn(&Exception) -> Option<f64>| {
        std::iter::once((&empty, default))
          .chain(self.exceptions.iter().filter_map(|e| Some((&e.place, get(e)?))))
          .collect::<Vec<_>>()
      };
      let highs = places(high, &upper);
      for (a, first) in places(low, &lower) {
        for &(b, last) in &highs {
          if last - first >= width {
            continue;
          }
          for case in self.intersections(schema, kinds, a, b) {
            let (mut low, mut high) = (low, high);
            for at in self.matching(&case) {
              let one = &self.exceptions[at];
              low = lower(one).unwrap_or(low);
              high = upper(one).unwrap_or(high);
            }
            if high - low < width {
              let where_ = if is_in(a, b) {
                told(schema, b)
              } else if is_in(b, a) {
                told(schema, a)
              } else {
                format!("{} and {}", told(schema, a), told(schema, b))
              };
              if exact {
                return Err(format!(
                  "{name} = {low} must be below {} = {high} for {where_}",
                  end.name
                ));
              }
              return Err(format!(
                "Leave at least one whole value between {name} = {low} and {} = {high} for {where_}",
                end.name,
              ));
            }
          }
        }
      }
    }
    Ok(())
  }

  /// Work out by what the exceptions go, and refuse those that hold nowhere.
  fn order(&mut self, schema: &Schema, kinds: &[u8]) -> Result<(), String> {
    for (name, value) in self.exceptions.iter().flat_map(|one| &one.place) {
      if *value == Answer::None
        && !kinds
          .iter()
          .any(|&kind| schema.of(kind).any(|p| p.name == *name && p.can_be_none()))
      {
        return Err(format!("{name} cannot be none on what this rule judges"));
      }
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
    let tables = profile.get_ref();
    let mut lines = match tables.get(rule.id.as_str()) {
      Some(entry) => Lines::of(
        entry.get_ref().as_table().ok_or("Expected a rule table")?,
        rule.primary(),
        &self.numbers,
        true,
      )?,
      None => Lines::default(),
    };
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
    // A rule-specific choice takes precedence. Validate every shared edit,
    // even when this particular rule uses only some of the folder's names.
    if let Some(table) = tables.get("shared") {
      let table = table.get_ref().as_table().ok_or("Use a [shared] table")?;
      if table.get("version").and_then(|v| whole(v.get_ref())) != Some(i64::from(schema.version)) {
        return Err(format!(
          "Review [shared] for this schema and set version = {}",
          schema.version
        ));
      }
      if table.get("why").and_then(|v| a_text(v.get_ref())).is_none() {
        return Err("Give [shared] a why for the review".into());
      }
      for (key, entry) in table {
        let key = &**key.get_ref();
        if matches!(key, "version" | "why") {
          continue;
        }
        let shared = schema
          .shared
          .get(key)
          .ok_or_else(|| format!("No shared number {key} in schema.toml"))?;
        let value = whole(entry.get_ref()).ok_or_else(|| format!("Use a whole number for {key}"))?;
        shared.check(schema, key, value, true)?;
        if self.shared.as_deref() == Some(key) {
          lines.limit.get_or_insert(value);
        }
        for n in &self.numbers {
          if n.shared.as_deref() == Some(key) {
            lines.numbers.entry(n.name.clone()).or_insert(value);
          }
        }
      }
    }
    for n in self.guarded(rule) {
      rule.check_horizon(
        schema,
        &n.unit,
        Some(n),
        lines
          .numbers
          .get(&n.name)
          .into_iter()
          .chain(lines.except.iter().filter_map(|e| e.numbers.get(&n.name)))
          .map(|&value| value as f64),
      )?;
    }
    for number in &mut self.numbers {
      if let Some(&value) = lines.numbers.get(&number.name) {
        number.check_value(value, true)?;
        number.value = Some(value);
      }
    }
    for one in &lines.except {
      check_exception(&self.numbers, &one.numbers, true)?;
    }
    let name = rule.primary();
    let mut limits = lines
      .limit
      .into_iter()
      .chain(lines.except.iter().filter_map(|one| one.limit));
    rule.check_horizon(schema, unit, None, limits.clone().map(|n| n as f64))?;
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
    if let Some(limit) = lines.limit {
      self.limit = Some(limit as f64);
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
    self.check_steps_and_bands(schema, kinds, rule, unit)?;
    let everywhere = Exception {
      place: Place::new(),
      limit: lines.limit.map(|v| v as f64),
      numbers: lines.numbers,
      off: None,
      severity: lines.severity,
    };
    let mut notes = self.meets(
      schema,
      &everywhere,
      rule.primary(),
      rule.limit.as_ref().map_or(0, |l| l.stricter),
      unit,
      true,
    )?;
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
        let differs = |(name, is): (&String, &Answer)| line.place.get(name).is_some_and(|other| other != is);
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
  // spell "true".
  let all: Vec<_> = place
    .iter()
    .map(|(name, is)| {
      let Answer::Text(is) = is else {
        return format!("{name} = false");
      };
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
    // An unquoted id makes nested tables. A copied [numbers] table
    // needs a different repair, even if the id also lacks quotes.
    let nested = |value: &DeValue<'_>| {
      let mut all = value.as_table()?.iter();
      let is_id = |name: &str| name != "except" && name != "where";
      let (name, _) = all.find(|(name, value)| is_id(name.get_ref()) && value.get_ref().as_table().is_some())?;
      Some(name.get_ref().to_string())
    };
    while let Some(name) = nested(inner) {
      if name == "numbers" {
        return Err(format!(
          "the profile: put each number directly under [{path:?}], alongside `version` and `why`. \
           Only the rule file uses a [numbers] table. Here is a profile for a chute rule.\n[\"chute.run\"]\nversion = 1\nmin_run_mm = 700\nwhy = \"Count the short rides too\""
        ));
      }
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

/// A decimal TOML count in the exact range shared by all hosts.
pub fn whole(value: &DeValue<'_>) -> Option<i64> {
  match value {
    DeValue::Integer(n) if n.radix() == 10 => {
      let n = n.as_str().parse::<i64>().ok()?;
      (n.unsigned_abs() < 1 << 53).then_some(n)
    }
    DeValue::Float(n) => {
      let text = n.as_str().replace('_', "");
      let count = crate::rows::exact(text.parse().ok()?)?;
      // A fine fraction or a tiny exponent can round to an integer
      // during parsing. Check the decimal places in the token too.
      let (mantissa, exponent) = text.split_once(['e', 'E']).unwrap_or((&text, "0"));
      if count == 0 {
        return mantissa
          .bytes()
          .all(|b| matches!(b, b'+' | b'-' | b'0' | b'.'))
          .then_some(0);
      }
      let digits = mantissa.replace('.', "");
      let places = mantissa.split_once('.').map_or(0, |(_, part)| part.len());
      let zeros = digits.len() - digits.trim_end_matches('0').len();
      (exponent.parse::<i64>().ok()? >= places as i64 - zeros as i64).then_some(count)
    }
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
    known.retain(|key| !key.is_empty());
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
          // Integer range endpoints have always used the full i64 range.
          // Decimal endpoints must pass the same exactness check as limits.
          let endpoint = |one: &DeValue<'_>| match one {
            DeValue::Integer(n) if n.radix() == 10 => n.as_str().parse::<i64>().ok(),
            _ => whole(one),
          };
          let ends = value
            .as_array()
            .map(|all| all.iter().map(|one| endpoint(one.get_ref())).collect::<Vec<_>>());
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
          if !is_profile
            && name == limit
            && let Some(key) = value.as_str()
          {
            all.shared = Some(key.to_owned());
            continue;
          }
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
    known.retain(|key| !key.is_empty());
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
  /// Schema findings after applying severity changes. The original level
  /// survives in `original_severity` when overridden.
  pub findings: Vec<Value>,
  /// Check id and diagnostic, including selectors that matched no finding.
  pub notes: Vec<(String, String)>,
  /// Schema check ids mentioned by the profile, even without a match.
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
        | "required_link"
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

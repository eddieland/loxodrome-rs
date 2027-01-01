//! Small maps made from the same layout, declarations and compiled reads
//! used by a checked worker. No source language or example is involved.

mod precise;
mod scenarios;
#[cfg(test)]
mod tests;

use std::collections::{BTreeMap, BTreeSet};

use serde_json::{Value, json};

use crate::pieces::Inputs;
use crate::rule::Unit;
use crate::schema::{Crs, Property, Schema};
use crate::session::Session;
use crate::space::Space;

impl Session {
  /// Observe actual comparisons from each subject. Importing precedes
  /// alone tells us nothing about which emitted partners use ownership.
  pub fn watch_pairs(&mut self) {
    self.comparisons = Some(BTreeSet::new());
  }

  /// Only two-sided searches qualify. Keep directed emissions unrelated
  /// to these searches out of the selection check.
  pub fn compared_pairs(&mut self) -> Vec<[String; 2]> {
    let Some(pairs) = self.comparisons.take() else {
      return vec![];
    };
    let Some(map) = self.map() else { return vec![] };
    pairs
      .iter()
      .filter(|&&(a, b)| a < b && pairs.contains(&(b, a)))
      .map(|&(a, b)| [map.id(a).to_owned(), map.id(b).to_owned()])
      .collect()
  }
}

#[derive(Clone, Copy, PartialEq)]
enum Role {
  Reach,
  Horizon,
  Primary,
  Input,
  Additional,
  Literal,
}

/// A boundary in its author's units, with the selectors that put it there.
#[derive(PartialEq)]
struct Edge {
  role: Role,
  count: f64,
  factor: f64,
  step: f64,
  product: bool,
  quantity: String,
  name: String,
  place: Value,
}

impl Edge {
  // A fraction of a list entry or survey unit cannot separate two answers.
  fn discrete(&self, i: usize) -> f64 {
    self.count + self.step.max(1.) * OFFSETS[i % GROUP - 3]
  }

  fn literal(schema: &Schema, site: &Value) -> Option<Self> {
    let source = Self::number(schema, site)?;
    if site["factor"].as_f64()? != source.factor {
      return None;
    }
    match site.get("target") {
      Some(target) => Self::number(schema, target),
      None => Some(source),
    }
  }

  fn number(schema: &Schema, site: &Value) -> Option<Self> {
    let of = site["of"].as_str()?;
    let unit = site["unit"].as_str()?;
    let factor = match of {
      "count" | "share" if unit.is_empty() => 1.,
      _ => *schema.quantities.get(of)?.get(unit)?,
    };
    let step = site.get("step").map_or(Some(1.), Value::as_f64)?;
    let product = site.get("product").map_or(Some(false), Value::as_bool)?;
    let count = site["count"].as_f64()?;
    if factor <= 0. || step <= 0. || !((count.abs() + step) * factor).is_finite() || product && of != "Length" {
      return None;
    }
    Some(Self {
      role: Role::Literal,
      count,
      factor,
      step,
      product,
      quantity: if of == "count" { String::new() } else { of.to_owned() },
      name: unit.to_owned(),
      place: Value::Null,
    })
  }
}

// Three cases from the settings stream, then five for one new number.
// Share drawings between equal numbers, but retain each source location.
const OFFSETS: [f64; 5] = [0.5, -0.5, 1.0, -1.0, 0.0];
const GROUP: usize = 3 + OFFSETS.len();

/// One stream shared by both versions of a rule.
pub struct Generator {
  schema: std::sync::Arc<Schema>,
  space: Space,
  kinds: BTreeSet<u8>,
  judged: BTreeSet<u8>,
  edges: Vec<Edge>,
  literals: Vec<Edge>,
  texts: BTreeSet<String>,
  selectors: BTreeSet<String>,
  words: BTreeSet<String>,
  links: BTreeSet<usize>,
  required_targets: BTreeSet<u8>,
  shared: BTreeSet<String>,
  strict: bool,
  profiles: bool,
}

fn list(value: &Value) -> impl Iterator<Item = &Value> {
  value.as_array().into_iter().flatten()
}

impl Generator {
  /// Include either version's dependencies so that even a forgotten read
  /// or exception can be exercised.
  ///
  /// # Errors
  /// Returns a schema error for an unknown kind or a missing declaration.
  pub fn new(schema: Schema, modules: &[(&Value, &Inputs)]) -> Result<Self, String> {
    if matches!(schema.crs, Crs::Flat { .. }) {
      return Err(Crs::NOT_BUILT.into());
    }
    let map = crate::map::Map::new(schema)?;
    let mut result = Self {
      space: map.space(),
      schema: map.schema.clone(),
      kinds: BTreeSet::new(),
      judged: BTreeSet::new(),
      edges: Vec::new(),
      literals: Vec::new(),
      texts: BTreeSet::new(),
      selectors: BTreeSet::new(),
      words: BTreeSet::new(),
      links: BTreeSet::new(),
      required_targets: BTreeSet::new(),
      shared: BTreeSet::new(),
      strict: false,
      profiles: false,
    };
    for &(section, spec) in modules {
      result.judged.extend(&spec.kinds);
      result.kinds.extend(&spec.kinds);
      result.links.extend(spec.each);
      result.links.extend(&spec.links);
      result
        .words
        .extend(list(&section["reads"]).filter_map(Value::as_str).map(String::from));
      // A custom measurement can inspect all vertices internally.
      result.profiles |=
        section["measures"].as_object().is_some_and(|m| !m.is_empty()) || result.words.contains("position_count");
      // A written list never dereferences a row, so the worker plan
      // omits that dependency. Supply its targets here.
      if list(&section["reads"]).any(|w| w == "written") {
        let names = &section["properties"];
        for p in &result.schema.properties {
          if p.link == "several"
            && p.reverse_of.is_none()
            && (list(names).next().is_none() || list(names).any(|pair| pair[0] == p.of && pair[1] == p.name))
          {
            result.links.insert(p.number);
          }
        }
      }
      result.selectors.extend(spec.limits_by.iter().cloned());
      result.texts.extend(
        list(&section["texts"])
          .filter_map(|s| s.as_str().or_else(|| s["literal"].as_str()))
          .map(String::from),
      );
      for kind in list(&section["kinds"]).filter_map(Value::as_str) {
        result.kinds.extend(result.schema.below(kind)?);
      }
      // Literal kind masks (Rust) and searches inside measurements can
      // name any spatial kind, even one with no property reads.
      if let Some(reach) = spec.reach_um {
        if list(&section["kinds"]).next().is_none() || section["measures"].as_object().is_some_and(|m| !m.is_empty()) {
          for k in result.schema.tables().filter_map(|k| k.number) {
            if result.schema.of(k).any(Property::geometry) {
              result.kinds.insert(k);
            }
          }
        }
        result.add(Role::Reach, "reach_mm", "Length", reach as f64 / 1000.0, &Value::Null);
      }
      result.boundaries(&section["rule"]);
      let compiled = list(&section["literals"]).map(|site| (site, true));
      let native = list(&section["targets"]).map(|site| (site, false));
      for (site, compiled) in compiled.chain(native) {
        let error = if compiled {
          "invalid source number or unit in lox.literals"
        } else {
          "invalid source number or unit in lox.targets"
        };
        let edge = Edge::literal(&result.schema, site).ok_or(error)?;
        let valid_site = if compiled {
          site["site"]
            .as_array()
            .is_some_and(|pair| pair.len() == 2 && pair.iter().all(Value::is_u64))
        } else {
          site.get("site").is_none()
        };
        if !site["file"].is_string() || !site["line"].is_u64() || !site["column"].is_u64() || !valid_site {
          return Err(error.to_owned());
        }
        if !result.literals.contains(&edge) {
          result.literals.push(edge);
        }
      }
    }
    result
      .literals
      .sort_by_key(|e| (e.count == 0.0, e.quantity != "Length"));
    if result.edges.is_empty() || result.judged.is_empty() {
      return Err("a generator needs a rule and its limit".into());
    }
    // A reverse read needs actual forward rows.
    for p in &result.schema.properties {
      if result.links.contains(&p.number)
        && let Some(source) = &p.reverse_of
      {
        for &k in &p.to {
          result
            .links
            .extend(result.schema.of(k).filter(|q| q.name == *source).map(|q| q.number));
        }
      }
    }
    // Follow only reachable paths.
    loop {
      let before = result.kinds.clone();
      for k in &before {
        for p in result.schema.of(*k) {
          // Even an unread required link needs a real row. Reserve one
          // concrete destination before drawing any links, including cycles.
          if p.required
            && let Some(&k) = p.to.first()
          {
            result.required_targets.insert(k);
            result.kinds.insert(k);
          }
          if result.links.contains(&p.number) || result.selectors.contains(&p.name) {
            result.kinds.extend(&p.to);
          }
        }
      }
      if before == result.kinds {
        break;
      }
    }
    Ok(result)
  }

  fn add(&mut self, role: Role, name: &str, of: &str, count: f64, place: &Value) {
    let factor = Unit::named(&self.schema, name, of).map_or(1.0, |unit| unit.factor);
    let edge = Edge {
      role,
      count,
      factor,
      step: 1.,
      product: false,
      quantity: of.to_owned(),
      name: name.to_owned(),
      place: place.clone(),
    };
    if !self.edges.contains(&edge) {
      self.edges.push(edge);
    }
  }

  fn boundaries(&mut self, rule: &Value) {
    let limit = &rule["limit"];
    let base = &limit["value"];
    let defaults = json!({});
    let numbers = || list(&rule["numbers"]).chain(list(&rule["ends"]));
    self.strict |= limit["break_at"] == true;
    for n in std::iter::once(limit).chain(numbers()) {
      if n["shared"].is_string()
        && let Some(name) = n["name"].as_str()
      {
        self.shared.insert(name.to_owned());
      }
    }
    let horizon = &rule["horizon"];
    if let Some(count) = horizon.as_f64() {
      self.add(Role::Horizon, "horizon", "", count, &Value::Null);
    } else if let Some(um) = horizon["count"].as_f64()
      && horizon != &rule["reach"]
    {
      self.add(Role::Horizon, "horizon_um", "Length", um, &Value::Null);
    }
    let role = |n: &Value| {
      if n == limit {
        Role::Primary
      } else if n["stricter"] == 0 {
        Role::Input
      } else {
        Role::Additional
      }
    };
    for exception in std::iter::once(&defaults).chain(list(&rule["exceptions"])) {
      let place = &exception["where"];
      let value = if exception["limit"].is_null() {
        base
      } else {
        &exception["limit"]
      };
      let count = value["count"].as_f64().or_else(|| value.as_f64()).unwrap_or_default();
      self.add(
        Role::Primary,
        limit["name"].as_str().unwrap_or_default(),
        base["of"].as_str().unwrap_or_default(),
        count,
        place,
      );
      for n in numbers() {
        let name = n["name"].as_str().unwrap_or_default();
        let count = exception["numbers"][name]
          .as_f64()
          .or_else(|| n["value"].as_f64())
          .unwrap_or_default();
        self.add(role(n), name, n["of"].as_str().unwrap_or_default(), count, place);
      }
    }
    for n in std::iter::once(limit).chain(numbers()) {
      let (range, of) = if n == limit {
        (&rule["range"], &base["of"])
      } else {
        (&n["range"], &n["of"])
      };
      for count in list(range).filter_map(Value::as_f64) {
        self.add(
          role(n),
          n["name"].as_str().unwrap_or_default(),
          of.as_str().unwrap_or_default(),
          count,
          &Value::Null,
        );
      }
    }
  }

  /// Original case numbers that draw each exception at its primary limit.
  /// Each settings triple is followed by five probes while literals remain.
  pub fn exception_cases(&self) -> Vec<usize> {
    self
      .edges
      .iter()
      .enumerate()
      .filter(|(_, edge)| edge.role == Role::Primary && edge.place.is_object())
      .map(|(i, _)| i * 3 + i.min(self.literals.len()) * OFFSETS.len())
      .collect()
  }

  /// Zero-based case index for a probe near a literal in the source.
  /// Scans the recorded literals in order. A malformed site or one
  /// outside the selected rules gives `None`.
  pub fn first_case(&self, site: &Value) -> Option<usize> {
    let edge = Edge::literal(&self.schema, site)?;
    self.literals.iter().position(|e| *e == edge).map(|i| i * GROUP + 3)
  }

  /// Each index has its own random stream. Replaying or shrinking any
  /// earlier case cannot change it. All tables, including empty ones, are
  /// known.
  pub fn map(&self, seed: u64, index: u32, faulty: bool) -> Value {
    let i = index as usize;
    let group = i / GROUP;
    let literal = self.literals.get(group).filter(|_| i % GROUP >= 3);
    let (i, edge) = if let Some(edge) = literal {
      (i, edge)
    } else {
      let original = i - group.min(self.literals.len()) * OFFSETS.len();
      (original, &self.edges[(original / 3) % self.edges.len()])
    };
    let mut rng = Random(seed.wrapping_add((i as u64).wrapping_mul(0xd134_2543_de82_ef95)));
    let scenario = self.scenario(i, edge);
    let mut names = BTreeMap::<u8, Vec<String>>::new();
    let mut taken = BTreeSet::new();
    // A place named by a setting is a literal id, not a random label.
    for &k in &self.kinds {
      for p in self.schema.of(k).filter(|p| p.link == "one") {
        if let Some(id) = edge.place[&p.name].as_str()
          && let Some(&to) = p.to.iter().find(|t| self.kinds.contains(t))
          && taken.insert(id.to_owned())
        {
          names.entry(to).or_default().push(id.to_owned());
        }
      }
    }
    for &k in &self.kinds {
      let ids = names.entry(k).or_default();
      // The second row walks through every choice independently of
      // selectors on the first. Include explicit none and absent too.
      let sweep = self
        .schema
        .of(k)
        .any(|p| p.choices.as_ref().is_some_and(|c| i < c.len() + 2));
      let n = if literal.is_some() {
        // Keep two point anchors for distances. A small integer is also
        // worth trying as the size of a search result or an incoming list.
        let count = edge.discrete(i);
        if edge.quantity.is_empty() && (0.0..=12.0).contains(&count) {
          (count.round() as usize).max(usize::from(self.judged.contains(&k)))
        } else if edge.quantity == "Length" && !self.judged.contains(&k) {
          // A second, coincident neighbour can mask a search boundary.
          1
        } else {
          2
        }
      } else if i == 0 {
        3
      } else if i % 13 == 10 && !sweep && !self.judged.contains(&k) {
        0
      } else {
        (1 + rng.pick(3)).max(if sweep { 2 } else { 1 })
      };
      let n = scenario
        .population(k)
        .unwrap_or(n)
        .max(usize::from(self.required_targets.contains(&k)));
      for j in ids.len()..n {
        let mut id = format!("t{k}_{j}");
        while !taken.insert(id.clone()) {
          id.push('_');
        }
        ids.push(id);
      }
    }
    let mut data = json!({"crs":self.schema.crs,"units":{}});
    for table in self.schema.tables() {
      data[&table.name] = json!([]);
    }
    let mut lines = 0;
    for (&kind, ids) in &names {
      let table = self.schema.table(kind);
      let mut rows = Vec::new();
      for (j, id) in ids.iter().enumerate() {
        let mut row = json!({"id":id});
        let case = Case {
          i,
          j,
          kind,
          edge,
          names: &names,
          generator: self,
        };
        for p in self.schema.of(kind).filter(|p| p.reverse_of.is_none()) {
          if j == 1
            && let Some(choices) = &p.choices
            && i < choices.len() + 2
          {
            if i < choices.len() {
              row[&p.name] = json!(choices[(i + 1) % choices.len()]);
            } else if p.optional && i == choices.len() {
              row[&p.name] = Value::Null;
            }
            continue;
          }
          if !p.required && !case.guided() && (i + j + p.number) % 17 == 16 && edge.place[&p.name].is_null() {
            continue;
          }
          if p.geometry() {
            row[&p.name] = case.drawing(p, lines, &mut rng);
            lines += usize::from(p.holds.starts_with("line"));
          } else if let Some(value) = case.cell(p, &mut rng) {
            if self.schema.quantities.contains_key(&p.holds) {
              data["units"][table][&p.name] = json!(p.unit);
            }
            row[&p.name] = value;
          }
        }
        rows.push(row);
      }
      data[table] = Value::Array(rows);
    }
    scenario.arrange(self, &mut data);
    if faulty {
      // A link written on a sheet need not resolve. Keep the row readable
      // so the rule can still count repeated entries around the missing id.
      if i.is_multiple_of(3) && !taken.contains("missing") {
        for &k in &self.judged {
          if let Some(p) = self
            .schema
            .of(k)
            .find(|p| self.links.contains(&p.number) && p.reverse_of.is_none())
          {
            let row = &mut data[self.schema.table(k)][0];
            if row.is_object() {
              row[&p.name] = if p.link == "several" {
                let first = row[&p.name][0].as_str().unwrap_or("missing");
                json!([first, "missing", first])
              } else {
                json!("missing")
              };
              return data;
            }
          }
        }
      }
      // Keep row identities and the document readable. Damage a subject,
      // so a bad value, missing survey or broken link can affect a call.
      let kind = *self
        .judged
        .iter()
        .nth(rng.pick(self.judged.len()))
        .expect("judged kind");
      let row = &mut data[self.schema.table(kind)][0];
      let fields: Vec<_> = self.schema.of(kind).filter(|p| p.reverse_of.is_none()).collect();
      if fields.is_empty() {
        row["undeclared"] = json!(false);
      } else {
        let p = fields[i % fields.len()];
        if p.required {
          row.as_object_mut().expect("generated row").remove(&p.name);
        } else if !p.link.is_empty() && !taken.contains("missing") {
          row[&p.name] = json!("missing");
        } else {
          row[&p.name] = json!({"invalid":true});
        }
      }
    }
    data
  }
}

// SplitMix64. The high word and fixed width arithmetic also give the same
// stream on 32-bit machines. Never sample from hash table iteration order.
struct Random(u64);

impl Random {
  fn pick(&mut self, length: usize) -> usize {
    self.0 = self.0.wrapping_add(0x9e37_79b9_7f4a_7c15);
    let mut z = self.0;
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
    ((z ^ (z >> 31)) >> 32) as usize % length
  }
}

struct Case<'a> {
  i: usize,
  j: usize,
  kind: u8,
  edge: &'a Edge,
  names: &'a BTreeMap<u8, Vec<String>>,
  generator: &'a Generator,
}

impl Case<'_> {
  // Reserve one row at, below and above every setting, then mix the
  // other values and shapes independently of the boundary schedule.
  fn guided(&self) -> bool {
    self.edge.role == Role::Literal || self.j == 0 && self.i < self.generator.edges.len() * 3
  }

  fn multiplier(&self) -> usize {
    if self.edge.product { self.j + 1 } else { 1 }
  }

  fn count(&self) -> f64 {
    if self.edge.role == Role::Literal {
      let delta = self.edge.step * OFFSETS[self.i % GROUP - 3];
      if self.edge.product {
        return (self.edge.count + delta) / self.multiplier() as f64;
      }
      // Also try half and one percentage point for a fractional share.
      self.edge.count
        + if self.edge.quantity == "share" && self.j == 1 {
          delta / 100.0
        } else {
          delta
        }
    } else {
      self.edge.count + [0.0, -1.0, 1.0][(self.i + self.j) % 3]
    }
  }

  fn cell(&self, p: &Property, rng: &mut Random) -> Option<Value> {
    let (i, j) = (self.i, self.j);
    let selector = &self.edge.place[&p.name];
    if j == 0 && p.can_be_none() && selector == false {
      return Some(Value::Null);
    }
    if j == 0
      && !selector.is_null()
      && (p.link == "one"
        && p
          .to
          .iter()
          .filter_map(|k| self.names.get(k))
          .flatten()
          .any(|id| selector == id)
        || p.holds == "bool" && selector.is_boolean()
        || p.holds == "str"
          && selector
            .as_str()
            .is_some_and(|s| p.choices.as_ref().is_none_or(|c| c.iter().any(|v| v == s))))
    {
      return Some(selector.clone());
    }
    if self.guided() && self.generator.selectors.contains(&p.name) {
      if p.optional && !self.generator.edges.iter().any(|edge| edge.place[&p.name] == false) {
        return Some(Value::Null);
      }
      if p.holds == "bool" {
        let named = self
          .generator
          .edges
          .iter()
          .find_map(|edge| edge.place[&p.name].as_bool());
        return Some(json!(!named.unwrap_or(true)));
      }
    }
    if p.optional && !self.guided() && (i + j) % 7 == 5 {
      return Some(Value::Null);
    }
    if !p.link.is_empty() {
      let ids: Vec<_> = p.to.iter().filter_map(|k| self.names.get(k)).flatten().collect();
      if ids.is_empty() {
        return (p.link == "several" && j > 0).then(|| json!([]));
      }
      let first = ids[if self.guided() || i.is_multiple_of(4) {
        0
      } else {
        rng.pick(ids.len())
      }];
      if p.link == "one" {
        return Some(
          if p.optional
            && (!self.guided() && i.is_multiple_of(3)
              || p.to.contains(&self.kind) && j == 0 && !self.generator.selectors.contains(&p.name))
          {
            Value::Null
          } else {
            json!(first)
          },
        );
      }
      if self.guided() {
        let count = if self.edge.role == Role::Literal {
          self.edge.discrete(i)
        } else {
          self.count()
        };
        let length = if self.edge.product {
          self.multiplier()
        } else if self.edge.quantity.is_empty() && (0.0..=12.0).contains(&count) {
          count.round() as usize
        } else if self.edge.role == Role::Literal {
          ids.len().min(2)
        } else {
          1
        };
        return Some(json!(
          ids
            .iter()
            .cycle()
            .take(length.max((p.at_least as usize).min(12)).max(usize::from(p.required)))
            .collect::<Vec<_>>()
        ));
      }
      return Some(match (i + j) % 8 {
        1 if !p.required => json!([]),
        2 => json!([first, first]),
        3 => json!(ids),
        _ => json!([first]),
      });
    }
    let v = match p.holds.as_str() {
      "bool" => json!(rng.pick(2) == 1),
      "str" => {
        if let Some(choices) = p.choices.as_ref().filter(|v| !v.is_empty()) {
          json!(choices[(i + j) % choices.len()])
        } else {
          let texts = &self.generator.texts;
          json!(
            texts
              .iter()
              .nth((i + j) % (texts.len() + 1))
              .map_or("other", String::as_str)
          )
        }
      }
      _ => {
        let number = if self.edge.product && matches!(p.holds.as_str(), "float" | "int") {
          self.multiplier() as f64
        } else if self.edge.role == Role::Literal && self.edge.quantity.is_empty() && p.holds == "int" {
          self.edge.discrete(i)
        } else if self.edge.role == Role::Literal
          && matches!(p.holds.as_str(), "float" | "int")
          && matches!(self.edge.quantity.as_str(), "share" | "")
        {
          self.count()
        } else if self.edge.quantity == p.holds && (self.guided() || (i + j) % 4 != 3) {
          let unit = p.unit.as_deref().unwrap_or_default();
          self.count() * self.edge.factor / self.generator.schema.quantities[&p.holds][unit]
        } else if self.edge.quantity.is_empty() && j == 0 {
          self.count()
        } else {
          [0.0, 1.0, -1.0, 100.0, 500.0, rng.pick(3000) as f64][(i + j) % 6]
        };
        let factor = p
          .unit
          .as_ref()
          .and_then(|u| self.generator.schema.quantities.get(&p.holds)?.get(u))
          .copied()
          .unwrap_or(1.0);
        let number = (number * factor).clamp(-9e15, 9e15) / factor;
        if p.holds == "int" {
          json!(number.clamp(-9e15, 9e15) as i64)
        } else {
          json!(number)
        }
      }
    };
    Some(v)
  }

  // A list read from a survey can have one entry per stretch or per
  // vertex. Keep the first two rows for those two interpretations. Also
  // try the written fall on every stretch of a multi-part survey.
  fn stretches(&self, p: &Property) -> usize {
    if !self.generator.profiles || self.edge.role != Role::Literal || self.j > 1 || !p.holds.starts_with("line") {
      return 1;
    }
    let count = self.edge.discrete(self.i);
    if self.edge.quantity.is_empty() && (2.0..=12.0).contains(&count) {
      return count.round() as usize - self.j;
    }
    if self.j == 1 && p.datum.is_some() && self.edge.quantity == "Length" {
      return self
        .generator
        .literals
        .iter()
        .find(|e| e.quantity.is_empty() && (2.0..=12.0).contains(&e.count))
        .map_or(1, |e| e.count.round() as usize);
    }
    1
  }

  fn drawing(&self, p: &Property, line: usize, rng: &mut Random) -> Value {
    let (i, j) = (self.i, self.j);
    let mode = if self.guided() {
      0
    } else if j > 0 && i > 0 && rng.pick(2) == 0 {
      rng.pick(10)
    } else {
      (i + j) % 10
    };
    let count = self.count();
    // A rule may compare a measured length as a plain number of
    // millimetres. Keep those boundaries and bound the shape below.
    let meters = match self.edge.quantity.as_str() {
      "Length" => count * self.edge.factor / 1e6,
      "share" => count,
      _ if self.edge.name.ends_with("_um") => count / 1e6,
      _ => count / 1000.0,
    };
    let d = if self.edge.role == Role::Literal {
      meters.abs().min(Space::MAX_EXTENT_M)
    } else {
      meters.abs().clamp(0.001, Space::MAX_EXTENT_M)
    };
    let mut span = if self.edge.name.ends_with("_for_each_m") {
      1.0
    } else {
      d.max(0.0005)
    };
    // A short plan can hide the other end behind a length guard.
    // Probe additional limits there with every length input cleared.
    let end_edge = self.guided() && self.edge.role == Role::Additional;
    if p.datum.is_some() && end_edge {
      for e in &self.generator.edges {
        if e.role == Role::Input && e.quantity == "Length" {
          span = span.max(((e.count + 1.0) * e.factor / 1e6).min(Space::MAX_EXTENT_M));
        }
      }
    }
    let y = if line == 0 || d > 10_000.0 { 0.0 } else { d };
    let stretches = self.stretches(p);
    let xy = match p.holds.as_str() {
      "point" => vec![match mode {
        3 => [0.0, 0.0],
        4 => [span, 0.0],
        5 => [span / 2.0, 0.0],
        6 => [span / 2.0, -d],
        7 => [rng.pick(10000) as f64 / 1000.0, 0.0],
        _ => [
          0.0,
          match j {
            0 => d,
            1 => 0.0,
            _ => d * 0.5,
          },
        ],
      }],
      "polygon" => {
        // The rectangle is one metre high. AreaSize counts square
        // decimetres in the base unit, even for a literal named just m2.
        let width = if self.edge.quantity == "AreaSize" {
          (count.abs() * self.edge.factor / 100.0).clamp(0.001, 5000.0)
        } else if self.edge.name.ends_with("_dm2") {
          (count.abs() / 100.0).clamp(0.001, 5000.0)
        } else if self.edge.name.ends_with("_m2") {
          count.abs().clamp(0.001, 5000.0)
        } else {
          span
        };
        let x = match mode {
          3 => span,
          4 => 0.0,
          5 => -width,
          _ => span - width / 2.0,
        };
        vec![[x, -0.5], [x + width, -0.5], [x + width, 0.5], [x, 0.5]]
      }
      _ if stretches > 1 => (0..=stretches).map(|at| [at as f64, y]).collect(),
      _ if self.edge.quantity == "share" => {
        // Parallel banks with a small slope on the second bank. The
        // separation crosses a known limit at this fraction of the run.
        let threshold = self
          .generator
          .literals
          .iter()
          .chain(&self.generator.edges)
          .find(|e| e.quantity == "Length" && e.count > 0.0 && e.role != Role::Reach)
          .map_or(1.0, |e| (e.count * e.factor / 1e6).min(1000.0));
        let rise = threshold.min(1.0);
        let start = threshold - rise * count.clamp(0.0, 1.0);
        if line == 0 {
          vec![[0.0, 0.0], [100.0, 0.0]]
        } else {
          vec![[0.0, start], [100.0, start + rise]]
        }
      }
      _ if self.guided() && self.edge.name.ends_with("_deg") => {
        let (east, north) = crate::frame::sin_cos_deg(count);
        vec![[0.0, 0.0], [east * 2.0, north * 2.0]]
      }
      _ => match mode {
        3 => vec![[0.0, 0.0], [span, 0.0]],
        4 => vec![[span, 0.0], [span, 1.0]],
        5 if line > 0 => vec![[span / 2.0, -1.0], [span / 2.0, 1.0]],
        6 => vec![[0.0, 0.0], [span, 1.0], [0.0, 1.0], [span, 0.0]],
        7 => vec![[0.0, y], [span, y], [span - 1.0, y + 0.1]],
        8 => vec![[0.0, y], [0.0, y], [span, y]],
        9 => vec![[0.0, 0.0], [span, rng.pick(5000) as f64 / 1000.0], [span / 2.0, -1.0]],
        _ => vec![[0.0, y], [span, y]],
      },
    };
    // Scale the shape together, also checking from its first vertex.
    let space = self.generator.space;
    let mut extent = space.drawing_extent_m();
    for &[x, y] in &xy {
      extent = extent.max(x.hypot(y)).max((x - xy[0][0]).hypot(y - xy[0][1]));
    }
    let scale = space.drawing_extent_m() / extent;
    let lon = if i % 8 == 6 { space.eastern_edge_deg() } else { 0.0 };
    let fine = self.edge.role == Role::Literal
      && self.edge.quantity == "Length"
      && self.edge.factor * self.edge.step < space.grid_um()
      && d >= 0.0005
      && scale == 1.;
    let mut path = Vec::new();
    let mut start = None;
    for (at, pair) in xy.into_iter().enumerate() {
      let mut pos = space
        .offset(0., lon, 0., pair.map(|v| v * scale))
        .expect("bounded drawing");
      if fine {
        if p.holds == "point" && j == 0 {
          let origin = space.offset(0., lon, 0., [0., 0.]).expect("origin");
          pos = precise::diagonal(space, origin, pos, d);
        } else if p.holds.starts_with("line") && stretches == 1 {
          if let Some(first) = start {
            pos = precise::diagonal(space, first, pos, d);
          }
          start = Some(pos);
        }
      }
      let mut point = vec![json!(pos.lon_ndeg), json!(pos.lat_ndeg)];
      if p.datum.is_some() {
        let factor = self.generator.schema.quantities["Length"][p.unit.as_deref().unwrap_or_default()];
        let meters = if self.edge.role == Role::Literal
          && self.edge.quantity == "Length"
          && self.edge.step * self.edge.factor < factor
        {
          (self.edge.count * self.edge.factor + factor * OFFSETS[i % GROUP - 3]) / self.multiplier() as f64 / 1e6
        } else {
          meters
        };
        let z = if stretches > 1 {
          (stretches + j - at) as f64 * meters
        } else if self.guided() && self.edge.role == Role::Input && at == 1 {
          // Distinguish an inclusive input guard from an exclusive one.
          self
            .generator
            .edges
            .iter()
            .filter(|e| e.role == Role::Additional && e.quantity == "Length")
            .map(|e| (e.count + 1.0) * e.factor / 1e6)
            .fold(0.0, f64::max)
        } else if at == if end_edge { 1 } else { j % 2 } {
          meters
        } else if mode == 9 {
          2.5
        } else {
          0.0
        };
        let h = (z.clamp(-2e6, 2e6) * 1e6 / factor).round() as i64;
        point.push(if p.holds == "line_maybe_z" && (mode == 8 || (mode == 7 && at == 0)) {
          Value::Null
        } else {
          json!(h)
        });
      }
      path.push(Value::Array(point));
    }
    match p.holds.as_str() {
      "point" => path.remove(0),
      "polygon" => json!({"shell":path}),
      _ => Value::Array(path),
    }
  }
}

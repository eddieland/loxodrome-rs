//! The source proves coverage. Workers need only their own manifest and rows.
//! A job includes every occurrence of a link from its first thing.

use std::collections::{BTreeMap, BTreeSet, HashSet};

use loxodrome_digest::{digest, module};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use crate::judge::{globals, on};
use crate::map::{Holds, Map, NOT_HERE, Omitted, Thing};
use crate::rows;
use crate::schema::Schema;

/// Which ways of reaching another thing a module can use. A measurement
/// module can import words that its caller never imports.
#[derive(Serialize, Deserialize, Clone, Debug)]
pub struct Module {
  edition: String,
  links: bool,
  search: bool,
  texts: Vec<String>,
}

/// Inspect the actual imports of a rule or a module of measurements.
///
/// # Errors
/// Refuses unreadable imports. The host also validates the WebAssembly.
pub fn inspect(bytes: &[u8]) -> Result<Module, String> {
  let words = module::imports(bytes, "core").ok_or("cannot read the module's imports")?;
  let has = |word| words.iter().any(|name| name == word);
  let texts = module::section(bytes, "measures")
    .map(serde_json::from_slice::<Value>)
    .transpose()
    .map_err(|error| error.to_string())?
    .and_then(|mut section| section.as_object_mut()?.remove("texts"))
    .map(serde_json::from_value)
    .transpose()
    .map_err(|error| error.to_string())?
    .unwrap_or_default();
  Ok(Module {
    edition: digest(bytes),
    links: has("link_count") || has("link_at"),
    search: has("near_thing") || has("near_place"),
    texts,
  })
}

/// A conservative description on one schema. Property numbers are those
/// of the layout. `each` is one step and `links` can repeat in any order.
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct Inputs {
  pub id: String,
  pub version: u32,
  pub kinds: Vec<u8>,
  pub each: Option<usize>,
  pub links: Vec<usize>,
  pub limits_by: Vec<String>,
  pub reach_um: Option<u64>,
  pub trial: bool,
  schema: String,
  edition: String,
  texts: Vec<String>,
}

/// After checking the examples, ask about the effective rule, including
/// the newer file, profile and every module it can call.
///
/// # Errors
/// Refuses absent measurements, an unopened rule or an undeclared search.
pub fn inputs(
  number: i32,
  module: &Module,
  measures: &[Module],
  file: &str,
  profile: &str,
  times: u32,
) -> Result<Inputs, String> {
  on(number, |rule| {
    let section = &rule.section;
    let mut indirect = false;
    let mut search = module.search;
    let mut texts: BTreeSet<_> = section.texts.iter().cloned().collect();
    for edition in section.measures.values() {
      let part = measures
        .iter()
        .find(|m| m.edition == *edition)
        .ok_or("missing measurement module")?;
      indirect |= part.links;
      search |= part.search;
      texts.extend(part.texts.iter().cloned());
    }
    if search && rule.reach.is_none() {
      return Err(format!("{} searches without reach", section.rule.id));
    }
    let (properties, _) = globals(&rule.schema, &section.properties, &[])?;
    // Code using literal property numbers has the whole layout. An opaque
    // measurement can use any of it too. Never infer paths from examples.
    let reads = |n| indirect || (module.links && (properties.is_empty() || properties.contains(&n)));
    let links = rule
      .schema
      .properties
      .iter()
      .filter(|p| !p.link.is_empty() && reads(p.number));
    Ok(Inputs {
      id: section.rule.id.clone(),
      version: section.rule.version,
      kinds: rule.kinds.clone(),
      each: rule.link.as_ref().map(|one| one.number),
      links: links.map(|p| p.number).collect(),
      limits_by: rule.settings.limits_by.clone(),
      reach_um: rule.reach.map(|v| v.ceil() as u64),
      trial: rule.settings.trial,
      schema: rule.schema.digest.clone(),
      edition: stamp(&(&module.edition, file, profile, times)),
      texts: texts.into_iter().collect(),
    })
  })
}

fn stamp(value: &impl Serialize) -> String {
  digest(serde_json::to_vec(value).expect("a serializable manifest"))
}

/// Sorted latitude and longitude boundaries in units of 10⁻⁹ degrees.
pub type Cuts = [Vec<i64>; 2];
type Owner = [usize; 2];
type Inventory = BTreeMap<String, String>;

/// Why evidence ran out, and which rows to ask for.
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct Hole {
  pub reason: String,
  pub missing: Vec<String>,
}

/// The ordinal keeps source order even for equal printed keys.
#[derive(Serialize, Deserialize, Debug)]
pub struct Job {
  pub ordinal: usize,
  pub rule: usize,
  pub first: String,
  /// Even a missing worker must account for each known link occurrence.
  #[serde(default, skip_serializing_if = "Vec::is_empty")]
  pub ends: Vec<String>,
  pub need: Vec<String>,
  pub blocked: Option<Hole>,
  #[serde(skip_serializing_if = "Option::is_none")]
  pub cause: Option<String>,
}

/// Send one of these with the corresponding list of encoded rows.
#[derive(Serialize, Deserialize, Debug)]
pub struct Manifest {
  pub run: String,
  pub owner: Owner,
  pub jobs: Vec<Job>,
  pub expected: Inventory,
  header: String,
  // Only the source knows which missing rows could have been here.
  #[serde(default, skip_serializing_if = "Vec::is_empty")]
  omitted: Vec<Omitted>,
  columns: Vec<bool>,
  texts: Vec<String>,
  rules: String,
  tag: String,
}

impl Manifest {
  fn signature(&self) -> String {
    stamp(&(
      &self.run,
      self.owner,
      &self.jobs,
      &self.expected,
      &self.header,
      &self.omitted,
      &self.columns,
      &self.texts,
      &self.rules,
    ))
  }

  /// The manifest delivered to this worker.
  pub fn tag(&self) -> &str {
    &self.tag
  }
}

/// Keep this at the source until all replies have been checked.
#[derive(Serialize, Deserialize, Debug)]
pub struct Plan {
  pub rules: Vec<Inputs>,
  pub pieces: Vec<Manifest>,
  findings: Vec<Value>,
  tag: String,
}

impl Plan {
  fn signature(&self) -> String {
    stamp(&(
      &self.rules,
      self.pieces.iter().map(|p| &p.tag).collect::<Vec<_>>(),
      &self.findings,
    ))
  }
}

/// Each list in `rows` is parallel to one manifest in `plan.pieces`.
/// Each entry is JSON text of [table, row] to preserve decimal values.
#[derive(Serialize, Deserialize, Debug)]
pub struct Cut {
  pub plan: Plan,
  pub rows: Vec<Vec<String>>,
}

#[derive(Default)]
struct Incoming {
  unknown: Vec<String>,
  // With a partially supplied family of tables a known empty reverse
  // list can become unknown if the last row with the column disappears.
  witness: Option<Thing>,
}

fn incoming(map: &Map, header: &Value) -> Result<BTreeMap<usize, Incoming>, String> {
  let mut result = BTreeMap::new();
  for kind in map.schema.columns()? {
    for property in kind.properties {
      let Holds::Reverse(of) = property.holds else { continue };
      result.entry(property.number).or_insert_with(|| {
        let mut evidence = Incoming::default();
        let mut complete = true;
        for table in map.schema.tables() {
          let k = table.number.unwrap_or_default();
          if !map.schema.of(k).any(|p| p.number == of) {
            continue;
          }
          complete &= header.get(&table.name).is_some();
          for t in map.things(k) {
            evidence.witness.get_or_insert(t);
            if map.links(t, of).is_none() {
              evidence.unknown.push(map.id(t).to_owned());
            }
          }
        }
        evidence.unknown.sort_unstable();
        if complete {
          evidence.witness = None;
        }
        evidence
      });
    }
  }
  Ok(result)
}

struct Source<'a> {
  map: &'a Map,
  incoming: BTreeMap<usize, Incoming>,
  budget: usize,
}

impl Source<'_> {
  fn needed(&self, rule: &Inputs, first: Thing, rows: &mut Vec<Thing>, seen: &mut HashSet<Thing>) -> Result<(), Hole> {
    let map = self.map;
    rows.clear();
    seen.clear();
    let mut take = |t, rows: &mut Vec<Thing>| {
      if seen.insert(t) {
        if rows.len() >= self.budget {
          return Err(Hole {
            reason: "input_budget".into(),
            missing: vec![map.id(t).to_owned()],
          });
        }
        rows.push(t);
      }
      Ok(())
    };
    take(first, rows)?;
    let anchored = !map.ecef(first).is_empty();
    if let Some(each) = rule.each {
      for &other in map.links(first, each).unwrap_or_default() {
        take(other, rows)?;
      }
    }
    let ends = rows.len();
    let mut next = 0;
    let mut missing = Vec::new();
    while next < rows.len() {
      let here = rows[next];
      let end = next < ends;
      next += 1;
      let kind = map.kind(here);
      if kind == NOT_HERE {
        if let Some(o) = map.omission(here) {
          if here == first {
            let (reason, missing) = o.reason();
            return Err(Hole {
              reason: reason.into(),
              missing,
            });
          }
          // Its evidence travels in the manifest. The worker checks
          // whether the judgement actually reads it.
          continue;
        }
        missing.push(map.id(here).to_owned());
        continue;
      }
      if let Some(reach) = rule.reach_um
        && (here == first || !anchored)
      {
        for t in map.tree().around(map.ecef(here), reach as f64 / 1e6 + 0.001) {
          take(t, rows)?;
        }
      }
      if rule.links.is_empty() && rule.limits_by.is_empty() {
        continue;
      }
      for p in map.schema.of(kind).filter(|p| !p.link.is_empty()) {
        // Rule::values can continue up through successive parents.
        let limit = end && rule.limits_by.contains(&p.name)
          || !rule.limits_by.is_empty() && p.link == "one" && p.to.contains(&kind);
        if !limit && !rule.links.contains(&p.number) {
          continue;
        }
        let targets = map.links(here, p.number).unwrap_or_default();
        if let Some(evidence) = self.incoming.get(&p.number) {
          if evidence.unknown.len() > self.budget {
            return Err(Hole {
              reason: "input_budget".into(),
              missing: vec![evidence.unknown[0].clone()],
            });
          }
          if !evidence.unknown.is_empty() {
            return Err(Hole {
              reason: "unknown_incoming".into(),
              missing: evidence.unknown.clone(),
            });
          }
          if targets.is_empty()
            && let Some(t) = evidence.witness
          {
            take(t, rows)?;
          }
        }
        for &t in targets {
          take(t, rows)?;
        }
      }
    }
    if missing.is_empty() {
      Ok(())
    } else {
      Err(Hole {
        reason: "missing_thing".into(),
        missing,
      })
    }
  }
}

/// Cut a JSON snapshot, keeping the first position of a row on the high
/// side of a tie. Expansion has a row budget per job.
///
/// # Errors
/// Refuses invalid rows, cuts, duplicate rule ids or a different schema.
pub fn cut(layout: &str, data: &str, rules: &[Inputs], cuts: &Cuts, budget: usize) -> Result<Cut, String> {
  let mut map = Map::new(Schema::read(layout)?)?;
  rows::edit(&mut map, data)?;
  let mut unique = BTreeSet::new();
  for rule in rules {
    if rule.schema != map.schema.digest || !unique.insert(&rule.id) {
      return Err(format!("wrong schema or repeated rule {}", rule.id));
    }
  }
  if cuts.iter().any(|axis| axis.windows(2).any(|p| p[0] >= p[1])) {
    return Err("cuts must increase".into());
  }
  let mut header: Value = serde_json::from_str(data).map_err(|e| e.to_string())?;
  if header.get("removed").is_some() {
    return Err("cut a snapshot after applying edits".into());
  }
  let mut raw = vec![String::new(); map.ids.count()];
  for (kind, table) in header.as_object_mut().ok_or("expected a map")? {
    if kind == "units" || kind == "crs" {
      continue;
    }
    for row in std::mem::take(table.as_array_mut().ok_or("expected rows")?) {
      let Some(t) = row["id"].as_str().and_then(|id| map.ids.find(id)) else {
        continue;
      };
      if map.kind(t) == NOT_HERE {
        continue;
      }
      raw[t as usize] = json!([kind, row]).to_string();
    }
  }
  let source = Source {
    map: &map,
    incoming: incoming(&map, &header)?,
    budget,
  };
  let setup = stamp(&rules);
  let run = stamp(&(&setup, digest(data), cuts, budget));
  let columns: Vec<_> = map.schema.properties.iter().map(|p| map.has_column(p.number)).collect();
  let texts: Vec<_> = rules
    .iter()
    .flat_map(|rule| &rule.texts)
    .filter(|text| map.texts.find(text).is_some())
    .cloned()
    .collect::<BTreeSet<_>>()
    .into_iter()
    .collect();
  let mut tiles = BTreeMap::new();
  let mut ordinal = 0;
  let mut needed = Vec::new();
  let mut seen = HashSet::new();
  for (index, rule) in rules.iter().enumerate() {
    for first in map.subjects(&rule.kinds) {
      let owner = if map.ecef(first).is_empty() {
        [0, 0]
      } else {
        let p = map.position(first, 0);
        [
          cuts[0].partition_point(|&x| x <= p.lat_ndeg),
          cuts[1].partition_point(|&x| x <= p.lon_ndeg),
        ]
      };
      let tile = tiles.entry(owner).or_insert_with(|| Manifest {
        run: run.clone(),
        owner,
        jobs: Vec::new(),
        expected: Inventory::new(),
        header: header.to_string(),
        omitted: map.omitted.clone(),
        columns: columns.clone(),
        texts: texts.clone(),
        rules: setup.clone(),
        tag: String::new(),
      });
      let mut job = Job {
        ordinal,
        rule: index,
        first: map.id(first).into(),
        ends: rule
          .each
          .and_then(|p| map.links(first, p))
          .unwrap_or_default()
          .iter()
          .map(|&t| map.id(t).to_owned())
          .collect(),
        need: Vec::new(),
        blocked: None,
        cause: map
          .omission(first)
          .and_then(|o| o.problem["key"].as_str())
          .map(str::to_owned),
      };
      if map.kind(first) == NOT_HERE {
        job.ends = map.omitted_ends(first, rule.each);
      }
      match source.needed(rule, first, &mut needed, &mut seen) {
        Err(hole) => job.blocked = Some(hole),
        Ok(()) => {
          for &t in &needed {
            if map.kind(t) == NOT_HERE {
              continue;
            }
            let id = map.id(t).to_owned();
            tile
              .expected
              .entry(id.clone())
              .or_insert_with(|| digest(&raw[t as usize]));
            job.need.push(id);
          }
        }
      }
      tile.jobs.push(job);
      ordinal += 1;
    }
  }
  let mut pieces = Vec::new();
  let mut rows = Vec::new();
  for mut tile in tiles.into_values() {
    tile.tag = tile.signature();
    rows.push(
      tile
        .expected
        .keys()
        .filter_map(|id| map.ids.find(id))
        .map(|t| raw[t as usize].clone())
        .collect(),
    );
    pieces.push(tile);
  }
  let findings = map.validation("")?.findings;
  let mut plan = Plan {
    rules: rules.to_vec(),
    pieces,
    findings,
    tag: String::new(),
  };
  plan.tag = plan.signature();
  Ok(Cut { plan, rows })
}

#[cfg(test)]
mod tests;

mod replies;
pub use replies::*;

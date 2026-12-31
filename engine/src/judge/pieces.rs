//! The source proves coverage. Workers need only their own manifest and rows.
//! A job includes every occurrence of a link from its first thing.

use std::collections::{BTreeMap, BTreeSet, HashSet};

use loxodrome_digest::{digest, module};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use crate::judge::{globals, on};
use crate::map::{Coverage, Map, NOT_HERE, Omitted, Thing};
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
#[doc = "Inspect the actual imports of a rule or a module of measurements.\n\n# Errors"]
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
    links: has("incoming") || has("link_count") || has("link_at") || has("links_to"),
    search: has("near_thing_drawn")
      || has("near_place_drawn")
      || has("near_thing")
      || has("near_pair")
      || has("near_place")
      || has("near_thing_if_covered")
      || has("near_place_if_covered"),
    texts,
  })
}
/// A conservative description on one schema. Property numbers are those
/// of the layout. `each` is one step and `links` can repeat in any order.
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct Inputs {
  /// Rule key in the report. Must be unique among the planned rules.
  pub id: String,
  /// Revision declared in the module, independent of the effective limits.
  pub version: u32,
  /// Concrete starting tables, expanded from the declared kind.
  pub kinds: Vec<u8>,
  /// Single link followed for each comparison, or `None` for a single subject.
  pub each: Option<usize>,
  #[doc = "Layout property numbers a rule may follow repeatedly, including indirect\nreads."]
  pub links: Vec<usize>,
  /// Effective selectors whose values can change a local limit.
  pub limits_by: Vec<String>,
  /// Maximum search in micrometres, rounded up. `None` forbids searches.
  pub reach_um: Option<u64>,
  /// Keep these results separate from checks in force.
  pub trial: bool,
  /// Request the passing keys as well as failures. Defaults to false.
  #[serde(default, skip_serializing_if = "std::ops::Not::not")]
  pub record_passes: bool,
  /// Include keyed skip reasons in each receipt.
  #[serde(default, skip_serializing_if = "std::ops::Not::not")]
  pub record_skips: bool,
  schema: String,
  edition: String,
  texts: Vec<String>,
}
#[doc = include_str!("docs/pieces-inputs.md")]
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
      record_passes: false,
      record_skips: false,
      schema: rule.schema.digest.clone(),
      edition: stamp(&(&module.edition, file, profile, times)),
      texts: texts.into_iter().collect(),
    })
  })
}

fn stamp(value: &impl Serialize) -> String {
  digest(serde_json::to_vec(value).expect("a serializable manifest"))
}
/// Strictly increasing longitude then latitude cuts in nanodegrees.
/// Equal coordinates go to the higher cell. Two empty vectors give one cell.
pub type Cuts = [Vec<i64>; 2];
/// Zero-based longitude and latitude cell indices.
pub type Owner = [usize; 2];
/// Optional assignments by first id, shared by every rule on that id.
pub type Owners = BTreeMap<String, Owner>;
type Inventory = BTreeMap<String, String>;
/// Why evidence ran out, and which rows to ask for.
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct Hole {
  /// Why the source could not establish coverage, for example `input_budget`.
  pub reason: String,
  /// Source ids needed to close the gap, when known.
  pub missing: Vec<String>,
}
/// The ordinal keeps source order even for equal printed keys.
#[derive(Serialize, Deserialize, Debug)]
pub struct Job {
  /// Zero-based position across all rules and pieces in the source run.
  pub ordinal: usize,
  /// Zero-based index into [`Plan::rules`].
  pub rule: usize,
  /// Source id that owns this job, independent of the worker's numbering.
  pub first: String,
  /// Even a missing worker must account for each known link occurrence.
  #[serde(default, skip_serializing_if = "Vec::is_empty")]
  pub ends: Vec<String>,
  /// Planned rows, including links on branches that might never run.
  pub need: Vec<String>,
  /// Length of the prefix needed before execution. Check further rows on link
  /// reads.
  pub required: usize,
  /// Ids known to be absent from the source, never a delivery failure.
  #[serde(default, skip_serializing_if = "Vec::is_empty")]
  pub absent: Vec<String>,
  /// Source coverage failure, even with a complete delivery.
  pub blocked: Option<Hole>,
  /// Key of the schema finding for an omitted first row, if available.
  #[serde(skip_serializing_if = "Option::is_none")]
  pub cause: Option<String>,
}
/// Send one of these with the corresponding list of encoded rows.
#[derive(Serialize, Deserialize, Debug)]
pub struct Manifest {
  /// Stamp of the source, settings and partition choices. Reject stale replies.
  pub run: String,
  /// Zero-based cell expected to answer these jobs.
  pub owner: Owner,
  /// Assigned first subjects. Keep repeated link occurrences within each job.
  pub jobs: Vec<Job>,
  #[doc = "Source id to digest of its encoded row. Workers report the subset\nreceived."]
  pub expected: Inventory,
  // A lost forward row leaves no trace in a worker's reverse index.
  // Receiver, reverse property and source, using positions in expected.
  #[serde(default, skip_serializing_if = "Vec::is_empty")]
  reverse: Vec<(usize, usize, usize)>,
  header: String,
  // Only the source knows which missing rows could have been here.
  #[serde(default, skip_serializing_if = "Vec::is_empty")]
  omitted: Vec<Omitted>,
  incomplete: Coverage,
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
      &self.reverse,
      &self.header,
      &self.omitted,
      &self.incomplete,
      &self.columns,
      &self.texts,
      &self.rules,
    ))
  }
  /// Copy this tag into every reply to bind it to this delivery.
  pub fn tag(&self) -> &str {
    &self.tag
  }
}
/// Keep this at the source until all replies have been checked.
#[derive(Serialize, Deserialize, Debug)]
pub struct Plan {
  /// Effective inputs in caller order. Preserve it when merging replies.
  pub rules: Vec<Inputs>,
  /// One manifest per occupied cell. Cells without jobs need no reply.
  pub pieces: Vec<Manifest>,
  findings: Vec<Value>,
  // Only the source can distinguish an absent table from one with no jobs.
  missing_tables: BTreeMap<String, Vec<String>>,
  tag: String,
}

impl Plan {
  fn signature(&self) -> String {
    stamp(&(
      &self.rules,
      self.pieces.iter().map(|p| &p.tag).collect::<Vec<_>>(),
      &self.findings,
      &self.missing_tables,
    ))
  }
}
/// Each list in `rows` is parallel to one manifest in `plan.pieces`.
/// Each entry is JSON text of [table, row] to preserve decimal values.
#[derive(Serialize, Deserialize, Debug)]
pub struct Cut {
  /// Retain at the source to check the worker receipts.
  pub plan: Plan,
  /// Send list `i` with manifest `i`. Each string encodes a table and one
  /// row. Keep the bytes intact because the inventory checks them.
  pub rows: Vec<Vec<String>>,
}

struct Source<'a> {
  map: &'a Map,
  budget: usize,
}
impl Source<'_> {
  fn needed(
    &self,
    rule: &Inputs,
    first: Thing,
    rows: &mut Vec<Thing>,
    seen: &mut HashSet<Thing>,
    absent: &mut Vec<String>,
  ) -> Result<usize, Hole> {
    let map = self.map;
    rows.clear();
    seen.clear();
    let mut take = |t, rows: &mut Vec<Thing>| {
      if seen.insert(t) {
        if t != first && map.kind(t) == NOT_HERE {
          // Evidence of a rejection already travels with the manifest.
          // Neither a rejected nor an absent target needs a row.
          if map.omission(t).is_none() {
            absent.push(map.id(t).to_owned());
          }
          return Ok(());
        }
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
    if rule.reach_um.is_some() {
      for &witness in map.tree().unknown.values() {
        take(witness, rows)?;
      }
    }
    let mut required = rows.len();
    let mut next = 0;
    while next < rows.len() {
      let here = rows[next];
      let end = next < ends;
      next += 1;
      let kind = map.kind(here);
      if kind == NOT_HERE
        && let Some(o) = map.omission(here)
      {
        let (reason, missing) = o.reason();
        return Err(Hole {
          reason: reason.into(),
          missing,
        });
      }
      if let Some(reach) = rule.reach_um
        && (here == first || !anchored)
      {
        for t in map.tree().around(map.ecef(here), reach as f64 / 1e6 + 0.001) {
          take(t, rows)?;
        }
        // A missing search candidate could silently change a negative
        // answer. Without an anchor every reached shape is a search origin.
        required = rows.len();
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
        for &t in targets {
          take(t, rows)?;
        }
      }
    }
    Ok(required)
  }
}
#[doc = include_str!("docs/pieces-cut.md")]
pub fn cut(layout: &str, data: &str, rules: &[Inputs], cuts: &Cuts, budget: usize) -> Result<Cut, String> {
  cut_with_owners(layout, data, rules, cuts, budget, &Owners::new())
}
#[doc = include_str!("docs/pieces-cut_with_owners.md")]
pub fn cut_with_owners(
  layout: &str,
  data: &str,
  rules: &[Inputs],
  cuts: &Cuts,
  budget: usize,
  owners: &Owners,
) -> Result<Cut, String> {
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
  for (id, &[x, y]) in owners {
    if x > cuts[0].len() || y > cuts[1].len() {
      return Err(format!("owner [{x}, {y}] for {id} is outside the cuts"));
    }
  }
  let mut unused: BTreeSet<_> = owners.keys().map(String::as_str).collect();
  let mut header: Value = serde_json::from_str(data).map_err(|e| e.to_string())?;
  if header.get("removed").is_some() {
    return Err("cut a snapshot after applying edits".into());
  }
  let mut raw = vec![String::new(); map.ids.count()];
  for (kind, table) in header.as_object_mut().ok_or("expected a map")? {
    if matches!(kind.as_str(), "units" | "crs" | "covers") {
      continue;
    }
    for (ordinal, row) in std::mem::take(table.as_array_mut().ok_or("expected rows")?)
      .into_iter()
      .enumerate()
    {
      let Some(t) = row["id"].as_str().and_then(|id| map.ids.find(id)) else {
        continue;
      };
      if map.kind(t) == NOT_HERE {
        continue;
      }
      // Bind the original table position to the row revision. Inventory
      // order and delivery order both differ from source order.
      raw[t as usize] = json!([kind, row, ordinal]).to_string();
    }
  }
  let source = Source { map: &map, budget };
  let setup = stamp(&rules);
  let run = stamp(&(&setup, digest(data), cuts, budget, owners));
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
      let id = map.id(first);
      let owner = if let Some(&cell) = owners.get(id) {
        unused.remove(id);
        cell
      } else if map.ecef(first).is_empty() {
        [0, 0]
      } else {
        let p = map.vertex(first, 0);
        [
          cuts[0].partition_point(|&x| x <= p.lon_ndeg),
          cuts[1].partition_point(|&y| y <= p.lat_ndeg),
        ]
      };
      let tile = tiles.entry(owner).or_insert_with(|| Manifest {
        run: run.clone(),
        owner,
        jobs: Vec::new(),
        expected: Inventory::new(),
        reverse: Vec::new(),
        header: header.to_string(),
        omitted: map.omitted.clone(),
        incomplete: map.incomplete.clone(),
        columns: columns.clone(),
        texts: texts.clone(),
        rules: setup.clone(),
        tag: String::new(),
      });
      let mut job = Job {
        ordinal,
        rule: index,
        first: id.into(),
        ends: rule
          .each
          .and_then(|p| map.links(first, p))
          .unwrap_or_default()
          .iter()
          .map(|&t| map.id(t).to_owned())
          .collect(),
        need: Vec::new(),
        required: 0,
        absent: Vec::new(),
        blocked: None,
        cause: map
          .omission(first)
          .and_then(|o| o.finding["key"].as_str())
          .map(str::to_owned),
      };
      if map.kind(first) == NOT_HERE {
        job.ends = map.omitted_ends(first, rule.each);
      }
      match source.needed(rule, first, &mut needed, &mut seen, &mut job.absent) {
        Err(hole) => job.blocked = Some(hole),
        Ok(required) => {
          job.required = required;
          for &t in &needed {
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
  if let Some(id) = unused.first() {
    return Err(format!("owner given for {id}, which is not a first id"));
  }
  let mut pieces = Vec::new();
  let mut rows = Vec::new();
  for mut tile in tiles.into_values() {
    tile.index_reverse(&map, rules);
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
    missing_tables: map.missing_tables(rules.iter().map(|r| (r.id.as_str(), r.kinds.as_slice()))),
    tag: String::new(),
  };
  plan.tag = plan.signature();
  Ok(Cut { plan, rows })
}

#[cfg(test)]
mod tests;

mod delivery;
pub(crate) use delivery::Delivery;
mod replies;
pub use replies::*;

//! Evidence for a gap. Nothing here can supply a value to a rule.

use std::collections::{BTreeMap, HashMap};

use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use super::{Batch, Cells, Columns, Holds, Kind, Map, MissingTarget, NOT_HERE, TableId, Thing};
use crate::grid::GridPosition;
use crate::pin;
use crate::space::Space;

#[derive(Debug)]
pub(crate) struct Defect {
  pub code: &'static str,
  pub property: String,
  pub found: Value,
  pub expected: String,
}

impl Defect {
  pub fn new(code: &'static str, property: &str, found: impl Into<Value>, expected: impl Into<String>) -> Self {
    Self {
      code,
      property: property.into(),
      found: found.into(),
      expected: expected.into(),
    }
  }
}

#[derive(Default)]
pub(crate) struct Defects {
  pub rows: BTreeMap<usize, Defect>,
  pub repairs: BTreeMap<usize, Box<crate::rows::Repair>>,
  pub units: Vec<(usize, usize, Defect)>,
}

/// Keep source names and integers so a worker can use its own numbering.
#[derive(Debug, Clone, Deserialize, Serialize)]
pub(crate) struct Omitted {
  pub kind: u8,
  pub id: String,
  #[serde(deserialize_with = "read_plan")]
  pub plan: Vec<[i64; 2]>,
  // Absence of a list leaves every possible destination in doubt.
  #[serde(deserialize_with = "super::snapshot::distinct")]
  pub links: BTreeMap<usize, Vec<String>>,
  // Only these omissions can be repaired by an edit to a different row.
  pub missing: Vec<String>,
  #[serde(default, skip_serializing_if = "Vec::is_empty")]
  pub bad_targets: Vec<usize>,
  #[serde(deserialize_with = "super::snapshot::finding")]
  pub finding: Value,
  // A duplicate id does not identify a single table row.
  #[serde(default, skip_serializing_if = "Option::is_none")]
  pub(super) source: Option<TableId>,
  #[serde(skip)]
  pub repair: Option<Box<crate::rows::Repair>>,
}

// Kept maps and workers can supply an omitted row without going through
// the live columns. Its outline still participates in distance checks.
fn read_plan<'de, D: serde::Deserializer<'de>>(reader: D) -> Result<Vec<[i64; 2]>, D::Error> {
  let plan = Vec::<[i64; 2]>::deserialize(reader)?;
  for &[x, y] in &plan {
    super::check_grid(y, x).map_err(serde::de::Error::custom)?;
  }
  Ok(plan)
}

impl Omitted {
  pub(super) fn from_batch(
    batch: &Batch<'_>,
    row: usize,
    offset: usize,
    located: bool,
    defect: Defect,
    kind: &Kind,
    map: &Columns,
  ) -> Self {
    let range = batch.starts[row] as usize..batch.starts[row + 1] as usize;
    let plan = if located {
      range.map(|i| [batch.lon_ndeg[i], batch.lat_ndeg[i]]).collect()
    } else {
      Vec::new()
    };
    let links = batch
      .cells
      .iter()
      .filter_map(|(p, cells)| {
        let Cells::Links(ranges, ids) = cells else { return None };
        let (start, count) = ranges[row]?;
        let targets = &ids[start as usize..(start + count) as usize];
        Some((*p, targets.iter().map(|s| (*s).into()).collect()))
      })
      .collect();
    let id = batch.ids[row];
    let mut omitted = Self {
      kind: batch.kind,
      id: id.into(),
      plan,
      links,
      missing: Vec::new(),
      bad_targets: Vec::new(),
      finding: Value::Null,
      source: None,
      repair: None,
    };
    omitted.describe(map.space, kind, row + offset, defect, map.edit);
    omitted
  }

  pub(crate) fn reason(&self) -> (&'static str, Vec<String>) {
    if self.missing.is_empty() {
      ("bad_row", vec![self.id.clone()])
    } else {
      ("missing_thing", self.missing.clone())
    }
  }

  fn describe(&mut self, space: Space, kind: &Kind, row: usize, defect: Defect, edit: usize) {
    let Defect {
      code,
      property,
      mut found,
      expected,
    } = defect;
    let anonymous = self.id.is_empty();
    let id = (!anonymous).then_some(&self.id);
    let label = id.map_or_else(String::new, |id| format!(" (id {})", json!(id)));
    // An ordinary id survives reordering. Only an anonymous or ambiguous
    // occurrence needs its source row as well.
    let rule = format!("schema.{code}");
    let occurrence = anonymous || code == "duplicate_id";
    let submission = (anonymous && edit > 0).then(|| format!("edit {edit}"));
    let ordinal = occurrence.then(|| (row + 1).to_string());
    let judged = id
      .map(String::as_str)
      .into_iter()
      .chain(occurrence.then_some(kind.name.as_str()))
      .chain(ordinal.as_deref())
      .chain(submission.as_deref());
    let key = crate::judge::result_key(&rule, judged, [property.as_str()]);
    let at = self
      .plan
      .first()
      .map(|&[lon_ndeg, lat_ndeg]| pin::write(space, GridPosition { lat_ndeg, lon_ndeg }));
    found.sort_all_objects();
    let where_ = format!("{} row {}{label}", kind.name, row + 1);
    let text = if code == "missing_target" {
      format!("{where_} has {found} for {property}. Expected {expected}. The target is unavailable.")
    } else if code == "invalid_unit" {
      format!("{where_} has unit {found} for {property}. Expected {expected}. The value was left out.")
    } else {
      format!("{where_} was left out. It has {found} for {property}. Expected {expected}.")
    };
    crate::rows::preserve_diagnostic_integers(&mut found);
    let subjects: Vec<_> = id.into_iter().collect();
    self.finding = json!({
      "rule":rule, "version":1, "key":key, "at":at, "subjects":subjects,
      "kind":kind.name, "row":row+1, "property":property, "found":found, "expected":expected,
      "detail":text, "shown":{}, "measured":0, "unit":"values",
      "limit":{"name":"required","value":1,"where":{},"certain":true,"alternatives":[]},
    });
    if anonymous {
      // A legal id cannot contain a space.
      self.id = where_;
      if let Some(edit) = submission {
        self.id.push(' ');
        self.id.push_str(&edit);
      }
    }
  }
}

impl Map {
  /// Remember each rejected claimant by its original one-based row, before any
  /// edits.
  pub fn remember_rejected(&mut self, kind: u8, prefix_bytes: u8, integer_ids: &[bool]) {
    for row in self.omitted.iter_mut().filter(|row| row.kind == kind) {
      if let Some(index) = row.finding["row"].as_u64()
        && let Some(&integer) = integer_ids.get(index as usize - 1)
      {
        row.source = Some(TableId {
          kind,
          prefix_bytes,
          integer,
        });
      }
    }
  }

  /// Map id, schema finding key and original table identity for each named
  /// rejection.
  pub fn rejected_sources(&self) -> impl Iterator<Item = (&str, &str, TableId)> {
    self.omitted.iter().filter_map(|row| {
      let id = row.finding["subjects"][0].as_str()?;
      let source = row.source.or_else(|| {
        // A later edit can make an originally valid link point to the wrong
        // kind.
        let thing = self.ids.find(id)?;
        self
          .table_ids
          .get(thing as usize)?
          .filter(|source| source.kind == row.kind)
      })?;
      Some((id, row.finding["key"].as_str()?, source))
    })
  }

  /// One job per first id, including ambiguous ids claimed by several
  /// kinds that the same rule covers. Never deduplicate the links of a job.
  pub fn subjects(&self, kinds: &[u8]) -> Vec<Thing> {
    let mut subjects: Vec<_> = kinds.iter().flat_map(|&kind| self.things(kind)).collect();
    let mut rejected = std::collections::HashSet::new();
    for o in &self.omitted {
      if !o.finding["subjects"][0].is_null()
        && kinds.contains(&o.kind)
        && let Some(t) = self.ids.find(&o.id)
        && rejected.insert(t)
      {
        subjects.push(t);
      }
    }
    subjects
  }

  pub(crate) fn omission(&self, t: Thing) -> Option<&Omitted> {
    self.omitted.iter().find(|o| o.id == self.ids.name(t))
  }

  pub(crate) fn omitted_ends(&self, t: Thing, each: Option<usize>) -> Vec<String> {
    let Some(p) = each else { return Vec::new() };
    self
      .omitted
      .iter()
      .filter(|o| o.id == self.ids.name(t))
      .filter_map(|o| o.links.get(&p))
      .flatten()
      .cloned()
      .collect()
  }
}

fn bad_target(code: &'static str, property: &str, id: &str, there: u8, to: &[u8], layout: &[Kind]) -> Defect {
  let expected: Vec<_> = to.iter().map(|&n| layout[n as usize].name.as_str()).collect();
  Defect::new(
    code,
    property,
    json!({"id":id,"kind":layout.get(there as usize).map(|k|&k.name)}),
    format!("an id of an existing {}", expected.join(" or ")),
  )
}

impl super::Columns {
  /// Restore the stored columns before checking all links against the new
  /// snapshot. A replacement target can now be of the right kind.
  pub(crate) fn restore_sources(&mut self) {
    self.omitted.retain(|o| {
      if o.missing.is_empty() {
        return true;
      }
      if let Some(t) = self.ids.find(&o.id) {
        self.kinds[t as usize] = o.kind;
      }
      false
    });
  }
}

impl Map {
  // Keep a known wrong kind visible to the link checker even when its row
  // was rejected. For an ambiguous id, prefer a claimant of an allowed kind.
  fn target_kind(&self, target: Thing, to: &[u8]) -> u8 {
    let there = self.kind(target);
    if there != NOT_HERE {
      return there;
    }
    self.omitted_target(target, to).map_or(NOT_HERE, |row| row.kind)
  }

  // The diagnostic must name the same claimant as the link checker.
  pub(super) fn omitted_target(&self, target: Thing, to: &[u8]) -> Option<&Omitted> {
    let id = self.ids.name(target);
    let mut rows = self.omitted.iter().filter(|row| row.id == id);
    let first = rows.next()?;
    Some(if to.contains(&first.kind) {
      first
    } else {
      rows.find(|row| to.contains(&row.kind)).unwrap_or(first)
    })
  }

  fn absent_target(&self, property: usize, to: &[u8], finding: impl FnOnce() -> Value) -> MissingTarget {
    // A coverage claim cannot supply an absent destination table.
    if let Some(&kind) = to.iter().find(|&&k| self.missing_table(k).is_some()) {
      return MissingTarget::Table(kind);
    }
    if let Some(kind) = self.window.as_ref().and_then(|w| w.destination(to)) {
      return MissingTarget::Outside(kind);
    }
    let mut finding = finding();
    let level = self.schema.properties[property].severity;
    finding["severity"] = level.map_or("error", |v| v.name()).into();
    MissingTarget::Fault(finding)
  }

  // A row that an earlier check hid for a link to the wrong kind can also
  // name an id without a row. A kept map has such a row only as an omission,
  // whose links still have every target in the written order.
  fn missing_targets_of_hidden_rows(&self, layout: &[Kind], missing: &mut BTreeMap<(Thing, usize), MissingTarget>) {
    for row in self.omitted.iter().filter(|row| !row.missing.is_empty()) {
      let Some(thing) = self.ids.find(&row.id) else { continue };
      let kind = &layout[row.kind as usize];
      for property in &kind.properties {
        let Holds::Links(to) = &property.holds else { continue };
        let mut targets = row.links.get(&property.number).into_iter().flatten();
        let absent = |id: &&String| {
          self
            .ids
            .find(id)
            .is_none_or(|target| self.target_kind(target, to) == NOT_HERE)
        };
        let Some(id) = targets.find(absent) else { continue };
        let why = self.absent_target(property.number, to, || {
          let defect = bad_target("missing_target", &property.name, id, NOT_HERE, to, layout);
          let ordinal = row.finding["row"].as_u64().unwrap_or(1) as usize;
          let mut again = row.clone();
          again.describe(self.space, kind, ordinal.saturating_sub(1), defect, 0);
          again.finding
        });
        missing.insert((thing, property.number), why);
      }
    }
  }

  /// Decide against the same set of destinations for every source. Hiding
  /// them as we go would make a chain depend on table order.
  pub(super) fn check_targets(&mut self, layout: &[Kind]) {
    let mut bad = BTreeMap::<Thing, Omitted>::new();
    let mut missing = BTreeMap::new();
    for (k, kind) in layout.iter().enumerate() {
      for property in &kind.properties {
        let Holds::Links(to) = &property.holds else { continue };
        for thing in self.things(k as u8) {
          for &target in self.links(thing, property.number).unwrap_or_default() {
            let there = self.target_kind(target, to);
            if to.contains(&there) {
              continue;
            }
            let id = self.ids.name(target);
            let diagnostic = |code| {
              let mut o = Omitted {
                kind: k as u8,
                id: self.ids.name(thing).into(),
                links: BTreeMap::new(),
                plan: self
                  .range(thing)
                  .map(|i| {
                    let p = self.positions[i].grid();
                    [p.lon_ndeg, p.lat_ndeg]
                  })
                  .collect(),
                missing: Vec::new(),
                bad_targets: Vec::new(),
                finding: Value::Null,
                source: None,
                repair: None,
              };
              let defect = bad_target(code, &property.name, id, there, to, layout);
              let row = self
                .source_rows
                .get(&thing)
                .copied()
                .unwrap_or(self.rows[thing as usize] as usize);
              o.describe(self.space, kind, row, defect, 0);
              o
            };
            if there == NOT_HERE {
              missing
                .entry((thing, property.number))
                .or_insert_with(|| self.absent_target(property.number, to, || diagnostic("missing_target").finding));
              continue;
            }
            let omitted = bad.entry(thing).or_insert_with(|| {
              let mut o = diagnostic("wrong_link_kind");
              o.links = kind
                .properties
                .iter()
                .filter(|p| matches!(p.holds, Holds::Links(_)))
                .filter_map(|p| {
                  let ids = self
                    .links(thing, p.number)?
                    .iter()
                    .map(|&t| self.ids.name(t).to_owned())
                    .collect();
                  Some((p.number, ids))
                })
                .collect();
              o
            });
            omitted.missing.push(id.into());
          }
        }
      }
    }
    self.missing_targets_of_hidden_rows(layout, &mut missing);
    self.missing_targets = missing;
    for (thing, omitted) in bad {
      self.kinds[thing as usize] = NOT_HERE;
      self.omitted.push(omitted);
    }
    // A known id that has no row cannot add a link to another id.
    // A wrong kind still makes the intended destination uncertain.
    let bad_targets: Vec<Vec<usize>> = self
      .omitted
      .iter()
      .map(|o| {
        layout[o.kind as usize]
          .properties
          .iter()
          .filter_map(|p| {
            let Holds::Links(to) = &p.holds else { return None };
            let targets = o.links.get(&p.number)?;
            targets
              .iter()
              .any(|id| {
                let there = self.ids.find(id).map_or(NOT_HERE, |t| self.target_kind(t, to));
                there != NOT_HERE && !to.contains(&there)
              })
              .then_some(p.number)
          })
          .collect()
      })
      .collect();
    for (o, targets) in self.omitted.iter_mut().zip(bad_targets) {
      o.bad_targets = targets;
    }
  }

  /// Resolve each occurrence while the map is open. Added rows can lack a
  /// source.
  pub fn sources(&self, said: &mut Value) {
    if self.table_ids.is_empty() {
      return;
    }
    let mut rejected = HashMap::new();
    for (id, key, meta) in self.rejected_sources() {
      rejected.insert((id, Some(key)), Some(meta));
      // A link with no matching cause can only name an unambiguous row.
      rejected
        .entry((id, None))
        .and_modify(|entry| *entry = None)
        .or_insert(Some(meta));
    }
    for field in ["findings", "gaps"] {
      let Some(items) = said.get_mut(field).and_then(Value::as_array_mut) else {
        continue;
      };
      for item in items {
        let key = item["cause"].as_str().or_else(|| item["key"].as_str());
        let source = |subject: &Value| -> Option<Value> {
          let id = subject.as_str()?;
          let thing = self.ids.find(id)?;
          let meta = if self.kind(thing) == NOT_HERE {
            rejected
              .get(&(id, key))
              .or_else(|| rejected.get(&(id, None)))?
              .as_ref()?
          } else {
            self
              .table_ids
              .get(thing as usize)?
              .as_ref()
              .filter(|m| m.kind == self.kind(thing))?
          };
          let original = meta.original(id)?;
          Some(json!({"kind":self.schema.table(meta.kind), "id":original, "integer":meta.integer}))
        };
        let mut sources: Vec<_> = item["subjects"].as_array().into_iter().flatten().map(source).collect();
        if sources.is_empty() && item["row"].is_number() {
          sources.push(None);
        }
        item["sources"] = json!(sources);
      }
    }
  }
}

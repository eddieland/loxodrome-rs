//! A named plan uses flat position arrays. Its survey is
//! a separate column, indexed only for kinds which have one.
use std::collections::BTreeMap;

use serde_json::{Value, json};

use super::{Map, Thing};
use crate::frame::chord_m;
use crate::judge::result_key;
use crate::pin;
use crate::schema::Property;
use crate::space::Space;

#[doc = "Temporary survey column in micrometers. Only optional heights may be\n[ABSENT]."]
#[derive(Default, Debug)]
pub struct Survey {
  /// One entry per vertex, or empty without a survey. Use [`ABSENT`] for
  #[doc = "a missing optional sample. Valid readings are −2,147,483,648,000\nthrough 2,147,483,647,000 micrometres."]
  pub heights: Vec<i64>,
  pub(crate) null_plans: std::collections::BTreeSet<usize>,
  pub(crate) failures: BTreeMap<usize, Vec<Failure>>,
}

/// Outside the survey domain. Used only in the input buffer.
pub const ABSENT: i64 = i64::MIN;
#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
pub(crate) struct Failure {
  pub property: usize,
  #[serde(deserialize_with = "super::snapshot::finding")]
  pub finding: Value,
  // The reader of a batch has no map to ask, so the vertex waits here as in
  // the row, or null. The map writes its pin when it takes the row.
  #[serde(skip)]
  vertex: Value,
}

impl Failure {
  pub(super) fn new(property: usize, finding: Value) -> Self {
    Self {
      property,
      finding,
      vertex: Value::Null,
    }
  }

  pub(super) fn pinned(&self, space: Space) -> Self {
    let mut pinned = Self::new(self.property, self.finding.clone());
    if !self.vertex.is_null() {
      pinned.finding["at"] = pin::from_row(space, &self.vertex);
    }
    pinned
  }
}

impl Survey {
  /// The rows of this batch come after so many others of their table.
  #[cfg(not(target_arch = "wasm32"))]
  pub(crate) fn move_rows(&mut self, offset: usize) {
    for failure in self.failures.values_mut().flatten() {
      if let Some(row) = failure.finding["row"].as_u64() {
        failure.finding["row"] = (row + offset as u64).into();
      }
    }
  }

  pub(crate) fn fail(
    &mut self,
    row: usize,
    id: &str,
    p: &Property,
    height: Option<(usize, usize, Value)>,
    detail: String,
  ) {
    let (rule, level, found, expected, vertex, unit) = match height {
      Some((good, total, vertex)) => ("schema.height", p.height_severity, good, total, vertex, "vertices"),
      None => ("schema.required", p.severity, 0, 1, Value::Null, "values"),
    };
    let key = result_key(rule, [id], [p.name.as_str()]);
    let finding = json!({"key":key,"rule":rule,"version":1,"subjects":[id],"kind":p.of,"row":row+1,"property":p.name,
      "found":found,"expected":expected,"measured":found,"unit":unit,
      "limit":{"name":"required","value":expected,"where":{},"certain":true,"alternatives":[]},
      "at":null,"severity":level.map(|s|s.name()).unwrap_or("error"),"shown":{},"detail":detail});
    self.failures.entry(row).or_default().push(Failure {
      property: p.number,
      finding,
      vertex,
    });
  }
}

#[derive(Clone, Default, Debug)]
pub(super) struct Lines {
  heights: Vec<i64>,
  missing: Vec<u64>,
  pub(super) null_plans: std::collections::HashSet<Thing>,
  pub(crate) failures: BTreeMap<Thing, Vec<Failure>>,
}

// The geometry property belongs to the table. All point rows share
// the same zero length. Only surveyed lines need a height offset.
#[derive(Clone, Default, Debug)]
pub(super) struct Plans {
  property: Option<usize>,
  point: bool,
  lengths: Vec<f64>,
  first_z: Vec<usize>,
}

impl Plans {
  pub(super) fn store(&mut self, row: usize, p: &Property, plan: &[crate::frame::Ecef], z: &[i64], lines: &mut Lines) {
    self.property = Some(p.number);
    self.point = p.holds == "point";
    let at = if self.point { 0 } else { row };
    if self.lengths.len() <= at {
      self.lengths.resize(at + 1, 0.0);
    }
    let meters: f64 = plan.windows(2).map(|edge| chord_m(edge[0], edge[1])).sum();
    self.lengths[at] = meters * 1e6;
    if p.survey() == 0 {
      return;
    }
    if self.first_z.len() <= row {
      self.first_z.resize(row + 1, usize::MAX);
    }
    self.first_z[row] = if z.is_empty() { usize::MAX } else { lines.heights.len() };
    for &height in z {
      if height == ABSENT {
        let i = lines.heights.len();
        lines.missing.resize(i / 64 + 1, 0);
        lines.missing[i / 64] |= 1 << (i % 64);
      }
      lines.heights.push(height);
    }
  }
}
/// A plan borrowed from this snapshot. Only the map can make one.
#[derive(Clone, Copy)]
pub struct Line<'a> {
  map: &'a Map,
  plans: &'a Plans,
  row: usize,
  thing: Thing,
}

impl Line<'_> {
  /// Cached sum of consecutive horizontal chords in micrometres. A point
  /// has length zero. The sum retains fractional micrometres.
  #[inline]
  pub fn length_um(self) -> f64 {
    self.plans.lengths[self.row]
  }

  /// Whole micrometers, only for a sound survey with an observation here.
  #[inline]
  pub fn height_um(self, index: usize) -> Option<i64> {
    if self.map.failure(self.thing, self.plans.property?).is_some() {
      return None;
    }
    self.height(index)
  }

  pub(crate) fn height(self, index: usize) -> Option<i64> {
    let lines = &self.map.lines;
    let first = *self.plans.first_z.get(self.row)?;
    if first == usize::MAX || index >= self.map.count[self.thing as usize] as usize {
      return None;
    }
    let i = first + index;
    if lines
      .missing
      .get(i / 64)
      .is_some_and(|bits| bits & (1 << (i % 64)) != 0)
    {
      return None;
    }
    lines.heights.get(i).copied()
  }
}

impl Map {
  pub(crate) fn null_plan(&self, t: Thing) -> bool {
    self.lines.null_plans.contains(&t)
  }

  pub(crate) fn drawing_property(&self, t: Thing) -> Option<usize> {
    self.tables.get(usize::from(self.kind(t)))?.plans.property
  }

  pub(crate) fn geometry_property(&self, t: Thing) -> Option<usize> {
    let property = self.drawing_property(t)?;
    (self.count[t as usize] > 0).then_some(property)
  }

  /// The named plan, only for a live owner of this exact property.
  #[inline]
  pub fn geometry(&self, t: Thing, property: usize) -> Option<Line<'_>> {
    let k = usize::from(self.kind(t));
    let plans = &self.tables.get(k)?.plans;
    if plans.property != Some(property) || self.count[t as usize] == 0 {
      return None;
    }
    let row = if plans.point { 0 } else { self.rows[t as usize] as usize };
    Some(Line {
      map: self,
      plans,
      row,
      thing: t,
    })
  }

  pub(crate) fn failure(&self, t: Thing, property: usize) -> Option<&str> {
    self
      .lines
      .failures
      .get(&t)?
      .iter()
      .find(|f| f.property == property)?
      .finding["key"]
      .as_str()
  }
}

impl Map {
  /// One stream of actionable checks, even when no rules have been loaded.
  /// Overrides only change the presentation of the stored evidence.
  ///
  /// # Errors
  /// Refuses invalid settings, including an exception without a reason.
  pub fn validation(&self, profile: &str) -> Result<crate::settings::Validation, String> {
    let mut findings: Vec<_> = self
      .missing_targets
      .values()
      .filter_map(|why| match why {
        super::MissingTarget::Fault(finding) => Some(finding.clone()),
        super::MissingTarget::Outside(_) | super::MissingTarget::Table(_) => None,
      })
      .collect();
    for (&t, failures) in &self.lines.failures {
      let mut kind = self.kind(t);
      if kind == super::NOT_HERE
        && let Some(source) = self.omission(t)
      {
        kind = source.kind;
      }
      for failure in failures {
        let mut entry = failure.finding.clone();
        entry["kind"] = self.schema.table(kind).into();
        if entry["at"].is_null() {
          entry["at"] = json!(self.diagnostic_pin(t));
        }
        findings.push(entry);
      }
    }
    for skipped in &self.omitted {
      let mut entry = skipped.finding.clone();
      let severity = self
        .schema
        .of(skipped.kind)
        .find(|p| entry["property"] == p.name)
        .and_then(|p| p.severity)
        .map_or("error", |v| v.name());
      entry["severity"] = severity.into();
      findings.push(entry);
    }
    findings.sort_by(|a, b| a["key"].as_str().cmp(&b["key"].as_str()));
    crate::settings::validation(profile, findings)
  }
}

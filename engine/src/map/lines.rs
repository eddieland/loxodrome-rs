//! A named plan uses flat position arrays. Its survey is
//! a separate column, indexed only for kinds which have one.
use std::collections::BTreeMap;

use serde_json::{Value, json};

use super::{Map, Thing};
use crate::frame::chord_m;
use crate::judge::result_key;
use crate::schema::Property;

/// Temporary survey column of a JSON batch.
#[derive(Default, Debug)]
pub struct Survey {
  pub heights: Vec<i64>,
  pub(crate) failures: BTreeMap<usize, Vec<Failure>>,
}

/// Outside the survey domain. Used only in the input buffer.
pub(crate) const ABSENT: i64 = i64::MIN;

#[derive(Debug, Clone)]
pub(crate) struct Failure {
  pub property: usize,
  pub finding: Value,
}

impl Survey {
  pub(crate) fn fail(
    &mut self,
    row: usize,
    id: &str,
    p: &Property,
    height: Option<(usize, usize, Value)>,
    detail: String,
  ) {
    let (rule, level, found, expected, at, unit) = match height {
      Some((good, total, pin)) => ("schema.height", p.height_severity, good, total, pin, "vertices"),
      None => ("schema.required", p.severity, 0, 1, Value::Null, "values"),
    };
    let key = result_key(rule, [id], [p.name.as_str()]);
    let finding = json!({"key":key,"rule":rule,"version":1,"subjects":[id],"kind":p.of,"property":p.name,
      "found":found,"expected":expected,"measured":found,"unit":unit,
      "limit":{"name":"required","value":expected,"where":{}},
      "at":at,"severity":level.map(|s|s.name()).unwrap_or("error"),"shown":{},"detail":detail});
    self.failures.entry(row).or_default().push(Failure {
      property: p.number,
      finding,
    });
  }
}

#[derive(Default, Debug)]
pub(super) struct Lines {
  slots: Vec<Slot>,
  heights: Vec<i64>,
  missing: Vec<u64>,
  pub(crate) failures: BTreeMap<Thing, Vec<Failure>>,
}

#[derive(Default, Debug, Clone, Copy)]
struct Slot {
  property: usize,
  length_um: f64,
  first_z: usize,
}

impl Lines {
  pub(super) fn store(&mut self, t: Thing, p: &Property, plan: &[crate::frame::Ecef], z: &[i64]) {
    let meters: f64 = plan.windows(2).map(|edge| chord_m(edge[0], edge[1])).sum();
    let slot = Slot {
      property: p.number,
      length_um: meters * 1e6,
      first_z: if z.is_empty() { usize::MAX } else { self.heights.len() },
    };
    if self.slots.len() <= t as usize {
      self.slots.resize(t as usize + 1, Slot::default());
    }
    self.slots[t as usize] = slot;
    for &height in z {
      if height == ABSENT {
        let i = self.heights.len();
        self.missing.resize(i / 64 + 1, 0);
        self.missing[i / 64] |= 1 << (i % 64);
      }
      self.heights.push(height);
    }
  }
}

/// A plan borrowed from this snapshot. Only the map can make one.
#[derive(Clone, Copy)]
pub struct Line<'a> {
  map: &'a Map,
  slot: &'a Slot,
  thing: Thing,
}

impl Line<'_> {
  /// Sum of plan chords, in micrometers.
  #[inline]
  pub fn length_um(self) -> f64 {
    self.slot.length_um
  }

  /// Whole micrometers, only for a sound survey with an observation here.
  #[inline]
  pub fn height_um(self, index: usize) -> Option<i64> {
    if self.map.failure(self.thing, self.slot.property).is_some() {
      return None;
    }
    self.height(index)
  }

  pub(crate) fn height(self, index: usize) -> Option<i64> {
    let lines = &self.map.lines;
    if self.slot.first_z == usize::MAX || index >= self.map.count[self.thing as usize] as usize {
      return None;
    }
    let i = self.slot.first_z + index;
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
  pub(crate) fn geometry_property(&self, t: Thing) -> Option<usize> {
    let slot = self.lines.slots.get(t as usize)?;
    self.geometry(t, slot.property).map(|_| slot.property)
  }

  /// The named plan, only for a live owner of this exact property.
  #[inline]
  pub fn geometry(&self, t: Thing, property: usize) -> Option<Line<'_>> {
    let slot = self.lines.slots.get(t as usize)?;
    (slot.property == property && self.kind(t) != super::NOT_HERE && self.count[t as usize] > 0).then_some(Line {
      map: self,
      slot,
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
    let mut findings = Vec::new();
    for (&t, failures) in &self.lines.failures {
      for failure in failures {
        let mut entry = failure.finding.clone();
        entry["kind"] = self.schema.table(self.kind(t)).into();
        if entry["at"].is_null() && !self.ecef(t).is_empty() {
          entry["at"] = json!(self.position(t, 0));
        }
        findings.push(entry);
      }
    }
    for skipped in &self.omitted {
      let mut entry = skipped.problem.clone();
      let severity = self
        .schema
        .of(skipped.kind)
        .find(|p| entry["property"] == p.name)
        .and_then(|p| p.severity)
        .map_or("error", |v| v.name());
      entry["rule"] = format!("schema.{}", entry["code"].as_str().unwrap_or_default()).into();
      entry["subjects"] = entry["id"].as_str().into_iter().map(Value::from).collect();
      entry["version"] = 1.into();
      entry["severity"] = severity.into();
      entry["shown"] = json!({});
      entry["detail"] = entry["text"].take();
      if let Some(fields) = entry.as_object_mut() {
        for name in ["id", "text", "code"] {
          fields.remove(name);
        }
      }
      entry["limit"] = json!({"name":"required","value":1,"where":{}});
      entry["measured"] = 0.into();
      entry["unit"] = "values".into();
      findings.push(entry);
    }
    findings.sort_by(|a, b| a["key"].as_str().cmp(&b["key"].as_str()));
    crate::settings::validation(profile, findings)
  }
}

//! An unknown selector chooses one complete set of limits. Its choices
//! have the same order for every reading and include disabled settings.
use serde_json::{Value, json};

use super::{End, Gap, Held, Rule, Severity};
use crate::session::Bound;

#[derive(Clone)]
pub(super) struct Reading<'a> {
  pub name: &'a str,
  pub unit: &'a str,
  pub direction: i8,
  pub break_at: bool,
  pub upper: Option<(&'a str, f64)>,
  pub default: f64,
  /// Full readings and their thresholds stay in base units until display.
  /// Rounded readings and counts already use the named unit.
  pub value: f64,
  pub scale: f64,
  pub exact: bool,
}

pub(super) struct Breach {
  pub slot: usize,
  pub held: Held,
  pub certain: bool,
  pub alternatives: Vec<String>,
}

pub(super) struct Selector {
  pub gap: Gap,
  /// Number of combinations before adding this selector, and its own width.
  pub prefixes: usize,
  pub choices: usize,
}

impl End {
  /// Each block fixes the earlier selectors. Equal offsets in its slices
  /// fix the later ones. Only this selector differs between the slices.
  fn decisive(&self, failed: &[bool]) -> Option<Gap> {
    for selector in &self.unknown {
      let block = failed.len() / selector.prefixes;
      let stride = block / selector.choices;
      for group in failed.chunks_exact(block) {
        let (first, others) = group.split_at(stride);
        if others.chunks_exact(stride).any(|other| first != other) {
          return Some(selector.gap.clone());
        }
      }
    }
    None
  }
}

enum Failure {
  Never,
  Possible,
  Certain,
}

pub(super) fn number(value: f64) -> Value {
  if value.fract() == 0. && value.abs() < crate::rows::TOO_LARGE {
    json!(value as i64)
  } else {
    json!(value)
  }
}

impl Reading<'_> {
  pub(super) fn count(&self) -> f64 {
    let count = self.value / self.scale;
    // A custom unit can itself have a fractional factor. Preserve equality
    // and the side of a whole threshold when converting back for display.
    let nearest = count.round();
    let edge = nearest * self.scale;
    if edge == self.value {
      nearest
    } else if count != nearest {
      count
    } else if self.value > edge {
      count.next_up()
    } else {
      count.next_down()
    }
  }

  pub(super) fn comparison(&self) -> &'static str {
    if self.unit.is_empty() {
      "count"
    } else if self.exact {
      "exact"
    } else {
      "rounded"
    }
  }

  pub(super) fn describe(&self, measured: bool, show_mode: bool) -> Value {
    let sense = match (self.upper, self.direction, self.break_at) {
      (Some(_), _, _) => "band",
      (_, 1, true) => "below",
      (_, 1, false) => "at_most",
      (_, _, true) => "above",
      _ => "at_least",
    };
    let mut v = json!({"name":self.name,"unit":self.unit,"sense":sense});
    if measured {
      v["measured"] = number(self.count());
    }
    if show_mode {
      v["comparison"] = self.comparison().into();
    }
    v
  }

  pub(super) fn result(&self, held: Held, bound: Option<&Bound>) -> &'static str {
    match self.failure(held, bound) {
      Failure::Never => "pass",
      Failure::Certain => "finding",
      Failure::Possible => "gap",
    }
  }

  // The endpoints of a band pass. A half-line can meet its interior
  // even when both the observed value and the far end pass.
  fn failure(&self, held: Held, bound: Option<&Bound>) -> Failure {
    let low = held.limit * self.scale;
    if let Some((high, _)) = held.upper {
      let high = high * self.scale;
      return match bound {
        Some(b) if b.direction == 1 && self.value < high => Failure::Possible,
        Some(b) if b.direction == -1 && self.value > low => Failure::Possible,
        None if self.value > low && self.value < high => Failure::Certain,
        _ => Failure::Never,
      };
    }
    let distance = (self.value - low) * f64::from(self.direction);
    let fails = distance > 0. || self.break_at && distance == 0.;
    if let Some(b) = bound
      && fails != (b.direction == i32::from(self.direction))
    {
      return Failure::Possible;
    }
    if fails { Failure::Certain } else { Failure::Never }
  }
}

impl Rule {
  // A pass can cover both ends of a link and several possible settings.
  // Keep actual pairs for bands, including when only one end changes.
  pub(super) fn passing(ends: &[End], key: &str, readings: &[Reading<'_>], bound: Option<&Bound>) -> Value {
    let mut values = Vec::new();
    for (slot, r) in readings.iter().enumerate() {
      let mut v = r.describe(true, true);
      if slot == 0
        && let Some(b) = bound
      {
        v["bound"] = if b.direction == 1 { "lower" } else { "upper" }.into();
      }
      let mut limits = Vec::new();
      for h in ends.iter().flat_map(|e| e.choices(slot)).flatten() {
        let mut limit = json!({"value":h.limit as i64});
        if let Some((high, _)) = h.upper {
          limit["upper"] = json!(high as i64);
        }
        if !limits.contains(&limit) {
          limits.push(limit);
        }
      }
      v["limits"] = limits.into();
      values.push(v);
    }
    json!({"key":key,"readings":values})
  }

  pub(super) fn verdict(&self, readings: &[Reading<'_>], bound: Option<&Bound>) -> Result<Option<Breach>, Gap> {
    let mut depends_on_bound = false;
    let mut possible = vec![false; readings.len()];
    let mut severity = Severity::Info;
    let mut unsure = None;
    let mut winner: Option<Breach> = None;
    for end in &self.ends {
      let mut failed = vec![false; end.can.len()];
      let mut partial = Vec::new();
      let mut candidate: Option<Breach> = None;
      for (slot, reading) in readings.iter().enumerate() {
        let mut certain = true;
        let mut loosest: Option<Held> = None;
        let direction = f64::from(reading.direction);
        let bound = bound.filter(|_| slot == 0);
        for (i, &choice) in end.choices(slot).iter().enumerate() {
          let Some(held) = choice else {
            certain = false;
            continue;
          };
          let failure = reading.failure(held, bound);
          if !matches!(failure, Failure::Never) {
            possible[slot] = true;
            severity = severity.max(held.severity);
          }
          if !matches!(failure, Failure::Certain) {
            if matches!(failure, Failure::Possible) {
              partial.push(i);
            }
            certain = false;
            continue;
          }
          failed[i] = true;
          if loosest.is_none_or(|other| (held.limit - other.limit) * direction > 0.) {
            loosest = Some(held);
          }
        }
        // Prefer an individually certain breach. Otherwise take the first
        // possible breach in declaration order. Never compare unlike units.
        if let Some(held) = loosest
          && candidate.as_ref().is_none_or(|previous| certain && !previous.certain)
        {
          candidate = Some(Breach {
            slot,
            held,
            certain,
            alternatives: Vec::new(),
          });
        }
      }
      // A certain breach of an additional limit settles that choice
      // even if the primary reading could still go either way.
      depends_on_bound |= partial.into_iter().any(|i| !failed[i]);
      let Some(mut candidate) = candidate else { continue };
      if !failed.iter().all(|&failure| failure) {
        if unsure.is_none() {
          unsure = end.decisive(&failed);
        }
        continue;
      }
      // Either end can make failure certain. The selectors of distinct ends
      // vary independently, so if both can pass there is a passing combination.
      candidate.held.severity = end.can.iter().flatten().map(|h| h.severity).max().unwrap_or_default();
      let prefer = |other: &Breach| {
        if candidate.certain != other.certain {
          candidate.certain
        } else if candidate.slot != other.slot {
          candidate.held.severity > other.held.severity
            || (candidate.held.severity == other.held.severity && candidate.slot < other.slot)
        } else {
          self.before(&candidate.held, &other.held, readings[candidate.slot].direction)
        }
      };
      if winner.as_ref().is_none_or(prefer) {
        winner = Some(candidate);
      }
    }
    if let Some(mut breach) = winner {
      breach.held.severity = severity;
      for (slot, reading) in readings.iter().enumerate() {
        if possible[slot] && slot != breach.slot {
          breach.alternatives.push(reading.name.to_owned());
        }
      }
      return Ok(Some(breach));
    }
    if depends_on_bound && let Some(bound) = bound {
      return Err(bound.gap.clone());
    }
    unsure.map_or(Ok(None), Err)
  }
}

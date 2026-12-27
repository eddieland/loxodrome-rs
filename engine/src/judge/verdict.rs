//! An unknown selector chooses one complete set of limits. Its choices
//! have the same order for every reading and include disabled settings.
use super::{End, Gap, Held, Rule, Severity};

pub(super) struct Reading<'a> {
  pub name: &'a str,
  pub unit: &'a str,
  pub direction: i8,
  pub default: f64,
  pub count: f64,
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

impl Rule {
  /// With fixed settings, failure is monotone in the primary reading.
  /// Compare both extremes of the interval with all the same selectors.
  pub(super) fn verdict(
    &self,
    readings: &mut [Reading<'_>],
    bound: Option<&crate::session::Bound>,
  ) -> Result<Option<Breach>, Gap> {
    let Some(bound) = bound else {
      return self.exact(readings);
    };
    let count = readings[0].count;
    let endpoint = self.exact(readings);
    readings[0].count = f64::from(bound.direction) * f64::INFINITY;
    let unbounded = self.exact(readings);
    readings[0].count = count;
    let (best, worst) = if bound.direction == i32::from(readings[0].direction) {
      (endpoint, unbounded)
    } else {
      (unbounded, endpoint)
    };
    match (best, worst) {
      (Ok(Some(mut breach)), Ok(Some(other))) => {
        // The best case proves the failure. The worst sees every
        // possible additional breach, including a more severe one.
        breach.held.severity = other.held.severity;
        let name = readings[breach.slot].name;
        breach.alternatives = readings
          .iter()
          .enumerate()
          .filter(|(i, r)| r.name != name && (*i == other.slot || other.alternatives.iter().any(|n| n == r.name)))
          .map(|(_, r)| r.name.to_owned())
          .collect();
        Ok(Some(breach))
      }
      (_, Ok(None)) => Ok(None),
      (Err(a), Err(b)) if a == b => Err(a),
      _ => Err(bound.gap.clone()),
    }
  }

  fn exact(&self, readings: &[Reading<'_>]) -> Result<Option<Breach>, Gap> {
    let mut possible = vec![false; readings.len()];
    let mut severity = Severity::Info;
    let mut unsure = None;
    let mut winner: Option<Breach> = None;
    for end in &self.ends {
      let mut failed = vec![false; end.can.len()];
      let mut candidate: Option<Breach> = None;
      for (slot, reading) in readings.iter().enumerate() {
        let mut certain = true;
        let mut loosest: Option<Held> = None;
        let direction = f64::from(reading.direction);
        for (failure, choice) in failed.iter_mut().zip(end.choices(slot)) {
          let Some(held) = choice.filter(|h| (reading.count - h.limit) * direction > 0.) else {
            certain = false;
            continue;
          };
          possible[slot] = true;
          *failure = true;
          severity = severity.max(held.severity);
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
    unsure.map_or(Ok(None), Err)
  }
}

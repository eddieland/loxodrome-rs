//! An unknown selector chooses one complete set of limits. Its choices
//! have the same order for every reading and include disabled settings.
use super::{End, Gap, Held, Rule, Severity};
use crate::session::Bound;

#[derive(Clone, Copy)]
pub(super) struct Reading<'a> {
  pub name: &'a str,
  pub unit: &'a str,
  pub direction: i8,
  pub break_at: bool,
  pub upper: Option<(&'a str, f64)>,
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

enum Failure {
  Never,
  Possible,
  Certain,
}

impl Reading<'_> {
  // The endpoints of a band pass. A half-line can meet its interior
  // even when both the observed value and the far end pass.
  fn failure(&self, held: Held, bound: Option<&Bound>) -> Failure {
    if let Some((high, _)) = held.upper {
      return match bound {
        Some(b) if b.direction == 1 && self.count < high => Failure::Possible,
        Some(b) if b.direction == -1 && self.count > held.limit => Failure::Possible,
        None if self.count > held.limit && self.count < high => Failure::Certain,
        _ => Failure::Never,
      };
    }
    let distance = (self.count - held.limit) * f64::from(self.direction);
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
  // A candidate below the certain minimum matters only if it can fail.
  // All later candidates pass once the first passing distance is reached.
  pub(super) fn decisive_lists(&self, bound: &Bound, reading: &Reading<'_>) -> Vec<String> {
    let matters = |&(distance, _): &(f64, crate::map::Thing)| {
      let count = crate::rows::whole(distance / self.unit.factor);
      let candidate = Reading { count, ..*reading };
      self
        .ends
        .iter()
        .flat_map(|e| e.choices(0))
        .flatten()
        .any(|&held| matches!(candidate.failure(held, None), Failure::Certain))
    };
    crate::session::with(|session| {
      let map = session.map().expect("a judgement has a map");
      bound
        .candidates
        .iter()
        .copied()
        .take_while(matters)
        .map(|(_, thing)| map.id(thing).to_owned())
        .collect()
    })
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

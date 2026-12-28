//! Optional reuse for a host reviewing settings and watched snapshots.
//! Save coordinates, never place handles. Look up exceptions again, including
//! for things previously switched off (which may need a first measurement).
use std::collections::HashMap;

use super::{Destination, Gap, Object, RULES, Rule, Thing, Value, session, with};

#[derive(Default)]
pub(super) struct Cache {
  pub(super) map: (i32, u64),
  pub(super) skipped: u64,
  // A pair can emit several readings. Keep passes and uncertain readings
  // too. Only comparison with the current settings can tell them apart.
  pub(super) readings: HashMap<(i32, i32), Job>,
}

#[derive(Default)]
pub(super) struct Job {
  // Empty dependencies never survive a map edit.
  #[cfg(not(target_arch = "wasm32"))]
  pub(super) inputs: Box<[Thing]>,
  pub(super) steps: u64,
  answers: Vec<Saved>,
}

#[derive(Clone)]
pub(super) enum Saved {
  Nothing,
  Unknown {
    gap: Gap,
    target: Option<Destination>,
    cause: Option<String>,
    named: Vec<Thing>,
  },
  Reading {
    bound: Option<session::Bound>,
    target: Option<Destination>,
    value: f64,
    at: Option<Value>,
    named: Vec<Thing>,
    numbers: Vec<(session::Slot, Option<f64>)>,
    shown: Object<String, Value>,
  },
}

pub(super) fn transfer(previous: i32, next: i32) -> i32 {
  RULES.with_borrow_mut(|all| {
    let Ok([before, after]) = all.get_disjoint_mut([previous as usize, next as usize]) else {
      return -1;
    };
    let (Some(before), Some(after)) = (before, after) else {
      return -1;
    };
    let Some(mut cache) = before.cache.take() else { return 0 };
    let same = before.source == after.source
      && before
        .settings
        .numbers
        .iter()
        .zip(&after.settings.numbers)
        .all(|(a, b)| a.stricter != 0 || a.value == b.value);
    if !same {
      cache.readings.clear();
    }
    cache.skipped = 0;
    after.cache = Some(cache);
    i32::from(same)
  })
}

impl Rule {
  pub(super) fn saving(&self) -> bool {
    self.cache.is_some() && self.reads.is_none() && !self.is_drawn() && with(|s| s.call.selection.is_none())
  }

  pub(super) fn save(&mut self, reading: Saved) {
    if self.saving()
      && let (Some(cache), Some(key)) = (&mut self.cache, self.now)
    {
      // Most jobs have exactly one answer. Vec::push would reserve four.
      cache
        .readings
        .entry(key)
        .or_insert_with(|| Job {
          answers: Vec::with_capacity(1),
          ..Job::default()
        })
        .answers
        .push(reading);
    }
  }

  pub(super) fn save_gap(&mut self, gap: &Gap) {
    if self.saving() {
      self.save(Saved::Unknown {
        gap: gap.clone(),
        target: None,
        cause: None,
        named: with(|s| s.named().to_vec()),
      });
    }
  }

  pub(super) fn replay(&mut self) -> bool {
    if !self.saving() {
      return false;
    }
    let (Some(cache), Some(key)) = (&mut self.cache, self.now) else {
      return false;
    };
    let map = with(|s| s.map_stamp());
    if cache.map != map {
      cache.readings.clear();
      cache.map = map;
    }
    let Some(job) = cache.readings.get(&key) else {
      return false;
    };
    cache.skipped = cache.skipped.saturating_add(job.steps);
    let readings = job.answers.clone();
    // An emitted target owns its names. Never append those names to the
    // judgement, where they would leak into the next candidate.
    let restore = |named: Vec<Thing>| {
      for thing in named {
        session::name(thing as i32);
      }
    };
    for reading in readings {
      match reading {
        Saved::Nothing => {}
        Saved::Unknown {
          gap,
          named,
          target,
          cause,
        } => {
          if let Some(target) = target {
            self.note_cause(key.0, gap, Some((&target, &named)), cause);
          } else {
            restore(named);
            self.note(key.0, gap, None);
          }
        }
        Saved::Reading {
          bound,
          target,
          value,
          at,
          named,
          numbers,
          shown,
        } => {
          self.shown = shown;
          with(|s| {
            s.call.numbers = numbers;
            s.call.bound = bound;
          });
          let emitted = if let Some(target) = &target {
            Some((target, named.as_slice()))
          } else {
            restore(named);
            None
          };
          if let Err(error) = self.compare(value, -1, Some(at), emitted) {
            self.wrong.get_or_insert(error);
            break;
          }
        }
      }
    }
    true
  }
}

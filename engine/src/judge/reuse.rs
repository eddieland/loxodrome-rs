//! Optional reuse for a host reviewing settings on an unchanged map.
//! Save coordinates, never place handles. Look up exceptions again, including
//! for things previously switched off (which may need a first measurement).
use std::collections::HashMap;

use super::{Gap, Object, RULES, Rule, Thing, Value, session, with};

#[derive(Default)]
pub(super) struct Cache {
  map: (i32, u64),
  readings: HashMap<(i32, i32), Saved>,
}

#[derive(Clone)]
pub(super) enum Saved {
  Nothing,
  Unknown(Gap),
  Reading {
    value: f64,
    at: Option<Value>,
    named: Vec<Thing>,
    numbers: Vec<(bool, Option<f64>)>,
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
    after.cache = Some(cache);
    i32::from(same)
  })
}

impl Rule {
  pub(super) fn saving(&self) -> bool {
    self.cache.is_some() && self.reads.is_none() && !self.is_drawn()
  }

  pub(super) fn save(&mut self, reading: Saved) {
    if self.saving()
      && let (Some(cache), Some(key)) = (&mut self.cache, self.now)
    {
      cache.readings.insert(key, reading);
    }
  }

  pub(super) fn save_gap(&mut self, gap: &Gap) {
    if self.saving() {
      self.save(Saved::Unknown(gap.clone()));
    }
  }

  pub(super) fn replay(&mut self) -> bool {
    if !self.saving() {
      return false;
    }
    let (Some(cache), Some(key)) = (&mut self.cache, self.now) else {
      return false;
    };
    let map = with(|s| (s.selected(), s.revision));
    if cache.map != map {
      cache.readings.clear();
      cache.map = map;
    }
    match cache.readings.get(&key).cloned() {
      None => return false,
      Some(Saved::Nothing) => {}
      Some(Saved::Unknown(gap)) => self.note(key.0, gap, None),
      Some(Saved::Reading {
        value,
        at,
        named,
        numbers,
        shown,
      }) => {
        self.shown = shown;
        for thing in named {
          session::name(thing as i32);
        }
        with(|s| s.numbers = numbers);
        if let Err(error) = self.compare(value, -1, Some(at), None) {
          self.wrong.get_or_insert(error);
        }
      }
    }
    true
  }
}

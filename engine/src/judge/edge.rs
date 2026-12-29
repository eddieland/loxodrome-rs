//! Observe the ordinary verdict. Never adjust the measurement or its limits.

use super::verdict::{Breach, Reading};
use super::{End, Gap, Rule, key_part};

pub(super) struct Check {
  key: String,
  name: String,
  result: Option<Result<(), String>>,
}

impl Check {
  pub(super) fn new(rule: &str, on: String, name: String) -> Self {
    Self {
      key: format!("{}/{on}", key_part(rule)),
      name,
      result: None,
    }
  }

  pub(super) fn observe(
    &mut self,
    key: &str,
    ends: &[End],
    readings: &[Reading<'_>],
    bound: bool,
    verdict: &Result<Option<Breach>, Gap>,
  ) {
    if key != self.key {
      return;
    }
    let check = || {
      if self.result.is_some() {
        return Err("the key occurs more than once".into());
      }
      let (slot, r) = readings
        .iter()
        .enumerate()
        .find(|(_, r)| r.exact && (r.name == self.name || r.upper.is_some_and(|(name, _)| name == self.name)))
        .ok_or("name an exact quantity limit")?;
      if bound && slot == 0 {
        return Err("a bound cannot show equality".into());
      }
      for held in ends.iter().flat_map(|end| end.choices(slot)) {
        let held = held.ok_or("the rule can be off")?;
        let limit = if r.name == self.name {
          held.limit
        } else {
          held.upper.ok_or("missing upper end")?.0
        };
        if r.value != limit * r.scale {
          return Err(format!("{} {} measured, {limit} expected", r.count(), r.unit));
        }
      }
      match verdict {
        Ok(None) if !r.break_at => Ok(()),
        Ok(Some(b)) if r.break_at && b.slot == slot && b.certain => Ok(()),
        _ => Err("expected a verdict on this limit alone".into()),
      }
    };
    self.result = Some(check());
  }
}

impl Rule {
  // Each order of judgement has to supply its own evidence.
  pub(crate) fn check_edge(&mut self) -> Result<(), String> {
    let Some(edge) = &mut self.edge else { return Ok(()) };
    edge
      .result
      .take()
      .unwrap_or_else(|| Err("no comparison".into()))
      .map_err(|why| format!("{} at {}: {why}", edge.key, edge.name))
  }
}

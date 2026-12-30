//! Non-numeric answers still depend on selectors, missing reads and pins.
//! Store an index into the rule's literals, never a map text handle.
use serde_json::json;

use super::{Gap, Rule, Target, Violation, answered, with};
use crate::session::Outcome;

/// Finish a direct decision. As for judge_measured, return 0 on a pass,
/// 1 for a finding, 2 for a gap or −1 on error.
pub fn judge_decided(number: i32, status: i32, reason: i32, place: i32) -> i32 {
  answered(number, |rule| {
    let value = rule.outcome(status, reason, place)?;
    if with(|s| !s.call.emitted.is_empty()) {
      return Err("after emit, finish with an empty return".into());
    }
    with(|s| s.call.finish_search());
    if rule.blocked() {
      return Ok(2);
    }
    rule.measured(value, place, None)
  })
  .unwrap_or(-1)
}

impl Rule {
  pub(crate) fn outcome(&self, status: i32, reason: i32, place: i32) -> Result<Outcome, String> {
    if self.section.format != 4 {
      return Err("a decision or explicit skip needs format 4".into());
    }
    if status != 5 && self.section.rule.limit.is_some() {
      return Err("a rule with limits must return a reading".into());
    }
    if status == 3 && reason == -1 && place == -1 {
      return Ok(Outcome::Pass);
    }
    if !matches!(status, 4 | 5) || place < -1 || status == 5 && place != -1 {
      return Err("invalid decision".into());
    }
    let index = reason as usize;
    let text = self.section.texts.get(index).ok_or("unknown reason in rule texts")?;
    if !loxodrome_digest::module::valid_reason(text) {
      return Err("give a nonempty reason of at most 512 UTF-8 bytes without control characters".into());
    }
    Ok(if status == 5 {
      Outcome::Skip(index)
    } else {
      Outcome::Fail(index)
    })
  }

  pub(super) fn decide(&self, outcome: Outcome) -> Result<Result<Option<Violation>, Gap>, String> {
    if !matches!(outcome, Outcome::Fail(_)) && !self.shown.is_empty() {
      return Err("a decision pass or skip cannot show places".into());
    }
    if matches!(outcome, Outcome::Skip(_))
      && with(|s| {
        s.call
          .numbers
          .iter()
          .any(|(slot, v)| *slot != crate::session::Slot::Input && v.is_some())
      })
    {
      return Err("a skip cannot have readings".into());
    }
    if let Outcome::Fail(index) = outcome {
      // One end that is certainly on suffices. Otherwise an unknown
      // selector can change the failure into a disabled check.
      if !self.ends.iter().any(|e| e.can.iter().all(Option::is_some)) {
        let gap = self
          .ends
          .iter()
          .find_map(|e| e.decisive(&e.can.iter().map(Option::is_some).collect::<Vec<_>>()))
          .ok_or("a decision while the rule is off")?;
        return Ok(Err(gap));
      }
      let severity = self
        .ends
        .iter()
        .flat_map(|e| e.can.iter().flatten())
        .map(|h| h.severity)
        .max()
        .ok_or("no enabled end")?;
      return Ok(Ok(Some(Violation::Decision(index, severity))));
    }
    Ok(Ok(None))
  }

  pub(super) fn record_skip(&mut self, first: i32, second: i32, emitted: Option<Target<'_>>, index: usize) {
    self.explain_decision(emitted, "skip", Some(index), None);
    if !self.is_drawn() && self.skipped.is_some() {
      let (key, subjects) = self.identity(first, second, emitted);
      if let Some(rows) = &mut self.skipped {
        rows
          .push(json!({"rule":self.section.rule.id,"key":key,"subjects":subjects,"reason":self.section.texts[index]}));
      }
    }
  }
}

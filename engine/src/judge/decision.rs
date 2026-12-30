//! Non-numeric answers still depend on selectors, missing reads and pins.
//! Store an index into the rule's literals, never a map text handle.
use serde_json::json;

use super::{Pin, Rule, Target, answered, id, with};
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
    if text.trim().is_empty() || text.len() > 512 || text.chars().any(char::is_control) {
      return Err("give a nonempty reason of at most 512 UTF-8 bytes without control characters".into());
    }
    Ok(if status == 5 {
      Outcome::Skip(index)
    } else {
      Outcome::Fail(index)
    })
  }

  pub(super) fn resolve(
    &mut self,
    outcome: Outcome,
    place: i32,
    saved: Option<Pin>,
    emitted: Option<Target<'_>>,
  ) -> Result<i32, String> {
    if let Outcome::Reading(value) = outcome {
      return self.compare(value, place, saved, emitted);
    }
    let (first, second) = self.now.ok_or("a decision without a judgement")?;
    if !matches!(outcome, Outcome::Fail(_)) && !self.shown.is_empty() {
      return Err("a decision pass or skip cannot show places".into());
    }
    if with(|s| s.call.bound.is_some()) {
      return Err("only readings can have bounds".into());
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
        self.note(first, gap, emitted);
        return Ok(2);
      }
      let severity = self
        .ends
        .iter()
        .flat_map(|e| e.can.iter().flatten())
        .map(|h| h.severity)
        .max()
        .ok_or("no enabled end")?;
      let pin = saved.unwrap_or_else(|| self.pin_evidence(first, second, emitted, place));
      if pin.at.is_none() {
        if self.section.requires_optional_drawings
          && place < 0
          && let Some(name) = with(|s| {
            let map = s.map()?;
            let p = &map.schema.properties[map.drawing_property(first as u32)?];
            (!p.required).then(|| p.name.clone())
          })
        {
          self.record_gap(first, ("missing_value".into(), name), emitted, None, Some(pin));
          return Ok(2);
        }
        return Err(format!("{} has no place, so say where the finding points", id(first)));
      }
      let (key, subjects) = self.identity(first, second, emitted);
      self.explain_decision(emitted, "finding", Some(index), Some((&pin, place >= 0)));
      let rule = &self.section.rule;
      let mut finding = json!({"key":key,"rule":rule.id,"version":rule.version,"subjects":subjects,
        "at":null,"reason":self.section.texts[index],"severity":severity.name(),"shown":std::mem::take(&mut self.shown)});
      pin.attach(&mut finding);
      self.findings.push(finding);
      return Ok(1);
    }
    let (shared, local) = with(|s| (s.call.unlocated, s.call.local_search));
    if let Some(missing) = shared.or(local) {
      self.note(
        first,
        ("missing_value".into(), id(missing as i32)),
        if shared.is_some() { None } else { emitted },
      );
      return Ok(2);
    }
    if let Outcome::Skip(index) = outcome {
      self.explain_decision(emitted, "skip", Some(index), None);
      if !self.is_drawn() && self.skipped.is_some() {
        let (key, subjects) = self.identity(first, second, emitted);
        if let Some(rows) = &mut self.skipped {
          rows.push(
            json!({"rule":self.section.rule.id,"key":key,"subjects":subjects,"reason":self.section.texts[index]}),
          );
        }
      }
      return Ok(0);
    }
    self.explain_decision(emitted, "pass", None, None);
    if !self.is_drawn()
      && let Some(keys) = &mut self.passed
    {
      keys.push(with(|s| Self::key(s, &self.section.rule.id, first, second, emitted)).into());
    }
    Ok(0)
  }
}

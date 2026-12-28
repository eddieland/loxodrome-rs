//! Compare the same occurrence twice, before a passing reading or a repeated
//! key loses its identity. Keep only decisions that differ.
use serde_json::{Value, json};

use super::verdict::{Breach, Reading, number};
use super::{Gap, Held, Rule, Target, id, on};
use crate::session::Bound;

type Verdict = Result<Option<Breach>, Gap>;

#[derive(Default)]
pub(super) struct Preview {
  limits: Vec<Value>,
  compared: usize,
  passes: usize,
  changes: Vec<Value>,
  unavailable: Option<String>,
}

/// Start a whole-map preview after checking the examples. The next
/// [super::judge_said] drains it, discarding it on error. Do not batch.
///
/// # Errors
/// The rule is closed or its limits cannot be read.
pub fn start(number: i32) -> Result<(), String> {
  on(number, |rule| {
    let readings = Rule::readings(&rule.section.rule, &rule.unit, &rule.settings, None, false)?;
    let limits = readings
      .iter()
      .map(|r| {
        let mut limit = r.describe(false, true);
        limit["value"] = json!(r.default as i64);
        if let Some((name, high)) = r.upper {
          limit["upper"] = json!({"name":name,"value":high as i64});
        }
        if r.comparison() == "rounded" {
          limit["changed"] = json!(0);
        }
        limit
      })
      .collect();
    rule.preview = Some(Box::new(Preview {
      limits,
      ..Preview::default()
    }));
    Ok(())
  })
}

impl Preview {
  pub(super) fn report(mut self, id: &str, said: &Value) -> Value {
    if let Some(why) = self.unavailable {
      return json!({"rule":id,"unavailable":why});
    }
    if self.compared == 0 {
      for limit in &mut self.limits {
        if limit["comparison"] == "rounded" {
          limit["changed"] = Value::Null;
        }
      }
    }
    self.changes.sort_by(|a, b| a["key"].as_str().cmp(&b["key"].as_str()));
    let mut report = json!({"rule":id,"compared":self.compared,"passes":self.passes,
      "findings":said["findings"].as_array().map_or(0,Vec::len),"gaps":said["gaps"].as_array().map_or(0,Vec::len),
      "not_in_data":said["not_in_data"]});
    report["limits"] = self.limits.into();
    report["changes"] = self.changes.into();
    report
  }

  #[allow(clippy::too_many_arguments)]
  pub(super) fn observe(
    &mut self,
    rule: &Rule,
    value: f64,
    readings: &[Reading<'_>],
    bound: Option<&Bound>,
    before: &Verdict,
    emitted: Option<Target<'_>>,
    has_place: impl FnOnce() -> bool,
  ) {
    self.compared += 1;
    self.passes += usize::from(matches!(before, Ok(None)));
    if self.unavailable.is_some() || !readings.iter().any(|r| r.comparison() == "rounded") {
      return;
    }
    let full = match Rule::readings(&rule.section.rule, &rule.unit, &rule.settings, Some(value), true) {
      Ok(full) => full,
      Err(why) => {
        self.unavailable = Some(why);
        return;
      }
    };
    let exact = rule.verdict(&full, bound);
    if *before == exact {
      return;
    }
    let (first, second) = rule.now.unwrap();
    let (key, subjects) = rule.identity(first, second, emitted);
    if matches!(exact, Ok(Some(_))) && !matches!(before, Ok(Some(_))) && !has_place() {
      self.unavailable = Some(format!("{key} would need a place for its finding"));
      return;
    }

    // A selector can have several possible values. Preserve the actual
    // pairs, including different exceptions on the two ends of a band.
    let mut limits = Vec::new();
    for (slot, (old, new)) in readings.iter().zip(&full).enumerate() {
      if old.comparison() != "rounded" {
        continue;
      }
      let bound = bound.filter(|_| slot == 0);
      let start = limits.len();
      for (end, choices) in rule.ends.iter().enumerate() {
        for &held in choices.choices(slot).iter().flatten() {
          let (a, b) = (old.result(held, bound), new.result(held, bound));
          if a == b {
            continue;
          }
          let mut limit = threshold(rule, new, held);
          limit["end"] = id([first, second][end]).into();
          limit["measured"] = number(new.count());
          limit["rounded"] = number(old.count());
          limit["before"] = a.into();
          limit["exact"] = b.into();
          if let Some(b) = bound {
            limit["bound"] = if b.direction == 1 { "lower" } else { "upper" }.into();
          }
          if !limits[start..].contains(&limit) {
            limits.push(limit);
          }
        }
      }
      if limits.len() > start {
        let count = &mut self.limits[slot]["changed"];
        *count = json!(count.as_u64().unwrap() + 1);
      }
    }
    self.changes.push(
      json!({"key":key,"subjects":subjects,"occurrence":self.compared,"limits":limits,
      "before":describe(rule,readings,before),"exact":describe(rule,&full,&exact)}),
    );
  }
}

fn threshold(rule: &Rule, reading: &Reading<'_>, held: Held) -> Value {
  let source = |by: Option<usize>| by.map_or_else(|| json!({}), |i| json!(rule.settings.exceptions[i].place));
  let mut limit = reading.describe(false, false);
  limit["value"] = json!(held.limit as i64);
  limit["where"] = source(held.by);
  if let (Some((name, _)), Some((high, by))) = (reading.upper, held.upper) {
    limit["upper"] = json!({"name":name,"value":high as i64,"where":source(by)});
  }
  limit
}

fn describe(rule: &Rule, readings: &[Reading<'_>], verdict: &Verdict) -> Value {
  match verdict {
    Ok(None) => json!({"status":"pass"}),
    Err((reason, about)) => json!({"status":"gap","reason":reason,"about":about}),
    Ok(Some(b)) => json!({"status":"finding","limit":threshold(rule,&readings[b.slot],b.held),
      "severity":b.held.severity.name(),"certain":b.certain,"alternatives":b.alternatives}),
  }
}

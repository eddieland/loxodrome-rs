//! Evidence private to a single, freshly opened rule. The ordinary report
//! remains authoritative, in particular when an entire call is discarded.
mod distance;
mod origin;
mod reads;

use std::cell::RefCell;

use serde_json::{Value, json};

use super::verdict::{Breach, Reading};
use super::{Answer, Gap, Rule, Target, id, on, pin};
use crate::session::Bound;

#[derive(Default)]
pub(super) struct Trace {
  key: String,
  sources: origin::Sources,
  active: bool,
  ends: RefCell<Vec<Value>>,
  reads: reads::Reads,
  pub(super) answers: Vec<Value>,
  pub(super) pending: Option<Value>,
  fallback: Value,
  missing: RefCell<Option<Value>>,
}

/// Start observing one key. Files contain the TOML actually used in this run.
///
/// # Errors
/// The rule is closed or a source cannot be read.
pub fn start(number: i32, key: &str, files: &Value) -> Result<(), String> {
  on(number, |rule| {
    let sources = origin::Sources::new(rule, files)?;
    rule.trace = Some(Box::new(Trace {
      key: key.to_owned(),
      sources,
      ..Trace::default()
    }));
    Ok(())
  })
}

/// Only ask for source positions on the requested call.
pub fn active(number: i32) -> bool {
  on(number, |r| Ok(r.focus().is_some())).unwrap_or(false)
}

/// A word observed by the native host, before transient handles expire.
pub fn word(number: i32, name: &str, args: &[f64], result: f64, source: Value) {
  let _ = on(number, |r| {
    if let Some(trace) = r.trace.as_mut().filter(|t| t.active) {
      trace
        .reads
        .word(name, args, result, source, (&r.settings, &r.unit), &trace.sources);
    }
    Ok(())
  });
}

/// As [word], also returning the semantic event in call order. Record the
/// full key before the host releases any temporary station or partner.
pub fn recorded_word(number: i32, name: &str, args: &[f64], result: f64, source: Value) -> Option<Value> {
  on(number, |r| {
    let Some(trace) = r.trace.as_mut().filter(|t| t.active) else {
      return Ok(None);
    };
    let next = trace.reads.events.len();
    trace.reads.word(
      name,
      args,
      result,
      source.clone(),
      (&r.settings, &r.unit),
      &trace.sources,
    );
    if let Some(mut event) = trace.reads.events.get(next).cloned() {
      event["kind"] = "read".into();
      return Ok(Some(event));
    }
    if name == "emit_begin"
      && let Some(&other) = args.first()
    {
      return Ok(Some(
        json!({"kind":"read","op":name,"id":id(other as i32),"code":source}),
      ));
    }
    if matches!(name, "emit" | "emit_gap")
      && result == 0.
      && let Some((first, second)) = r.now
    {
      return Ok(crate::session::with(|s| {
        let e = s.call.emitted.last()?;
        let key = Rule::key(s, &r.section.rule.id, first, second, Some((&e.target, &e.named)));
        let mut event = json!({"kind":"exit","op":name,"key":key,"code":source});
        if name == "emit" {
          event["value"] = json!(e.value / r.unit.factor);
          event["unit"] = json!(r.unit.name);
        }
        Some(event)
      }));
    }
    Ok(None)
  })
  .ok()
  .flatten()
}

/// The guest's exit, before the engine rounds the primary reading. The
/// memory word at byte 16 is an integer for counts and a double otherwise.
pub fn recorded_exit(number: i32, code: Option<i32>, memory: &[u8]) -> Option<Value> {
  on(number, |r| {
    let Some((first, second)) = r.now else { return Ok(None) };
    let key = crate::session::with(|s| Rule::key(s, &r.section.rule.id, first, second, None));
    // A blocked read unwinds the guest without a return code. The host
    // discards the pending emissions and records a gap on the base key.
    let blocked = crate::session::read_status() == 1;
    let op = match code {
      _ if blocked => "gap",
      Some(0) => "measured",
      Some(1) => "nothing",
      Some(2) => "gap",
      _ => "stop",
    };
    let mut event = json!({"kind":"exit","op":op,"key":key});
    if blocked {
      if let Some(trace) = r.focus() {
        event["code"] = trace.reads.formed.clone();
      }
    } else if code == Some(0) {
      let bytes = memory
        .get(16..24)
        .ok_or("missing reading")?
        .try_into()
        .map_err(|_| "missing reading")?;
      event["value"] = if r.unit.of.is_empty() {
        json!(i64::from_le_bytes(bytes))
      } else {
        json!(f64::from_le_bytes(bytes) / r.unit.factor)
      };
      event["unit"] = json!(r.unit.name);
    }
    Ok(Some(event))
  })
  .ok()
  .flatten()
}

/// Where the returned measurement was constructed in a build with lines.
pub fn formed(number: i32, source: Value) {
  let _ = on(number, |r| {
    if let Some(trace) = r.trace.as_mut().filter(|t| t.active) {
      trace.reads.formed = source;
    }
    Ok(())
  });
}

/// Take the evidence only after successful completion. Include source gaps
/// made before a module was called and preserve repeated occurrences.
///
/// # Errors
/// The rule was closed or observation was never started.
pub fn finish(number: i32, report: &Value) -> Result<Vec<Value>, String> {
  on(number, |r| {
    let trace = r.trace.take().ok_or("no observation")?;
    let mut answers = trace.answers;
    let mut gaps = report["gaps"]
      .as_array()
      .into_iter()
      .flatten()
      .filter(|g| g["key"] == trace.key);
    let mut findings = report["findings"]
      .as_array()
      .into_iter()
      .flatten()
      .filter(|g| g["key"] == trace.key);
    for a in &mut answers {
      if a["status"] == "finding" {
        a["finding"] = findings.next().cloned().unwrap_or_default();
      } else if a["status"] == "gap" && a["gap"].is_null() {
        a["gap"] = gaps.next().cloned().unwrap_or_default();
      }
    }
    for gap in gaps {
      answers.push(json!({"status":"gap","subjects":gap["subjects"],"gap":gap}));
    }
    if answers.is_empty() && !trace.fallback.is_null() {
      answers.push(trace.fallback);
    }
    Ok(answers)
  })
}

impl Trace {
  pub(super) fn turn(&mut self, base: &str) {
    self.active = base == self.key.split('@').next().unwrap_or_default();
    self.ends.get_mut().clear();
    self.reads = reads::Reads::default();
    self.missing.get_mut().take();
  }

  pub(super) fn missing(&self, subject: i32, name: &str) {
    self.missing.replace(Some(json!({"id":id(subject),"property":name})));
  }

  pub(super) fn parent(&self, thing: i32, name: &str, count: i32, parent: i32) {
    self
      .reads
      .selectors
      .borrow_mut()
      .push(json!({"op":"parent","id":id(thing),"property":name,
      "known":count>=0,"value":(parent>=0).then(||id(parent))}));
  }

  pub(super) fn selector(&self, thing: i32, name: &str, values: &[Option<Answer>], gap: Option<&Gap>, flag: bool) {
    let value = answers(values, flag);
    let read = json!({"op":"selector","id":id(thing),"property":name,"values":value,"known":gap.is_none()});
    self.reads.selectors.borrow_mut().push(read);
  }

  pub(super) fn end(&self, rule: &Rule, thing: i32, places: &[Vec<Vec<Option<Answer>>>]) {
    let settings = &rule.settings;
    let cases = places
      .iter()
      .map(|p| {
        let mut when = json!({});
        for (name, values) in settings.limits_by.iter().zip(p) {
          let kind = crate::session::with(|s| s.map().unwrap().kind(thing as u32));
          let flag = rule.schema.of(kind).any(|v| v.name == *name && v.holds == "bool");
          when[name] = answers(values, flag);
        }
        let mut case = json!({"when":when});
        for i in settings.matching(p) {
          if let Some(off) = settings.exceptions[i].off {
            case["switch"] = self.limit(rule, "off", Some(i), json!(off));
          }
        }
        case
      })
      .collect::<Vec<_>>();
    self.ends.borrow_mut().push(json!({"id":id(thing),"cases":cases}));
  }

  fn limit(&self, rule: &Rule, name: &str, by: Option<usize>, value: Value) -> Value {
    let mut out = json!({"name":name,"value":value,"source":self.sources.at(name,by)});
    if let Some(i) = by {
      out["exception"] = json!(i + 1);
      let mut selectors = json!({});
      for (key, answer) in &rule.settings.exceptions[i].place {
        let flag = rule
          .schema
          .properties
          .iter()
          .any(|p| p.name == *key && p.holds == "bool");
        selectors[key] = typed(answer, flag);
      }
      out["where"] = selectors;
    }
    out
  }
}

fn typed(value: &Answer, flag: bool) -> Value {
  match value {
    Answer::Text(text) if flag => json!(text == "true"),
    _ => json!(value),
  }
}
fn answers(values: &[Option<Answer>], flag: bool) -> Value {
  values.iter().flatten().map(|v| typed(v, flag)).collect()
}

impl Rule {
  pub(super) fn focus(&self) -> Option<&Trace> {
    self.trace.as_deref().filter(|t| t.active)
  }

  pub(super) fn explain_absence(&mut self, off: bool) {
    let Some(trace) = self.focus() else { return };
    let Some((first, second)) = self.now else { return };
    let (_, subjects) = self.identity(first, second, None);
    let status = if off { "off" } else { "no_comparison" };
    let mut note = json!({"status":status,"subjects":subjects,"ends":trace.ends.borrow().clone()});
    trace.reads.attach(&mut note, None);
    self.trace.as_mut().unwrap().fallback = note;
  }

  pub(super) fn explain_empty(&mut self) {
    if let Some(t) = self.trace.as_mut()
      && !t.key.contains('@')
      && !t.fallback.is_null()
    {
      t.reads.attach(&mut t.fallback, None);
    }
  }

  pub(super) fn explain_gap(&mut self, emitted: Option<Target<'_>>, gap: Option<Value>) {
    if let Some(trace) = &mut self.trace
      && let Some(mut evidence) = trace.pending.take()
    {
      evidence["gap"] = gap.unwrap_or_default();
      trace.answers.push(evidence);
      return;
    }
    let Some(trace) = self.focus() else { return };
    let Some((first, second)) = self.now else { return };
    let (key, subjects) = self.identity(first, second, emitted);
    let missing = trace.missing.take();
    if key != trace.key {
      return;
    }
    let mut note = json!({"status":"gap","subjects":subjects,"gap":gap});
    if let Some(missing) = missing {
      note["missing"] = missing;
    }
    if let Ok(readings) = Self::readings(&self.section.rule, &self.unit, &self.settings, None) {
      self.describe(trace, &mut note, &readings, None, false);
    }
    trace.reads.attach(&mut note, emitted);
    self.trace.as_mut().unwrap().answers.push(note);
  }

  pub(super) fn explain_comparison(
    &self,
    readings: &[Reading<'_>],
    bound: Option<&Bound>,
    verdict: &Result<Option<Breach>, Gap>,
    place: i32,
    emitted: Option<Target<'_>>,
  ) -> Option<Value> {
    let trace = self.focus()?;
    let (first, second) = self.now?;
    let (key, subjects) = self.identity(first, second, emitted);
    if key != trace.key {
      return None;
    }
    let status = match verdict {
      Ok(Some(_)) => "finding",
      Ok(None) => "pass",
      Err(_) => "gap",
    };
    let mut note =
      json!({"status":status,"subjects":subjects,"at":pin(first,place),"explicit":place>=0,"shown":self.shown});
    if let Some(b) = bound {
      note["bound"] = json!({"direction":if b.direction==1 {"lower"} else {"upper"},"reason":b.gap.0,"about":b.gap.1});
    }
    self.describe(trace, &mut note, readings, bound, true);
    if let Ok(breach) = verdict {
      self.changes(&mut note, readings, bound, breach.is_some());
    }
    trace.reads.attach(&mut note, emitted);
    Some(note)
  }

  fn describe(&self, trace: &Trace, note: &mut Value, readings: &[Reading<'_>], bound: Option<&Bound>, measured: bool) {
    let mut ends = trace.ends.borrow().clone();
    let mut values = Vec::new();
    let show_mode = readings.iter().any(|r| r.exact);
    for (slot, r) in readings.iter().enumerate() {
      values.push(r.describe(measured, show_mode));
      for (end, output) in self.ends.iter().zip(&mut ends) {
        for (held, case) in end.choices(slot).iter().zip(output["cases"].as_array_mut().unwrap()) {
          let Some(held) = held else {
            case["off"] = true.into();
            continue;
          };
          let mut limit = trace.limit(self, r.name, held.by, json!(held.limit as i64));
          if let (Some((high, by)), Some((name, _))) = (held.upper, r.upper) {
            limit["upper"] = trace.limit(self, name, by, json!(high as i64));
          }
          if measured {
            limit["result"] = r.result(*held, bound.filter(|_| slot == 0)).into();
          }
          if slot == 0 {
            case["limits"] = json!([]);
          }
          case["limits"].as_array_mut().unwrap().push(limit);
        }
      }
    }
    note["readings"] = values.into();
    note["ends"] = ends.into();
  }

  // Try each edge and the next reading on either side. For an open
  // boundary, name a possible target, never promise a smallest map edit.
  fn changes(&self, note: &mut Value, readings: &[Reading<'_>], bound: Option<&Bound>, failed: bool) {
    let mut trial = readings.to_vec();
    let mut joint = readings.to_vec();
    let mut together = Vec::new();
    let mut out = Vec::new();
    for (slot, r) in readings.iter().enumerate() {
      let mut candidates = Vec::new();
      for h in self.ends.iter().flat_map(|e| e.choices(slot)).flatten() {
        for edge in std::iter::once(h.limit).chain(h.upper.map(|u| u.0)) {
          let at = edge * r.scale;
          // A band can have adjacent whole ends. Stay inside even when
          // the setting uses the smallest unit.
          let step = if r.exact { (r.scale / 2.).min(1.) } else { 1. };
          candidates.extend([at - step, at, at + step]);
        }
      }
      let now = r.value;
      candidates.sort_by(|a, b| (a - now).abs().total_cmp(&(b - now).abs()).then_with(|| a.total_cmp(b)));
      candidates.dedup();
      let mut directions = [false; 2];
      let passes = |reading: &Reading<'_>| {
        self
          .ends
          .iter()
          .flat_map(|e| e.choices(slot))
          .flatten()
          .all(|&h| reading.result(h, None) == "pass")
      };
      let mut fixed = passes(r);
      for to in candidates {
        if to == now || directions[usize::from(to > now)] {
          continue;
        }
        trial[slot].value = to;
        let change = || {
          let mut out = json!({"name":r.name,"to":super::verdict::number(trial[slot].count()),
            "delta":super::verdict::number((to-now)/r.scale),"unit":r.unit});
          if r.exact {
            out["comparison"] = "exact".into();
          }
          out
        };
        if failed && !fixed && passes(&trial[slot]) {
          joint[slot].value = to;
          together.push(change());
          fixed = true;
        }
        if self.verdict(&trial, bound).is_ok_and(|b| b.is_some() != failed) {
          out.push(change());
          directions[usize::from(to > now)] = true;
          if r.upper.is_none() {
            break;
          }
        }
      }
      trial[slot].value = r.value;
    }
    if failed && out.is_empty() && !together.is_empty() && matches!(self.verdict(&joint, None), Ok(None)) {
      note["together"] = together.into();
    }
    note["changes"] = out.into();
  }
}

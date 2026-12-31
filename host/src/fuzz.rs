//! Run unmodified rule modules on generated maps. Keep map handles and
//! worker receipts inside the host. Only ordinary report data crosses out.

use std::collections::BTreeMap;

use loxodrome_engine::fuzz::Generator;
use loxodrome_engine::schema::Schema;
use loxodrome_engine::{example, judge, pieces, rows, session};
use serde_json::{Value, json};

use crate::pieces::Pieces;
use crate::{Rule, open_map, says};

struct Subject {
  section: Value,
  workers: Pieces,
}

/// A pair shares its generator, never its guest memory.
pub struct Fuzzer {
  layout: String,
  generator: Generator,
  subjects: Vec<Subject>,
}

impl Fuzzer {
  /// Open the rule and optionally its reference, with the schema's
  /// measurements.
  ///
  /// # Errors
  /// Refuses incompatible modules or different rule ids.
  pub fn new(
    layout: &str,
    rules: &[Vec<u8>],
    measures: &[Vec<u8>],
    times: &BTreeMap<String, u32>,
  ) -> Result<Self, String> {
    let mut subjects = Vec::new();
    for module in rules {
      let mut section: Value = serde_json::from_str(&says(module)?).map_err(|e| format!("{e}"))?;
      // Native rules can leave out the compiler's word list. Use the
      // imports checked by the loader for every source language.
      section["reads"] = json!(loxodrome_digest::module::imports(module, "core").ok_or("cannot read imports")?);
      if let Some(bytes) = loxodrome_digest::module::section(module, "lox.literals") {
        let sites: Vec<Value> = serde_json::from_slice(bytes).map_err(|e| format!("lox.literals: {e}"))?;
        section["literals"] = Value::Array(sites);
      } else if let Some(bytes) = loxodrome_digest::module::section(module, "lox.targets") {
        let targets: Vec<Value> = serde_json::from_slice(bytes).map_err(|e| format!("lox.targets: {e}"))?;
        section["targets"] = Value::Array(targets);
      }
      let needs = section["measures"].as_object().is_some_and(|m| !m.is_empty());
      let modules: Vec<_> = std::iter::once(module)
        .chain(measures.iter().filter(|_| needs))
        .map(Vec::as_slice)
        .collect();
      let mut workers = Pieces::load(layout, &modules, "", &BTreeMap::new(), times, false)?;
      workers.record_passes(true);
      workers.record_skips(true);
      subjects.push(Subject { section, workers });
    }
    let specs: Vec<_> = subjects.iter().map(|s| (&s.section, &s.workers.inputs()[0])).collect();
    if specs.len() == 2 && specs[0].1.id != specs[1].1.id {
      return Err(format!("different rule ids {} and {}", specs[0].1.id, specs[1].1.id));
    }
    let generator = Generator::new(Schema::read(layout)?, &specs)?;
    Ok(Self {
      layout: layout.to_owned(),
      generator,
      subjects,
    })
  }

  /// The declarations, including each version's literal selectors.
  pub fn sections(&self) -> Value {
    self
      .subjects
      .iter()
      .map(|s| {
        let mut section = s.section.clone();
        section["exception_cases"] = json!(self.generator.exception_cases());
        for key in ["literals", "targets"] {
          for site in section.get_mut(key).and_then(Value::as_array_mut).into_iter().flatten() {
            if let Some(first) = self.generator.first_case(site) {
              site["first"] = first.into();
            }
          }
        }
        section
      })
      .collect()
  }

  /// Does the installed example suite accept this version?
  ///
  /// # Errors
  /// Reports a stopped rule or examples that cannot be run.
  pub fn examples_pass(&mut self) -> Result<bool, String> {
    let rule = &mut self.subjects[0].workers.rules[0];
    rule
      .check_drawings(example::drawings(rule.number, false)?, |_| {})
      .map(|problems| problems.is_empty())
  }

  /// A replayable JSON map, with a deliberately invalid row if requested.
  pub fn map(&self, seed: u64, index: u32, faulty: bool) -> Value {
    self.generator.map(seed, index, faulty)
  }

  /// Use `whole` for the subject, `against` for the reference, `edit` to
  /// apply an update with retained readings and `pieces` for a partitioned
  /// run. Cuts are longitude then latitude in nanodegrees.
  /// One side of a comparison. Repeat on the same instance to detect retained
  /// state. For an edit, warm the real reading cache on the original first.
  ///
  /// # Errors
  /// Refuses malformed maps, failed plans and unknown modes. A guest stop is
  /// data.
  pub fn run(&mut self, data: &str, mode: &str, edit: &str, cuts: &pieces::Cuts) -> Result<Value, String> {
    let subject = self
      .subjects
      .get_mut(usize::from(mode == "against"))
      .ok_or("no reference rule")?;
    if mode == "pieces" {
      return subject.pieces(data, cuts);
    }
    let previous = session::selected();
    let map = open_map(&self.layout, data)?;
    let rule = &mut subject.workers.rules[0];
    pieces::checking();
    judge::judge_reads(rule.number, 0);
    rule.remember(mode == "edit");
    let watch = mode == "whole"
      && subject.section["reads"]
        .as_array()
        .is_some_and(|words| words.iter().any(|w| w == "precedes"));
    if watch {
      session::with(session::Session::watch_pairs);
    }
    let mut result = whole(rule, mode, edit);
    if watch {
      let pairs = session::with(session::Session::compared_pairs);
      if let Ok(report) = &mut result {
        report["pairs"] = json!(pairs);
      }
    }
    rule.remember(false);
    session::drop_map(map);
    session::select(previous);
    result
  }
}

fn whole(rule: &mut Rule, mode: &str, edit: &str) -> Result<Value, String> {
  let mut said = if mode == "selected" {
    let id: String = serde_json::from_str(edit).map_err(|e| e.to_string())?;
    rule.selected(&id)
  } else {
    rule.all_recording(crate::Recording {
      passes: true,
      skips: true,
    })
  };
  if said.is_ok() {
    match mode {
      "repeat" => said = rule.everything(true).and_then(|()| judge::judge_said(rule.number)),
      "edit" => {
        session::with(|s| rows::edit(s.map_mut().ok_or("no open map")?, edit))?;
        said = rule.all_recording(crate::Recording {
          passes: true,
          skips: true,
        });
      }
      "whole" | "against" | "selected" => {}
      _ => return Err(format!("unknown check {mode}")),
    }
  }
  let mut out = said.unwrap_or_else(|why| json!({"stopped":why}));
  if out["skipped"].as_array().is_some_and(Vec::is_empty) {
    out.as_object_mut().unwrap().remove("skipped");
  }
  out["invalid"] = json!(session::validation("")?.findings);
  out["exceptions"] = json!(judge::met_exceptions(rule.number)?);
  out["calls"] = rule.asked().judged.into();
  Ok(out)
}

impl Subject {
  fn pieces(&mut self, data: &str, cuts: &pieces::Cuts) -> Result<Value, String> {
    pieces::checking();
    let cut = self.workers.cut(data, cuts, usize::MAX)?;
    let count = cut.plan.pieces.len();
    let mut receipts = Vec::new();
    for (manifest, rows) in cut.plan.pieces.iter().zip(&cut.rows).rev() {
      receipts.push(self.workers.work(manifest, rows)?);
    }
    let joined = self.workers.join(&cut.plan, receipts)?;
    let spec = &self.workers.inputs()[0];
    let mut report = joined.report;
    if spec.trial {
      report = report["tried"].take();
    }
    if let Some(why) = report["stopped"][0]["why"].as_str() {
      return Ok(json!({"stopped":why}));
    }
    // A validated complete snapshot should have no holes. Preserve their
    // reasons even if the whole-map rule short-circuited before that read.
    let holes: Vec<_> = joined
      .jobs
      .iter()
      .filter(|j| j.said.is_none() && j.status != pieces::Status::Passed)
      .map(|j| &j.reason)
      .collect();
    let mut out = json!({
      "pieces":count, "holes":holes, "not_in_data":report["not_in_data"], "passed":report["passed"]
    });
    for name in ["findings", "gaps", "skipped"] {
      out[name] = report[name]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|v| v["rule"] == spec.id)
        .cloned()
        .collect();
    }
    if out["skipped"].as_array().is_some_and(Vec::is_empty) {
      out.as_object_mut().unwrap().remove("skipped");
    }
    Ok(out)
  }
}

impl Rule {
  // Like Judge.some, keep the complete map available to the search.
  fn selected(&mut self, id: &str) -> Result<Value, String> {
    let (thing, kind) = session::with(|s| {
      let map = s.map()?;
      let thing = map.ids.find(id)?;
      Some((thing, map.kind(thing)))
    })
    .ok_or("unknown selection")?;
    // Match Judge.some. Rejected rows still go to judge_begin for their gap.
    let eligible = kind == loxodrome_engine::map::NOT_HERE || self.first_kinds().contains(&kind);
    let selection: Vec<_> = eligible.then_some(thing).into_iter().collect();
    judge::judge_passes(self.number, 1);
    judge::judge_skips(self.number, 1);
    self.start()?;
    session::with(|s| s.enter(self.number, Some(selection.clone())))?;
    let done = self.on_things(selection);
    judge::judge_leave(self.number);
    let said = judge::judge_said(self.number);
    done.and(said)
  }

  /// Read probes on each drawing before the next one resets the instance.
  ///
  /// # Errors
  /// Reports a stopped rule or an example that cannot be drawn.
  pub fn probe_examples(&mut self, observe: impl FnMut(&mut Self)) -> Result<(), String> {
    self
      .check_drawings(example::drawings(self.number, false)?, observe)
      .map(|_| ())
  }

  /// Read a probe from an instrumented copy after it has judged a map.
  pub fn probe(&mut self, name: &str) -> Option<i32> {
    self.running.probe(name)
  }
}

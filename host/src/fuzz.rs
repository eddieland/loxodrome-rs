//! Run unmodified rule modules on generated maps. Keep map handles and
//! worker receipts inside the host. Only ordinary report data crosses out.

use std::collections::BTreeMap;

use loxodrome_engine::fuzz::Generator;
use loxodrome_engine::schema::Schema;
use loxodrome_engine::{judge, pieces, rows, session};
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
      let section: Value = serde_json::from_str(&says(module)?).map_err(|e| format!("{e}"))?;
      let needs = section["measures"].as_object().is_some_and(|m| !m.is_empty());
      let modules: Vec<_> = std::iter::once(module)
        .chain(measures.iter().filter(|_| needs))
        .map(Vec::as_slice)
        .collect();
      let workers = Pieces::load(layout, &modules, "", &BTreeMap::new(), times, false)?;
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
    self.subjects.iter().map(|s| s.section.clone()).collect()
  }

  /// A replayable JSON map, with a deliberately invalid row if requested.
  pub fn map(&self, seed: u64, index: u32, faulty: bool) -> Value {
    self.generator.map(seed, index, faulty)
  }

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
    let result = whole(rule, mode, edit);
    rule.remember(false);
    session::drop_map(map);
    session::select(previous);
    result
  }
}

fn whole(rule: &mut Rule, mode: &str, edit: &str) -> Result<Value, String> {
  let mut said = rule.all();
  if said.is_ok() {
    match mode {
      "repeat" => said = rule.everything(true).and_then(|()| judge::judge_said(rule.number)),
      "edit" => {
        session::with(|s| rows::edit(s.map_mut().ok_or("no open map")?, edit))?;
        said = rule.all();
      }
      "whole" | "against" => {}
      _ => return Err(format!("unknown check {mode}")),
    }
  }
  let mut out = said.unwrap_or_else(|why| json!({"stopped":why}));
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
    let mut out = json!({"pieces":count,"holes":holes,"not_in_data":report["not_in_data"]});
    for name in ["findings", "gaps"] {
      out[name] = report[name]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|v| v["rule"] == spec.id)
        .cloned()
        .collect();
    }
    Ok(out)
  }
}

impl Rule {
  /// Read a probe from an instrumented copy after it has judged a map.
  pub fn probe(&mut self, name: &str) -> Option<i32> {
    self.running.probe(name)
  }
}

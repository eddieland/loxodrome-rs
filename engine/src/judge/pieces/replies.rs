//! A pass is a reply too. A vanishing job must never look like one.

use std::cell::RefCell;
use std::collections::{BTreeMap, BTreeSet};

use loxodrome_digest::codes::{Code, Diagnostic};
use loxodrome_digest::digest;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use super::{Delivery, Hole, Inputs, Inventory, Job, Manifest, Owner, Plan, stamp};
use crate::judge::{self, MetThere, on};
use crate::map::Map;
use crate::schema::Schema;
use crate::{rows, session};
/// Summary of one job. Read [`Answer::said`] for all comparisons.
/// A gap takes priority even if another link gave a finding.
#[derive(Serialize, Deserialize, Debug, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum Status {
  /// At least one failed comparison and no overriding gap.
  Findings,
  /// Completed without a finding or gap. This includes zero comparisons.
  Passed,
  /// Incomplete evidence or a stopped rule. Check [`Answer::reason`].
  NoVerdict,
}
/// One answer per first thing. A job with several links may have both
/// findings and engine gaps. In that case keep both under `said`.
#[derive(Serialize, Deserialize, Debug)]
pub struct Answer {
  /// Copy of the source job position, used to restore order after delivery.
  pub ordinal: usize,
  /// Zero-based source rule index, independent of the worker's handles.
  pub rule: usize,
  /// Original id, even when the row never reached this worker.
  pub first: String,
  /// Outcome for the entire first subject, including all its links.
  pub status: Status,
  /// Machine-readable cause of a missing verdict, if any.
  pub reason: Option<String>,
  /// Stable diagnostic alongside the job reason. Older receipts omit it.
  #[serde(default, skip_serializing_if = "Option::is_none")]
  pub code: Option<String>,
  /// Ids that could account for the gap. Empty when the cause needs no row.
  pub missing: Vec<String>,
  #[doc = "Engine findings, gaps and requested keys. Can be absent on success\nwhen there are no recorded passes."]
  pub said: Option<Value>,
  stopped: Option<String>,
  #[serde(default, skip_serializing_if = "Option::is_none")]
  stop_code: Option<String>,
  // Leave the old check readable by old mergers.
  #[serde(default, skip_serializing_if = "Option::is_none")]
  stop_check: Option<String>,
  met: MetThere,
  #[serde(skip_serializing_if = "Option::is_none")]
  check: Option<String>,
}
impl Answer {
  /// The error that stopped this rule on the worker, if there was one.
  pub fn stopped(&self) -> Option<&str> {
    self.stopped.as_deref()
  }

  /// Keep the first failure for subsequent jobs. A worker predating
  /// stop codes can only tell us that the rule stopped on its piece.
  pub fn problem(&self) -> Option<Diagnostic> {
    let code = self
      .stop_code
      .as_deref()
      .and_then(Code::lookup)
      .unwrap_or(Code::PieceStop);
    self.stopped().map(|why| code.error(why))
  }

  fn stop_signature(&self) -> Option<String> {
    self.stop_code.as_ref().map(|code| stamp(&(&self.check, code)))
  }

  fn signature(&self, tag: &str) -> String {
    stamp(&(
      tag,
      self.ordinal,
      self.rule,
      &self.first,
      &self.status,
      &self.reason,
      &self.missing,
      &self.said,
      &self.stopped,
      &self.met,
    ))
  }

  pub(super) fn seal(mut self, tag: &str) -> Self {
    self.check = Some(self.signature(tag));
    self.stop_check = self.stop_signature();
    self
  }
}
impl Job {
  fn answer(&self, status: Status) -> Answer {
    Answer {
      ordinal: self.ordinal,
      rule: self.rule,
      first: self.first.clone(),
      status,
      reason: None,
      code: None,
      missing: Vec::new(),
      said: None,
      stopped: None,
      stop_code: None,
      stop_check: None,
      met: MetThere::new(),
      check: None,
    }
  }

  fn gap(&self, reason: &str, missing: Vec<String>) -> Answer {
    let mut answer = self.answer(Status::NoVerdict);
    answer.reason = Some(reason.to_owned());
    answer.code = Some(judge::gap_code(reason).to_owned());
    answer.missing = missing;
    answer
  }

  fn short(&self, have: &Inventory) -> Option<Answer> {
    if let Some(Hole { reason, missing }) = &self.blocked {
      return Some(self.gap(reason, missing.clone()));
    }
    let missing: Vec<_> = self.need[..self.required]
      .iter()
      .filter(|id| !have.contains_key(*id))
      .cloned()
      .collect();
    (!missing.is_empty()).then(|| self.gap("missing_rows", missing))
  }
}
/// Evidence and all answers of one worker.
#[derive(Serialize, Deserialize, Debug)]
pub struct Receipt {
  /// Stamp copied from the manifest. Do not reuse across cuts.
  pub run: String,
  /// Cell responsible for all answers here.
  pub owner: Owner,
  /// Digests of the rows actually received, by source id.
  pub have: Inventory,
  /// Include passes and blocked jobs so a lost result cannot pass silently.
  pub answers: Vec<Answer>,
  tag: String,
}
#[doc = include_str!("docs/replies-Work.md")]
#[derive(Serialize, Debug)]
pub struct Work {
  #[doc = "Selected thread-local handle. Release with [`session::drop_map`] after\njudging."]
  pub map: i32,
  /// Pairs of manifest job index and worker-local thing number still to judge.
  pub todo: Vec<(usize, i32)>,
  #[doc = "Already accounts for blocked work. Append one answer for each pair in\n`todo`."]
  pub receipt: Receipt,
}
#[doc = include_str!("docs/replies-prepare.md")]
pub fn prepare(layout: &str, rules: &[Inputs], piece: &Manifest, rows: &[String]) -> Result<Work, String> {
  if piece.rules != stamp(&rules) || piece.tag != piece.signature() {
    return Err("changed manifest or rules".into());
  }
  let mut data: Value = serde_json::from_str(&piece.header).map_err(|e| e.to_string())?;
  let mut have = Inventory::new();
  let mut delivered = Vec::with_capacity(rows.len());
  for raw in rows {
    let (table, row, ordinal): (String, Value, usize) = serde_json::from_str(raw).map_err(|e| e.to_string())?;
    let id = row["id"].as_str().ok_or("missing row id")?;
    let revision = digest(raw);
    if piece.expected.get(id) != Some(&revision) {
      return Err(format!("unexpected or stale row {id}"));
    }
    if have.insert(id.into(), revision).is_some() {
      return Err(format!("{id} delivered twice"));
    }
    delivered.push((ordinal, table, row));
  }
  delivered.sort_unstable_by_key(|r| r.0);
  for (_, table, row) in delivered {
    data[&table].as_array_mut().ok_or("unplanned table")?.push(row);
  }
  let mut map = Map::new(Schema::read(layout)?)?;
  if rules.iter().any(|r| r.schema != map.schema.digest) {
    return Err("wrong schema".into());
  }
  rows::edit(&mut map, &data.to_string())?;
  if !piece.omitted.is_empty() {
    map.omitted.clone_from(&piece.omitted);
    map.connect();
  }
  map.incomplete.clone_from(&piece.incomplete);
  map.piece_columns.clone_from(&piece.columns);
  for text in &piece.texts {
    map.texts.number(text);
  }
  map.delivery = Delivery::for_piece(&map, piece, &have);
  let mut todo = Vec::new();
  let mut answers = Vec::new();
  for (at, job) in piece.jobs.iter().enumerate() {
    if let Some(gap) = job.short(&have) {
      answers.push(gap.seal(&piece.tag));
    } else {
      let first = map.ids.find(&job.first).ok_or("absent owner")?;
      todo.push((at, first as i32));
    }
  }
  let receipt = Receipt {
    run: piece.run.clone(),
    owner: piece.owner,
    tag: piece.tag.clone(),
    have,
    answers,
  };
  Ok(Work {
    map: session::with(|s| s.hold_map(map)),
    todo,
    receipt,
  })
}

thread_local! {
  static LINKS: RefCell<BTreeSet<usize>> = const {RefCell::new(BTreeSet::new())};
}
#[doc = include_str!("docs/replies-observe_link.md")]
pub fn observe_link(property: i32) {
  LINKS.with_borrow_mut(|all| all.insert(property as usize));
}
/// Discard observations from an earlier, possibly aborted module check.
pub fn checking() {
  LINKS.take();
}
#[doc = include_str!("docs/replies-begin.md")]
pub fn begin(number: i32, rule: &Inputs) -> Result<(), String> {
  check_links(rule)?;
  judge::judge_reads(number, 1);
  judge::judge_skips(number, i32::from(rule.record_skips));
  judge::judge_passes(number, i32::from(rule.record_passes));
  on(number, |r| {
    r.met.all.clear();
    Ok(())
  })
}

fn check_links(rule: &Inputs) -> Result<(), String> {
  for p in LINKS.take() {
    if !rule.links.contains(&p) {
      return Err(format!("{} read unplanned link {p}", rule.id));
    }
  }
  Ok(())
}
#[doc = include_str!("docs/replies-finish.md")]
pub fn finish(number: i32, rule: &Inputs, job: &Job, tag: &str, error: Option<String>) -> Answer {
  finish_diagnostic(number, rule, job, tag, error.map(|why| Code::PieceStop.error(why)))
}

/// Like [finish], retaining the worker's reason for a stopped rule.
pub fn finish_diagnostic(number: i32, rule: &Inputs, job: &Job, tag: &str, error: Option<Diagnostic>) -> Answer {
  let mut answer = finish_job(number, rule, job, error);
  session::with(|s| {
    let Some(delivery) = s.map().and_then(|map| map.delivery.as_ref()) else {
      return answer.seal(tag);
    };
    let missing = delivery.read.take();
    if !missing.is_empty() && answer.stopped.is_none() {
      answer = job.gap("missing_rows", missing.into_iter().collect());
    }
    answer.seal(if job.required < job.need.len() {
      &delivery.tag
    } else {
      tag
    })
  })
}

fn finish_job(number: i32, rule: &Inputs, job: &Job, error: Option<Diagnostic>) -> Answer {
  let said = judge::judge_result(number);
  let met = on(number, |r| Ok(std::mem::take(&mut r.met.all))).unwrap_or_default();
  let checked = check_links(rule).map_err(|e| Code::PieceStop.error(e)).and(said);
  let mut said = match (error, checked) {
    (None, Ok(said)) => said,
    (Some(why), _) | (_, Err(why)) => {
      let mut a = job.gap("stopped", vec![]);
      a.stopped = Some(why.message);
      a.stop_code = Some(why.code.id().to_owned());
      return a;
    }
  };
  let reads = said.as_object_mut().and_then(|o| o.remove("reads"));
  let Some(reads) = reads.as_ref().and_then(Value::as_array) else {
    return job.gap("unchecked_reads", vec![]);
  };
  let outside = session::with(|s| {
    let map = s.map()?;
    let index = (job.need.len() > 16).then(|| job.need.iter().map(String::as_str).collect::<BTreeSet<_>>());
    let contains = |id: &str| match &index {
      Some(ids) => ids.contains(id),
      None => job.need.iter().any(|one| one == id),
    };
    reads
      .iter()
      .map(|n| n.as_u64().unwrap_or(u64::MAX) as u32)
      .filter(|&t| map.omission(t).is_none())
      .map(|t| map.id(t))
      .find(|id| !contains(id) && !job.absent.iter().any(|absent| absent == id))
      .map(str::to_owned)
  });
  if let Some(id) = outside {
    return job.gap("unplanned_read", vec![id]);
  }
  let mut answer = if let Some(reason) = said["gaps"][0]["reason"].as_str() {
    let missing = said["gaps"]
      .as_array()
      .into_iter()
      .flatten()
      .filter(|gap| {
        matches!(
          gap["reason"].as_str(),
          Some("schema" | "missing_thing" | "unknown_incoming" | "missing_table" | "outside_coverage")
        )
      })
      .filter_map(|gap| gap["about"].as_str().map(str::to_owned))
      .collect();
    job.gap(reason, missing)
  } else if said["not_in_data"].as_object().is_some_and(|o| !o.is_empty()) {
    job.gap("not_in_data", vec![])
  } else if !said["findings"][0].is_null() {
    job.answer(Status::Findings)
  } else {
    job.answer(Status::Passed)
  };
  // A successful job can have zero, one or many passing comparisons.
  if answer.status != Status::Passed
    || (rule.record_skips && !said["skipped"][0].is_null())
    || (rule.record_passes && !said["passed"][0].is_null())
  {
    answer.said = Some(said);
  }
  answer.met = met;
  answer
}
/// What a whole-map host would hear from one rule.
#[derive(Default, Serialize)]
pub struct Heard {
  /// Rule key from the source inputs.
  pub id: String,
  /// Whether the run treated this rule as a trial.
  pub trial: bool,
  /// Combined engine output for the rule, in report order.
  pub said: Value,
  /// Profile diagnostics after combining observations across pieces.
  pub notes: Vec<String>,
  /// Failure that stopped the rule, if any. Discard partial conclusions.
  #[serde(skip_serializing_if = "Option::is_none")]
  pub why: Option<String>,
  /// Reason for the first stop, independent of any individual job's gap.
  #[serde(skip_serializing_if = "Option::is_none")]
  pub code: Option<&'static str>,
  #[serde(skip)]
  met: MetThere,
}
impl Heard {
  fn add(&mut self, answer: &Answer, job: &Job, piece: &Manifest, rule: &Inputs) {
    if self.why.is_none()
      && let Some(problem) = answer.problem()
    {
      self.code = Some(problem.code.id());
      self.why = Some(problem.message);
    }
    for (&at, &off) in &answer.met {
      let before = self.met.entry(at).or_insert(off);
      *before = before.and(off);
    }
    if let Some(said) = &answer.said {
      if rule.record_passes && said.get("pass_readings").is_some() && self.said.get("pass_readings").is_none() {
        self.said["pass_readings"] = json!([]);
      }
      if rule.record_skips && self.said.get("skipped").is_none() {
        self.said["skipped"] = json!([]);
      }
      for key in ["findings", "gaps", "passed", "pass_readings", "skipped"] {
        if let Some(rows) = self.said.get_mut(key).and_then(Value::as_array_mut) {
          rows.extend(said[key].as_array().into_iter().flatten().cloned());
        }
      }
      for (key, n) in said["not_in_data"].as_object().into_iter().flatten() {
        let cell = &mut self.said["not_in_data"][key];
        *cell = json!(cell.as_u64().unwrap_or_default() + n.as_u64().unwrap_or_default());
      }
    } else if let Some(reason) = &answer.reason
      && let Some(gaps) = self.said["gaps"].as_array_mut()
    {
      if job.cause.is_some()
        && job.blocked.is_some()
        && reason != "missing_reply"
        && let Some(blocked) = judge::schema_gaps(&self.id, &answer.first, &rule.kinds, rule.each, &piece.omitted)
      {
        gaps.extend(blocked);
      } else {
        gaps.extend(judge::source_gaps(
          &self.id,
          &answer.first,
          &job.ends,
          reason,
          &answer.missing,
        ));
      }
    }
  }
}
/// All answers, and inputs to the host's usual report assembly.
#[derive(Serialize)]
pub struct Merged {
  /// Replies in source order, including gaps for missing work.
  pub jobs: Vec<Answer>,
  /// One contribution per source rule for assembling the report.
  pub heard: Vec<Heard>,
  /// Schema evidence from the source, counted once across pieces.
  pub findings: Vec<Value>,
  /// Affected rule ids grouped by omitted starting table.
  pub missing_tables: BTreeMap<String, Vec<String>>,
}
#[doc = include_str!("docs/replies-merge.md")]
pub fn merge(numbers: &[i32], rules: &[Inputs], plan: &Plan, replies: Vec<Receipt>) -> Result<Merged, String> {
  if plan.tag != plan.signature() || plan.rules != rules || rules.len() != numbers.len() {
    return Err("another set of rules".into());
  }
  let mut by_owner = BTreeMap::new();
  for receipt in replies {
    if by_owner.insert(receipt.owner, receipt).is_some() {
      return Err("repeated piece".into());
    }
  }
  let setup = stamp(&rules);
  let mut jobs = Vec::new();
  for piece in &plan.pieces {
    if piece.rules != setup || piece.tag != piece.signature() {
      return Err("changed manifest".into());
    }
    let Some(receipt) = by_owner.remove(&piece.owner) else {
      jobs.extend(piece.jobs.iter().map(|j| {
        if let Some(hole) = &j.blocked {
          j.gap(&hole.reason, hole.missing.clone())
        } else {
          j.gap("missing_piece", j.need.clone())
        }
      }));
      continue;
    };
    if receipt.run != piece.run || receipt.tag != piece.tag {
      return Err("stale piece".into());
    }
    if receipt.have.iter().any(|(id, v)| piece.expected.get(id) != Some(v)) {
      return Err("unexpected or stale row".into());
    }
    let delivery = piece.delivery_tag(&receipt.have);
    let mut answers = BTreeMap::new();
    for answer in receipt.answers {
      if answers.insert(answer.ordinal, answer).is_some() {
        return Err("repeated answer".into());
      }
    }
    for job in &piece.jobs {
      let mut answer = answers.remove(&job.ordinal);
      // Codes are derived from the signed reason, even for older receipts.
      if let Some(a) = &mut answer {
        a.code = a.reason.as_deref().map(|reason| judge::gap_code(reason).to_owned());
      }
      if answer
        .as_ref()
        .is_some_and(|a| a.first != job.first || a.rule != job.rule)
      {
        return Err("wrong job".into());
      }
      let short = job.short(&receipt.have);
      // An executed job with conditional inputs must have checked exactly
      // this delivery. A complete answer cannot cover a later row loss.
      let tag = if short.is_none() && job.required < job.need.len() {
        delivery.as_ref().unwrap_or(&piece.tag)
      } else {
        &piece.tag
      };
      if answer
        .as_ref()
        .is_some_and(|a| a.check.as_deref() != Some(&a.signature(tag)) || a.stop_check != a.stop_signature())
      {
        return Err("changed answer".into());
      }
      jobs.push(short.or(answer).unwrap_or_else(|| job.gap("missing_reply", vec![])));
    }
    if !answers.is_empty() {
      return Err("wrong owner".into());
    }
  }
  if !by_owner.is_empty() {
    return Err("unexpected piece".into());
  }
  jobs.sort_unstable_by_key(|a| a.ordinal);
  let mut heard: Vec<_> = rules
    .iter()
    .map(|r| Heard {
      id: r.id.clone(),
      trial: r.trial,
      said: if r.record_passes {
        json!({"findings":[],"gaps":[],"passed":[],"not_in_data":{}})
      } else {
        json!({"findings":[],"gaps":[],"not_in_data":{}})
      },
      ..Heard::default()
    })
    .collect();
  let mut planned = vec![None; jobs.len()];
  for piece in &plan.pieces {
    for job in &piece.jobs {
      *planned.get_mut(job.ordinal).ok_or("wrong job order")? = Some((job, piece));
    }
  }
  for (i, a) in jobs.iter().enumerate() {
    if a.ordinal != i {
      return Err("wrong job order".into());
    }
    let (job, piece) = planned[i].ok_or("missing job")?;
    heard
      .get_mut(a.rule)
      .ok_or("unknown rule")?
      .add(a, job, piece, &rules[a.rule]);
  }
  for (one, &number) in heard.iter_mut().zip(numbers) {
    one.notes = judge::notes_for(number, Some(&one.met))?;
    if one.why.is_some() {
      one.said = Value::Null;
    }
  }
  // A worker can only know about stops on its own piece. Do not leave
  // provisional passes in the joined jobs of a rule that stopped elsewhere.
  if heard.iter().any(|one| one.why.is_some()) {
    for job in &mut jobs {
      if heard[job.rule].why.is_some()
        && let Some(said) = &mut job.said
      {
        for field in ["passed", "skipped"] {
          if let Some(keys) = said.get_mut(field).and_then(Value::as_array_mut) {
            keys.clear();
          }
        }
        said.as_object_mut().unwrap().remove("pass_readings");
      }
    }
  }
  Ok(Merged {
    jobs,
    heard,
    findings: plan.findings.clone(),
    missing_tables: plan.missing_tables.clone(),
  })
}

//! A checked set of compiled rules. A source, worker and merger can each
//! open their own instance with the same modules and settings.

use std::collections::BTreeMap;

use loxodrome_engine::{judge, pieces, session, settings};
pub use pieces::{Answer, Cut, Cuts, Inputs, Manifest, Owner, Owners, Plan, Receipt, Status};
use serde_json::{Value, json};
use wasmtime::{Caller, Config};

use crate::{Asked, Host, Measures, Rule, State, Sums, Watch, asked, checked_read};

/// A report in the usual form and one answer even for jobs that passed.
pub struct Joined {
  /// Combined active and trial results with schema evidence counted once.
  pub report: Value,
  /// One answer per source job in ordinal order, including gaps from missing
  /// workers.
  pub jobs: Vec<Answer>,
}

/// Use one per thread. No change to the linker of a whole-map host.
pub struct Pieces {
  record_passes: bool,
  layout: String,
  profile: String,
  pub(crate) rules: Vec<Rule>,
  inputs: Vec<Inputs>,
}

impl Pieces {
  /// Load modules in report order. Include any measurements in the same list.
  /// Files and budget multipliers are keyed by rule id.
  ///
  /// # Errors
  /// Refuses a bad module, examples, declaration or profile.
  pub fn new(
    layout: &str,
    modules: &[&[u8]],
    profile: &str,
    files: &BTreeMap<String, String>,
    times: &BTreeMap<String, u32>,
  ) -> Result<Self, String> {
    Self::load(layout, modules, profile, files, times, true)
  }

  // A fuzzer must be able to exercise even a module whose examples trap.
  // Keep module and read validation on both paths.
  pub(crate) fn load(
    layout: &str,
    modules: &[&[u8]],
    profile: &str,
    files: &BTreeMap<String, String>,
    times: &BTreeMap<String, u32>,
    examples: bool,
  ) -> Result<Self, String> {
    let host = Host::watched(
      Config::new(),
      Watch {
        replay: None,
        failed_example: |_| {},
        begin: |_| {},
        end: |_, _, _| {},
        started: |_, _| Ok(()),
        link: |_, linker| {
          linker.allow_shadowing(true);
          linker.func_wrap("core", "incoming", |mut c: Caller<'_, State>, t: i32, p: i32| {
            asked(&mut c)?;
            pieces::observe_link(p);
            checked_read(session::incoming(t, p))
          })?;
          linker.func_wrap("core", "link_count", |mut c: Caller<'_, State>, t: i32, p: i32| {
            asked(&mut c)?;
            pieces::observe_link(p);
            checked_read(session::link_count(t, p))
          })?;
          linker.func_wrap("core", "link_at", |mut c: Caller<'_, State>, t: i32, p: i32, i: i32| {
            asked(&mut c)?;
            pieces::observe_link(p);
            checked_read(session::link_at(t, p, i))
          })?;
          linker.func_wrap(
            "core",
            "links_to",
            |mut c: Caller<'_, State>, t: i32, p: i32, other: i32| {
              asked(&mut c)?;
              pieces::observe_link(p);
              checked_read(session::links_to(t, p, other))
            },
          )?;
          Ok(())
        },
      },
    )?;
    let mut measures = Vec::new();
    let mut inspected = Vec::new();
    for &bytes in modules.iter().filter(|b| Measures::are_in(b)) {
      measures.push(Measures::new(&host, layout, bytes)?);
      inspected.push(pieces::inspect(bytes)?);
    }
    let mut inputs = Vec::new();
    let mut rules = Vec::new();
    for &bytes in modules.iter().filter(|b| !Measures::are_in(b)) {
      pieces::checking();
      let mut rule = Rule::new(&host, layout, bytes, &measures)?;
      let file = files.get(rule.id()).map_or("", String::as_str);
      rule.lay(layout, file, profile)?;
      rule.allow(times.get(rule.id()).copied().unwrap_or(1));
      let spec = pieces::inputs(
        rule.number,
        &pieces::inspect(bytes)?,
        &inspected,
        file,
        profile,
        rule.times,
      )?;
      if examples {
        let wrong = rule.check()?;
        if !wrong.is_empty() {
          return Err(wrong.join("\n"));
        }
      }
      pieces::begin(rule.number, &spec)?;
      rules.push(rule);
      inputs.push(spec);
    }
    Ok(Self {
      record_passes: false,
      layout: layout.into(),
      profile: profile.into(),
      rules,
      inputs,
    })
  }

  /// Set before cutting the map. The default is off. The planner,
  /// workers and merger must agree because the flag changes what each
  /// job needs to return.
  pub fn record_passes(&mut self, yes: bool) {
    self.record_passes = yes;
    for spec in &mut self.inputs {
      spec.record_passes = yes;
    }
  }

  /// Set before cutting. Workers and merger must agree on skip recording.
  pub fn record_skips(&mut self, yes: bool) {
    for spec in &mut self.inputs {
      spec.record_skips = yes;
    }
  }

  /// One dependency description per rule in report order. These name
  /// possible reads before any job has inspected a particular map.
  pub fn inputs(&self) -> &[Inputs] {
    &self.inputs
  }

  /// Assign a subject by its first position. Supply strictly increasing
  /// longitude then latitude cuts in nanodegrees. A tie goes to the higher
  /// cell. Empty cuts give one cell. `max_rows` limits expansion per job.
  /// An exhausted budget can produce a gap in a successful cut.
  /// # Errors
  /// As [`pieces::cut`](../../loxodrome_engine/judge/pieces/fn.cut.html).
  pub fn cut(&self, data: &str, cuts: &Cuts, max_rows: usize) -> Result<Cut, String> {
    pieces::cut(&self.layout, data, &self.inputs, cuts, max_rows)
  }

  /// Assign some first ids to explicit cells, keeping the first position for
  /// the rest.
  ///
  /// # Errors
  /// As [`pieces::cut_with_owners`](../../loxodrome_engine/judge/pieces/fn.cut_with_owners.html).
  pub fn cut_with_owners(&self, data: &str, cuts: &Cuts, max_rows: usize, owners: &Owners) -> Result<Cut, String> {
    pieces::cut_with_owners(&self.layout, data, &self.inputs, cuts, max_rows, owners)
  }

  /// Judge the covered jobs, stopping a failed rule on this piece only.
  ///
  /// # Errors
  /// Refuses inconsistent manifests or stale rows.
  pub fn work(&mut self, manifest: &Manifest, rows: &[String]) -> Result<Receipt, String> {
    let before = session::selected();
    let mut work = pieces::prepare(&self.layout, &self.inputs, manifest, rows)?;
    let index = |at: usize| manifest.jobs[at].rule;
    for group in work.todo.chunk_by(|a, b| index(a.0) == index(b.0)) {
      let i = index(group[0].0);
      let rule = &mut self.rules[i];
      let spec = &self.inputs[i];
      let mut stopped = pieces::begin(rule.number, spec)
        .and_then(|()| rule.start())
        .map_err(|e| crate::Code::Start.error(e))
        .err();
      rule.asked = Asked {
        things: group.len(),
        ..Asked::default()
      };
      rule.running.expect(group.len());
      for &(at, first) in group {
        let job = &manifest.jobs[at];
        if stopped.is_none() {
          for k in 0..judge::judge_begin(rule.number, first) {
            let other = judge::judge_at(rule.number, first, k);
            if other != crate::NEXT
              && let Err(why) = rule.one(first, other)
            {
              stopped = Some(why);
              break;
            }
          }
        }
        let a = pieces::finish_diagnostic(rule.number, spec, job, manifest.tag(), stopped.clone());
        stopped = a.problem();
        work.receipt.answers.push(a);
      }
    }
    session::drop_map(work.map);
    session::select(before);
    Ok(work.receipt)
  }

  /// Reassemble in source order against the retained plan. A receipt
  /// includes successful jobs even when passing keys were not requested.
  ///
  /// ```
  /// # fn main() -> Result<(), String> {
  /// use loxodrome_host::pieces::Pieces;
  /// # let mut layout = serde_json::json!({"format":3,"crs":"OGC:CRS84","name":"park",
  /// #     "version":1,"limits_by":[],"quantities":{},"kinds":[]});
  /// # layout["digest"] = serde_json::json!(loxodrome_digest::of_layout(&layout));
  /// # let layout = layout.to_string();
  /// # let modules = [];
  /// let mut park = Pieces::new(
  ///   &layout,
  ///   &modules,
  ///   "",
  ///   &Default::default(),
  ///   &Default::default(),
  /// )?;
  /// let cuts = [vec![0], vec![]];
  /// let cut = park.cut(r#"{"crs":"OGC:CRS84"}"#, &cuts, 500)?;
  /// let mut replies = Vec::new();
  /// for (piece, rows) in cut.plan.pieces.iter().zip(&cut.rows) {
  ///   replies.push(park.work(piece, rows)?);
  /// }
  /// let result = park.join(&cut.plan, replies)?;
  /// assert!(result.jobs.is_empty());
  /// # Ok(())
  /// # }
  /// ```
  /// # Errors
  /// Refuses mixed or repeated replies. Missing replies give no verdict.
  pub fn join(&self, plan: &Plan, replies: Vec<Receipt>) -> Result<Joined, String> {
    let numbers: Vec<_> = self.rules.iter().map(|r| r.number).collect();
    let merged = pieces::merge(&numbers, &self.inputs, plan, replies)?;
    let checks = settings::validation(&self.profile, merged.findings)?;
    let mut ids: Vec<_> = self.inputs.iter().map(|r| r.id.clone()).collect();
    ids.extend(checks.ids);
    let mut notes = settings::strangers(&self.profile, &ids)?;
    let (mut main, mut tried) = (Sums::new(self.record_passes), Sums::new(self.record_passes));
    if self.inputs.iter().any(|r| r.record_skips) {
      main.skipped = Some(vec![]);
      tried.skipped = Some(vec![]);
    }
    notes.extend(checks.notes);
    main.findings = checks.findings;
    for one in merged.heard {
      let sums = if one.trial { &mut tried } else { &mut main };
      if let Some(why) = one.why {
        sums.stopped.push(json!({"rule":one.id,"why":why, "code":one.code}));
      } else {
        sums.add(one.said);
        notes.extend(one.notes.into_iter().map(|text| (one.id.clone(), text)));
      }
    }
    notes.sort();
    let mut report = main.said();
    report["builds"] = crate::builds(&self.rules);
    if !merged.missing_tables.is_empty() {
      report["missing_tables"] = json!(merged.missing_tables);
    }
    report["problems"] = json!([]);
    report["tried"] = tried.said();
    report["notes"] = notes
      .into_iter()
      .map(|(rule, text)| json!({"rule":rule,"text":text}))
      .collect();
    Ok(Joined {
      report,
      jobs: merged.jobs,
    })
  }
}

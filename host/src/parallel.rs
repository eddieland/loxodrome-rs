//! The unit of work is a whole rule, including its original subject order
//! and aggregate fuel allowance. Only immutable data crosses threads.

use std::marker::PhantomData;
use std::path::Path;
use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::thread;

use loxodrome_engine::{measures, session};
use serde_json::Value;
use wasmtime::Module;

use crate::timing::Clock;
use crate::{Cost, Measures, Opened, Part, Rule};

pub(crate) struct Pool<'a> {
  pub jobs: usize,
  pub schema: &'a str,
  // Share compiled code. Opaque engine handles and guest instances stay
  // on the thread that created them.
  pub measures: Vec<(Module, &'a [u8])>,
  pub settings: Vec<&'a str>,
}

struct Plan<'a> {
  module: Module,
  build: &'a Value,
  section: &'a str,
  settings: &'a str,
  times: u32,
  count: bool,
  step_limit: Option<u64>,
}

pub(crate) struct Output {
  pub said: Result<Value, String>,
  pub notes: Vec<String>,
  pub costs: Option<Vec<Cost>>,
  pub exhausted: bool,
  pub unmeasured: bool,
  pub batch: Option<crate::spill::Batch>,
}

pub(crate) fn judge(rule: &mut Rule, passes: crate::Recording, timings: bool, dir: Option<&Path>) -> Output {
  rule.batch = dir.map(crate::spill::Batch::new);
  let clock = timings.then(|| Clock::start(true));
  let mut said = rule.all_recording(passes);
  let exhausted = rule.step_limit.is_some() && rule.running.out_of_fuel;
  if exhausted {
    said = Err(format!(
      "{} exhausted its step budget after {} calls. {}",
      rule.id(),
      rule.asked().judged,
      crate::running::STEP_HINT
    ));
  }
  let notes = if said.is_ok() { rule.notes() } else { Vec::new() };
  if let Some(clock) = clock {
    clock.end("rule", Some(rule));
  }
  Output {
    said,
    notes,
    costs: None,
    exhausted,
    // Count before the worker goes away, including for disk batches.
    unmeasured: rule.asked().judged == rule.asked().nothing,
    batch: rule.batch.take(),
  }
}

impl Pool<'_> {
  pub fn run(
    &self,
    rules: &[Rule],
    profile: &str,
    passes: crate::Recording,
    timings: bool,
    dir: Option<&Path>,
  ) -> Result<Vec<Output>, String> {
    let map = session::with(|s| s.share()).ok_or("no map is open")?;
    let plans: Vec<_> = rules
      .iter()
      .zip(&self.settings)
      .map(|(rule, settings)| Plan {
        module: rule.part.module.clone(),
        build: &rule.build,
        section: &rule.section,
        settings,
        times: rule.times,
        count: rule.costs.is_some(),
        step_limit: rule.step_limit,
      })
      .collect();
    let next = AtomicUsize::new(0);
    let worker = || {
      let mut measures = Vec::new();
      for (module, bytes) in &self.measures {
        let number = measures::open_measures(self.schema, bytes)?;
        let part = Part {
          module: module.clone(),
          facts: measures::measures_facts(number)?,
        };
        measures.push(Measures(Arc::new(Opened { number, part }), PhantomData));
      }
      let held = session::with(|s| s.hold_shared(&map));
      let mut answers = Vec::new();
      loop {
        let index = next.fetch_add(1, Ordering::Relaxed);
        let Some(plan) = plans.get(index) else { break };
        // The author checks ran with exactly these modules and settings.
        // Initialisation must still run without access to any map.
        session::select(-1);
        let mut rule = Rule::saying(
          plan.module.clone(),
          plan.build.clone(),
          self.schema,
          plan.section,
          &measures,
          None,
        )?;
        rule.allow(plan.times);
        rule.step_limit = plan.step_limit;
        rule.lay(self.schema, plan.settings, profile)?;
        if plan.count {
          rule.count();
        }
        session::select(held);
        let mut output = judge(&mut rule, passes, timings, dir);
        if plan.count {
          output.costs = Some(rule.costs());
        }
        answers.push((index, output));
      }
      session::drop_map(held);
      Ok::<_, String>(answers)
    };
    thread::scope(|scope| {
      let mut threads = Vec::new();
      for _ in 0..self.jobs.min(plans.len()) {
        threads.push(
          thread::Builder::new()
            .spawn_scoped(scope, worker)
            .map_err(|e| e.to_string())?,
        );
      }
      let mut all = Vec::new();
      for thread in threads {
        all.extend(thread.join().map_err(|_| "rule worker panicked")??);
      }
      // Stopped rules, ties and trials retain their input order.
      all.sort_unstable_by_key(|(index, _)| *index);
      Ok(all.into_iter().map(|(_, output)| output).collect())
    })
  }
}

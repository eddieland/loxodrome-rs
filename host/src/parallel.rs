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
use crate::{Code, Cost, Diagnostic, Measures, Opened, Part, Rule};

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
  pub said: Result<Value, Diagnostic>,
  pub notes: Vec<String>,
  pub costs: Option<Vec<Cost>>,
  pub exhausted: bool,
  pub unmeasured: bool,
  pub batch: Option<crate::spill::Batch>,
}

pub(crate) fn judge(rule: &mut Rule, passes: crate::Recording, timings: bool, dir: Option<&Path>) -> Output {
  rule.batch = dir.map(crate::spill::Batch::new);
  let clock = timings.then(|| Clock::start(true));
  let mut said = rule.recorded(passes);
  let exhausted = rule.step_limit.is_some() && rule.running.out_of_fuel;
  if exhausted {
    said = Err(Code::Fuel.error(format!(
      "{} exhausted its step budget after {} calls. {}",
      rule.id(),
      rule.asked().judged,
      crate::running::STEP_HINT
    )));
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
    let threads = (0..self.jobs.min(plans.len())).map(|_| thread::Builder::new());
    let mut all: Vec<_> = on_all(threads, worker)?.into_iter().flatten().collect();
    // Stopped rules, ties and trials retain their input order.
    all.sort_unstable_by_key(|(index, _)| *index);
    Ok(all.into_iter().map(|(_, output)| output).collect())
  }
}

/// Run a worker on each of these threads. All of them have ended when this
/// returns, also with an error. A scope alone would only wait for the closures,
/// and a worker's thread-local session lets go of the shared map after that.
fn on_all<T: Send>(
  threads: impl Iterator<Item = thread::Builder>,
  worker: impl Fn() -> Result<T, String> + Sync,
) -> Result<Vec<T>, String> {
  thread::scope(|scope| {
    let mut running = Vec::new();
    let mut refused = None;
    for thread in threads {
      match thread.spawn_scoped(scope, &worker) {
        Ok(thread) => running.push(thread),
        Err(error) => {
          refused = Some(Err(error.to_string()));
          break;
        }
      }
    }
    let ended: Vec<_> = running.into_iter().map(thread::ScopedJoinHandle::join).collect();
    let said = ended
      .into_iter()
      .map(|one| one.unwrap_or_else(|_| Err("rule worker panicked".into())));
    refused.into_iter().chain(said).collect()
  })
}

#[cfg(test)]
mod tests {
  use std::sync::Barrier;
  use std::time::Duration;

  use super::*;

  static ENDED: AtomicUsize = AtomicUsize::new(0);
  /// What a thread lets go of as slowly as a session with a large map.
  struct Slow;
  impl Drop for Slow {
    fn drop(&mut self) {
      thread::sleep(Duration::from_millis(20));
      ENDED.fetch_add(1, Ordering::SeqCst);
    }
  }
  thread_local! {
    static HELD: Slow = const { Slow };
  }

  #[test]
  fn every_worker_has_let_go_before_an_error_returns() {
    let (next, all_here) = (AtomicUsize::new(0), Barrier::new(4));
    let failed = on_all((0..4).map(|_| thread::Builder::new()), || {
      HELD.with(|_| all_here.wait());
      match next.fetch_add(1, Ordering::SeqCst) {
        0 => Err("no memory".to_owned()),
        1 => panic!("on purpose"),
        n => Ok(n),
      }
    });
    assert_eq!(ENDED.swap(0, Ordering::SeqCst), 4);
    assert!(failed.is_err());

    // No system gives a thread this much stack.
    let stacks = [1 << 20, 1 << 20, 1 << 60];
    let threads = stacks.map(|size| thread::Builder::new().stack_size(size));
    let failed = on_all(threads.into_iter(), || {
      HELD.with(|_| ());
      Ok(())
    });
    assert!(failed.is_err());
    assert_eq!(ENDED.load(Ordering::SeqCst), 2);
  }
}

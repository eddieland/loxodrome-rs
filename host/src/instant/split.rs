//! Use independent guests on large full runs. Split only between first
//! subjects and reassemble in the original order.

use std::thread;

use loxodrome_engine::judge::watch::split;
use loxodrome_engine::session;

use super::Tracking;
use crate::{Asked, Rule, running};

const MIN_PER_WORKER: usize = 4096;

impl Rule {
  pub(crate) fn split(&mut self, subjects: &[u32]) -> bool {
    let Some(layout) = self.watch_layout.as_deref() else {
      return false;
    };
    if self.tracking != Tracking::Calls
      || subjects.len() < 2 * MIN_PER_WORKER
      || self.step_limit.is_some()
      || self.watch.is_some()
      || self.costs.is_some()
      || self.batch.is_some()
      || !split::ready(self.number)
    {
      return false;
    }
    let workers = thread::available_parallelism()
      .map_or(1, |n| n.get())
      .min(4)
      .min(subjects.len() / MIN_PER_WORKER);
    if workers < 2 {
      return false;
    }
    let Some(shared) = session::with(|s| s.share()) else {
      return false;
    };
    let section = &self.section;
    let module = &self.part.module;
    let times = self.times;
    let run = |rows: &[u32]| {
      session::with(|s| s.hold_shared(&shared));
      let mut one = Self::saying(module.clone(), serde_json::json!({}), layout, section, &[], None).ok()?;
      one.allow(times);
      one.follow(true);
      one.start().ok()?;
      one.on_things(rows.to_vec()).ok()?;
      if one.tracking != Tracking::Calls {
        return None;
      }
      Some((one.asked, one.running.charged(None), split::take(one.number)?))
    };
    let Some(parts) = thread::scope(|scope| {
      let mut jobs = Vec::new();
      for rows in subjects.chunks(subjects.len().div_ceil(workers)) {
        jobs.push(thread::Builder::new().spawn_scoped(scope, move || run(rows)).ok()?);
      }
      jobs
        .into_iter()
        .map(|j| j.join().ok().flatten())
        .collect::<Option<Vec<_>>>()
    }) else {
      return false;
    };
    self.running.expect(subjects.len());
    let mut left = self.running.budget().2;
    let mut total = Asked::default();
    let mut batches = Vec::new();
    for (asked, spent, batch) in parts {
      let Some(remaining) = left.checked_sub(spent) else {
        return false;
      };
      left = remaining;
      total.things += asked.things;
      total.nothing += asked.nothing;
      total.no_verdict += asked.no_verdict;
      if total.judged == 0 {
        total.first = asked.first;
        total.words = asked.words;
        total.steps = asked.steps;
      } else {
        total.steps += spent;
        total.words += (spent - asked.first - asked.steps) / running::WORD + asked.words;
      }
      total.judged += asked.judged;
      batches.push(batch);
    }
    if !split::join(self.number, batches) {
      return false;
    }
    self.asked = total;
    self.running.restore_budget((total.things, total.judged, left));
    true
  }
}

//! Run the same function host on one map, bare cuts and checked pieces.
mod maps;
mod pieces;
mod rules;

use std::collections::BTreeMap;
use std::time::{Duration, Instant};

use loxodrome_engine::session;
use maps::Random;
use pieces::{Cuts, Plan, Receipt, Report, Rows, load, tile, work};
use rules::{Check, Engine};
use serde_json::Value;

fn whole(engine: &Engine, rows: &Rows) -> Report {
  let map = load(engine, rows);
  let jobs = engine.jobs(&map);
  let handle = session::with(|s| s.hold_map(map));
  let report = jobs
    .into_iter()
    .map(|job| {
      let (answer, _) = engine.judge(&job);
      (job, Ok(answer))
    })
    .collect();
  session::drop_map(handle);
  report
}

// Simplest cut: send a complete row to every cell its bounding box meets.
// No margin, no link fetch, no owner. Concatenate every answer.
fn bare(engine: &Engine, rows: &Rows, cuts: &Cuts) -> Vec<Report> {
  let mut cells = BTreeMap::new();
  for (id, row) in rows {
    let at = &row.1["at"];
    let mut lo = tile(cuts, &at[0]);
    let mut hi = lo;
    for point in at.as_array().into_iter().flatten() {
      let cell = tile(cuts, point);
      for i in 0..2 {
        lo[i] = lo[i].min(cell[i]);
        hi[i] = hi[i].max(cell[i]);
      }
    }
    for y in lo[0]..=hi[0] {
      for x in lo[1]..=hi[1] {
        cells
          .entry([y, x])
          .or_insert_with(Rows::new)
          .insert(id.clone(), row.clone());
      }
    }
  }
  cells.values().map(|cell| whole(engine, cell)).collect()
}

fn pieces(engine: &Engine, plan: &Plan, rows: &Rows) -> Vec<Receipt> {
  plan
    .tiles
    .iter()
    .rev()
    .map(|(&tile, tasks)| {
      let shipment = plan.shipment(tile, rows);
      work(engine, &plan.run, tile, tasks, &shipment)
    })
    .collect()
}

fn findings(answer: &Value) -> &[Value] {
  answer["findings"].as_array().unwrap()
}

// Count complete finding records with multiplicity, so a changed value
// costs one missing and one unexpected record. Ignore order between jobs.
fn bag<'a>(reports: impl IntoIterator<Item = &'a Report>) -> BTreeMap<String, usize> {
  let mut counts = BTreeMap::new();
  for report in reports {
    for answer in report.values() {
      for finding in findings(answer.as_ref().unwrap()) {
        *counts.entry(finding.to_string()).or_default() += 1;
      }
    }
  }
  counts
}

#[derive(Default, Debug)]
struct Totals {
  rows: usize,
  shipped: usize,
  tiles: usize,
  full_tiles: usize,
  jobs: usize,
  findings: usize,
  gaps: usize,
  bare_wrong_maps: usize,
  lost: usize,
  copies: usize,
  unexpected: usize,
  withheld: usize,
  rerun: usize,
  after: usize,
  whole: Duration,
  bare: Duration,
  checked: Duration,
}

impl Totals {
  fn compare(&mut self, truth: &Report, bare: &[Report]) {
    let expected = bag([truth]);
    let actual = bag(bare);
    self.findings += expected.values().sum::<usize>();
    self.bare_wrong_maps += usize::from(expected != actual);
    for (key, &n) in &expected {
      let got = actual.get(key).copied().unwrap_or(0);
      self.lost += n.saturating_sub(got);
      self.copies += got.saturating_sub(n);
    }
    self.unexpected += actual
      .iter()
      .filter(|(key, _)| !expected.contains_key(*key))
      .map(|(_, n)| n)
      .sum::<usize>();
  }
}

fn same(i: usize, truth: &Report, actual: &Report) {
  assert_eq!(actual.len(), truth.len(), "map {i}");
  for (job, wanted) in truth {
    assert_eq!(actual.get(job), Some(wanted), "map {i}, {job:?}");
  }
}

fn experiment(seed: u64, count: usize) -> Totals {
  let engine = Engine::new();
  let mut rng = Random(seed);
  let mut totals = Totals::default();
  let mut hits = BTreeMap::new();
  for i in 0..count {
    let cuts = rng.cuts();
    let mut rows = rng.map(&cuts);
    let start = Instant::now();
    let truth = whole(&engine, &rows);
    totals.whole += start.elapsed();
    totals.rows += rows.len();
    totals.jobs += truth.len();
    for ((check, _), answer) in &truth {
      let said = answer.as_ref().unwrap();
      totals.gaps += said["gaps"].as_array().unwrap().len();
      *hits.entry(*check).or_insert(0) += findings(said).len();
    }

    let start = Instant::now();
    let naive = bare(&engine, &rows, &cuts);
    totals.bare += start.elapsed();
    totals.compare(&truth, &naive);

    let start = Instant::now();
    let plan = Plan::new(&engine, &rows, &cuts);
    let replies = pieces(&engine, &plan, &rows);
    totals.tiles += replies.len();
    totals.full_tiles += replies.iter().filter(|r| r.have.len() == rows.len()).count();
    totals.shipped += replies.iter().map(|r| r.have.len()).sum::<usize>();
    totals.checked += start.elapsed();
    let mut damaged = replies.clone();
    let start = Instant::now();
    let answer = plan.merge(replies).unwrap();
    totals.checked += start.elapsed();
    same(i, &truth, &answer.answers);

    // Remove an actual neighbour, leaving the advertised reach unchanged.
    let owner = tile(&cuts, &rows["m0"].1["at"][0]);
    let tasks = &plan.tiles[&owner];
    let mut shipment = plan.shipment(owner, &rows);
    shipment.remove("m1").unwrap();
    let receipt = damaged.iter_mut().find(|r| r.tile == owner).unwrap();
    *receipt = work(&engine, &plan.run, owner, tasks, &shipment);
    let partial = plan.merge(damaged).unwrap().answers;
    assert!(partial[&(Check::Triangle, "m0".into())].is_err());
    for (job, wanted) in &truth {
      if tasks.get(job).is_some_and(|need| need.contains_key("m1")) {
        assert_eq!(partial[job], Err("missing row"));
        totals.withheld += 1;
      } else {
        assert_eq!(&partial[job], wanted, "map {i}, {job:?}");
      }
    }

    rng.edit(&mut rows, i);
    let mut change = Plan::new(&engine, &rows, &cuts);
    let mut updated = change.take_unchanged(&answer);
    let fresh = change.merge(pieces(&engine, &change, &rows)).unwrap().answers;
    totals.rerun += fresh.len();
    updated.extend(fresh);
    totals.after += updated.len();
    same(i, &whole(&engine, &rows), &updated);
  }
  assert_eq!(hits.len(), 12);
  assert!(hits.values().all(|&n| n > 0), "{hits:?}");
  totals
}

fn main() {
  let totals = experiment(42, 200);
  println!("seed 42, 200 maps, 12 rules, 200 edits\n{totals:#?}");
}

#[cfg(test)]
mod tests;

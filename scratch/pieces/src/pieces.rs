//! The source issues a list of required rows per job. A worker receives only
//! its own list and the union of those rows. The merger keeps the original
//! list.
use std::collections::{BTreeMap, BTreeSet};

use loxodrome_digest::digest;
use loxodrome_engine::map::{Map, NOT_HERE, Thing};
use loxodrome_engine::{rows, session};
use serde_json::{Value, json};

use crate::rules::{Engine, Job, Rule, Step};

pub type Rows = BTreeMap<String, (&'static str, Value)>;
pub type Cuts = [Vec<i64>; 2]; // sorted latitude and longitude boundaries, in ndeg
pub type Tile = [usize; 2];
type Inventory = BTreeMap<String, String>; // stable id -> revision
type Tasks = BTreeMap<Job, Inventory>;
pub type Report = BTreeMap<Job, Result<Value, &'static str>>;

#[derive(Debug, PartialEq)]
pub struct Plan {
  pub run: String,
  pub tiles: BTreeMap<Tile, Tasks>,
  unknown: Report,
}

// Only the plan that checked the replies can vouch for their inputs.
#[derive(Debug, PartialEq)]
pub struct Finished<'a> {
  plan: &'a Plan,
  pub answers: Report,
}

#[derive(Clone)]
pub struct Receipt {
  pub run: String,
  pub tile: Tile,
  pub have: Inventory,
  pub answers: Report,
}

pub fn tile(cuts: &Cuts, position: &Value) -> Tile {
  // Equality goes to the higher tile. Lists without a position go to [0, 0].
  [0, 1].map(|i| position[i].as_i64().map_or(0, |x| cuts[i].partition_point(|&c| c <= x)))
}

pub fn load(engine: &Engine, rows: &Rows) -> Map {
  // All four tables are known in these fixtures, even when empty.
  let mut data = json!({});
  for table in engine.schema.tables() {
    data[&table.name] = json!([]);
  }
  for (id, (kind, row)) in rows {
    assert_eq!(row["id"], *id);
    data[*kind].as_array_mut().unwrap().push(row.clone());
  }
  let mut map = Map::new(engine.schema.clone()).unwrap();
  rows::edit(&mut map, &data.to_string()).unwrap();
  assert!(map.problems().is_empty(), "{:?}", map.problems());
  map
}

fn inventory(rows: &Rows) -> Inventory {
  rows
    .iter()
    .map(|(id, row)| (id.clone(), digest(serde_json::to_vec(row).unwrap())))
    .collect()
}

// Apply each step to *all* candidates from the preceding step. This also
// covers a search from a linked origin and a link followed after a search.
fn required(map: &Map, first: Thing, rule: &Rule, links_known: bool) -> Result<BTreeSet<Thing>, &'static str> {
  let mut all = BTreeSet::from([first]);
  let mut frontier = vec![first];
  for step in rule.steps {
    let mut found = BTreeSet::new();
    while let Some(from) = frontier.pop() {
      match *step {
        Step::Near(kind) => {
          let positions = map.ecef(from);
          if positions.is_empty() {
            return Err("unknown search origin");
          }
          let candidates = map.tree().around(positions, rule.reach_um / 1e6 + 0.001);
          found.extend(candidates.into_iter().filter(|&t| map.kind(t) == kind));
        }
        Step::Links(property) | Step::Closure(property) => {
          if !links_known && map.schema.properties[property].reverse_of.is_some() {
            return Err("unknown incoming links");
          }
          for &to in map.links(from, property).ok_or("unknown links")? {
            if map.kind(to) == NOT_HERE {
              return Err("missing target");
            }
            if found.insert(to) && matches!(step, Step::Closure(_)) {
              frontier.push(to);
            }
          }
        }
      }
    }
    all.extend(&found);
    frontier = found.into_iter().collect();
  }
  Ok(all)
}

impl Plan {
  pub fn new(engine: &Engine, rows: &Rows, cuts: &Cuts) -> Self {
    let map = load(engine, rows);
    let links_known = Engine::incoming_known(&map);
    let mut unknown = Report::new();
    let revisions = inventory(rows);
    let run = digest(json!([engine.schema.digest, digest(include_str!("rules.rs")), cuts, revisions]).to_string());
    let mut tiles: BTreeMap<Tile, Tasks> = BTreeMap::new();
    for job in engine.jobs(&map) {
      let owner = tile(cuts, &rows[&job.1].1["at"][0]);
      let first = map.ids.find(&job.1).unwrap();
      let needs = match required(&map, first, &engine.rules[&job.0], links_known) {
        Ok(ids) => ids,
        Err(reason) => {
          unknown.insert(job, Err(reason));
          continue;
        }
      };
      let need = needs
        .into_iter()
        .map(|thing| {
          let id = map.id(thing);
          (id.to_owned(), revisions[id].clone())
        })
        .collect();
      assert!(tiles.entry(owner).or_default().insert(job, need).is_none());
    }
    Self { run, tiles, unknown }
  }

  pub fn shipment(&self, tile: Tile, rows: &Rows) -> Rows {
    let ids: BTreeSet<_> = self.tiles[&tile].values().flat_map(|need| need.keys()).collect();
    ids.into_iter().map(|id| (id.clone(), rows[id].clone())).collect()
  }

  pub fn merge(&self, receipts: Vec<Receipt>) -> Result<Finished<'_>, &'static str> {
    let mut out = self.unknown.clone();
    let mut seen = BTreeSet::new();
    for receipt in receipts {
      if receipt.run != self.run {
        return Err("stale piece");
      }
      if !seen.insert(receipt.tile) {
        return Err("repeated piece");
      }
      let tasks = self.tiles.get(&receipt.tile).ok_or("unplanned piece")?;
      if !valid_rows(tasks, &receipt.have) {
        return Err("unexpected or stale row");
      }
      for (job, answer) in receipt.answers {
        let need = tasks.get(&job).ok_or("wrong owner")?;
        let answer = if covers(&receipt.have, need) {
          answer
        } else {
          Err("missing row")
        };
        assert!(out.insert(job, answer).is_none());
      }
    }
    for job in self.tiles.values().flat_map(|tasks| tasks.keys()) {
      out.entry(job.clone()).or_insert(Err("missing reply"));
    }
    Ok(Finished {
      plan: self,
      answers: out,
    })
  }

  // Only map rows change here. Recompute the lists, including empty searches
  // and reverse links. Retire old jobs by building the answer from the new set.
  pub fn take_unchanged(&mut self, previous: &Finished<'_>) -> Report {
    let mut reusable = Report::new();
    for (tile, tasks) in &mut self.tiles {
      tasks.retain(|job, need| {
        if previous.plan.tiles.get(tile).and_then(|t| t.get(job)) == Some(need) && previous.answers[job].is_ok() {
          reusable.insert(job.clone(), previous.answers[job].clone());
          return false;
        }
        true
      });
    }
    self.tiles.retain(|_, tasks| !tasks.is_empty());
    reusable
  }
}

fn covers(have: &Inventory, need: &Inventory) -> bool {
  need.iter().all(|(id, revision)| have.get(id) == Some(revision))
}

fn valid_rows(tasks: &Tasks, have: &Inventory) -> bool {
  // A stray row could enter a previously empty search or reverse list.
  let allowed: BTreeMap<_, _> = tasks.values().flatten().collect();
  have.iter().all(|(id, revision)| allowed.get(id) == Some(&revision))
}

pub fn work(engine: &Engine, run: &str, tile: Tile, tasks: &Tasks, rows: &Rows) -> Receipt {
  let have = inventory(rows);
  assert!(valid_rows(tasks, &have), "unexpected or stale row");
  let handle = session::with(|s| s.hold_map(load(engine, rows)));
  let mut answers = Report::new();
  for (job, need) in tasks {
    let answer = if covers(&have, need) {
      let (said, reads) = engine.judge(job);
      assert!(
        reads.iter().all(|id| need.contains_key(id)),
        "undeclared read in {job:?}"
      );
      Ok(said)
    } else {
      Err("missing row")
    };
    answers.insert(job.clone(), answer);
  }
  session::drop_map(handle);
  Receipt {
    run: run.to_owned(),
    tile,
    have,
    answers,
  }
}

//! A deliberately narrow Live experiment, kept out of the command.
//! These generated edits replace known rows in place. The example has
//! no profile, schema problems, omitted tables, stops or changes to ids.
//! Compare to a separate fresh process before accepting any timing.

use std::collections::BTreeMap;
use std::fs;
use std::io::BufReader;
use std::path::Path;
use std::time::Instant;

use loxodrome_engine::schema::Schema;
use loxodrome_engine::{judge, rows, session};
use serde_json::{Value, json};

use crate::{Host, NEXT, Rule, Sums, builds};

// Unlike a Python dictionary per job, a sequence with one terminator per
// owner fits in RAM. Store replies only where there was something to say.
#[derive(Default)]
struct Saved {
  inputs: Vec<u32>,
  replies: BTreeMap<u32, Value>,
}

fn start(rule: &mut Rule, n: usize) {
  rule.start().unwrap();
  rule.running.expect(n);
  rule.asked = Default::default();
}

fn owner(rule: &mut Rule, first: u32) -> Value {
  let first = first as i32;
  for at in 0..judge::judge_begin(rule.number, first) {
    let other = judge::judge_at(rule.number, first, at);
    if other != NEXT {
      rule.one(first, other).unwrap();
    }
  }
  judge::judge_said(rule.number).unwrap()
}

fn trace(rule: &mut Rule) -> Saved {
  let mut saved = Saved::default();
  let things = session::with(|s| s.map().unwrap().subjects(&rule.first_kinds()));
  start(rule, things.len());
  judge::judge_reads(rule.number, 1);
  for first in things {
    let mut said = owner(rule, first);
    saved.inputs.push(first);
    for read in said["reads"].as_array().unwrap() {
      let other = read.as_u64().unwrap() as u32;
      if first != other {
        saved.inputs.push(other);
      }
    }
    saved.inputs.push(u32::MAX);
    assert_eq!(said["not_in_data"], json!({}));
    if !said["findings"][0].is_null() || !said["gaps"][0].is_null() {
      said.as_object_mut().unwrap().remove("reads");
      saved.replies.insert(first, said);
    }
  }
  judge::judge_reads(rule.number, 0);
  saved
}

fn replay(rule: &mut Rule, mut saved: Saved, changed: &[u32], total: usize, sums: &mut Sums) -> (usize, usize) {
  let mut dirty = vec![false; total];
  for &thing in changed {
    dirty[thing as usize] = true;
    // Include new candidates of previously empty searches.
    for nearby in judge::judge_near(rule.number, thing as i32).unwrap() {
      dirty[nearby as usize] = true;
    }
  }
  let jobs = saved.inputs.split(|&v| v == u32::MAX).filter(|row| !row.is_empty());
  let mut counts = (0, 0);
  start(rule, saved.inputs.iter().filter(|&&v| v == u32::MAX).count());
  for deps in jobs {
    let first = deps[0];
    counts.0 += 1;
    let answer = if deps.iter().any(|&v| dirty[v as usize]) {
      counts.1 += 1;
      Some(owner(rule, first))
    } else {
      saved.replies.remove(&first)
    };
    if let Some(said) = answer {
      sums.add(said);
    }
  }
  assert!(rule.notes().is_empty());
  counts
}

#[test]
#[ignore = "needs the generated country, edit and a full second-night report"]
fn second_night() {
  let root = Path::new("../target/full");
  let n = std::env::var("ROWS").unwrap();
  let total = n.parse::<usize>().unwrap();
  let country = root.join("country");
  let schema = fs::read_to_string(country.join("schema.json")).unwrap();
  let host = Host::new().unwrap();
  let mut files: Vec<_> = fs::read_dir(country.join("modules"))
    .unwrap()
    .map(|p| p.unwrap().path())
    .collect();
  files.sort();
  let mut rules = Vec::new();
  for file in files {
    let mut rule = Rule::new(&host, &schema, &fs::read(file).unwrap(), &[]).unwrap();
    rule.lay(&schema, "", "").unwrap();
    assert!(rule.check().unwrap().is_empty());
    rules.push(rule);
  }
  assert_eq!(rules.len(), 60);
  let file = fs::File::open(root.join(format!("{n}.lox"))).unwrap();
  let map = rows::packed::open(Schema::read(&schema).unwrap(), BufReader::new(file), || || ()).unwrap();
  assert_eq!(map.ids.count(), total);
  assert!(map.validation("").unwrap().findings.is_empty());
  map.tree();
  let held = session::with(|s| s.hold_map(map));

  // The settings cache used by watch. Even unchanged readings must be
  // reconsidered against limits. A changed map invalidates all readings.
  let sign = rules.iter().find(|r| r.id() == "sign.mount").unwrap();
  let mut watch = sign.again(&schema, &sign.section).unwrap();
  watch.remember(true);
  let before = Instant::now();
  let first = watch.all().unwrap();
  let calls = watch.asked().judged;
  let measured = before.elapsed();
  watch.lay(&schema, "", "").unwrap();
  let same = Instant::now();
  assert_eq!(watch.all().unwrap(), first);
  assert_eq!(watch.asked().judged, 0);
  eprintln!(
    "settings {calls} calls in {measured:?}, 0 calls in {:?}",
    same.elapsed()
  );

  let before = Instant::now();
  let saved: Vec<_> = rules.iter_mut().map(trace).collect();
  eprintln!("first night with dependencies {:?}", before.elapsed());
  let next = Instant::now();
  let edit = fs::read_to_string(root.join(format!("edit{n}.json"))).unwrap();
  let (changed, came) = session::with(|s| {
    let map = s.map_mut().unwrap();
    let change = rows::edit(map, &edit).unwrap();
    assert_eq!(map.ids.count(), total);
    assert!(map.validation("").unwrap().findings.is_empty());
    map.tree();
    change
  });
  assert_eq!(came.len(), total / 100);
  assert_eq!(changed, came);
  eprintln!("edit and indexes {:?}", next.elapsed());
  let mut main = Sums::default();
  let mut tried = Sums::default();
  let mut all = (0, 0);
  for (rule, old) in rules.iter_mut().zip(saved) {
    let sums = if rule.is_on_trial() { &mut tried } else { &mut main };
    let (jobs, refreshed) = replay(rule, old, &changed, total, sums);
    eprintln!("{} {refreshed}/{jobs}", rule.id());
    all.0 += jobs;
    all.1 += refreshed;
  }
  let mut report = main.said();
  report["builds"] = builds(&rules);
  report["problems"] = json!([]);
  report["tried"] = tried.said();
  report["notes"] = json!([]);
  let data = format!("{report:#}\n");
  let elapsed = next.elapsed();
  let full = fs::read(root.join(format!("night{n}.report"))).unwrap();
  assert!(full == data.as_bytes(), "reused report differs from the fresh run");
  eprintln!("second night {}/{} in {elapsed:?}, exact match", all.1, all.0);
  drop(report);
  let after = Instant::now();
  assert_ne!(watch.all().unwrap(), first);
  assert_eq!(watch.asked().judged, calls);
  eprintln!("settings cache after edit {calls} calls in {:?}", after.elapsed());
  session::drop_map(held);
}

//! A small function host like engine/src/judge_tests.rs. The extra steps live
//! beside the rule. The engine only sees the existing contract.
use std::collections::{BTreeMap, BTreeSet};

use loxodrome_engine::judge::{
  judge_at, judge_begin, judge_gap, judge_measured, judge_reads, judge_said, open_rule, rule_facts, rule_texts,
};
use loxodrome_engine::map::Map;
use loxodrome_engine::schema::Schema;
use loxodrome_engine::session::{
  area_holds, crossings, kind, line_length, link_at, link_count, list_add, list_at, list_count, list_new, name,
  near_thing, number_of, place_distance, place_on, with,
};
use serde_json::{Value, json};

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Check {
  High,
  Long,
  Alone,
  Crowd,
  Triangle,
  Cross,
  Inside,
  Jump,
  Incoming,
  Walk,
  Via,
  Group,
}

#[derive(Debug)]
pub enum Step {
  Near(u8),
  Links(usize), // also covers a property turned around by the schema
  Closure(usize),
}

pub struct Rule {
  handle: i32,
  pub kind: u8,
  pub reach_um: f64,
  pub steps: &'static [Step],
}

pub struct Engine {
  pub schema: Schema,
  pub rules: BTreeMap<Check, Rule>,
}

pub type Job = (Check, String);

const SCORE: usize = 0;
const NEXT: usize = 1;
const PREVIOUS: usize = 2;
const MEMBERS: usize = 3;
const MARK: u8 = 0;
const PATH: u8 = 1;

impl Engine {
  pub fn new() -> Self {
    use Check::*;
    use Step::*;
    let layout = loxodrome_schema::read("schema.toml", include_str!("../schema.toml"))
      .unwrap()
      .json();
    let schema = Schema::read(&layout).unwrap();
    assert_eq!(schema.table(MARK), "mark");
    assert_eq!(schema.table(PATH), "path");
    let columns: Vec<_> = schema.properties.iter().map(|p| p.column()).collect();
    assert_eq!(columns, ["mark.score", "mark.next", "mark.previous", "group.members"]);

    // Body, first kind, maximum, reach in metres, and how to get its inputs.
    let specs: [(Check, &str, i32, i32, &'static [Step]); 12] = [
      (High, "mark", 5, 0, &[]),
      (Long, "path", 50, 0, &[]),
      (Alone, "mark", 0, 10, &[Near(MARK)]),
      (Crowd, "mark", 2, 17, &[Near(MARK)]),
      (Triangle, "mark", 0, 12, &[Near(MARK)]),
      (Cross, "path", 0, 1, &[Near(PATH)]),
      (Inside, "zone", 1, 2, &[Near(MARK)]),
      (Jump, "mark", 25, 0, &[Links(NEXT)]),
      (Incoming, "mark", 1, 0, &[Links(PREVIOUS)]),
      (Walk, "mark", 3, 0, &[Closure(NEXT)]),
      (Via, "mark", 5, 9, &[Near(MARK), Links(NEXT)]),
      (Group, "group", 1, 15, &[Links(MEMBERS), Near(MARK)]),
    ];
    let mut rules = BTreeMap::new();
    for (check, kind, max, reach_m, steps) in specs {
      let link = match check {
        Jump => Some("next"),
        Group => Some("members"),
        _ => None,
      };
      let id = format!("{kind}.{check:?}").to_lowercase();
      let section = json!({
        "format": 1, "words_of_core": 1, "schema": schema.digest,
        "rule": { "id": id, "version": 1, "text": id, "kind": kind, "link": link,
          "reach": (reach_m > 0).then(|| json!({"count":reach_m, "unit":"m", "of":"Length"})),
          "limit": {"name":"max_count", "value": max, "stricter":1, "why":"Exercise both outcomes"} }
      });
      let handle = open_rule(&layout, &section.to_string(), "", "").unwrap();
      let facts = rule_facts(handle).unwrap();
      let kind = facts["kinds"][0].as_u64().unwrap() as u8;
      let reach_um = facts["reach_um"].as_f64().unwrap_or_default();
      assert_eq!(judge_reads(handle, 1), 0);
      rules.insert(
        check,
        Rule {
          handle,
          kind,
          reach_um,
          steps,
        },
      );
    }
    Self { schema, rules }
  }

  // An omitted outgoing list can hide an incoming link anywhere.
  pub fn incoming_known(map: &Map) -> bool {
    map.things(MARK).all(|n| map.links(n, NEXT).is_some())
  }

  pub fn jobs(&self, map: &Map) -> Vec<Job> {
    self
      .rules
      .iter()
      .flat_map(|(&check, rule)| {
        map
          .things(rule.kind)
          .map(move |first| (check, map.id(first).to_owned()))
      })
      .collect()
  }

  // One batch includes all occurrences of each link from first, even repeats.
  pub fn judge(&self, (check, id): &Job) -> (Value, BTreeSet<String>) {
    let rule = &self.rules[check];
    let first = with(|s| s.map().unwrap().ids.find(id).unwrap() as i32);
    let handle = rule.handle;
    rule_texts(handle).unwrap();
    for at in 0..judge_begin(handle, first) {
      let other = judge_at(handle, first, at);
      if other == -2 {
        continue;
      }
      match measure(*check, first, other, rule.reach_um) {
        Ok((value, place)) => {
          judge_measured(handle, value, place);
        }
        Err(Gap::Target(id)) => {
          judge_gap(handle, 2, 1, id, 0);
        }
        Err(Gap::Score(id)) => {
          judge_gap(handle, 0, 2, id, SCORE as i32);
        }
      }
    }
    let mut said = judge_said(handle).unwrap();
    let reads = said.as_object_mut().unwrap().remove("reads").unwrap();
    let ids = with(|s| {
      reads
        .as_array()
        .unwrap()
        .iter()
        .map(|n| s.map().unwrap().id(n.as_u64().unwrap() as u32).to_owned())
        .collect()
    });
    (said, ids)
  }
}

fn near(first: i32, kind: u8, within_um: f64) -> Vec<i32> {
  let kinds = list_new();
  list_add(kinds, kind.into());
  let list = near_thing(first, kinds, within_um);
  assert!(list >= 0);
  (0..list_count(list)).map(|i| list_at(list, i) as i32).collect()
}

fn links(first: i32, property: usize) -> Vec<i32> {
  let count = link_count(first, property as i32);
  assert!(count >= 0); // every synthetic row supplies its link list
  (0..count).map(|i| link_at(first, property as i32, i)).collect()
}

enum Gap {
  Score(i32),
  Target(i32),
}

fn score(mark: i32) -> Result<f64, Gap> {
  let n = number_of(mark, SCORE as i32);
  if n.is_nan() { Err(Gap::Score(mark)) } else { Ok(n) }
}

// Value and where to show it, or a reason for no verdict.
fn measure(check: Check, first: i32, other: i32, reach_um: f64) -> Result<(f64, i32), Gap> {
  use Check::*;
  let marks = || near(first, MARK, reach_um);
  let count = match check {
    High => return Ok((score(first)?, -1)),
    Long => return Ok((line_length(first) / 1e6, -1)),
    Alone => usize::from(marks().is_empty()),
    Crowd => marks().len(),
    Triangle => {
      if let [a, b, ..] = marks()[..] {
        name(a);
        name(b);
        return Ok((1.0, place_on(b, 0)));
      }
      0
    }
    Cross => near(first, PATH, reach_um)
      .into_iter()
      .map(|line| {
        let hits = crossings(first, line);
        assert!(hits >= 0);
        list_count(hits) as usize
      })
      .sum(),
    Inside => marks()
      .into_iter()
      .filter(|&m| area_holds(first, place_on(m, 0)) == 1)
      .count(),
    Jump => return Ok((place_distance(place_on(first, 0), place_on(other, 0)) / 1e6, -1)),
    Incoming => links(first, PREVIOUS).len(),
    Walk => {
      let mut seen = BTreeSet::new();
      let mut todo = vec![first];
      while let Some(one) = todo.pop() {
        if kind(one) < 0 {
          return Err(Gap::Target(one));
        }
        if seen.insert(one) {
          todo.extend(links(one, NEXT));
        }
      }
      seen.len() - 1
    }
    Via => {
      // Read beyond the search circle by following the nearest mark's link.
      if let Some(&a) = marks().first()
        && let Some(&b) = links(a, NEXT).first()
      {
        if kind(b) < 0 {
          return Err(Gap::Target(b));
        }
        name(a);
        name(b);
        return Ok((score(b)?, place_on(b, 0)));
      }
      0
    }
    Group => return Ok((near(other, MARK, reach_um).len() as f64, place_on(other, 0))),
  };
  Ok((count as f64, -1))
}

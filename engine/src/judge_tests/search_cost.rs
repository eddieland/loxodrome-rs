//! Same point search and count on a complete map and a partial survey.
use std::time::Instant;

use super::*;
use crate::session::{drop_map, list_add, list_count};

const N: usize = 10_000;

fn search_rule() -> (Value, i32) {
  let mut layout = schema();
  layout["kinds"][8]["properties"][0]["required"] = json!(false);
  let layout = signed(layout);
  let section = json!({"format":crate::FORMAT,"words_of_core":crate::rule::WORDS,"schema":layout["digest"],
    "rule":{"numbers":[],"id":"left.count","version":1,"kind":"left","text":"Count nearby seats.",
      "limit":{"name":"max_count","value":0,"stricter":1,"why":"Keep clear"},
      "reach":{"count":1000000,"unit":"um","of":"Length"}}});
  let rule = open_rule(&layout.to_string(), &section.to_string(), "", "").unwrap();
  crate::judge::judge_passes(rule, 1);
  (layout, rule)
}

#[test]
fn incomplete_search() {
  let (layout, rule) = search_rule();
  let mut map = Map::new(Schema::read(&layout.to_string()).unwrap()).unwrap();
  edit(
    &mut map,
    &json!({"crs":"OGC:CRS84","left":[{"id":"post","plan":[0,0]}],
    "right":[{"id":"Z"},{"id":"A","plan":null}]})
    .to_string(),
  )
  .unwrap();
  let handle = with(|s| s.hold_map(map));
  judge(rule, &[3], |post, _| {
    let kinds = list_new();
    list_add(kinds, 4.);
    Some(list_count(near_thing(post, kinds, 1e6)).into())
  });
  let report = judge_said(rule).unwrap();
  assert_eq!(report["passed"], json!([]));
  assert_eq!(report["gaps"].as_array().unwrap().len(), 1);
  assert_eq!(report["gaps"][0]["about"], "A");
  drop_map(handle);
  drop_rule(rule);
}

#[test]
#[ignore = "Time repeated searches on an otherwise idle machine"]
fn optional_search_cost() {
  let (layout, rule) = search_rule();
  let posts: Vec<_> = (0..N)
    .map(|i| json!({"id":format!("p{i}"),"plan":[i*20000,0]}))
    .collect();
  for missing in [0, 1, N] {
    let mut map = Map::new(Schema::read(&layout.to_string()).unwrap()).unwrap();
    let mut seats: Vec<_> = (0..N)
      .map(|i| json!({"id":format!("b{i}"),"plan":[i*20000,12000]}))
      .collect();
    seats.extend((0..missing).map(|i| json!({"id":format!("z{i}")})));
    edit(
      &mut map,
      &json!({"crs":"OGC:CRS84","left":posts,"right":seats}).to_string(),
    )
    .unwrap();
    let owners = map.things(3).collect::<Vec<_>>();
    assert_eq!(owners.len(), N);
    let handle = with(|s| s.hold_map(map));
    let mut times = Vec::new();
    let mut counts = (0, 0);
    for run in 0..12 {
      let start = Instant::now();
      for &first in &owners {
        let first = first as i32;
        assert_eq!(judge_begin(rule, first), 1);
        assert_eq!(judge_at(rule, first, 0), -1);
        let kinds = list_new();
        list_add(kinds, 4.);
        let found = near_thing(first, kinds, 1e6);
        assert!(found >= 0);
        assert!(judge_measured(rule, list_count(found).into(), -1) >= 0);
      }
      let report = judge_said(rule).unwrap();
      if run > 0 {
        times.push(start.elapsed().as_secs_f64() * 1000.);
      }
      counts = (
        report["passed"].as_array().unwrap().len(),
        report["gaps"].as_array().unwrap().len(),
      );
      assert_eq!(counts.0 + counts.1, N);
    }
    times.sort_by(f64::total_cmp);
    println!(
      "missing={missing} passed={} gaps={} median_ms={:.3}",
      counts.0,
      counts.1,
      times[times.len() / 2]
    );
    drop_map(handle);
  }
  drop_rule(rule);
}

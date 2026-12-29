//! Compare the preview with ordinary judgements on the same readings.

use serde_json::json;

use super::{NUMBERS, map, numbered, on, open, section};
use crate::judge::{drop_rule, judge_at, judge_measured, judge_passes, judge_said, open_rule, preview};
use crate::session::place_on;

#[test]
fn preview_matches_both_runs_at_adjacent_readings_and_bounds() {
  map(&json!({"line":[{"id":"L","plan":[[0,0,null],[9,0,null]]}],"thing":[{"id":"A"}]}));
  let edge = 100_000_f64;
  for (direction, strict) in [(1, false), (-1, false), (1, true), (-1, true)] {
    let mut said = section();
    said["rule"]["exceptions"] = json!([]);
    said["rule"]["limit"]["stricter"] = json!(direction);
    said["rule"]["limit"]["break_at"] = json!(strict);
    let old = open(&said).unwrap();
    said["rule"]["limit"]["exact"] = json!(true);
    let new = open(&said).unwrap();
    for value in [
      edge - 500.,
      edge - 300.,
      edge.next_down(),
      edge,
      edge.next_up(),
      edge + 300.,
      edge + 500.,
    ] {
      for bound in [-1, 0, 1] {
        let run = |rule, observe| {
          if observe {
            preview::start(rule).unwrap();
          }
          judge_passes(rule, 1);
          assert_eq!(judge_at(rule, 1, 0), -1);
          if bound != 0 {
            crate::session::rule_bound(bound, 3, 1);
          }
          let status = ["pass", "finding", "gap"][judge_measured(rule, value, place_on(0, 0)) as usize];
          (status, judge_said(rule).unwrap())
        };
        let (before, mut report) = run(old, true);
        let preview = report.as_object_mut().unwrap().remove("exact_preview").unwrap();
        assert_eq!(report, run(old, false).1);
        let (exact, _) = run(new, false);
        let changes = preview["changes"].as_array().unwrap();
        assert_eq!(changes.len(), usize::from(before != exact));
        if before != exact {
          assert_eq!(changes[0]["before"]["status"], before);
          assert_eq!(changes[0]["exact"]["status"], exact);
          assert_eq!(changes[0]["limits"][0]["measured"].as_f64(), Some(value / 1000.));
        }
      }
    }
    drop_rule(old);
    drop_rule(new);
  }
}

#[test]
fn preview_keeps_a_switch_of_winning_limit_and_both_band_edges() {
  let mut said = numbered();
  said["rule"]["limit"]["break_at"] = json!(true);
  said["rule"]["numbers"][1] = json!({"name":"low_mm","stricter":1,"upper":"high_mm","of":"Length"});
  let file = format!(
    "{}\nhigh_mm={{value=5,why='room'}}",
    NUMBERS.replace("max_posts", "low_mm")
  );
  let filled = crate::settings::fill(&on().to_string(), &said.to_string(), &file).unwrap();
  let rule = open_rule(&on().to_string(), &filled, "", "").unwrap();
  map(&json!({"line":[{"id":"L","plan":[[0,0,null],[9,0,null]]}],"thing":[{"id":"A"}]}));
  preview::start(rule).unwrap();
  for value in [2200., 4800.] {
    assert_eq!(judge_at(rule, 1, 0), -1);
    assert_eq!(crate::session::rule_also(1, value), 0);
    assert_eq!(judge_measured(rule, 100_200., place_on(0, 0)), 1);
  }
  let report = judge_said(rule).unwrap();
  let preview = &report["exact_preview"];
  assert_eq!(preview["limits"].as_array().unwrap().len(), 2);
  assert_eq!(preview["limits"][1]["changed"], 2);
  for (i, reading) in [2.2, 4.8].into_iter().enumerate() {
    let change = &preview["changes"][i];
    assert_eq!(change["key"], "thing.wide/A");
    assert_eq!(change["occurrence"], i + 1);
    assert_eq!(change["before"]["limit"]["name"], "min_width_mm");
    assert_eq!(change["exact"]["limit"]["name"], "low_mm");
    assert_eq!(change["limits"][1]["measured"], reading);
    assert_eq!(change["limits"][1]["upper"]["value"], 5);
  }
}

#[test]
fn preview_discards_partial_changes_if_the_exact_run_would_stop() {
  let rule = open(&section()).unwrap();
  map(&json!({"line":[{"id":"L","plan":[[0,0,null],[9,0,null]]}],"thing":[{"id":"A","sort":"x","likes":[]}]}));
  preview::start(rule).unwrap();
  for placed in [true, false] {
    assert_eq!(judge_at(rule, 1, 0), -1);
    assert_eq!(
      judge_measured(rule, 49_900., if placed { place_on(0, 0) } else { -1 }),
      0
    );
  }
  let report = judge_said(rule).unwrap();
  let preview = &report["exact_preview"];
  assert!(preview["unavailable"].as_str().unwrap().contains("thing.wide/A"));
  assert!(preview.get("changes").is_none());
}

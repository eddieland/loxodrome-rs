use serde_json::json;

use super::*;
use crate::maps::at;
use crate::rules::Check::*;

fn marks(points: &[(&str, i64, &[&str])]) -> Rows {
  points
    .iter()
    .map(|&(id, x, next)| {
      (
        id.to_owned(),
        ("mark", json!({"id":id, "at":[at(0,x)], "next":next, "score":6})),
      )
    })
    .collect()
}

fn checked(engine: &Engine, rows: &Rows, cuts: &Cuts) -> Report {
  let plan = Plan::new(engine, rows, cuts);
  let report = plan.merge(pieces(engine, &plan, rows)).unwrap().answers;
  same(0, &whole(engine, rows), &report);
  report
}

#[test]
fn equal_printed_keys_are_three_occurrences() {
  let engine = Engine::new();
  let rows = marks(&[
    ("a", -50, &["b/c", "b/c"]),
    ("b/c", 40, &[]),
    ("a/b", 50, &["c"]),
    ("c", -40, &[]),
  ]);
  let report = checked(&engine, &rows, &[vec![], vec![0]]);
  let jumps = |id: &str| findings(report[&(Jump, id.into())].as_ref().unwrap());
  assert_eq!((jumps("a").len(), jumps("a/b").len()), (2, 1));
  assert_eq!(jumps("a")[0]["key"], jumps("a/b")[0]["key"]);
  assert_ne!(jumps("a")[0]["subjects"], jumps("a/b")[0]["subjects"]);
}

#[test]
fn a_crossing_beyond_the_owners_margin_with_no_vertex_near_it() {
  let engine = Engine::new();
  let mut rows = Rows::new();
  rows.insert(
    "east".into(),
    ("path", json!({"id":"east", "at":[at(0,-90), at(0,90)]})),
  );
  rows.insert(
    "north".into(),
    ("path", json!({"id":"north", "at":[at(-50,80), at(50,80)]})),
  );
  let report = checked(&engine, &rows, &[vec![0], vec![0]]);
  for id in ["east", "north"] {
    let found = findings(report[&(Cross, id.into())].as_ref().unwrap());
    assert_eq!(found[0]["measured"], 1);
  }
}

#[test]
fn missing_incoming_source_is_not_a_shorter_list() {
  let engine = Engine::new();
  let rows = marks(&[("a", -90, &["c"]), ("b", -80, &["c"]), ("c", 0, &[])]);
  let plan = Plan::new(&engine, &rows, &[vec![], vec![0]]);
  let owner = [0, 1];
  let mut shipment = plan.shipment(owner, &rows);
  shipment.remove("a").unwrap();
  let job = (Incoming, "c".into());
  assert_eq!(findings(whole(&engine, &rows)[&job].as_ref().unwrap()).len(), 1);
  assert!(findings(whole(&engine, &shipment)[&job].as_ref().unwrap()).is_empty());
  let receipt = work(&engine, &plan.run, owner, &plan.tiles[&owner], &shipment);
  let answer = plan.merge(vec![receipt]).unwrap().answers;
  assert_eq!(answer[&job], Err("missing row"));
  assert_eq!(answer[&(High, "a".into())], Err("missing reply"));
  assert!(answer[&(High, "c".into())].is_ok());
}

#[test]
fn an_empty_search_becomes_nonempty() {
  let engine = Engine::new();
  let mut rows = marks(&[("a", 0, &[]), ("b", -90, &[])]);
  let cuts = [vec![], vec![0]];
  let old = Plan::new(&engine, &rows, &cuts);
  let before = old.merge(pieces(&engine, &old, &rows)).unwrap();
  same(0, &whole(&engine, &rows), &before.answers);
  let job = (Alone, "a".into());
  assert_eq!(findings(before.answers[&job].as_ref().unwrap()).len(), 1);
  rows.get_mut("b").unwrap().1["at"] = json!([at(0, -1)]);
  let mut new = Plan::new(&engine, &rows, &cuts);
  let mut kept = new.take_unchanged(&before);
  assert!(!kept.contains_key(&job));
  kept.extend(new.merge(pieces(&engine, &new, &rows)).unwrap().answers);
  same(0, &whole(&engine, &rows), &kept);
  assert!(findings(kept[&job].as_ref().unwrap()).is_empty());
}

#[test]
fn receipts_must_fit_the_plan_even_for_a_pass() {
  let engine = Engine::new();
  let rows = marks(&[("a", 0, &[]), ("b", -1, &[])]);
  let plan = Plan::new(&engine, &rows, &[vec![], vec![0]]);
  let replies = pieces(&engine, &plan, &rows);
  let mut one = replies[0].clone();
  let job = (Alone, "a".into());
  let pass = one.answers.remove(&job).unwrap();
  assert!(findings(pass.as_ref().unwrap()).is_empty());
  assert_eq!(
    plan.merge(vec![one.clone()]).unwrap().answers[&job],
    Err("missing reply")
  );
  assert_eq!(plan.merge(vec![one.clone(), one.clone()]), Err("repeated piece"));
  one.run.push('x');
  assert_eq!(plan.merge(vec![one]), Err("stale piece"));
  let mut wrong = replies[1].clone();
  wrong.answers.insert(job.clone(), pass);
  assert_eq!(plan.merge(vec![wrong]), Err("wrong owner"));
  let mut missing = replies[0].clone();
  missing.have.remove("b").unwrap();
  assert_eq!(plan.merge(vec![missing]).unwrap().answers[&job], Err("missing row"));
  let mut stale = replies[0].clone();
  stale.have.insert("a".into(), "old".into());
  assert_eq!(plan.merge(vec![stale]), Err("unexpected or stale row"));
}

#[test]
fn random_cuts_missing_rows_and_edits() {
  let totals = experiment(98765, 24);
  assert!(totals.lost > 0 && totals.copies > 0 && totals.unexpected > 0);
  assert!(totals.withheld > 0 && totals.withheld < totals.jobs);
  assert!(totals.rerun > 0 && totals.rerun < totals.after);
}

#[test]
fn no_certificate_for_a_broken_chain_or_an_unknown_reverse_list() {
  let engine = Engine::new();
  let mut rows = marks(&[("a", 0, &["b"]), ("b", 90, &["absent"]), ("c", -90, &[])]);
  rows.get_mut("c").unwrap().1.as_object_mut().unwrap().remove("next");
  let plan = Plan::new(&engine, &rows, &[vec![], vec![0]]);
  let report = plan.merge(pieces(&engine, &plan, &rows)).unwrap().answers;
  assert_eq!(report[&(Walk, "a".into())], Err("missing target"));
  assert_eq!(report[&(Jump, "c".into())], Err("unknown links"));
  assert_eq!(report[&(Incoming, "a".into())], Err("unknown incoming links"));
  assert!(report[&(Jump, "a".into())].is_ok());
}

#[test]
fn a_previous_answer_must_belong_to_the_previous_plan() {
  let engine = Engine::new();
  let cuts = [vec![], vec![]];
  let mut rows = marks(&[("a", 0, &[])]);
  let first = Plan::new(&engine, &rows, &cuts);
  let stale = first.merge(pieces(&engine, &first, &rows)).unwrap();
  rows.get_mut("a").unwrap().1["score"] = json!(3);
  let second = Plan::new(&engine, &rows, &cuts);
  let current = second.merge(pieces(&engine, &second, &rows)).unwrap();
  let job = (High, "a".into());
  assert_ne!(stale.answers[&job], current.answers[&job]);

  // Only the second run saw this score.
  let next = || Plan::new(&engine, &rows, &cuts);
  assert!(!next().take_unchanged(&stale).contains_key(&job));
  assert_eq!(next().take_unchanged(&current)[&job], current.answers[&job]);
}

#[test]
fn an_undeclared_search_can_pass_every_receipt_check() {
  let mut engine = Engine::new();
  engine.rules.retain(|&check, _| check == Alone);
  engine.rules.get_mut(&Alone).unwrap().steps = &[];
  let rows = marks(&[("a", -1, &[]), ("b", 1, &[])]);
  let plan = Plan::new(&engine, &rows, &[vec![], vec![0]]);
  let job = (Alone, "a".into());
  let split = plan.merge(pieces(&engine, &plan, &rows)).unwrap().answers;
  assert!(findings(whole(&engine, &rows)[&job].as_ref().unwrap()).is_empty());
  assert_eq!(findings(split[&job].as_ref().unwrap()).len(), 1);
}

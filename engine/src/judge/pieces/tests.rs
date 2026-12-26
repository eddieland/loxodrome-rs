use super::*;
use crate::tests::{schema, signed};

fn spec(layout: &Value, links: Vec<usize>, reach_um: Option<u64>) -> Inputs {
  Inputs {
    id: "line.ends".into(),
    version: 1,
    kinds: vec![0],
    each: None,
    links,
    limits_by: vec![],
    reach_um,
    trial: false,
    schema: layout["digest"].as_str().unwrap().into(),
    edition: "test".into(),
  }
}

#[test]
fn a_line_through_ten_pieces_meets_another_far_from_every_endpoint() {
  let layout = schema();
  let mut lines = vec![json!({"id":"long","at":[[0,0],[0,9900000]]})];
  for i in 0..10 {
    let x = i * 1_000_000 + 500_000;
    lines.push(json!({"id":format!("cross{i}"),"at":[[-400000,x],[400000,x]]}));
  }
  let data = json!({"line":lines});
  let cuts = [vec![], (1..10).map(|i| i * 1_000_000).collect()];
  let plan = cut(
    &layout.to_string(),
    &data.to_string(),
    &[spec(&layout, vec![], Some(0))],
    &cuts,
    100,
  )
  .unwrap()
  .plan;
  assert_eq!(plan.pieces.len(), 10);
  let long = &plan.pieces[0].jobs[0];
  assert_eq!(long.need.len(), 11);
  assert!(long.need.contains(&"cross9".to_owned()));
  assert_eq!(plan.pieces[9].jobs[0].first, "cross9");
}

fn with_points() -> Value {
  let mut layout = schema();
  layout["kinds"][2]["shape"] = json!("point");
  signed(layout)
}

#[test]
fn one_way_cycle_unknown_incoming_and_budget() {
  let layout = with_points();
  let data = json!({"thing":[
    {"id":"a","at":[[0,-100000]],"likes":["b"]},
    {"id":"b","at":[[0,0]],"likes":["c"]},
    {"id":"c","at":[[0,100000]],"likes":["b"]},
    {"id":"d","at":[[0,100001]]}
  ]});
  let make = |links, cap| {
    let mut rule = spec(&layout, links, None);
    rule.kinds = vec![2];
    cut(&layout.to_string(), &data.to_string(), &[rule], &[vec![], vec![0]], cap)
      .unwrap()
      .plan
  };
  let plan = make(vec![2], 3);
  assert_eq!(plan.pieces[0].jobs[0].need, ["a", "b", "c"]);
  assert_eq!(plan.pieces[1].jobs[0].need, ["b", "c"]);
  let small = make(vec![2], 2);
  let hole = small.pieces[0].jobs[0].blocked.as_ref().unwrap();
  assert_eq!(hole.reason, "input_budget");
  assert_eq!(hole.missing, ["c"]);
  assert!(small.pieces[1].jobs[0].blocked.is_none());
  let back = make(vec![3], 10);
  let hole = back.pieces[0].jobs[0].blocked.as_ref().unwrap();
  assert_eq!(hole.reason, "unknown_incoming");
  assert_eq!(hole.missing, ["d"]);
}

#[test]
fn a_list_with_an_unknown_member_never_shrinks() {
  let layout = schema();
  let data = json!({"thing":[{"id":"a","likes":["b","lost"]},{"id":"b","likes":[]}]});
  let mut rule = spec(&layout, vec![], None);
  rule.kinds = vec![2];
  rule.each = Some(2);
  let plan = cut(&layout.to_string(), &data.to_string(), &[rule], &[vec![], vec![]], 10)
    .unwrap()
    .plan;
  assert_eq!(plan.pieces[0].jobs[0].blocked.as_ref().unwrap().missing, ["lost"]);
}

fn line_rule(layout: &Value) -> (i32, Inputs) {
  let section = json!({"format":1, "words_of_core":1, "schema":layout["digest"],
    "rule":{"id":"line.cross","version":1,"kind":"line","text":"Every crossing matters.",
    "limit":{"name":"max_count","value":0,"stricter":1,"why":"Keep lines apart"},
    "reach":{"count":1000,"unit":"um","of":"Length"}}});
  let number = crate::judge::open_rule(&layout.to_string(), &section.to_string(), "", "").unwrap();
  let module = Module {
    links: false,
    search: true,
    edition: "x".into(),
  };
  let spec = inputs(number, &module, &[], "", "", 1).unwrap();
  (number, spec)
}

fn worker(layout: &str, number: i32, rule: &Inputs, manifest: &Manifest, data: &[String]) -> Receipt {
  use crate::{judge, session};
  let mut work = prepare(layout, std::slice::from_ref(rule), manifest, data).unwrap();
  begin(number, rule).unwrap();
  for (index, first) in work.todo {
    let count = judge::judge_begin(number, first);
    assert_eq!(count, 1);
    assert_eq!(judge::judge_at(number, first, 0), -1);
    let kinds = session::list_new();
    session::list_add(kinds, 0.);
    let hits = session::near_thing(first, kinds, 1000.);
    assert!(judge::judge_measured(number, session::list_count(hits).into(), -1) >= 0);
    work
      .receipt
      .answers
      .push(finish(number, rule, &manifest.jobs[index], None));
  }
  session::drop_map(work.map);
  work.receipt
}

#[test]
fn damaged_pieces_never_erase_a_job() {
  let layout = schema();
  let (number, rule) = line_rule(&layout);
  let rules = std::slice::from_ref(&rule);
  let layout = layout.to_string();
  let data = json!({"line":[
    {"id":"east","at":[[0,-900000],[0,900000]]},
    {"id":"north","at":[[-500000,800000],[500000,800000]]},
    {"id":"alone","at":[[800000,-900000],[900000,-900000]]}
  ]});
  let mut cut = cut(&layout, &data.to_string(), rules, &[vec![], vec![0]], 100).unwrap();
  let pieces = &cut.plan.pieces;
  let all = || {
    pieces
      .iter()
      .zip(&cut.rows)
      .map(|(p, r)| worker(&layout, number, &rule, p, r))
      .collect::<Vec<_>>()
  };
  let parts = all();
  let joined = |parts| merge(&[number], rules, &cut.plan, parts);
  let jobs = joined(parts).unwrap().jobs;
  assert_eq!(jobs.len(), 3);
  assert_eq!(jobs[0].status, Status::Findings);
  assert_eq!(jobs[2].status, Status::Passed);
  let mut data = cut.rows[0].clone();
  data.retain(|row| !row.contains("north"));
  let r = worker(&layout, number, &rule, &pieces[0], &data);
  let jobs = joined(vec![r]).unwrap().jobs;
  assert_eq!(jobs[0].missing, ["north"]);
  assert_eq!(jobs[1].reason.as_deref(), Some("missing_piece"));
  assert_eq!(jobs[2].status, Status::Passed);
  data[0] = data[0].replace("900000", "900001");
  assert!(prepare(&layout, rules, &pieces[0], &data).is_err());
  let mut receipts = all();
  receipts[0].have.remove("north");
  assert_eq!(joined(receipts).unwrap().jobs[0].missing, ["north"]);
  let mut receipts = all();
  receipts[0].answers.pop();
  assert_eq!(
    joined(receipts).unwrap().jobs[2].reason.as_deref(),
    Some("missing_reply")
  );
  let mut receipts = all();
  receipts.push(all().remove(0));
  assert!(joined(receipts).is_err());
  let mut receipts = all();
  receipts[0].run.push('x');
  assert!(joined(receipts).is_err());
  let mut receipts = all();
  let wrong = receipts[0].answers.pop().unwrap();
  receipts[1].answers.push(wrong);
  assert!(joined(receipts).is_err());
  cut.plan.pieces.pop();
  assert!(merge(&[number], rules, &cut.plan, vec![]).is_err());
}

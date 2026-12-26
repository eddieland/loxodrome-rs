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

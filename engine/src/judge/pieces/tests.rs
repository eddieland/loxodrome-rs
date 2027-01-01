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
    record_passes: false,
    record_skips: false,
    schema: layout["digest"].as_str().unwrap().into(),
    edition: "test".into(),
    texts: vec![],
  }
}

#[test]
fn a_line_through_ten_pieces_meets_another_far_from_every_endpoint() {
  let layout = schema();
  let mut lines = vec![json!({"id":"long","plan":[[0,0,null],[9900000,0,null]]})];
  for i in 0..10 {
    let x = i * 1_000_000 + 500_000;
    lines.push(json!({"id":format!("cross{i}"),"plan":[[x,-400000,null],[x,400000,null]]}));
  }
  let data = json!({"crs":"OGC:CRS84","line":lines});
  let cuts = [(1..10).map(|i| i * 1_000_000).collect(), vec![]];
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
  layout["kinds"][2]["is"] = json!(["has_point"]);
  signed(layout)
}

#[test]
fn incoming_order_survives_delivery_and_a_cut() {
  use crate::session::{self, incoming, list_at, list_count};

  let layout = with_points();
  let mut rule = spec(&layout, vec![3], None);
  rule.kinds = vec![2];
  let rules = [rule];
  let data = json!({"crs":"OGC:CRS84","thing":[
    {"id":"Z","plan":[10,0],"likes":["X","X"]},
    {"id":"A","plan":[20,0],"likes":["X"]},
    {"id":"X","plan":[-20,0],"likes":[]}
  ]});
  let layout = layout.to_string();
  let mut cut = cut(&layout, &data.to_string(), &rules, &[vec![0], vec![]], 3).unwrap();
  assert_eq!(cut.plan.pieces.len(), 2);
  for _ in 0..2 {
    let work = prepare(&layout, &rules, &cut.plan.pieces[0], &cut.rows[0]).unwrap();
    let first = work.todo[0].1;
    session::begin(first, -1);
    let got = incoming(first, 3);
    assert_eq!(list_count(got), 3);
    let ids = [0, 1, 2].map(|i| {
      let t = list_at(got, i) as Thing;
      session::with(|s| s.map().unwrap().id(t).to_owned())
    });
    assert_eq!(ids, ["Z", "Z", "A"]);
    session::drop_map(work.map);
    cut.rows[0].reverse();
  }
  // Losing Z removes both occurrences from the worker's local index.
  // The reverse evidence still blocks a count, but not an unrelated read.
  let piece = &cut.plan.pieces[0];
  cut.rows[0].retain(|row| !row.contains("\"Z\""));
  let work = prepare(&layout, &rules, piece, &cut.rows[0]).unwrap();
  let first = work.todo[0].1;
  session::begin(first, -1);
  assert_eq!(session::link_count(first, 2), 0);
  assert_eq!(incoming(first, 3), -1);
  session::drop_map(work.map);
  cut.plan.pieces[0].reverse.clear();
  assert!(prepare(&layout, &rules, &cut.plan.pieces[0], &cut.rows[0]).is_err());
}

#[test]
fn one_way_cycle_unknown_incoming_and_budget() {
  let layout = with_points();
  let data = json!({"crs":"OGC:CRS84","thing":[
    {"id":"a","plan":[-100000,0],"likes":["b"]},
    {"id":"b","plan":[0,0],"likes":["c"]},
    {"id":"c","plan":[100000,0],"likes":["b"]},
    {"id":"d","plan":[100001,0]}
  ]});
  let make = |links, cap| {
    let mut rule = spec(&layout, links, None);
    rule.kinds = vec![2];
    cut(&layout.to_string(), &data.to_string(), &[rule], &[vec![0], vec![]], cap)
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
  // The worker consults this only if the judgement actually reads the list.
  assert_eq!(
    back.pieces[0].incomplete[&3],
    crate::map::Incomplete::Incoming("d".into())
  );
  assert!(back.pieces[0].jobs[0].blocked.is_none());
}

#[test]
fn a_list_with_an_unknown_member_never_shrinks() {
  let layout = schema();
  let data = json!({"crs":"OGC:CRS84","thing":[{"id":"a","likes":["b","lost"]},{"id":"b","likes":["c","c"]},{"id":"c","likes":[]}]});
  let mut rule = spec(&layout, vec![], None);
  rule.kinds = vec![2];
  rule.each = Some(2);
  // Two delivered rows suffice. A lost end does not use the row budget.
  let plan = cut(&layout.to_string(), &data.to_string(), &[rule], &[vec![], vec![]], 2)
    .unwrap()
    .plan;
  let job = plan.pieces[0].jobs.iter().find(|j| j.first == "a").unwrap();
  assert!(job.blocked.is_none());
  assert_eq!(job.absent, ["lost"]);
  assert_eq!(job.need, ["a", "b"]);
  assert_eq!(job.ends, ["b", "lost"]);
  let sound = plan.pieces[0].jobs.iter().find(|j| j.first == "b").unwrap();
  assert_eq!(sound.ends, ["c", "c"]);
  assert_eq!(sound.need, ["b", "c"]);
}

fn line_rule(layout: &Value) -> (i32, Inputs) {
  let section = json!({"format":3, "words_of_core":3, "schema":layout["digest"],
    "rule":{"numbers": [],"id":"line.cross","version":1,"kind":"line","text":"Every crossing matters.",
    "limit":{"name":"max_count","value":0,"stricter":1,"why":"Keep lines apart"},
    "reach":{"count":1000,"unit":"um","of":"Length"}}});
  let number = crate::judge::open_rule(&layout.to_string(), &section.to_string(), "", "").unwrap();
  let module = Module {
    links: false,
    search: true,
    edition: "x".into(),
    texts: vec![],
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
      .push(finish(number, rule, &manifest.jobs[index], manifest.tag(), None));
  }
  session::drop_map(work.map);
  work.receipt
}

#[test]
fn searches_receive_the_same_unknown_drawing_across_a_cut() {
  let mut layout = schema();
  layout["kinds"][6]["properties"][0]["required"] = json!(false);
  let layout = signed(layout);
  let (number, rule) = line_rule(&layout);
  let layout = layout.to_string();
  let data = json!({"crs":"OGC:CRS84","line":[
    {"id":"Z"}, {"id":"A","plan":null}, {"id":"B"},
    {"id":"east","plan":[[900000,0,null],[910000,0,null]]}
  ]});
  let parts = cut(
    &layout,
    &data.to_string(),
    std::slice::from_ref(&rule),
    &[vec![0], vec![]],
    100,
  )
  .unwrap();
  let east = &parts.plan.pieces[1];
  assert_eq!(east.jobs[0].need.len(), 2);
  let receipt = worker(&layout, number, &rule, east, &parts.rows[1]);
  let gap = &receipt.answers[0].said.as_ref().unwrap()["gaps"][0];
  assert_eq!(gap["reason"], "missing_value");
  assert_eq!(gap["about"], "A");
  crate::judge::drop_rule(number);
}

#[test]
fn damaged_pieces_never_erase_a_job() {
  let layout = schema();
  let (number, rule) = line_rule(&layout);
  let rules = std::slice::from_ref(&rule);
  let layout = layout.to_string();
  let data = json!({"crs":"OGC:CRS84","line":[
    {"id":"east","plan":[[-900000,0,null],[900000,0,null]]},
    {"id":"north","plan":[[800000,-500000,null],[800000,500000,null]]},
    {"id":"alone","plan":[[-900000,800000,null],[-900000,900000,null]]}
  ]});
  let mut cut = cut(&layout, &data.to_string(), rules, &[vec![0], vec![]], 100).unwrap();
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
  data.push(data[0].clone());
  assert!(prepare(&layout, rules, &pieces[0], &data).is_err());
  data.pop();
  data.retain(|row| !row.contains("north"));
  let r = worker(&layout, number, &rule, &pieces[0], &data);
  assert_eq!(r.answers[0].reason.as_deref(), Some("missing_rows"));
  assert_eq!(r.answers[0].missing, ["north"]);
  let jobs = joined(vec![r]).unwrap().jobs;
  assert_eq!(jobs[0].missing, ["north"]);
  assert_eq!(jobs[1].reason.as_deref(), Some("missing_piece"));
  assert_eq!(jobs[2].status, Status::Passed);
  data[0] = data[0].replace("900000", "900001");
  assert!(prepare(&layout, rules, &pieces[0], &data).is_err());
  let mut receipts = all();
  receipts[0].have.insert("north".into(), "older".into());
  assert!(joined(receipts).is_err());
  let mut receipts = all();
  let mut answer = receipts[0].answers.remove(0);
  answer.first.push('x');
  receipts[0].answers.push(answer.seal(cut.plan.pieces[0].tag()));
  assert!(joined(receipts).is_err());
  let mut receipts = all();
  receipts[0].answers.push(all().remove(0).answers.remove(0));
  assert!(joined(receipts).is_err());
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
  let mut new_rules = rule.clone();
  new_rules.edition.push('x');
  assert!(prepare(&layout, &[new_rules], &pieces[0], &cut.rows[0]).is_err());
  cut.plan.pieces[0].jobs[0].need.clear();
  assert!(prepare(&layout, rules, &cut.plan.pieces[0], &cut.rows[0]).is_err());
  assert!(merge(&[number], rules, &cut.plan, vec![]).is_err());
  cut.plan.pieces.clear();
  assert!(merge(&[number], rules, &cut.plan, vec![]).is_err());
}

#[test]
fn a_reverse_count_needs_evidence_from_missing_and_refused_lines() {
  let mut layout = schema();
  layout["kinds"][2]["properties"][2]["number"] = json!(0);
  layout["kinds"][2]["properties"][0]["number"] = json!(1);
  layout["kinds"][2]["properties"][1]["number"] = json!(2);
  layout["kinds"][0]["properties"] = json!([layout["kinds"][2]["properties"][2]]);
  layout["kinds"][2]["properties"].as_array_mut().unwrap().remove(2);
  layout["kinds"][2]["properties"][2]["type"] = json!("line");
  let layout = signed(layout);
  let mut rule = spec(&layout, vec![3], None);
  rule.kinds = vec![2];
  let data = json!({"crs":"OGC:CRS84","thing":[{"id":"a"}],"line":[{"id":"bad","plan":[0,0]}]});
  let plan = cut(&layout.to_string(), &data.to_string(), &[rule], &[vec![], vec![]], 10)
    .unwrap()
    .plan;
  assert_eq!(plan.findings.len(), 1);
  assert_eq!(plan.pieces[0].omitted[0].id, "bad");
}

#[test]
fn an_edit_cannot_settle_what_a_piece_leaves_unknown() {
  use crate::map::Batch;
  use crate::session::{self, link_count, with};

  let layout = with_points();
  let mut rule = spec(&layout, vec![3], None);
  rule.kinds = vec![2];
  let rules = [rule];
  let layout = layout.to_string();
  // A likes a post, so nobody knows who likes B. In the second map the row
  // in doubt lies in the other piece, and this one left out nothing.
  let posts = json!({"crs":"OGC:CRS84","left":[{"id":"P","plan":[10,0]}],
    "thing":[{"id":"B","plan":[-20,0],"likes":[]},{"id":"A","plan":[-10,0],"likes":["P"]}]});
  let apart = json!({"crs":"OGC:CRS84",
    "thing":[{"id":"B","plan":[-20,0],"likes":[]},{"id":"D","plan":[20,0]}]});
  for (data, left_out) in [(posts, true), (apart, false)] {
    let cut = cut(&layout, &data.to_string(), &rules, &[vec![0], vec![]], 10).unwrap();
    let work = prepare(&layout, &rules, &cut.plan.pieces[0], &cut.rows[0]).unwrap();
    let keys = || with(|s| json!(s.map().unwrap().validation("").unwrap().findings)).to_string();
    let b = with(|s| s.map().unwrap().ids.find("B").unwrap()) as i32;
    let unknown = || {
      session::begin(b, -1);
      assert_eq!(link_count(b, 3), -1);
    };
    let before = keys();
    assert_eq!(before.contains("schema.wrong_link_kind/A@likes"), left_out);
    unknown();
    let why = "Cannot edit a piece of a map. Rows outside it are missing here. Edit the original map and cut it again.";
    for change in [
      r#"{"crs":"OGC:CRS84"}"#,
      r#"{"crs":"OGC:CRS84","thing":[{"id":"far","plan":[-30,0],"likes":[]}]}"#,
      r#"{"crs":"OGC:CRS84","removed":["A"]}"#,
      r#"{"crs":"OGC:CRS84","left":null}"#,
    ] {
      assert_eq!(with(|s| s.edit(change)).unwrap_err(), why, "{change}");
      assert_eq!(keys(), before);
      unknown();
    }
    let typed = Batch {
      kind: 2,
      starts: vec![0],
      ..Batch::default()
    };
    assert_eq!(with(|s| s.map_mut().unwrap().add(&typed)).unwrap_err(), why);
    // Removing rows cannot fail, so the evidence has to last.
    with(|s| {
      let map = s.map_mut().unwrap();
      map.remove(&["P"]);
      map.connect();
    });
    assert_eq!(keys().contains("schema.wrong_link_kind/A@likes"), left_out);
    unknown();
    session::drop_map(work.map);
  }
}

/// B in one piece with A, which likes it, and the rows of both.
#[cfg(not(target_arch = "wasm32"))]
fn liked() -> (String, [Inputs; 1], Manifest, Vec<String>) {
  let layout = with_points();
  let mut rule = spec(&layout, vec![3], None);
  rule.kinds = vec![2];
  let rules = [rule];
  let layout = layout.to_string();
  let data = json!({"crs":"OGC:CRS84","thing":[
    {"id":"A","plan":[10,0],"likes":["B"]},{"id":"B","plan":[20,0],"likes":[]}]});
  let mut cut = cut(&layout, &data.to_string(), &rules, &[vec![], vec![]], 10).unwrap();
  (layout, rules, cut.plan.pieces.remove(0), cut.rows.remove(0))
}

#[cfg(not(target_arch = "wasm32"))]
#[test]
fn a_table_load_cannot_replace_the_rows_a_piece_lost() {
  use crate::map::{Batch, Cells, Survey};
  use crate::session::{self, with};

  let (layout, rules, piece, _) = liked();
  let work = prepare(&layout, &rules, &piece, &[]).unwrap();
  assert!(work.todo.is_empty());
  let plan = || (vec![0, 1], vec![0], vec![20], Survey::default());
  let only_b = || {
    let (starts, lat_ndeg, lon_ndeg, survey) = plan();
    Batch {
      kind: 2,
      ids: vec!["B"],
      starts,
      lat_ndeg,
      lon_ndeg,
      survey,
      cells: vec![(2, Cells::Links(vec![Some((0, 0))], vec![]))],
    }
  };
  with(|s| {
    let why = "Cannot edit a piece of a map.";
    assert!(s.load_tables(&[only_b()]).unwrap_err().starts_with(why));
    let loaded = s.try_load(|map| map.with_tables(vec![only_b()], |_| Ok(plan())));
    assert!(loaded.unwrap_err().starts_with(why));
    assert_eq!(s.map().unwrap().ids.count(), 0);
  });
  session::drop_map(work.map);
}

#[cfg(not(target_arch = "wasm32"))]
#[test]
fn a_lost_row_stays_lost_in_every_copy() {
  use crate::session::{self, incoming, link_count, with};

  let (layout, rules, piece, mut rows) = liked();
  rows.retain(|row| !row.contains(r#""id":"A""#));
  assert_eq!(rows.len(), 1);
  let work = prepare(&layout, &rules, &piece, &rows).unwrap();
  let b = with(|s| s.map().unwrap().ids.find("B").unwrap()) as i32;
  let lost = || with(|s| s.map().unwrap().lost_reads.borrow().clone());
  let unknown = || {
    assert!(lost().is_empty());
    session::begin(b, -1);
    assert_eq!(link_count(b, 3), -1);
    assert_eq!(incoming(b, 3), -1);
    assert_eq!(lost(), BTreeSet::from(["A".to_owned()]));
  };
  unknown();
  let loan = with(|s| s.share()).unwrap();
  std::thread::scope(|scope| {
    scope.spawn(|| {
      with(|s| s.hold_shared(&loan));
      unknown();
      // A copy of a copy, and the private copy of a load.
      let again = with(|s| s.share()).unwrap();
      with(|s| s.hold_shared(&again));
      unknown();
      with(|s| {
        let copy = s.map().unwrap().staged();
        s.hold_map(copy)
      });
      unknown();
    });
  });
  session::drop_map(work.map);
}

#[test]
fn checking_and_execution_both_catch_unplanned_reads() {
  use crate::{judge, session};
  let layout = schema();
  let (number, rule) = line_rule(&layout);
  observe_link(99);
  assert!(begin(number, &rule).is_err());
  let data = json!({"crs":"OGC:CRS84","line":[{"id":"a","plan":[[0,0,null],[300000,0,null]]},{"id":"b","plan":[[0,1,null],[300000,1,null]]}]});
  let rules = std::slice::from_ref(&rule);
  let layout = layout.to_string();
  let cut = cut(&layout, &data.to_string(), rules, &[vec![], vec![]], 8).unwrap();
  let piece = &cut.plan.pieces[0];
  let work = prepare(&layout, rules, piece, &cut.rows[0]).unwrap();
  begin(number, &rule).unwrap();
  let (_, first) = work.todo[0];
  judge::judge_begin(number, first);
  judge::judge_at(number, first, 0);
  let kinds = session::list_new();
  session::list_add(kinds, 0.);
  let hits = session::near_thing(first, kinds, 1000.);
  assert_eq!(session::list_count(hits), 1);
  judge::judge_measured(number, 1., -1);
  // A neighbouring job brought b. That does not make a's plan sound.
  let mut job = serde_json::from_value::<Job>(json!(piece.jobs[0])).unwrap();
  job.need.retain(|id| id != "b");
  let gap = finish(number, &rule, &job, piece.tag(), None);
  assert_eq!(gap.reason.as_deref(), Some("unplanned_read"));
  assert_eq!(gap.missing, ["b"]);
  session::drop_map(work.map);
}

#[test]
fn search_results_can_lead_out_of_the_margin() {
  let layout = with_points();
  let data = json!({"crs":"OGC:CRS84","thing":[
    {"id":"a","plan":[0,0],"likes":[]},
    {"id":"b","plan":[1000,0],"likes":["far"]},
    {"id":"far","plan":[9000000,0],"likes":[]}
  ]});
  let mut rule = spec(&layout, vec![2], Some(200000));
  rule.kinds = vec![2];
  let plan = cut(
    &layout.to_string(),
    &data.to_string(),
    &[rule],
    &[vec![0, 1], vec![0]],
    4,
  )
  .unwrap()
  .plan;
  assert_eq!(plan.pieces[0].owner, [1, 1]);
  assert_eq!(plan.pieces[0].jobs[0].need, ["a", "b", "far"]);
}

#[test]
fn a_list_searches_around_each_member_and_follows_parents() {
  let mut layout = schema();
  layout["kinds"][2]["properties"][2]["type"] = json!("line");
  layout["kinds"][2]["properties"].as_array_mut().unwrap().remove(3);
  layout["kinds"][2]["properties"][3]["number"] = json!(3);
  layout["kinds"][2]["properties"][4]["number"] = json!(4);
  for (i, k) in [3, 6, 7, 8].into_iter().enumerate() {
    layout["kinds"][k]["properties"][0]["number"] = json!(5 + i);
  }
  let layout = signed(layout);
  let mut rule = spec(&layout, vec![2], Some(500000));
  rule.kinds = vec![2];
  let data = json!({"crs":"OGC:CRS84","thing":[{"id":"list","likes":["a","b"]}],"line":[
    {"id":"a", "plan":[[0,0,null],[10000,0,null]]},
    {"id":"b", "plan":[[30000000,0,null],[30010000,0,null]]},
    {"id":"c", "plan":[[30000000,1000,null],[30010000,1000,null]]}
  ]});
  let plan = cut(&layout.to_string(), &data.to_string(), &[rule], &[vec![0], vec![0]], 4)
    .unwrap()
    .plan;
  assert_eq!(plan.pieces[0].owner, [0, 0]);
  assert_eq!(plan.pieces[0].jobs[0].need, ["list", "a", "b", "c"]);

  let mut layout = schema();
  layout["kinds"][2]["properties"][2]["link"] = json!("one");
  let layout = signed(layout);
  let mut rule = spec(&layout, vec![], None);
  rule.kinds = vec![2];
  rule.limits_by = vec!["likes".into()];
  let data = json!({"crs":"OGC:CRS84","thing":[{"id":"a","likes":"b"},{"id":"b","likes":"c"},{"id":"c","likes":"a"}]});
  let plan = cut(&layout.to_string(), &data.to_string(), &[rule], &[vec![], vec![]], 3)
    .unwrap()
    .plan;
  assert_eq!(plan.pieces[0].jobs[0].need, ["a", "b", "c"]);
}

#[test]
fn a_measurement_cannot_hide_a_search() {
  let layout = schema();
  let (number, _) = line_rule(&layout);
  on(number, |r| {
    r.section.measures.insert("depth".into(), "deep".into());
    r.reach = None;
    Ok(())
  })
  .unwrap();
  let module = Module {
    edition: "direct".into(),
    links: false,
    search: false,
    texts: vec![],
  };
  let indirect = Module {
    edition: "deep".into(),
    links: false,
    search: true,
    texts: vec![],
  };
  assert!(
    inputs(number, &module, &[indirect], "", "", 1)
      .unwrap_err()
      .contains("reach")
  );
}

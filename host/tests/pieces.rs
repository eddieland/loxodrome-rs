//! A directed line across ten cuts. The incoming rule deliberately reads
//! the count alone. There is no link_at in its body to give the game away.
use loxodrome_host::pieces::{Pieces, Status};
use loxodrome_host::{Host, Rule, report};
use serde_json::{Value, json};

fn layout() -> loxodrome_schema::Layout {
  loxodrome_schema::read(
    "line.toml",
    r#"
name="line"
version=1
[kind.Track]
is="line"
about="A part of the way"
[kind.Track.next]
links="Track"
about="The way forward"
[kind.Track.previous]
links="Track"
reverse="next"
about="The way back"
"#,
  )
  .unwrap()
}

fn compiled(back: bool, wrong: bool) -> Vec<u8> {
  let (name, p, id, x) = if back {
    ("incoming", "previous", "b", 1)
  } else {
    ("walk", "next", "a", 0)
  };
  let section = json!({
    "format":1,"words_of_core":1,"schema":layout().digest(),
    "properties":[["track",if wrong {"next"}else{p}]],
    "rule":{"id":format!("track.{name}"),"version":2,"kind":"track","link":null,"text":"Count steps.",
      "limit":{"name":"max_steps","value":0,"stricter":1,"why":"Every step matters"}},
    "examples":[{"name":"A step","things":[
      {"kind":"track","id":"a","values":{"next":["b"]},"at":[[0,0],[1,0]]},
      {"kind":"track","id":"b","values":{"next":[]},"at":[[1,0],[2,0]]}],
      "expect":[{"on":id,"value":1,"at":[x,0],"shown":{}}]}]
  });
  let text = section.to_string().replace('"', "\\\"");
  let walk = r#"
    (local.set $t (local.get $first))
    (block $done (loop $again
      ;; A silent module on a bare fragment. Only the source knows
      ;; that the missing link should have been present.
      (if (i32.lt_s (call $count (local.get $t)(global.get $p)) (i32.const 0))
        (then (return (i32.const 1))))
      (br_if $done (i32.le_s (call $count (local.get $t)(global.get $p)) (i32.const 0)))
      (local.set $t (call $link (local.get $t)(global.get $p)(i32.const 0)))
      (local.set $n (i32.add (local.get $n)(i32.const 1)))
      (br_if $again (i32.ne (local.get $t)(local.get $first)))))"#;
  let count = if wrong {
    "(local.set $n (call $count (local.get $first)(i32.const 1)))"
  } else {
    "(local.set $n (call $count (local.get $first)(global.get $p)))"
  };
  let body = if back { count } else { walk };
  wat::parse_str(format!(
    r#"(module
    (import "core" "link_count" (func $count (param i32 i32)(result i32)))
    (import "core" "link_at" (func $link (param i32 i32 i32)(result i32)))
    (import "property" "0" (global $p i32))
    (memory (export "memory") 1)
    (func (export "judge") (param $first i32)(param i32)(result i32)(local $t i32)(local $n i32)
      {body}
      (i64.store (i32.const 16)(i64.extend_i32_s(local.get $n)))
      (i32.store (i32.const 24)(i32.const -1))(i32.const 0))
    (@custom "rule" "{text}"))"#
  ))
  .unwrap()
}

fn line(cycle: bool) -> Value {
  let rows: Vec<_> = (0..10)
    .map(|i| {
      let x = i * 100_000;
      let next = if cycle || i < 9 {
        vec![format!("t{}", (i + 1) % 10)]
      } else {
        vec![]
      };
      json!({"id":format!("t{i}"),"at":[[0,x],[0,x+100000]],"next":next})
    })
    .collect();
  json!({"track":rows})
}

#[test]
fn a_count_hidden_behind_a_wrong_declaration_is_refused_on_examples() {
  let r = Pieces::new(
    &layout().json(),
    &[&compiled(true, true)],
    "",
    &Default::default(),
    &Default::default(),
  );
  assert!(r.err().unwrap().contains("unplanned link"));
}

#[test]
fn walk_and_reverse_agree_or_name_the_missing_row() {
  let schema = layout().json();
  let modules = [compiled(false, false), compiled(true, false)];
  let bytes = modules.each_ref().map(Vec::as_slice);
  let host = Host::new().unwrap();
  let mut whole = bytes.map(|b| Rule::new(&host, &schema, b, &[]).unwrap());
  let mut worker = Pieces::new(&schema, &bytes, "", &Default::default(), &Default::default()).unwrap();
  let cuts = [vec![], (1..10).map(|n| n * 100000).collect()];
  for cycle in [false, true] {
    let data = line(cycle).to_string();
    let expected = report(&schema, &data, &mut whole, "").unwrap();
    if !cycle {
      let mut fragment = line(false);
      fragment["track"].as_array_mut().unwrap().pop();
      let bare = report(&schema, &fragment.to_string(), &mut whole[..1], "").unwrap();
      assert_eq!(bare["findings"], json!([]));
      assert_eq!(bare["gaps"], json!([]));
      assert_eq!(bare["stopped"], json!([]));
    }
    let mut cut = worker.cut(&data, &cuts, 32).unwrap();
    assert_eq!(cut.plan.pieces.len(), 10);
    let work = |w: &mut Pieces, rows: &[Vec<String>]| {
      cut
        .plan
        .pieces
        .iter()
        .zip(rows)
        .rev()
        .map(|(p, d)| w.work(p, d).unwrap())
        .collect()
    };
    let got = worker
      .join(
        &cut.plan,
        work(
          &mut Pieces::new(&schema, &bytes, "", &Default::default(), &Default::default()).unwrap(),
          &cut.rows,
        ),
      )
      .unwrap();
    assert_eq!(got.report.to_string(), expected.to_string());
    assert_eq!(got.jobs.len(), 20);
    assert_eq!(
      got.report["findings"].as_array().unwrap().len(),
      if cycle { 20 } else { 18 }
    );
    cut.rows[0].retain(|r| !r.contains("\"id\":\"t9\""));
    let replies: Vec<_> = work(&mut worker, &cut.rows);
    let lost = replies.last().unwrap().answers.iter().find(|a| a.ordinal == 0).unwrap();
    assert_eq!(lost.missing, ["t9"]);
    let damaged = worker.join(&cut.plan, replies).unwrap();
    assert_eq!(damaged.jobs[0].status, Status::NoVerdict);
    assert_eq!(damaged.jobs[0].missing, ["t9"]);
    assert_eq!(damaged.jobs[1].status, Status::Findings);
    let limited = worker.cut(&data, &cuts, 2).unwrap();
    assert_eq!(
      limited.plan.pieces[0].jobs[0].blocked.as_ref().unwrap().reason,
      "input_budget"
    );
  }
}

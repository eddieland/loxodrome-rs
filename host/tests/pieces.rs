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
crs="OGC:CRS84"
version=1
[kind.Track]

about="A part of the way"
[kind.Track.geometry]
holds="line"
required=true
about="Survey."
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
    "format": 3,"words_of_core": 4,"schema":layout().digest(),
    "properties":[["track",if wrong {"next"}else{p}]],
    "rule":{"numbers": [],"id":format!("track.{name}"),"version":2,"kind":"track","link":null,"text":"Count steps.",
      "limit":{"name":"max_steps","value":0,"stricter":1,"why":"Every step matters"}},
    "examples":[{"name":"A step","things":[
      {"kind":"track","id":"a","values":{"geometry":[[0,0],[1,0]],"next":["b"]}},
      {"kind":"track","id":"b","values":{"geometry":[[1,0],[2,0]],"next":[]}}],
      "expect":[{"on":id,"value":1,"at":[x,0],"shown":{}}]}]
  });
  let text = section.to_string().replace('"', "\\\"");
  let walk = r#"
    (local.set $t (local.get $first))
    (block $done (loop $again
      ;; Return nothing on a broken chain. The host must still report
      ;; the missing dependency, even when the module ignores it.
      (if (i32.lt_s (call $count (local.get $t)(global.get $p)) (i32.const 0))
        (then (return (i32.const 1))))
      (br_if $done (i32.le_s (call $count (local.get $t)(global.get $p)) (i32.const 0)))
      (local.set $t (call $link (local.get $t)(global.get $p)(i32.const 0)))
      (local.set $n (i32.add (local.get $n)(i32.const 1)))
      (br_if $again (i32.ne (local.get $t)(local.get $first)))))"#;
  let count = if wrong {
    "(local.set $n (call $count (local.get $first)(i32.const 2)))"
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
      json!({"id":format!("t{i}"),"geometry":[[x,0],[x+100000,0]],"next":next})
    })
    .collect();
  json!({"crs":"OGC:CRS84","track":rows})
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
fn missing_starting_tables_survive_a_plan_without_jobs() {
  let schema = layout().json();
  let modules = [compiled(false, false), compiled(true, false)];
  let bytes = modules.each_ref().map(Vec::as_slice);
  let host = Host::new().unwrap();
  let mut rules = bytes.map(|b| Rule::new(&host, &schema, b, &[]).unwrap());
  let worker = Pieces::new(&schema, &bytes, "", &Default::default(), &Default::default()).unwrap();
  let missing = json!({"crs":"OGC:CRS84"}).to_string();
  let empty = json!({"crs":"OGC:CRS84","track":[]}).to_string();
  let mut said = report(&schema, &missing, &mut rules, "").unwrap();
  let cut = worker.cut(&missing, &Default::default(), 10).unwrap();
  let joined = worker.join(&cut.plan, vec![]).unwrap();
  assert!(joined.jobs.is_empty());
  assert_eq!(joined.report, said);
  let notice = said.as_object_mut().unwrap().remove("missing_tables");
  assert_eq!(notice, Some(json!({"track":["track.incoming","track.walk"]})));
  assert_eq!(said, report(&schema, &empty, &mut rules, "").unwrap());

  let mut changed = json!(cut.plan);
  changed["missing_tables"] = json!({});
  assert!(worker.join(&serde_json::from_value(changed).unwrap(), vec![]).is_err());
}

#[test]
fn walk_and_reverse_agree_or_name_the_missing_row() {
  let schema = layout().json();
  let modules = [compiled(false, false), compiled(true, false)];
  let bytes = modules.each_ref().map(Vec::as_slice);
  let host = Host::new().unwrap();
  let mut whole = bytes.map(|b| Rule::new(&host, &schema, b, &[]).unwrap());
  let mut worker = Pieces::new(&schema, &bytes, "", &Default::default(), &Default::default()).unwrap();
  let cuts = [(1..10).map(|n| n * 100000).collect(), vec![]];
  for cycle in [false, true] {
    let data = line(cycle).to_string();
    let expected = report(&schema, &data, &mut whole, "").unwrap();
    if !cycle {
      let mut fragment = line(false);
      fragment["track"].as_array_mut().unwrap().pop();
      let bare = report(&schema, &fragment.to_string(), &mut whole[..1], "").unwrap();
      assert_eq!(bare["problems"], json!([]));
      assert_eq!(bare["findings"][0]["subjects"][0], "t8");
      assert_eq!(bare["gaps"].as_array().unwrap().len(), 9);
      for gap in bare["gaps"].as_array().unwrap() {
        assert_eq!(gap["about"], "t9");
        assert_eq!(gap["cause"], "schema.missing_target/t8@next");
      }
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
    // A row is supplied but unusable. Even the incoming rule, which
    // never follows a link, cannot infer zero from an empty piece.
    let mut broken = line(cycle);
    broken["track"][5]["typo"] = json!(true);
    let broken = broken.to_string();
    let incomplete = report(&schema, &broken, &mut whole, "").unwrap();
    let parts = worker.cut(&broken, &cuts, 32).unwrap();
    let replies = parts
      .plan
      .pieces
      .iter()
      .zip(&parts.rows)
      .map(|(p, rows)| worker.work(p, rows).unwrap())
      .collect();
    let joined = worker.join(&parts.plan, replies).unwrap();
    assert_eq!(joined.report, incomplete);
    for job in &joined.jobs {
      let index = job.first[1..].parse::<usize>().unwrap();
      let affected = if job.rule == 0 {
        cycle || index <= 5
      } else {
        index == 5 || index == 6
      };
      if affected {
        assert_eq!(job.status, Status::NoVerdict, "{job:?}");
        assert_eq!(job.missing, ["t5"]);
      } else {
        assert_eq!(
          job.status,
          got
            .jobs
            .iter()
            .find(|old| old.rule == job.rule && old.first == job.first)
            .unwrap()
            .status
        );
      }
    }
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

/// Run by make test-native once the park rules have been compiled.
#[test]
#[ignore = "uses the three post_room modules built by make test-native"]
fn replay_three_readings_whole_and_in_pieces() -> Result<(), Box<dyn std::error::Error>> {
  use std::fs;
  use std::path::Path;

  use loxodrome_engine::session;
  use loxodrome_host::{open_map, report_open};

  let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
  let schema = fs::read_to_string(root.join("target/park.json"))?;
  let data = include_str!("../../tests/park/three.json");
  let unknown = include_str!("../../tests/park/room-unknown.toml");
  let busy = include_str!("../../tests/park/room.toml");
  let higher = unknown.replace("1500", "1800");
  let map = open_map(&schema, data)?;
  let host = Host::new()?;
  for language in ["py", "rs", "ts"] {
    let bytes = fs::read(root.join(format!("target/post_room.{language}.wasm")))?;
    let mut saved = [Rule::new(&host, &schema, &bytes, &[])?];
    saved[0].remember(true);
    for (i, profile) in [unknown, &higher, "", busy, unknown].into_iter().enumerate() {
      session::select(map);
      saved[0].lay(&schema, "", profile)?;
      let replay = loxodrome_host::report_open_recording(&mut saved, profile, true)?;
      assert_eq!(saved[0].asked().judged, if i == 0 { 2 } else { 0 });
      let mut fresh = [Rule::new(&host, &schema, &bytes, &[])?];
      fresh[0].lay(&schema, "", profile)?;
      let expected = loxodrome_host::report_open_recording(&mut fresh, profile, true)?;
      let keys = if i == 1 || i == 3 {
        json!([])
      } else {
        json!(["post.room/P%40%2F%25@C%2F%252F%40"])
      };
      assert_eq!(expected["passed"], keys);
      assert_eq!(expected["tried"]["passed"], json!([]));
      assert!(report_open(&mut fresh, profile)?.get("passed").is_none());
      assert_eq!(expected["stopped"], json!([]));
      assert_eq!(replay, expected, "{language} review {i}");
      let mut worker = Pieces::new(&schema, &[&bytes], profile, &Default::default(), &Default::default())?;
      worker.record_passes(true);
      let cut = worker.cut(data, &[vec![50000], vec![]], 32)?;
      assert!(cut.plan.pieces.len() > 1);
      let mut replies = Vec::new();
      for (piece, rows) in cut.plan.pieces.iter().zip(&cut.rows).rev() {
        replies.push(worker.work(piece, rows)?);
      }
      assert_eq!(
        worker.join(&cut.plan, replies)?.report,
        expected,
        "{language} pieces {i}"
      );
    }
  }
  session::drop_map(map);
  Ok(())
}

/// The same checked reports drive all three hosts. See
/// tests/test_combinations.py.
#[test]
#[ignore = "uses target/combinations.json and chute_run modules built by make test-native"]
fn replay_every_flag_combination() -> Result<(), Box<dyn std::error::Error>> {
  use std::collections::BTreeMap;
  use std::fs;
  use std::path::Path;

  use loxodrome_engine::session;
  use loxodrome_host::{open_map, report_open};

  let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../target");
  let schema = fs::read_to_string(root.join("park.json"))?;
  let samples: Value = serde_json::from_slice(&fs::read(root.join("combinations.json"))?)?;
  let data = samples["data"].as_str().unwrap();
  let cuts = serde_json::from_value(samples["cuts"].clone())?;
  let count = serde_json::from_str::<Value>(data)?["chute"].as_array().unwrap().len();
  let map = open_map(&schema, data)?;
  let host = Host::new()?;
  for language in ["py", "rs", "ts"] {
    let bytes = fs::read(root.join(format!("chute_run.{language}.wasm")))?;
    let builds = json!({"chute.run":{"version":1,"module":loxodrome_digest::digest(&bytes)}});
    let mut saved = [Rule::new(&host, &schema, &bytes, &[])?];
    saved[0].remember(true);
    for (i, case) in samples["cases"].as_array().unwrap().iter().enumerate() {
      let file = case["file"].as_str().unwrap();
      session::select(map);
      let mut fresh = [Rule::new(&host, &schema, &bytes, &[])?];
      fresh[0].lay(&schema, file, "")?;
      let mut expected = case["report"].clone();
      expected["builds"] = builds.clone();
      assert_eq!(report_open(&mut fresh, "")?, expected, "{language} fresh {i}");
      saved[0].lay(&schema, file, "")?;
      assert_eq!(report_open(&mut saved, "")?, expected, "{language} replay {i}");
      assert_eq!(saved[0].asked().judged, if i == 0 { count } else { 0 });

      let files = BTreeMap::from([("chute.run".into(), file.into())]);
      let mut worker = Pieces::new(&schema, &[&bytes], "", &files, &Default::default())?;
      let cut = worker.cut(data, &cuts, 128)?;
      assert!(cut.plan.pieces.len() > 1);
      let mut replies = Vec::new();
      for (piece, rows) in cut.plan.pieces.iter().zip(&cut.rows).rev() {
        replies.push(worker.work(piece, rows)?);
      }
      assert_eq!(
        worker.join(&cut.plan, replies)?.report,
        expected,
        "{language} pieces {i}"
      );
    }
  }
  session::drop_map(map);
  Ok(())
}

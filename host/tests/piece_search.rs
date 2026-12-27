//! Seeded comparison against the ordinary native host, using invented maps
//! and hand-written modules. No planner output is used to choose oracle jobs.
use loxodrome_host::pieces::{Pieces, Receipt, Status};
use loxodrome_host::{Host, Rule, report};
use serde_json::{Value, json};

const SCHEMA: &str = r#"
name = "paths"
crs="OGC:CRS84"
version = 1
limits_by = ["mood"]
[kind.Dot]

about = "A dot."
[kind.Dot.geometry]
holds="point"
required=true
about="Survey."
[kind.Dot.mood]
choice = ["quiet", "loud"]
may_be_none = true
about = "What to say about the dot."
[kind.Dot.next]
links = "Dot"
about = "The outgoing path."
[kind.Dot.back]
links = "Dot"
reverse = "next"
about = "Who points here."
[kind.Dot.entries]
links = "Entry"
reverse = "post"
about = "Records for this post."
[kind.Entry]
about = "One inspection."
[kind.Entry.post]
link = "Dot"
may_be_none = true
about = "The post inspected."
[kind.Gate]
about = "An undrawn gate."
[kind.Gate.posts]
links = "Dot"
about = "Two posts."
[kind.Badge]

about = "A badge."
[kind.Badge.word]
choice = ["ember"]
about = "The badge's name."
[kind.Strip]

about = "One side of a strip."
[kind.Strip.geometry]
holds="line"
required=true
about="Survey."
[kind.Strip.sides]
links = "Strip"
about = "Other sides in walking order."
"#;

fn layout() -> loxodrome_schema::Layout {
  loxodrome_schema::read("paths.toml", SCHEMA).unwrap()
}

fn module(id: &str, properties: &[(&str, &str)], extra: Value, body: &str) -> Vec<u8> {
  let schema = layout();
  let mut section = json!({
    "format": 3, "words_of_core": 3, "schema": schema.digest(), "properties": properties,
    "rule": {"numbers": [],"id": id, "version": 1, "kind": "dot", "text": "Compare dots.",
      "limit": {"name": "max_count", "value": 0, "stricter": 1, "why": "Count them"}},
    "examples": [{"name": "One dot", "things": [
      {"kind":"dot","id":"sample","values":{"geometry":[0,0],"next":[],"mood":"quiet"}}],
      "expect": [{"on":"sample","value":1,"at":[0,0],"shown":{}}]}]
  });
  for (key, value) in extra.as_object().unwrap() {
    section[key] = value.clone();
  }
  let count = if body.contains("$count") {
    r#"(import "core" "link_count" (func $count (param i32 i32) (result i32)))"#
  } else {
    ""
  };
  let at = if body.contains("$at") {
    r#"(import "core" "link_at" (func $at (param i32 i32 i32) (result i32)))"#
  } else {
    ""
  };
  let search = if body.contains("$near") {
    r#"(import "core" "list_new" (func $list (result i32)))
    (import "core" "list_add" (func $add (param i32 f64) (result i32)))
    (import "core" "place_on" (func $place (param i32 i32) (result i32)))
    (import "core" "near_thing" (func $near (param i32 i32 f64) (result i32)))
    (import "core" "list_count" (func $size (param i32) (result i32)))"#
  } else {
    ""
  };
  let along = if section["rule"]["kind"] == "strip" {
    r#"(import "core" "list_new" (func $list (result i32)))
    (import "core" "list_add" (func $add (param i32 f64) (result i32)))
    (import "core" "along_open" (func $open (param i32 i32 i32) (result i32)))
    (import "core" "along_slice" (func $trim (param i32 i32 f64 f64) (result i32)))
    (import "core" "along_read" (func $read (param i32 i32 f64) (result i32)))
    (import "core" "along_stat" (func $stat (param i32 i32 f64) (result f64)))
    (import "core" "reading_length" (func $length (param i32 i32) (result f64)))"#
  } else {
    ""
  };
  let section = section.to_string().replace('"', "\\\"");
  wat::parse_str(format!(
    r#"(module
    {count}
    {at}
    (import "core" "text_of" (func $text (param i32 i32) (result i32)))
    (import "text" "number" (func $literal (param i32) (result i32)))
    {along}
    {search}
    (memory (export "memory") 1)
    (func (export "judge") (param $first i32) (param $second i32) (result i32)
      (local $n i32) (local $i i32) (local $other i32)
      (local.set $n (i32.const 1))
      (i32.store (i32.const 24) (i32.const -1))
      {body}
      (i64.store (i32.const 16) (i64.extend_i32_s (local.get $n)))
      (i32.const 0))
    (@custom "rule" "{section}"))"#
  ))
  .unwrap()
}

fn property(kind: &str, name: &str) -> u64 {
  let schema: Value = serde_json::from_str(&layout().json()).unwrap();
  schema["kinds"]
    .as_array()
    .unwrap()
    .iter()
    .find(|k| k["name"] == kind)
    .unwrap()["properties"]
    .as_array()
    .unwrap()
    .iter()
    .find(|p| p["name"] == name)
    .unwrap()["number"]
    .as_u64()
    .unwrap()
}

fn opened(schema: &str, bytes: &[&[u8]], profile: &str) -> Pieces {
  Pieces::new(schema, bytes, profile, &Default::default(), &Default::default()).unwrap()
}

fn receipts(host: &mut Pieces, cut: &loxodrome_host::pieces::Cut) -> Vec<Receipt> {
  cut
    .plan
    .pieces
    .iter()
    .zip(&cut.rows)
    .rev()
    .map(|(piece, rows)| host.work(piece, rows).unwrap())
    .collect()
}

fn whole(schema: &str, data: &str, bytes: &[&[u8]], profile: &str) -> Value {
  let host = Host::new().unwrap();
  let mut rules: Vec<_> = bytes
    .iter()
    .map(|b| {
      let mut rule = Rule::new(&host, schema, b, &[]).unwrap();
      rule.lay(schema, "", profile).unwrap();
      rule
    })
    .collect();
  report(schema, data, &mut rules, profile).unwrap()
}

struct Random(u64);
impl Random {
  fn below(&mut self, n: usize) -> usize {
    self.0 ^= self.0 << 13;
    self.0 ^= self.0 >> 7;
    self.0 ^= self.0 << 17;
    (self.0 >> 32) as usize % n
  }
}

#[test]
fn compare_jobs_on_seeded_graphs() {
  let schema = layout().json();
  let next = property("dot", "next");
  let back = property("dot", "back");
  let mood = property("dot", "mood");
  let mut draws = Random(0xde72_8941);
  let cases: Vec<_> = (0..6)
    .map(|gate| {
      let steps = draws.below(10);
      module(
        &format!("dot.walk{gate}"),
        &[("dot", "next"), ("dot", "back"), ("dot", "mood")],
        json!({"texts":["loud"]}),
        &format!(
          r#"
      (if (i32.eq (call $text (local.get $first) (i32.const {mood}))
                   (call $literal (i32.const 0)))
        (then
          (local.set $other (local.get $first))
          (block $done (loop $walk
            (br_if $done (i32.ge_u (local.get $i) (i32.const {steps})))
            (br_if $done (i32.le_s (call $count (local.get $other) (i32.const {next})) (i32.const 0)))
            (local.set $other (call $at (local.get $other) (i32.const {next}) (i32.const 0)))
            (local.set $i (i32.add (local.get $i) (i32.const 1)))
            (br $walk)))
          (if (i32.gt_s (call $count (local.get $first) (i32.const {next})) (i32.const 1))
            (then (local.set $n (call $count (local.get $other) (i32.const {back})))))))
      (if (i32.eq (call $text (local.get $first) (i32.const {mood})) (i32.const -1))
        (then
          (i32.store (i32.const 36) (i32.const 2))
          (i32.store (i32.const 40) (local.get $first))
          (i32.store (i32.const 44) (i32.const 2))
          (return (i32.const 2))))
      "#
        ),
      )
    })
    .collect();
  let bytes: Vec<_> = cases.iter().map(Vec::as_slice).collect();
  let profile = r#"["dot.walk0"]
version = 1
why = "Trial grouping"
except = [{ where = { mood = "quiet" }, off = true }]"#;
  let mut host = opened(&schema, &bytes, profile);
  let bare = Host::new().unwrap();
  let mut baseline: Vec<_> = bytes
    .iter()
    .map(|b| {
      let mut rule = Rule::new(&bare, &schema, b, &[]).unwrap();
      rule.lay(&schema, "", profile).unwrap();
      rule
    })
    .collect();
  let mut random = Random(0x5823_b17e);
  let mut jobs = 0;
  let mut blocked = 0;
  for sample in 0..180 {
    let n = 2 + random.below(10);
    let mut dots = Vec::new();
    for i in 0..n {
      let targets: Vec<_> = (0..random.below(4)).map(|_| format!("d{}", random.below(n))).collect();
      let x = 80_000 * (random.below(13) as i32 - 6);
      let mut dot = json!({"id":format!("d{i}"),"geometry":[x,0],"next":targets});
      match random.below(7) {
        0 => (),
        1 | 2 => dot["mood"] = json!("quiet"),
        _ => dot["mood"] = json!("loud"),
      }
      dots.push(dot);
    }
    let data = json!({"crs":"OGC:CRS84","dot":dots}).to_string();
    let wanted = report(&schema, &data, &mut baseline, profile).unwrap();
    let border = dots[random.below(n)]["geometry"][0].as_i64().unwrap();
    let cuts = [vec![border - 80_000, border, border + 80_000], vec![-1, 0, 1]];
    let cut = host.cut(&data, &cuts, n).unwrap();
    let replies = receipts(&mut host, &cut);
    let got = host.join(&cut.plan, replies).unwrap();
    assert_eq!(got.report.to_string(), wanted.to_string(), "sample {sample}: {data}");
    assert_eq!(got.jobs.len(), n * bytes.len());
    for (ordinal, job) in got.jobs.iter().enumerate() {
      let first = format!("d{}", ordinal % n);
      let rule = ordinal / n;
      assert_eq!(
        (job.ordinal, job.rule, job.first.as_str()),
        (ordinal, rule, first.as_str())
      );
      let findings: Vec<_> = wanted["findings"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|f| f["subjects"][0] == first && f["rule"] == format!("dot.walk{rule}"))
        .cloned()
        .collect();
      let gaps: Vec<_> = wanted["gaps"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|f| f["subjects"][0] == first && f["rule"] == format!("dot.walk{rule}"))
        .cloned()
        .collect();
      assert_eq!(
        job.status,
        if !gaps.is_empty() {
          Status::NoVerdict
        } else if findings.is_empty() {
          Status::Passed
        } else {
          Status::Findings
        }
      );
      if let Some(said) = &job.said {
        assert_eq!(said["findings"], json!(findings));
        assert_eq!(said["gaps"], json!(gaps));
      }
    }
    jobs += got.jobs.len();
    if sample % 3 == 0 {
      let mut missing = json!({"crs":"OGC:CRS84","dot":dots});
      missing["dot"][0]["next"] = json!(["absent"]);
      let missing = missing.to_string();
      let cut = host.cut(&missing, &cuts, n + 1).unwrap();
      let replies = receipts(&mut host, &cut);
      let joined = host.join(&cut.plan, replies).unwrap();
      let wanted = report(&schema, &missing, &mut baseline, profile).unwrap();
      assert_eq!(joined.report, wanted, "sample {sample}: {missing}");
      for job in joined.jobs {
        if job.first == "d0" && job.reason.as_deref() == Some("schema") {
          assert_eq!(job.missing, ["absent"]);
          assert_eq!(job.said.unwrap()["gaps"][0]["cause"], "schema.missing_target/d0@next");
          blocked += 1;
        }
      }
      let cut = host.cut(&data, &cuts, 0).unwrap();
      let replies = receipts(&mut host, &cut);
      for job in host.join(&cut.plan, replies).unwrap().jobs {
        assert_eq!(job.reason.as_deref(), Some("input_budget"));
        assert_eq!(job.missing, [job.first]);
        blocked += 1;
      }
    }
  }
  eprintln!("Compared {jobs} graph jobs and {blocked} explicit planning gaps");
}

#[test]
fn a_rule_can_ask_about_a_literal_elsewhere() {
  let schema = layout().json();
  let one = module(
    "dot.literal",
    &[],
    json!({"texts":["ember"]}),
    "(local.set $n (i32.add (local.get $n) (i32.ge_s (call $literal (i32.const 0)) (i32.const 0))))",
  );
  let bytes = [one.as_slice()];
  let mut host = opened(&schema, &bytes, "");
  let data = r#"{"crs":"OGC:CRS84","dot":[{"id":"D","geometry":[0,0]}],"badge":[{"id":"B","word":"ember"}]}"#;
  let cut = host.cut(data, &[vec![0], vec![]], 1).unwrap();
  let replies = receipts(&mut host, &cut);
  assert_eq!(
    host.join(&cut.plan, replies).unwrap().report,
    whole(&schema, data, &bytes, "")
  );
}

#[test]
fn a_gap_uses_the_snapshot_columns() {
  let schema = layout().json();
  let mood = property("dot", "mood");
  let one = module(
    "dot.gap",
    &[("badge", "word")],
    json!({"texts":["loud"]}),
    &format!(
      r#"
      (if (i32.eq (call $text (local.get $first) (i32.const {mood})) (call $literal (i32.const 0)))
        (then
          (i32.store (i32.const 32) (i32.const 0))
          (i32.store (i32.const 36) (i32.const 2))
          (i32.store (i32.const 40) (local.get $first))
          (i32.store (i32.const 44) (i32.const 0))
          (return (i32.const 2))))
    "#
    ),
  );
  let bytes = [one.as_slice()];
  let mut host = opened(&schema, &bytes, "");
  let data =
    r#"{"crs":"OGC:CRS84","dot":[{"id":"D","geometry":[0,0],"mood":"loud"}],"badge":[{"id":"B","word":"ember"}]}"#;
  let cut = host.cut(data, &[vec![0], vec![]], 1).unwrap();
  let replies = receipts(&mut host, &cut);
  let expected = whole(&schema, data, &bytes, "");
  assert_eq!(expected["gaps"][0]["reason"], "missing_value");
  assert_eq!(host.join(&cut.plan, replies).unwrap().report, expected);
}

#[test]
fn a_changed_finding_is_refused() {
  let schema = layout().json();
  let rule = module("dot.one", &[], json!({}), "");
  let bytes = [rule.as_slice()];
  let mut host = opened(&schema, &bytes, "");
  let data = r#"{"crs":"OGC:CRS84","dot":[{"id":"D","geometry":[0,0]}]}"#;
  let cut = host.cut(data, &[vec![0, 1], vec![-1, 0]], 1).unwrap();
  assert_eq!(cut.plan.pieces.len(), 1);
  assert_eq!(cut.plan.pieces[0].owner, [1, 2]);
  let mut replies = receipts(&mut host, &cut);
  replies[0].answers[0].said.as_mut().unwrap()["findings"][0]["measured"] = json!(999);
  assert!(host.join(&cut.plan, replies).is_err());
}

#[test]
fn a_host_can_retry_or_lose_a_piece_but_cannot_mix_plans() {
  let schema = layout().json();
  let rule = module("dot.one", &[], json!({}), "");
  let bytes = [rule.as_slice()];
  let mut host = opened(&schema, &bytes, "");
  let data = r#"{"crs":"OGC:CRS84","dot":[{"id":"first","geometry":[0,0]},{"id":"next","geometry":[1,0]}]}"#;
  let cuts = [vec![0, 1, 2], vec![-1, 0]];
  let cut = host.cut(data, &cuts, 1).unwrap();
  assert_eq!(cut.plan.pieces.len(), 2);

  let mut replies = receipts(&mut host, &cut);
  replies[1].answers.pop();
  let answered = host.join(&cut.plan, replies).unwrap();
  assert_eq!(answered.jobs[0].reason.as_deref(), Some("missing_reply"));
  let mut replies = receipts(&mut host, &cut);
  replies.pop();
  let answered = host.join(&cut.plan, replies).unwrap();
  assert_eq!(answered.jobs[0].reason.as_deref(), Some("missing_piece"));
  assert_eq!(answered.jobs[0].missing, ["first"]);
  assert_eq!(answered.jobs[1].status, Status::Findings);

  let mut replies = receipts(&mut host, &cut);
  replies.push(host.work(&cut.plan.pieces[0], &cut.rows[0]).unwrap());
  assert!(host.join(&cut.plan, replies).is_err());
  let other = host.cut(&data.replace("next", "later"), &cuts, 1).unwrap();
  let replies = receipts(&mut host, &cut);
  assert!(host.join(&other.plan, replies).is_err());

  let mut changed = serde_json::to_value(&cut.plan).unwrap();
  changed["pieces"][1]["jobs"][0] = changed["pieces"][0]["jobs"][0].clone();
  let changed = serde_json::from_value(changed).unwrap();
  assert!(host.join(&changed, vec![]).is_err());
  let retry = receipts(&mut host, &cut);
  assert_eq!(
    host.join(&cut.plan, retry).unwrap().report,
    whole(&schema, data, &bytes, "")
  );
}

#[test]
fn an_unplanned_read_stops_the_rule_on_the_piece() {
  let schema = layout().json();
  let mood = property("dot", "mood");
  let back = property("dot", "back");
  let rule = module(
    "dot.hidden",
    &[("dot", "mood")],
    json!({"texts":["loud"]}),
    &format!(
      r#"
      (if (i32.eq (call $text (local.get $first) (i32.const {mood})) (call $literal (i32.const 0)))
        (then (drop (call $count (local.get $first) (i32.const {back})))))
    "#
    ),
  );
  let bytes = [rule.as_slice()];
  let data = r#"{"crs":"OGC:CRS84","dot":[{"id":"A","geometry":[0,0],"mood":"loud","next":[]},{"id":"B","geometry":[1,0],"mood":"quiet","next":[]}]}"#;
  let mut host = opened(&schema, &bytes, "");
  let cut = host.cut(data, &[vec![], vec![]], 2).unwrap();
  let replies = receipts(&mut host, &cut);
  let answer = host.join(&cut.plan, replies).unwrap();
  assert!(answer.jobs.iter().all(|a| a.reason.as_deref() == Some("stopped")));
  assert!(answer.report["findings"].as_array().unwrap().is_empty());
  assert!(
    answer.report["stopped"][0]["why"]
      .as_str()
      .unwrap()
      .contains("unplanned link")
  );
}

#[test]
fn a_missing_target_is_different_from_a_lost_worker() {
  let schema = layout().json();
  let next = property("dot", "next");
  let rule = module(
    "dot.lost",
    &[("dot", "next")],
    json!({}),
    &format!("(drop (call $count (local.get $first) (i32.const {next})))"),
  );
  let bytes = [rule.as_slice()];
  let host = opened(&schema, &bytes, "");
  let data = r#"{"crs":"OGC:CRS84","dot":[{"id":"D","geometry":[0,0],"next":["absent","also-absent"]}]}"#;
  let cut = host.cut(data, &[vec![0], vec![]], 8).unwrap();
  let received = host
    .join(&cut.plan, receipts(&mut opened(&schema, &bytes, ""), &cut))
    .unwrap();
  assert_eq!(received.jobs[0].reason.as_deref(), Some("schema"));
  assert_eq!(received.jobs[0].missing, ["absent"]);
  assert_eq!(received.report["gaps"][0]["cause"], "schema.missing_target/D@next");
  assert_eq!(cut.plan.pieces[0].jobs[0].absent, ["absent", "also-absent"]);
  let answer = host.join(&cut.plan, vec![]).unwrap();
  assert_eq!(answer.jobs[0].reason.as_deref(), Some("missing_piece"));
  assert_eq!(answer.jobs[0].missing, ["D"]);
  assert_eq!(answer.report["findings"], received.report["findings"]);
}

#[test]
fn walk_both_sides_and_keep_repeated_findings_in_order() {
  let schema = layout().json();
  let modules: Vec<_> = ["minimum", "maximum", "mean", "paired"]
    .into_iter()
    .enumerate()
    .map(|(which, label)| {
      let id = format!("strip.{label}");
      let paired = which == 3;
      let method = if paired { 0 } else { 3 };
      let trim = if paired {
        "(local.set $n (call $trim (local.get $n) (i32.const 1) (f64.const 100000) (f64.const 0)))"
      } else {
        ""
      };
      let answer = if which >= 2 {
        "(call $stat (local.get $n) (i32.const 0) (f64.const 0))".to_owned()
      } else {
        format!("(call $length (call $read (local.get $n) (i32.const {which}) (f64.const 0)) (i32.const 0))")
      };
      module(
        &id,
        &[("strip", "sides")],
        json!({
          "rule":{"numbers": [],"id":id,"version":1,"kind":"strip","text":"Walk between the sides.","link":"sides",
            "limit":{"name":"max_width_mm","value":{"count":0,"unit":"mm","of":"Length"},"stricter":1,"why":"Find a width"}},
          "examples":[{"name":"Parallel","things":[
            {"kind":"strip","id":"L","values":{"geometry":[[0,0],[4,0]],"sides":["R"]}},
            {"kind":"strip","id":"R","values":{"geometry":[[0,1],[4,1]],"sides":[]}}],
            "expect":[{"on":"L/R","value":{"count":1000,"unit":"mm","of":"Length"},"at":[0,0],"shown":{}}]}]
        }),
        &format!(
          r#"
      (local.set $i (call $list))
      (local.set $other (call $list))
      (drop (call $add (local.get $i) (f64.convert_i32_s (local.get $first))))
      (drop (call $add (local.get $other) (f64.convert_i32_s (local.get $second))))
      (local.set $n (call $open (i32.const {method}) (local.get $i) (local.get $other)))
      {trim}
      (f64.store (i32.const 16) {answer})
      (return (i32.const 0))
    "#
        ),
      )
    })
    .collect();
  let bytes: Vec<_> = modules.iter().map(Vec::as_slice).collect();
  let mut host = opened(&schema, &bytes, "");
  let ordinary = Host::new().unwrap();
  let mut baseline: Vec<_> = bytes
    .iter()
    .map(|b| Rule::new(&ordinary, &schema, b, &[]).unwrap())
    .collect();
  let mut random = Random(0x2a91_007f);
  for _ in 0..72 {
    let n = 3 + random.below(6);
    let mut rows = vec![
      json!({"id":"L", "geometry":[[-300000,0],[300000,0]],"sides":["R/T","R/T","W"]}),
      json!({"id":"L/R", "geometry":[[-300000,90000],[300000,90000]],"sides":["T"]}),
    ];
    for (id, height) in [("R/T", 20000), ("W", 37000), ("T", 150000)] {
      let mut points: Vec<_> = (0..n)
        .map(|i| [(i as i32 - 1) * 100_000 - 200_000, height + random.below(8000) as i32])
        .collect();
      if random.below(2) == 0 {
        points.reverse();
      }
      rows.push(json!({"id":id,"geometry":points,"sides":[]}));
    }
    let cuts = [vec![-400_000, -300_000, 0, 200_000], vec![0, 25000]];
    let data = json!({"crs":"OGC:CRS84","strip":rows}).to_string();
    let wanted = report(&schema, &data, &mut baseline, "").unwrap();
    let cut = host.cut(&data, &cuts, 9).unwrap();
    let replies = receipts(&mut host, &cut);
    let got = host.join(&cut.plan, replies).unwrap();
    assert_eq!(got.report.to_string(), wanted.to_string(), "{data}");
    for group in got.jobs.chunks(5) {
      assert_eq!(group[0].status, Status::Findings);
      let findings = group[0].said.as_ref().unwrap()["findings"].as_array().unwrap();
      assert_eq!(findings.len(), 3);
      assert_eq!(findings[0], findings[1]);
      let other = &group[1].said.as_ref().unwrap()["findings"][0];
      assert!(findings[0]["key"].as_str().unwrap().ends_with("/L/R%2FT"));
      assert!(other["key"].as_str().unwrap().ends_with("/L%2FR/T"));
      assert_ne!(findings[0]["measured"], other["measured"]);
    }
  }
}

#[test]
#[ignore = "runs a rule up to the native map-wide fuel limit"]
fn collect_the_native_budget_counterexample() {
  let schema = layout().json();
  let mood = property("dot", "mood");
  let next = property("dot", "next");
  let module = module(
    "dot.cost",
    &[("dot", "next"), ("dot", "mood")],
    json!({"texts":["loud"]}),
    &format!(
      r#"
    (if (i32.eq (call $text (local.get $first) (i32.const {mood})) (call $literal (i32.const 0)))
      (then
        (loop $burn
          (drop (call $count (local.get $first) (i32.const {next})))
          (local.set $i (i32.add (local.get $i) (i32.const 1)))
          (br_if $burn (i32.lt_u (local.get $i) (i32.const 260000))))))
  "#
    ),
  );
  let bytes = [module.as_slice()];
  let dots: Vec<_> = (0..5)
    .map(|i| {
      json!({
        "id":format!("cost{i}"),"geometry":[i * 1000,0],"mood":"loud","next":[]
      })
    })
    .collect();
  let data = json!({"crs":"OGC:CRS84","dot":dots}).to_string();
  let wanted = whole(&schema, &data, &bytes, "");
  assert_eq!(wanted["stopped"].as_array().unwrap().len(), 1);
  let mut host = opened(&schema, &bytes, "");
  let cut = host.cut(&data, &[vec![1000, 2000, 3000, 4000], vec![]], 1).unwrap();
  let replies = receipts(&mut host, &cut);
  let got = host.join(&cut.plan, replies).unwrap();
  assert_eq!(got.report["findings"].as_array().unwrap().len(), 5);
  eprintln!("whole: {}; pieces: {} findings", wanted["stopped"], got.jobs.len());
}

#[test]
#[ignore = "demonstrates a rule that treats a local handle as data"]
fn collect_the_row_number_counterexample() {
  let schema = layout().json();
  let module = module(
    "dot.number",
    &[],
    json!({}),
    "(local.set $n (i32.add (local.get $first) (i32.const 1)))",
  );
  let bytes = [module.as_slice()];
  let data = r#"{"crs":"OGC:CRS84","dot":[{"id":"A","geometry":[-1,0]},{"id":"B","geometry":[1,0]}]}"#;
  let expected = whole(&schema, data, &bytes, "");
  let mut host = opened(&schema, &bytes, "");
  let cut = host.cut(data, &[vec![0], vec![]], 1).unwrap();
  let replies = receipts(&mut host, &cut);
  let got = host.join(&cut.plan, replies).unwrap();
  assert_eq!(expected["findings"][1]["measured"], 2);
  assert_eq!(got.report["findings"][1]["measured"], 1);
  assert_eq!(got.jobs[1].status, Status::Findings);
}

#[test]
fn a_record_without_its_link_cannot_prove_an_inspection_is_missing() {
  let schema = layout().json();
  let p = property("dot", "entries");
  let test = module(
    "dot.inspected",
    &[("dot", "entries")],
    json!({}),
    &format!("(local.set $n (i32.eqz (call $count (local.get $first) (i32.const {p}))))"),
  );
  let bytes = [test.as_slice()];
  let mut host = opened(&schema, &bytes, "");
  for (entry, expected) in [
    (json!({"id":"inspection"}), Status::NoVerdict),
    (json!({"id":"inspection","post":null}), Status::Findings),
    (json!({"id":"inspection","post":"P"}), Status::Passed),
  ] {
    let data = json!({"crs":"OGC:CRS84","dot":[{"id":"P","geometry":[1000,0]}],"entry":[entry]}).to_string();
    let cut = host.cut(&data, &[vec![0], vec![]], 3).unwrap();
    let replies = receipts(&mut host, &cut);
    let result = host.join(&cut.plan, replies).unwrap();
    assert_eq!(result.report.to_string(), whole(&schema, &data, &bytes, "").to_string());
    assert_eq!(result.jobs[0].status, expected);
    if expected == Status::NoVerdict {
      assert_eq!(result.jobs[0].missing, ["inspection"]);
      assert_eq!(result.jobs[0].reason.as_deref(), Some("unknown_incoming"));
      assert_eq!(result.report["findings"], json!([]));
    }
  }
}

#[test]
fn move_undrawn_gates_without_moving_their_searches() {
  let schema = layout().json();
  let dot = loxodrome_engine::schema::Schema::read(&schema)
    .unwrap()
    .kind("dot")
    .unwrap();
  let posts = property("gate", "posts");
  let test = module(
    "gate.room",
    &[("gate", "posts")],
    json!({
      "rule":{"numbers":[],"id":"gate.room","version":1,"kind":"gate","text":"No post near the first one.",
        "reach":{"count":2,"unit":"m","of":"Length"},
        "limit":{"name":"max_posts","value":0,"stricter":1,"why":"Make room"}},
      "examples":[{"name":"Room","things":[
        {"kind":"dot","id":"A","values":{"geometry":[0,0]}},
        {"kind":"dot","id":"B","values":{"geometry":[5,0]}},
        {"kind":"gate","id":"G","values":{"posts":["A","B"]}}],"expect":[]},
        {"name":"Another post","things":[
        {"kind":"dot","id":"A","values":{"geometry":[0,0]}},
        {"kind":"dot","id":"B","values":{"geometry":[1,0]}},
        {"kind":"gate","id":"G","values":{"posts":["A","B"]}}],
        "expect":[{"on":"G","value":1,"at":[0,0],"shown":{}}]}]
    }),
    &format!(
      r#"
      (local.set $other (call $at (local.get $first) (i32.const {posts}) (i32.const 0)))
      (local.set $i (call $list))
      (i32.store (i32.const 24) (call $place (local.get $other) (i32.const 0)))
      (drop (call $add (local.get $i) (f64.const {dot})))
      (local.set $n (call $size (call $near (local.get $other) (local.get $i) (f64.const 2000000))))
    "#
    ),
  );
  let bytes = [test.as_slice()];
  let mut host = opened(&schema, &bytes, "");
  let mut park = json!({
    "crs":"OGC:CRS84",
    "dot":[{"id":"I","geometry":[0,0]},{"id":"P","geometry":[99000,0]},{"id":"Q","geometry":[108000,0]}],
    "gate":[{"id":"west","posts":["I","P"]},{"id":"east","posts":["P","I"]}]
  });
  let cuts = [vec![0, 50000], vec![0]];
  let owners = [("east".into(), [2, 1])].into();
  for status in [Status::Findings, Status::NoVerdict] {
    let data = park.to_string();
    let plain = host.cut(&data, &cuts, 10).unwrap();
    assert_eq!(plain.plan.pieces.len(), 1);
    let moved = host.cut_with_owners(&data, &cuts, 10, &owners).unwrap();
    assert_eq!(moved.plan.pieces.len(), 2);
    for (i, piece) in moved.plan.pieces.iter().enumerate() {
      assert_eq!(piece.owner, [[0, 0], [2, 1]][i]);
      assert_eq!(piece.jobs[0].need, plain.plan.pieces[0].jobs[i].need);
    }
    let stale = receipts(&mut host, &plain);
    assert!(host.join(&moved.plan, stale).is_err());
    let replies = receipts(&mut host, &moved);
    let got = host.join(&moved.plan, replies).unwrap();
    assert_eq!(got.report.to_string(), whole(&schema, &data, &bytes, "").to_string());
    assert_eq!(got.jobs[0].status, Status::Passed);
    assert_eq!(got.jobs[1].status, status);
    if status == Status::NoVerdict {
      assert_eq!(got.jobs[1].reason.as_deref(), Some("outside_coverage"));
      assert_eq!(got.jobs[1].missing, ["dot"]);
    }
    for (id, owner) in [("west", [3, 0]), ("east", [0, 2]), ("P", [0, 0])] {
      assert!(
        host
          .cut_with_owners(&data, &cuts, 10, &[(id.into(), owner)].into())
          .is_err()
      );
    }
    park["dot"].as_array_mut().unwrap().truncate(2);
    park["covers"] = json!({"shell":[[-100000,-100000],[100000,-100000],[100000,100000],[-100000,100000]]});
  }
}

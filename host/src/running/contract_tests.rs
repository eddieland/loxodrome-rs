//! What a host reads from a module and what it makes of it, on the yard in
//! `tests/contract`. The compiler and the Rust library write the same.

use crate::*;

const LAYOUT: &str = include_str!("../../../tests/contract/layout.json");
const RULE: &str = include_str!("../../../tests/contract/rule-3.json");
/// The rule of format 4.
const LOAD: &str = include_str!("../../../tests/contract/rule-4.json");
const ROWS: &str = r#"{"crs": "OGC:CRS84", "post": [], "swing": [
  {"id": "S", "geometry": [[0, 0], [17966, 0]], "seats": 2, "age_group": "all"}]}"#;

fn read(text: &str) -> Value {
  serde_json::from_str(text).unwrap()
}

fn answer() -> Value {
  read(include_str!("../../../tests/contract/answer.json"))
}

fn at(name: &str) -> i64 {
  answer()["memory"][name].as_i64().unwrap()
}

fn code(name: &str) -> i64 {
  answer()["answers"][name].as_i64().unwrap()
}

/// The section of the example for a module that asks only `place_on`.
fn section() -> Value {
  let mut said = read(RULE);
  said["measures"] = json!({});
  said["reads"] = json!(["place_on"]);
  said["rule"]["trial"] = json!(false);
  said
}

/// A module with this section, memory and body of `judge`.
fn module(section: &Value, pages: usize, body: &str) -> Vec<u8> {
  let text = section.to_string().replace('\\', "\\\\").replace('"', "\\\"");
  let all = format!(
    r#"(module (import "core" "place_on" (func $place_on (param i32 i32) (result i32)))
      (memory (export "memory") {pages})
      (func (export "judge") (param $first i32) (param $second i32) (result i32) {body})
      (@custom "rule" "{text}"))"#
  );
  wat::parse_str(all).unwrap()
}

fn rule(section: &Value, body: &str) -> Result<Rule, String> {
  Rule::new(&Host::new()?, LAYOUT, &module(section, 1, body), &[])
}

fn told(section: &Value, body: &str) -> Value {
  let result = report(LAYOUT, ROWS, &mut [rule(section, body).unwrap()], "").unwrap();
  for part in [&result, &result["tried"]] {
    for field in ["stopped", "gaps"] {
      for item in part[field].as_array().unwrap() {
        let code = item["code"]
          .as_str()
          .and_then(Code::lookup)
          .expect("publish a code for each diagnostic");
        if field == "gaps" {
          assert_eq!(Some(code), Code::gap(item["reason"].as_str().unwrap()));
        }
      }
    }
  }
  result
}

/// Write numbers at the places that `answer.json` names.
fn put(all: &[(i64, i64)]) -> String {
  let put = |(at, value): &(i64, i64)| format!("(i32.store (i32.const {at}) (i32.const {value}))");
  all.iter().map(put).collect()
}

/// A measured quantity without a pin and without shown places.
fn measured(value: f64) -> String {
  let value = format!("(f64.store (i32.const {}) (f64.const {value}))", at("value"));
  value + &put(&[(at("place"), -1), (at("shown"), 0)])
}

#[test]
fn a_value_is_read_where_the_compiler_leaves_it() {
  let body = measured(1e6) + &format!("(i32.const {})", code("measured"));
  let said = told(&section(), &body);
  let one = &said["findings"][0];
  assert_eq!((&one["key"], &one["measured"]), (&json!("swing.room/S"), &json!(1000)));
  assert_eq!(one["at"], json!({"lat_ndeg": 0, "lon_ndeg": 0}));
}

#[test]
fn a_limit_without_a_unit_is_read_as_a_whole_number() {
  let mut section = section();
  section["rule"]["limit"] = json!({"name": "min_seats", "value": 9, "stricter": -1, "why": "so"});
  section["rule"]["exceptions"] = json!([]);
  section["rule"].as_object_mut().unwrap().remove("range");
  // Beyond what a double can hold, so that both ways to read it differ.
  let body = format!(
    "(i64.store (i32.const {}) (i64.const -7)) {} (i32.const 0)",
    at("value"),
    put(&[(at("place"), -1), (at("shown"), 0)])
  );
  assert_eq!(told(&section, &body)["findings"][0]["measured"], -7);
}

#[test]
fn a_pin_and_shown_places_are_read_where_the_compiler_leaves_them() {
  let form = answer()["list of shown places"].clone();
  let part = |name: &str| form[name].as_i64().unwrap();
  let mut section = section();
  section["labels"] = json!(["foot", "top"]);
  let (list, entries) = (128, 200);
  let entry = |number: i64, label: i64| {
    let begin = entries + number * part("bytes of an entry");
    format!(
      "(i32.store (i32.const {}) (i32.const {label}))
       (i32.store (i32.const {}) (call $place_on (local.get $first) (i32.const {number})))",
      begin + part("label"),
      begin + part("place")
    )
  };
  let body = measured(1e6)
    + &format!(
      "(i32.store (i32.const {}) (call $place_on (local.get $first) (i32.const 1)))",
      at("place")
    )
    + &put(&[
      (at("shown"), list),
      (list + part("count"), 2),
      (list + part("entries"), entries),
    ])
    // The second one has no zeros, as empty memory has.
    + &entry(0, 0)
    + &entry(1, 1)
    + "(i32.const 0)";
  let said = told(&section, &body);
  let one = &said["findings"][0];
  assert_eq!(one["at"]["lon_ndeg"], 17_966);
  let shown = |name: &str| one["shown"][name]["lon_ndeg"].clone();
  assert_eq!((shown("foot"), shown("top")), (json!(0), json!(17_966)));
}

#[test]
fn a_gap_is_read_where_the_compiler_leaves_it() {
  let abouts = answer()["about"].clone();
  for (number, name) in answer()["reasons"].as_array().unwrap().iter().enumerate() {
    if name == "as a measurement said" {
      continue;
    }
    for (about, wanted) in [(0, "toddlers"), (1, "S"), (2, "age_group")] {
      // The property is the second of the module and not of the schema.
      let body = put(&[(at("reason"), number as i64), (at("about"), about), (at("property"), 1)])
        + &format!(
          "(i32.store (i32.const {}) {}) (i32.const {})",
          at("subject"),
          if about == 0 {
            "(i32.const -3)"
          } else {
            "(local.get $first)"
          },
          code("no verdict")
        );
      let said = told(&section(), &body);
      let gap = &said["gaps"][0];
      let what = &abouts[about as usize];
      if name == "not_in_data" {
        // That is no gap of one thing, so it is only counted.
        assert_eq!((gap, &said["not_in_data"][wanted]), (&Value::Null, &json!(1)), "{what}");
      } else {
        assert_eq!((&gap["reason"], &gap["about"]), (name, &json!(wanted)), "{what}");
      }
      assert_eq!(said["findings"], json!([]));
    }
  }
}

#[test]
fn an_end_of_a_call_without_a_measurement_says_nothing() {
  let said = told(&section(), &format!("(i32.const {})", code("end of call")));
  assert_eq!((&said["findings"], &said["gaps"]), (&json!([]), &json!([])));
  assert_eq!(said["stopped"], json!([]));
}

/// The rule of format 4 for a module that asks only `place_on`.
fn load() -> Value {
  let mut said = read(LOAD);
  said["reads"] = json!(["place_on"]);
  said["rule"]["limit"].as_object_mut().unwrap().remove("exact").unwrap();
  for name in ["limit", "range", "comparison"] {
    said["rule"].as_object_mut().unwrap().remove(name).unwrap();
  }
  said["rule"]["numbers"] = json!([]);
  said["rule"]["exceptions"] = json!([]);
  said["texts"] = json!(["nobody can sit", "nobody tested it"]);
  said["examples"] = json!([]);
  said
}

#[test]
fn a_decision_is_read_where_the_compiler_leaves_it() {
  for (name, reason) in [("pass", -1), ("failure", 1), ("skip", 0)] {
    let body = put(&[(at("place"), -1), (at("shown"), 0), (at("reason"), reason)]);
    let body = body + &format!("(i32.const {})", code(name));
    let asked = Recording {
      passes: true,
      skips: true,
    };
    let said = report_recording(LAYOUT, ROWS, &mut [rule(&load(), &body).unwrap()], "", asked).unwrap();
    let told = ["passed", "findings", "skipped"].map(|list| said[list].as_array().unwrap().len());
    let wanted = ["pass", "failure", "skip"].map(|one| usize::from(one == name));
    assert_eq!((told, &said["stopped"]), (wanted, &json!([])), "{name}");
    match name {
      "pass" => assert_eq!(said["passed"], json!(["swing.load/S"])),
      "failure" => assert_eq!(said["findings"][0]["reason"], "nobody tested it"),
      _ => assert_eq!(said["skipped"][0]["reason"], "nobody can sit"),
    }
  }
}

#[test]
fn what_is_not_in_the_data_is_counted_over_all_rules() {
  let body = |subject: i64| {
    put(&[(at("reason"), 5), (at("about"), 0), (at("subject"), subject)])
      + &format!("(i32.const {})", code("no verdict"))
  };
  let named = |id: &str, on_trial: bool| {
    let mut section = section();
    section["rule"]["id"] = json!(id);
    section["rule"]["trial"] = json!(on_trial);
    section["texts"] = json!(["shade", "bark"]);
    section
  };
  // −3 is the first text of a rule that no map has, and −4 the second.
  let mut rules = [
    rule(&named("a.one", false), &body(-3)).unwrap(),
    rule(&named("a.two", false), &body(-3)).unwrap(),
    rule(&named("b.one", false), &body(-4)).unwrap(),
    rule(&named("c.one", true), &body(-3)).unwrap(),
  ];
  let mut rows = read(ROWS);
  let mut other = rows["swing"][0].clone();
  other["id"] = json!("T");
  rows["swing"].as_array_mut().unwrap().push(other);
  let said = report(LAYOUT, &rows.to_string(), &mut rules, "").unwrap();
  for part in [&said, &said["tried"]] {
    assert_eq!(part["not_in_data_code"], "G006");
  }
  assert_eq!(said["not_in_data"], json!({"shade": 4, "bark": 2}));
  assert_eq!(said["tried"]["not_in_data"], json!({"shade": 2}));
}

#[test]
fn nothing_of_a_rule_that_stopped_is_in_the_next_report() {
  // It measures the first thing of a map and stops at the second.
  let body = format!(
    "(if (local.get $first) (then (return (i32.const {})))) {} (i32.const 0)",
    -(1 << 24),
    measured(1e6)
  );
  let mut rule = [rule(&section(), &body).unwrap()];
  let mut rows = read(ROWS);
  let swing = |id: &str| json!({"id": id, "geometry": [[0, 0], [17_966, 0]], "seats": 2, "age_group": "all"});
  let mut told = |ids: &[&str]| {
    rows["swing"] = ids.iter().map(|id| swing(id)).collect();
    let said = report(LAYOUT, &rows.to_string(), &mut rule, "").unwrap();
    let keys: Vec<_> = said["findings"]
      .as_array()
      .unwrap()
      .iter()
      .map(|one| one["key"].as_str().unwrap().to_owned())
      .collect();
    (keys, said["stopped"].as_array().unwrap().len())
  };
  let none = Vec::<String>::new();
  assert_eq!(told(&["A", "B"]), (none.clone(), 1));
  assert_eq!(told(&["C"]), (vec!["swing.room/C".to_owned()], 0));
  assert_eq!(told(&["D", "E"]), (none, 1));
}

#[test]
fn a_stop_names_its_reason_its_file_and_its_line() {
  let why = |body: &str| {
    let said = told(&section(), body);
    assert_eq!((&said["findings"], &said["gaps"]), (&json!([]), &json!([])));
    said["stopped"][0]["why"].as_str().unwrap().to_owned()
  };
  for (number, name) in (1..).zip(answer()["stops"].as_array().unwrap()) {
    // The second file, line 7.
    let said = why(&format!("(i32.const {})", -(number << 24 | 1 << 16 | 7)));
    assert!(said.contains("kinds.py, line 7"), "{name}: {said}");
    let wanted = loxodrome_digest::module::fault(number as u32, "kinds.py");
    assert!(said.contains(&wanted), "{name}: {said}");
  }
  // Format 3 has no such answer. A later format may use the number, and then it
  // says so in other words.
  why("(i32.const 3)");
  assert!(why("(i32.const 99)").contains("99"));
}

#[test]
fn a_trap_leaves_its_line_and_its_text() {
  let text = "no rope";
  let mut body: String = text
    .bytes()
    .chain([0])
    .enumerate()
    .map(|(at, byte)| format!("(i32.store8 (i32.const {}) (i32.const {byte}))", 300 + at))
    .collect();
  body += &put(&[(at("stopped"), 1 << 16 | 9), (at("why"), 300)]);
  let said = told(&section(), &(body + "unreachable"));
  let why = said["stopped"][0]["why"].as_str().unwrap();
  assert!(why.contains("kinds.py, line 9") && why.contains(text), "{why}");
}

#[test]
fn a_module_has_4_mib_and_its_memory_32() {
  let host = Host::new().unwrap();
  let body = "(i32.const 1)";
  for (pages, fits) in [(512, true), (513, false)] {
    let made = Rule::new(&host, LAYOUT, &module(&section(), pages, body), &[]);
    let said = made.and_then(|rule| report(LAYOUT, ROWS, &mut [rule], ""));
    let is_judged = said.is_ok_and(|said| said["stopped"] == json!([]));
    assert_eq!(is_judged, fits, "{pages}");
  }
  let sound = module(&section(), 1, body);
  let with_length = |length: usize| {
    let mut all = sound.clone();
    // A section without a meaning: its kind, its size in four bytes, its name.
    let inner = length - all.len() - 5;
    all.push(0);
    all.extend([0, 7, 14, 21].map(|by| (inner >> by & 0x7f) as u8 | if by < 21 { 0x80 } else { 0 }));
    all.extend([1, b'x']);
    all.resize(length, 0);
    all
  };
  assert!(Rule::new(&host, LAYOUT, &with_length(4 << 20), &[]).is_ok());
  let error = Rule::new(&host, LAYOUT, &with_length((4 << 20) + 1), &[])
    .err()
    .unwrap();
  assert!(error.contains("4194304"), "{error}");
}

#[test]
fn a_word_counts_for_5000_steps() {
  assert_eq!(running::WORD, 5_000);
  let mut rule = rule(
    &section(),
    "(drop (call $place_on (local.get $first) (i32.const 0))) (i32.const 1)",
  )
  .unwrap();
  report(LAYOUT, ROWS, std::slice::from_mut(&mut rule), "").unwrap();
  let asked = rule.asked();
  // The few of the module itself come on top.
  assert!(
    (5_000..5_100).contains(&asked.first.max(rule.running.steps)),
    "{asked:?}"
  );
}

fn names(value: &Value) -> Vec<&str> {
  let mut all: Vec<_> = value.as_object().unwrap().keys().map(String::as_str).collect();
  all.sort_unstable();
  all
}

#[test]
fn a_report_has_the_fields_that_others_read() {
  let body = measured(1e6) + "(i32.const 0)";
  let mut on_trial = section();
  on_trial["rule"]["trial"] = json!(true);
  on_trial["rule"]["id"] = json!("swing.tried");
  let rules = || [rule(&section(), &body).unwrap(), rule(&on_trial, &body).unwrap()];
  let said = report(LAYOUT, ROWS, &mut rules(), "").unwrap();
  let own = ["findings", "gaps", "not_in_data", "stopped"];
  assert_eq!(names(&said["tried"]), own);
  for name in own.into_iter().chain(["builds", "tried"]) {
    assert!(said.get(name).is_some(), "{name}");
  }
  assert_eq!(said.get("passed"), None);
  assert_eq!(said.get("missing_tables"), None);
  // What is on trial is seen, and apart.
  assert_eq!(said["findings"].as_array().unwrap().len(), 1);
  assert_eq!(said["tried"]["findings"][0]["key"], "swing.tried/S");
  let passes = report_recording(LAYOUT, ROWS, &mut rules(), "", true).unwrap();
  assert_eq!(
    (&passes["passed"], &passes["tried"]["passed"]),
    (&json!([]), &json!([]))
  );
}

#[test]
fn a_build_is_the_digest_of_the_bytes_that_were_loaded() {
  let bytes = module(&section(), 1, "(i32.const 1)");
  let rule = Rule::new(&Host::new().unwrap(), LAYOUT, &bytes, &[]).unwrap();
  let said = report(LAYOUT, ROWS, &mut [rule], "").unwrap();
  let build = json!({"swing.room": {"version": 1, "module": loxodrome_digest::digest(&bytes)}});
  assert_eq!(said["builds"], build);
}

#[test]
fn a_missing_table_is_named_with_the_rules_that_begin_there() {
  let rows = r#"{"crs": "OGC:CRS84", "post": []}"#;
  let said = report(LAYOUT, rows, &mut [rule(&section(), "(i32.const 1)").unwrap()], "").unwrap();
  assert_eq!(said["missing_tables"], json!({"swing": ["swing.room"]}));
  assert_eq!(said["gaps"], json!([]));
}

#[test]
fn a_refused_map_has_one_problem_and_no_answers() {
  let said = report(LAYOUT, "{", &mut [rule(&section(), "(i32.const 1)").unwrap()], "").unwrap();
  let problems = said["problems"].as_array().unwrap();
  assert_eq!((problems.len(), &problems[0]["fatal"]), (1, &json!(true)));
  assert!(problems[0]["code"].is_string() && problems[0]["key"].is_string());
  assert_eq!(said["builds"], json!({}));
  for name in ["findings", "gaps", "stopped"] {
    assert_eq!((&said[name], &said["tried"][name]), (&json!([]), &json!([])), "{name}");
  }
}

#[test]
fn findings_come_by_key_and_gaps_by_rule_key_reason_and_about() {
  let one = |rule: &str, key: &str, reason: &str, about: Value| json!({"rule": rule, "key": key, "reason": reason, "about": about, "number": 1});
  let sorted = [
    one("a", "z", "z", json!("z")),
    one("b", "a", "z", json!("z")),
    one("b", "b", "a", json!("z")),
    one("b", "b", "b", json!(null)),
    one("b", "b", "b", json!("a")),
  ];
  let mut sums = Sums {
    gaps: sorted.iter().rev().cloned().collect(),
    findings: ["é", "a/", "a", "B"].map(|key| json!({ "key": key })).into(),
    ..Sums::default()
  };
  // Equal ones stay as they came.
  for number in [2, 3] {
    let mut again = sorted[0].clone();
    again["number"] = json!(number);
    sums.gaps.push(again);
  }
  let said = sums.said();
  let gaps = said["gaps"].as_array().unwrap();
  assert_eq!(
    [0, 1, 2].map(|at| gaps[at]["number"].clone()),
    [1, 2, 3].map(Value::from)
  );
  assert_eq!((&gaps[0], &gaps[3..]), (&sorted[0], &sorted[1..]));
  let keys: Vec<_> = said["findings"]
    .as_array()
    .unwrap()
    .iter()
    .map(|one| &one["key"])
    .collect();
  assert_eq!(keys, ["B", "a", "a/", "é"]);
}

/// Whether an object has these fields. Others may come beside them.
#[track_caller]
fn has(value: &Value, fields: &[&str]) {
  for field in fields {
    assert!(value.get(field).is_some(), "{field}: {value}");
  }
}

#[test]
fn pieces_have_the_fields_that_another_host_reads() {
  let body = measured(1e6) + "(i32.const 0)";
  let mut section = section();
  // This rule measures the same everywhere, also where nobody counted.
  let examples = section["examples"].as_array_mut().unwrap();
  examples.retain(|one| one["name"] != "Nobody counted the seats");
  let bytes = module(&section, 1, &body);
  let mut host = pieces::Pieces::new(LAYOUT, &[&bytes], "", &Default::default(), &Default::default()).unwrap();
  let mut rows = read(ROWS);
  let mut other = rows["swing"][0].clone();
  (other["id"], other["geometry"]) = (json!("T"), json!([[1_000_000, 0], [1_017_966, 0]]));
  rows["swing"].as_array_mut().unwrap().push(other);

  // Longitude first. A place on a boundary is east of it.
  let cut = host.cut(&rows.to_string(), &[vec![1_000_000], vec![]], 10).unwrap();
  let plan = json!(cut.plan);
  has(&plan, &["rules", "pieces"]);
  has(
    &plan["rules"][0],
    &[
      "id",
      "version",
      "kinds",
      "each",
      "links",
      "limits_by",
      "reach_um",
      "trial",
    ],
  );
  let owned = |piece: &Value| (piece["owner"].clone(), piece["jobs"][0]["first"].clone());
  assert_eq!(owned(&plan["pieces"][0]), (json!([0, 0]), json!("S")));
  assert_eq!(owned(&plan["pieces"][1]), (json!([1, 0]), json!("T")));
  has(&plan["pieces"][0], &["run", "owner", "jobs", "expected"]);
  let job = &plan["pieces"][1]["jobs"][0];
  has(job, &["ordinal", "rule", "first", "need", "required", "blocked"]);
  assert_eq!((&job["ordinal"], &job["rule"]), (&json!(1), &json!(0)));

  // The other worker never replies, and then without its answer.
  let receipt = |host: &mut pieces::Pieces, at: usize| host.work(&cut.plan.pieces[at], &cut.rows[at]).unwrap();
  let first = receipt(&mut host, 0);
  has(&json!(first), &["run", "owner", "have", "answers"]);
  let joined = host.join(&cut.plan, vec![first]).unwrap();
  let jobs = json!(joined.jobs);
  has(
    &jobs[0],
    &[
      "ordinal", "rule", "first", "status", "reason", "missing", "stopped", "said",
    ],
  );
  assert_eq!(jobs[0]["status"], "findings");
  let lost = |job: &Value| (job["status"].clone(), job["reason"].clone(), job["missing"].clone());
  assert_eq!(
    lost(&jobs[1]),
    (json!("no_verdict"), json!("missing_piece"), json!(["T"]))
  );
  assert_eq!(joined.report["findings"][0]["key"], "swing.room/S");
  assert_eq!(joined.report["gaps"][0]["key"], "swing.room/T");

  let (first, mut second) = (receipt(&mut host, 0), receipt(&mut host, 1));
  second.answers.clear();
  let joined = host.join(&cut.plan, vec![second, first]).unwrap();
  assert_eq!(lost(&json!(joined.jobs[1])).1, "missing_reply");
}

#[test]
fn stops_distinguish_the_guest_the_return_and_the_answer() {
  let mut rule = section();
  rule["files"] = json!(["mower.py"]);
  for (body, expected) in [
    ("unreachable", "S018"),
    ("(i32.const 17)", "S020"),
    ("(i32.const -16777217)", "S001"),
    ("(i32.const 3)", "S029"),
  ] {
    let said = told(&rule, body);
    assert_eq!(said["stopped"][0]["code"], expected, "{said}");
  }
}

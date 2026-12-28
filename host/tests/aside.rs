//! One bad rule does not take the answers of the others with it.

use std::fs;
use std::path::PathBuf;
use std::process::Command;

use serde_json::{Value, json};

const SCHEMA: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/../tests/park/schema.toml");

/// A rule that finds 1 mm at each post, after `body` ran, and an example that
/// expects this many of them.
fn rule(id: &str, body: &str, count: i64) -> Vec<u8> {
  rule_from(id, body, count, 1)
}

/// One that starts with so many pages of memory.
fn rule_from(id: &str, body: &str, count: i64, pages: usize) -> Vec<u8> {
  let layout = loxodrome_schema::open(SCHEMA).expect("the schema is sound");
  let mm = |count: i64| json!({"count": count, "unit": "mm", "of": "Length"});
  let section = json!({
    "format": 3, "words_of_core": 3, "schema": layout.digest(), "words": {},
    "properties": [], "kinds": [], "texts": [], "labels": [], "files": ["rules/some.wat"],
    "rule": {"numbers": [],
      "id": id, "version": 1, "text": "Some.", "kind": "post", "link": null,
      "limit": {"name": "min_mm", "value": mm(5), "stricter": -1, "why": "So"}, "exceptions": [],
    },
    "examples": [{
      "name": "A post",
      "things": [{"kind": "post", "id": "A", "values":{"geometry":[0,0],}}],
      "expect": [{"on": "A", "value": mm(count), "at": [0, 0], "shown": {}}],
    }],
  });
  let text = section.to_string().replace('"', "\\\"");
  let module = format!(
    r#"(module (memory (export "memory") {pages}) (global $calls (mut i32) (i32.const 0))
      (func (export "judge") (param i32 i32) (result i32) (local $n i32)
        (global.set $calls (i32.add (global.get $calls) (i32.const 1)))
        (f64.store (i32.const 16) (f64.const 1000)) (i32.store (i32.const 24) (i32.const -1))
        {body} (i32.const 0))
      (@custom "rule" "{text}"))"#
  );
  wat::parse_str(module).expect("the module is sound")
}

/// The report of these rules on a map with so many posts, and whether the
/// command ends well.
fn judged(name: &str, posts: usize, rules: &[Vec<u8>]) -> (Value, bool) {
  judged_with(name, posts, rules, None)
}

/// The same with a file `budgets.toml`.
fn judged_with(name: &str, posts: usize, rules: &[Vec<u8>], budgets: Option<&str>) -> (Value, bool) {
  judged_granting(name, posts, rules, budgets, &[])
}

/// The same with more options.
fn judged_granting(name: &str, posts: usize, rules: &[Vec<u8>], budgets: Option<&str>, more: &[&str]) -> (Value, bool) {
  let folder = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(name);
  fs::create_dir_all(&folder).expect("there is room");
  let write = |file: &str, bytes: &[u8]| {
    let path = folder.join(file);
    fs::write(&path, bytes).expect("there is room");
    path
  };
  let layout = loxodrome_schema::open(SCHEMA).expect("the schema is sound").json();
  let post: Vec<_> = (0..posts)
    .map(|at| json!({"id": format!("P{at}"), "geometry":[0,0]}))
    .collect();
  let mut command = Command::new(env!("CARGO_BIN_EXE_lox-judge"));
  command.args(more);
  if folder.join("profile.toml").exists() {
    command.arg("--profile").arg(folder.join("profile.toml"));
  }
  command.arg(write("schema.json", layout.as_bytes())).arg(write(
    "map.json",
    json!({ "crs":"OGC:CRS84","post": post }).to_string().as_bytes(),
  ));
  if let Some(text) = budgets {
    command.arg("--budgets").arg(write("budgets.toml", text.as_bytes()));
  }
  for (at, rule) in rules.iter().enumerate() {
    command.arg(write(&format!("{at}.wasm"), rule));
  }
  let said = command.output().expect("it runs");
  let report: Value = serde_json::from_slice(&said.stdout).expect("it prints a report");
  assert!(said.stdout == format!("{report:#}\n").as_bytes());
  let stopped = report["stopped"] != json!([]);
  let code = if stopped {
    1
  } else if report["findings"] != json!([]) {
    4
  } else {
    0
  };
  assert_eq!(said.status.code(), Some(code));
  (report, !stopped)
}

#[test]
fn a_report_for_people() {
  judged("text", 2, &[rule("post.sound", "", 1), rule("post.bad", "", 2)]);
  let folder = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("text");
  let said = Command::new(env!("CARGO_BIN_EXE_lox-judge"))
    .arg("--text")
    .args(["schema.json", "map.json", "0.wasm", "1.wasm"].map(|file| folder.join(file)))
    .output()
    .expect("it runs");
  let one = |id: &str| {
    format!(
      "warning: post.sound: {id}: longitude 0.000000000°, latitude 0.000000000°: 1 mm, the limit is 5 mm (min_mm)\n"
    )
  };
  let text = String::from_utf8_lossy(&said.stdout);
  let (stopped, rest) = text.split_at(text.find("warning").expect("it finds something"));
  assert!(stopped.starts_with("stopped: post.bad: "), "{text}");
  let sums = "findings: 2, without a verdict: 0, rules that stopped: 1\n";
  assert_eq!(rest, format!("{}{}{sums}", one("P0"), one("P1")));
  assert!(!said.status.success(), "somebody has to see it");
}

#[test]
fn a_setup_error_takes_precedence_over_a_refused_map() {
  let folder = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("command-setup");
  fs::create_dir_all(&folder).unwrap();
  let write = |name: &str, text: &str| {
    let path = folder.join(name);
    fs::write(&path, text).unwrap();
    path
  };
  let layout = loxodrome_schema::open(SCHEMA).unwrap().json();
  let good_schema = write("schema.json", &layout);
  let bad_schema = write("bad-schema.json", "{");
  let bad_map = write("bad-map.json", "{");
  let bad_profile = write("bad-profile.toml", "[");
  for (schema, profile) in [(&bad_schema, None), (&good_schema, Some(&bad_profile))] {
    let mut command = Command::new(env!("CARGO_BIN_EXE_lox-judge"));
    if let Some(profile) = profile {
      command.arg("--profile").arg(profile);
    }
    let said = command.args([schema, &bad_map]).output().unwrap();
    assert_eq!(said.status.code(), Some(2), "{}", String::from_utf8_lossy(&said.stdout));
    assert!(said.stdout.is_empty());
    assert!(!said.stderr.is_empty());
  }
}

/// The sound rule found all posts, and this is why the other one did not.
#[track_caller]
fn aside(name: &str, bad: Vec<u8>, why: &str) {
  let (report, ended_well) = judged(name, 3, &[rule("post.sound", "", 1), bad]);
  let stopped = report["stopped"].as_array().cloned().unwrap_or_default();
  assert_eq!(stopped.len(), 1, "{report:#}");
  assert!(
    stopped[0]["why"].as_str().is_some_and(|text| text.contains(why)),
    "{report:#}"
  );
  let findings = report["findings"].as_array().cloned().unwrap_or_default();
  let sound = |one: &Value| one["rule"] == "post.sound";
  assert!(findings.len() == 3 && findings.iter().all(sound), "{report:#}");
  let id = &stopped[0]["rule"];
  assert!(
    id.is_null() || id == "post.bad" || id == "post.sound",
    "the id, not the file: {id}"
  );
  assert!(!ended_well, "somebody has to see it");
}

#[test]
fn a_rule_that_stops_on_the_map() {
  // Its example has two calls. After two of the map it stops, and what it said
  // of them must not be in the report.
  let body = "(if (i32.eq (global.get $calls) (i32.const 3)) (then unreachable))";
  aside(
    "stops",
    rule("post.bad", body, 1),
    "post.bad: it stopped at P2: it gave up without a reason",
  );
}

#[test]
fn a_rule_whose_examples_do_not_hold() {
  aside("examples", rule("post.bad", "", 2), "A post");
}

#[test]
fn a_file_that_is_no_rule() {
  aside(
    "nothing",
    b"nothing".to_vec(),
    "1.wasm: this module does not say which rule it is",
  );
}

#[test]
fn two_rules_with_one_name() {
  aside(
    "twice",
    rule("post.sound", "", 1),
    "another rule is called post.sound too",
  );
}

#[test]
fn a_rule_that_is_slow_everywhere() {
  // So many turns for each thing are allowed for one, and not for all.
  let body = "(loop $on (local.set $n (i32.add (local.get $n) (i32.const 1)))
    (br_if $on (i32.lt_u (local.get $n) (i32.const 100000000))))";
  let (report, ended_well) = judged("slow", 40, &[rule("post.slow", body, 1), rule("post.sound", "", 1)]);
  let why = report["stopped"][0]["why"].as_str().unwrap_or_default();
  assert!(why.contains("steps for each thing, on average"), "{report:#}");
  assert_eq!(report["findings"].as_array().map(Vec::len), Some(40));
  assert!(!ended_well);
}

#[test]
fn the_order_of_the_map_does_not_matter() {
  // Five times as many steps as on average, for the first 20 of 100 posts: more
  // than they may take on average, and all in all less than the map may.
  let body = "(loop $on (local.set $n (i32.add (local.get $n) (i32.const 1)))
    (br_if $on (i32.and (i32.lt_s (global.get $calls) (i32.const 21)) (i32.lt_u (local.get $n) (i32.const 40000000)))))";
  let (report, ended_well) = judged("first", 100, &[rule("post.first", body, 1)]);
  assert_eq!(report["stopped"], json!([]));
  assert!(ended_well);
}

/// Pages of memory, all at once.
fn grows(pages: usize) -> String {
  format!(
    "(if (i32.eq (global.get $calls) (i32.const 1)) (then
      (if (i32.eq (memory.grow (i32.const {pages})) (i32.const -1)) (then unreachable))))"
  )
}

/// So many times the loop, which takes some six steps each time.
fn loops(times: &str) -> String {
  format!(
    "(loop $on (local.set $n (i32.add (local.get $n) (i32.const 1)))
      (br_if $on (i32.lt_u (local.get $n) (i32.const {times}))))"
  )
}

#[test]
fn a_rule_that_says_why_may_take_more() {
  let budgets = "[\"post.bad\"]\ntimes = 4\nwhy = \"It looks at all pairs.\"";
  for (name, body, posts, pages) in [
    ("more-steps", loops("40000000"), 60, 1),
    ("more-memory", grows(999), 1, 1),
    ("more-from-the-start", String::new(), 1, 1_000),
  ] {
    let rules = [rule_from("post.bad", &body, 1, pages)];
    let (report, ended_well) = judged(name, posts, &rules);
    let why = report["stopped"][0]["why"].as_str().expect("it is set aside");
    let asks = "ask for more in budgets.toml beside the schema, where a reviewer sees it: [\"post.bad\"] with times = 10 and why";
    assert!(why.contains(asks) && why.contains("It used ") && !ended_well, "{why}");
    assert_eq!(why.contains("and wanted 63 MB"), name != "more-steps", "{why}");
    let (report, ended_well) = judged_with(name, posts, &rules, Some(budgets));
    assert!(ended_well && report["stopped"] == json!([]), "{report}");
  }
}

#[test]
fn a_run_grants_only_so_much() {
  let budgets = "[\"post.bad\"]\ntimes = 4\nwhy = \"It looks at all pairs.\"";
  let rules = [rule("post.sound", "", 1), rule("post.bad", "", 1)];
  let (report, ended_well) = judged_granting("grants", 1, &rules, Some(budgets), &["--grants", "3"]);
  let why = report["stopped"][0]["why"].as_str().expect("it is set aside");
  assert_eq!(report["stopped"][0]["rule"], "post.bad");
  let text = "it asks for 4 times the usual budget, and this run grants 3. Its reason: It looks at all pairs.";
  assert!(why.contains(text) && !ended_well, "{why}");
  assert_eq!(report["findings"].as_array().map(Vec::len), Some(1));
  let (report, ended_well) = judged_granting("grants", 1, &rules, Some(budgets), &["--grants", "4"]);
  assert!(ended_well && report["stopped"] == json!([]), "{report}");
}

#[test]
fn what_it_used_and_no_advice_where_more_does_not_help() {
  let body = "(if (i32.gt_u (global.get $calls) (i32.const 4)) (then unreachable))";
  let (report, _) = judged("no-advice", 9, &[rule("post.bad", body, 1)]);
  let why = report["stopped"][0]["why"].as_str().expect("it is set aside");
  assert!(!why.contains("budgets.toml"), "{why}");
}

#[test]
fn nothing_is_set_aside_if_all_is_well() {
  let (report, ended_well) = judged("sound", 2, &[rule("post.sound", "", 1), rule("post.other", "", 1)]);
  assert_eq!(report["stopped"], json!([]));
  assert_eq!(report["findings"].as_array().map(Vec::len), Some(4));
  assert!(ended_well);
}

/// Put a file where [`judged`] has the rules of this name: `0.toml` beside the
/// first one, or `profile.toml`.
fn beside(name: &str, file: &str, text: &str) {
  let folder = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(name);
  fs::create_dir_all(&folder).expect("there is room");
  fs::write(folder.join(file), text).expect("there is room");
}

#[test]
fn a_rule_on_trial_is_seen_and_blocks_nobody() {
  let text = "[\"post.new\"]\ntrial = true\nwhy = \"To see what it finds\"\n";
  beside("trial", "profile.toml", text);
  let (report, ended_well) = judged("trial", 3, &[rule("post.sound", "", 1), rule("post.new", "", 1)]);
  let of = |list: &Value| {
    let all = list.as_array().into_iter().flatten();
    all
      .map(|one| one["rule"].as_str().unwrap_or_default().to_owned())
      .collect::<Vec<_>>()
  };
  assert_eq!(of(&report["findings"]), ["post.sound"; 3], "{report:#}");
  assert_eq!(of(&report["tried"]["findings"]), ["post.new"; 3], "{report:#}");
  assert!(ended_well);
  // Not even if it stops, or is wrong about its own examples.
  let stops = "(if (i32.eq (global.get $calls) (i32.const 3)) (then unreachable))";
  for bad in [rule("post.new", stops, 1), rule("post.new", "", 2)] {
    let (report, ended_well) = judged("trial", 3, &[rule("post.sound", "", 1), bad]);
    assert_eq!(of(&report["tried"]["stopped"]), ["post.new"], "{report:#}");
    assert_eq!(of(&report["stopped"]), [""; 0], "{report:#}");
    assert_eq!(report["notes"], json!([]), "{report:#}");
    assert!(ended_well);
  }
}

#[test]
fn a_newer_file_beside_the_module_holds() {
  // Each post measures 1 mm, and the module was built with at least 5.
  let file = |min: i64| format!("severity = \"info\"\nmin_mm = {min}\nwhy = \"So\"\n");
  for (min, count) in [(1, 0), (2, 3)] {
    beside("newer", "0.toml", &file(min));
    let (report, ended_well) = judged("newer", 3, &[rule("post.sound", "", 1)]);
    let findings = report["findings"].as_array().cloned().unwrap_or_default();
    assert_eq!(findings.len(), count, "{report:#}");
    assert!(
      findings
        .iter()
        .all(|one| one["severity"] == "info" && one["limit"]["value"] == 2)
    );
    assert!(ended_well, "{report:#}");
  }
}

#[test]
fn a_profile_that_does_not_fit() {
  let text = "[\"post.sound\"]\nversion = 1\nmin_mm = 3\nwhy = \"So\"\n[\"post.fuond\"]\nwhy = \"So\"\n";
  beside("fixed", "profile.toml", text);
  let (report, ended_well) = judged("fixed", 3, &[rule("post.sound", "", 1)]);
  let why = report["stopped"][0]["why"].as_str().unwrap_or_default();
  assert!(why.contains("nobody else may set min_mm"), "{report:#}");
  let note = json!([{"rule": "post.fuond", "text": "the profile names post.fuond, and no such rule is here"}]);
  assert_eq!(report["notes"], note, "{report:#}");
  assert!(!ended_well);
}

#[test]
fn parallel_rules_keep_order_discard_stops_and_check_examples() {
  let third = "(if (i32.eq (global.get $calls) (i32.const 3)) (then unreachable))";
  let rules = [
    rule("post.z", third, 1),
    rule("post.ok", "", 1),
    rule("post.a", third, 1),
    rule("post.example", "", 3),
  ];
  let serial = judged_granting("parallel", 100, &rules, None, &["--record-passes"]);
  let parallel = judged_granting(
    "parallel",
    100,
    &rules,
    None,
    &["--record-passes", "--jobs", "3", "--timings"],
  );
  assert_eq!(serial, parallel);
  assert_eq!(serial.0["findings"].as_array().unwrap().len(), 100);
  assert_eq!(serial.0["stopped"][1]["rule"], "post.z");
  assert_eq!(serial.0["stopped"][2]["rule"], "post.a");
}

#[test]
fn an_aggregate_cap_opens_one_gap_and_leaves_every_other_rule_alone() {
  let runaway = "(if (i32.gt_u (global.get $calls) (i32.const 2)) (then (loop $again (br $again))))";
  let rules = [rule("post.bad", runaway, 1), rule("post.sound", "", 1)];
  for workers in ["1", "2"] {
    let (result, ok) = judged_granting(
      "capped",
      5,
      &rules,
      None,
      &["--jobs", workers, "--rule-steps", "post.bad=20000"],
    );
    assert!(!ok);
    assert_eq!(
      result["gaps"],
      json!([{"rule":"post.bad","key":"post.bad","subjects":[],"reason":"budget","about":null}])
    );
    assert_eq!(result["stopped"][0]["rule"], "post.bad");
    assert!(result["stopped"][0]["why"].as_str().unwrap().contains("3 calls"));
    let findings = result["findings"].as_array().unwrap();
    assert_eq!(findings.len(), 5);
    assert!(findings.iter().all(|f| f["rule"] == "post.sound"));
  }
}

#[test]
fn disk_batches_preserve_report_bytes_and_throw_away_a_late_stop() {
  let late = "(if (i32.gt_u (global.get $calls) (i32.const 4097)) (then unreachable))";
  let rules = [
    rule("post.bad", late, 1),
    rule("post.good", "", 1),
    rule("post.new", "", 1),
  ];
  let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("batches");
  fs::create_dir_all(&dir).unwrap();
  beside(
    "spilled",
    "profile.toml",
    "[\"post.new\"]\ntrial = true\nwhy = \"To see what it finds\"\n",
  );
  let normal = judged_granting("spilled", 4100, &rules, None, &["--record-passes"]);
  let spilled = judged_granting(
    "spilled",
    4100,
    &rules,
    None,
    &["--record-passes", "--spill", dir.to_str().unwrap(), "--jobs", "2"],
  );
  assert!(normal == spilled);
  assert_eq!(spilled.0["findings"].as_array().unwrap().len(), 4100);
  assert_eq!(spilled.0["tried"]["findings"].as_array().unwrap().len(), 4100);
  assert_eq!(spilled.0["stopped"][0]["rule"], "post.bad");
  assert_eq!(fs::read_dir(dir).unwrap().count(), 0);
}

#[test]
fn keep_generated_parks_and_refusals() {
  use loxodrome_host::fuzz::Fuzzer;
  use loxodrome_host::keep::Run;

  let layout = loxodrome_schema::open(SCHEMA).unwrap().json();
  let module = rule("post.keep", "", 1);
  let fuzzer = Fuzzer::new(&layout, std::slice::from_ref(&module), &[], &Default::default()).unwrap();
  for map in (0..20)
    .map(|i| fuzzer.map(47, i, i % 2 == 0).to_string())
    .chain(["{".into(), r#"{"crs":"OGC:CRS84","covers":{}}"#.into()])
  {
    let modules = vec![("one.wasm".into(), module.clone(), None, String::new())];
    let run = Run::capture(layout.clone(), Some(&map), String::new(), String::new(), true, modules).unwrap();
    let (line, bytes) = run.pack().unwrap();
    let opened = Run::open(&line, &bytes).unwrap();
    assert_eq!(opened.pack().unwrap(), (line, bytes));
    let fresh = opened.replay().unwrap();
    assert_eq!(run.report.to_string(), fresh.to_string(), "{map}");
    assert_eq!(fresh["stopped"], json!([]));
    assert_eq!(fresh["map_digest"], loxodrome_digest::digest(map.as_bytes()));
    assert!(opened.compare(&fresh).0);
  }
}

#[test]
fn replay_preserves_the_unconverted_reading_in_an_overflow_diagnostic() {
  use loxodrome_host::keep::Run;

  let layout = loxodrome_schema::open(SCHEMA).unwrap().json();
  // The example has one post. On the second post compute 10^19 µm
  // for a limit in mm. Replay compares the whole stop message.
  let module = rule(
    "post.size",
    "(if (local.get 0) (then (f64.store (i32.const 16) (f64.mul (f64.const 1e12) (f64.const 1e7)))))",
    1,
  );
  let rows = r#"{"crs":"OGC:CRS84","post":[{"id":"A","geometry":[0,0]},{"id":"B","geometry":[1,0]}]}"#;
  let modules = vec![("size.wasm".into(), module, None, String::new())];
  let run = Run::capture(layout, Some(rows), String::new(), String::new(), true, modules).unwrap();
  let (line, bytes) = run.pack().unwrap();
  let opened = Run::open(&line, &bytes).unwrap();
  let fresh = opened.replay().unwrap();
  assert_eq!(
    fresh["stopped"][0]["why"],
    "post.size: it measured 10000000000000000000, which is no number that one can compare"
  );
  assert!(opened.compare(&fresh).0);
}

#[cfg(feature = "replay")]
#[test]
fn native_replay_grants_the_stored_budget_and_checks_the_entire_stream() {
  use std::io::Write;

  use flate2::Compression;
  use flate2::write::ZlibEncoder;
  use loxodrome_host::keep::{Run, replay_file};

  let layout = loxodrome_schema::open(SCHEMA).unwrap().json();
  let judge = |budget: &str| {
    Run::capture(
      layout.clone(),
      Some(r#"{"crs":"OGC:CRS84","post":[{"id":"P","geometry":[0,0]}]}"#),
      String::new(),
      budget.into(),
      true,
      vec![(
        "post.wasm".into(),
        rule_from("post.big", "", 1, 1_000),
        None,
        String::new(),
      )],
    )
    .unwrap()
  };
  assert!(!judge("").report["stopped"][0].is_null());
  let run = judge("[\"post.big\"]\ntimes = 4\nwhy = \"It looks at all pairs.\"");
  assert_eq!(run.report["stopped"], json!([]));
  let (line, body) = run.pack().unwrap();
  let mut encoder = ZlibEncoder::new(format!("{line}\n").into_bytes(), Compression::default());
  encoder.write_all(&body).unwrap();
  let bytes = encoder.finish().unwrap();
  let path = concat!(env!("CARGO_TARGET_TMPDIR"), "/native.lox");
  fs::write(path, &bytes).unwrap();
  assert!(replay_file(path).unwrap().0);
  let replay = |extra: &[&str]| {
    Command::new(env!("CARGO_BIN_EXE_lox-judge"))
      .args(["--replay", path])
      .args(extra)
      .output()
      .unwrap()
  };
  let parallel = replay(&["--jobs", "2"]);
  assert!(parallel.status.success());
  assert!(String::from_utf8_lossy(&parallel.stdout).contains("Same answer"));
  for (args, why) in [
    (&["--spill", "."][..], "Omit --spill"),
    (&["--packed"][..], "saved map"),
    (&["--jobs", "0"][..], "--jobs needs"),
  ] {
    let result = replay(args);
    assert_eq!(result.status.code(), Some(2));
    assert!(String::from_utf8_lossy(&result.stderr).contains(why));
  }
  fs::write(path, &bytes[..bytes.len() - 1]).unwrap();
  assert!(replay_file(path).is_err());
  fs::write(path, [&bytes[..], b"extra"].concat()).unwrap();
  assert!(replay_file(path).is_err());
}

#[test]
fn native_capture_names_the_command_that_writes_kept_files() {
  let said = Command::new(env!("CARGO_BIN_EXE_lox-judge"))
    .args(["--keep", "run.lox", "--jobs", "2", "--packed", "--spill", "."])
    .output()
    .unwrap();
  assert_eq!(said.status.code(), Some(2));
  assert!(String::from_utf8_lossy(&said.stderr).contains("lox judge --keep FILE without --spill"));
}

#[test]
fn preview_keeps_only_completed_runs_and_names_unreadable_modules() {
  // Both orders of the example see 1 mm. The last two posts on the map give 4.8
  // mm.
  let edge = "(if (i32.gt_u (global.get $calls) (i32.const 2)) (then (f64.store (i32.const 16) (f64.const 4800))))";
  let stop = format!("{edge} (if (i32.eq (global.get $calls) (i32.const 4)) (then unreachable))");
  let rules = [
    rule("post.ride", edge, 1),
    rule("post.late", &stop, 1),
    b"no section".to_vec(),
  ];
  let (ordinary, _) = judged("preview", 4, &rules);
  assert!(ordinary.get("exact_preview").is_none());
  for jobs in ["1", "2"] {
    let (mut report, ok) = judged_granting("preview", 4, &rules, None, &["--preview-exact", "--jobs", jobs]);
    assert!(!ok);
    let preview = report.as_object_mut().unwrap().remove("exact_preview").unwrap();
    assert_eq!(report, ordinary);
    assert_eq!(preview["rules"].as_array().unwrap().len(), 1);
    let ride = &preview["rules"][0];
    assert_eq!(ride["rule"], "post.ride");
    assert_eq!(ride["passes"], 2);
    assert_eq!(ride["limits"][0]["changed"], 2);
    assert_eq!(ride["changes"][1]["limits"][0]["measured"], 4.8);
    let unavailable = preview["unavailable"].as_array().unwrap();
    assert_eq!(unavailable.len(), 2);
    assert!(unavailable.iter().any(|r| r["rule"] == "post.late"));
    assert!(
      unavailable
        .iter()
        .any(|r| r["file"].as_str().is_some_and(|s| s.ends_with("2.wasm")))
    );
  }
}

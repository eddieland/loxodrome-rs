//! What stands in the bytes of a module, and how much it may take.

use serde_json::{Value, json};

use super::yard::{KINDS, section};
use super::{gives, made};
use crate::{Problem, compile, compile_with_lines, declare, read};

fn files(lines: &str) -> [(String, String); 2] {
  [
    ("rules.some".into(), super::written("", lines)),
    ("kinds".into(), KINDS.into()),
  ]
}

/// The rule with these lines, if Python said this about it.
fn said_so(change: impl Fn(&mut Value)) -> Result<Vec<u8>, Problem> {
  let files = files("a = 1");
  let mut said = declare::rule(&read(&files, None).unwrap()).unwrap().said;
  change(&mut said);
  compile(&files, &json!({"rule": said, "examples": []}), 1)
}

#[test]
fn python_and_the_compiler_read_the_same_declaration() {
  assert!(said_so(|_| {}).is_ok());
  // Python may say more.
  assert!(said_so(|said| said["limit"]["value"] = json!(4)).is_ok());
  assert!(said_so(|said| said["version"] = json!(1.0)).is_ok());
  for (part, value) in [
    ("id", json!("post.other")),
    ("version", json!(2)),
    ("kind", json!("walk")),
    ("link", json!("walks")),
    ("numbers", json!([{"name": "more"}])),
    ("limit", json!({"name": "most", "stricter": -1, "break_at": false})),
    ("limit", json!({"name": "most", "stricter": 1, "break_at": true})),
    ("limit", json!({"name": "least", "stricter": 1, "break_at": false})),
  ] {
    let problem = said_so(|said| said[part] = value.clone()).unwrap_err();
    let words = format!("the compiler reads the {part} of this rule as ");
    assert!(
      problem.text.starts_with(&words) && problem.text.ends_with("Write it out"),
      "{problem}"
    );
  }
}

#[test]
fn a_module_asks_only_for_what_its_rule_uses() {
  // A rule that returns a measurement can always say how far it knows.
  let of = |module: Vec<u8>| {
    let all = section(&module, "rule").unwrap()["reads"].clone();
    let all = all
      .as_array()
      .unwrap()
      .iter()
      .filter(|one| !one.as_str().unwrap().ends_with("_bound"));
    all.cloned().collect::<Vec<Value>>()
  };
  let reads = |lines: &str| of(made("", lines).unwrap());
  assert_eq!(reads("a = 1 + 2"), Vec::<Value>::new());
  assert_eq!(reads("a = post.load"), [json!("number_of")]);
  assert_eq!(reads("a = post.words == \"a\""), [json!("text_of")]);
  assert_eq!(reads("a = post.place()"), [json!("place_on")]);
  // A helper that nobody calls asks nothing.
  let unused = made("def far(post: Post) -> Weight:\n    return post.load\n", "a = 1").unwrap();
  assert_eq!(of(unused), Vec::<Value>::new());
}

#[test]
fn a_module_has_one_memory_with_a_limit_and_two_exports() {
  for times in [1, 4] {
    let files = files("a = [1]");
    let said = json!({"rule": declare::rule(&read(&files, None).unwrap()).unwrap().said, "examples": []});
    let module = compile(&files, &said, times).unwrap();
    let mut exports = Vec::new();
    for part in wasmparser::Parser::new(0).parse_all(&module) {
      match part.unwrap() {
        wasmparser::Payload::MemorySection(all) => {
          let all: Vec<_> = all.into_iter().map(Result::unwrap).collect();
          assert_eq!(all.len(), 1);
          assert_eq!((all[0].initial, all[0].maximum), (1, Some(256 * u64::from(times))));
        }
        wasmparser::Payload::ExportSection(all) => exports = all.into_iter().map(|one| one.unwrap().name).collect(),
        _ => {}
      }
    }
    assert_eq!(exports, ["judge", "memory"]);
  }
}

#[test]
fn a_list_that_outgrows_the_memory_stops_the_rule() {
  gives(&[
    (
      "all = [n(1)]\nwhile True:\n    all = all + all\n    if len(all) > 100000000:\n        break\nreturn len(all)",
      "stops: memory",
    ),
    // Each judgement begins with the whole memory again.
    (
      "all = [n(1)]\nfor i in range(18):\n    all = all + all\nreturn len(all)",
      "262144",
    ),
    (
      "all = [n(1)]\nfor i in range(18):\n    all = all + all\nreturn len(all) + 1",
      "262145",
    ),
  ]);
}

#[test]
fn a_literal_keeps_the_unit_that_its_author_wrote() {
  let module = made("", "a = mm(300)\nb = Weight(1.5, \"kg\")\nc = 7").unwrap();
  let all = section(&module, "lox.literals").unwrap();
  let read = |count: f64| {
    let one = all
      .as_array()
      .unwrap()
      .iter()
      .find(|one| one["count"] == count)
      .unwrap();
    (one["of"].clone(), one["unit"].clone(), one["factor"].clone())
  };
  assert_eq!(read(300.0), (json!("Length"), json!("mm"), json!(1000.0)));
  assert_eq!(read(1.5), (json!("Weight"), json!("kg"), json!(1000.0)));
  assert_eq!(read(7.0), (json!("count"), json!(""), json!(1.0)));
}

#[test]
fn a_function_or_a_rule_can_be_too_long() {
  // Constants are written out at each use, so few lines can ask for much.
  let mut top = "A0 = (1, 1, 1, 1, 1, 1, 1, 1)\n".to_owned();
  for number in 1..9 {
    let before = format!("A{}", number - 1);
    top += &format!("A{number} = ({})\n", [before.as_str(); 8].join(", "));
  }
  let Err((_, text)) = made(&top, "a = A8") else {
    panic!("compiled")
  };
  assert!(text.contains("too"), "{text}");
  let Err((_, text)) = made("", &format!("a = [{}]", ["1"; 30_000].join(","))) else {
    panic!("compiled")
  };
  assert_eq!(text, "`some` is too long to be compiled");
}

#[test]
fn lines_lie_beside_code_that_is_the_same() {
  let files = files("a = post.load\nif a > Weight(1, \"kg\"):\n    a = a * 2");
  let said = json!({"rule": declare::rule(&read(&files, None).unwrap()).unwrap().said, "examples": []});
  let code = |module: &[u8]| {
    let mut all = Vec::new();
    for part in wasmparser::Parser::new(0).parse_all(module) {
      if let wasmparser::Payload::CodeSectionEntry(one) = part.unwrap() {
        all.push(one.as_bytes().to_vec());
      }
    }
    all
  };
  let [plain, lined] = [compile, compile_with_lines].map(|build| build(&files, &said, 1).unwrap());
  assert!(code(&plain) == code(&lined) && plain.len() < lined.len());
}

#[test]
fn a_comparison_keeps_the_written_number_and_a_separate_drawing_target() {
  let module = made(
    "DIVISOR = 10\n",
    r#"run = post.frame.length().count("mm")
short = run / DIVISOR < 80
heavy = 6 < 2 * post.load.count("kg")
room = post.pool.geometry.square_meters() * 100 < 1250
busy = len(post.walks) * run > 800
free = 0 * run < 417"#,
  )
  .unwrap();
  let sites = section(&module, "lox.literals").unwrap();
  let site = |count: f64| sites.as_array().unwrap().iter().find(|n| n["count"] == count).unwrap();
  let target = |count| &site(count)["target"];
  assert_eq!(site(80.)["unit"], "");
  assert_eq!(site(80.)["factor"], 1.);
  assert_eq!(target(80.)["count"], 800.);
  assert_eq!(target(80.)["unit"], "mm");
  assert_eq!(target(6.)["count"], 3.);
  assert_eq!(target(6.)["of"], "Weight");
  assert_eq!(target(1250.)["count"], 12.5);
  assert_eq!(target(1250.)["unit"], "m2");
  assert!(target(800.).is_null());
  assert!(target(417.).is_null());
}

#[test]
fn scaled_quantities_use_the_unit_on_the_limit() {
  let module = made(
    "",
    r#"run = post.frame.length()
short = run * 2 < mm(902)
busy = len(post.walks) * run > mm(803)"#,
  )
  .unwrap();
  let sites = section(&module, "lox.literals").unwrap();
  let target = |count| &sites.as_array().unwrap().iter().find(|s| s["count"] == count).unwrap()["target"];
  assert_eq!(target(902.)["count"], 451.);
  assert_eq!(target(902.)["unit"], "mm");
  assert!(target(803.).is_null());
}

#[test]
fn rebound_names_never_supply_a_drawing_target() {
  for binding in [
    "run, n = post.frame.length().count(\"mm\"), 1",
    "for run in [1.0]:\n    pass",
    "seen = [run < 1200 for run in [1.0]]",
    "seen = {1: run < 1200 for run in [1.0]}",
    "seen = {run < 1200: 1 for run in [1.0]}",
    "seen = {1: 1 for run in [1.0] if run < 1200}",
    "run *= 10",
    "run = post.frame.length().count(\"mm\") / 2",
  ] {
    let body =
      format!("run = post.frame.length().count(\"mm\") / 10\nbefore = run < 700\n{binding}\nshort = run < 1200");
    let sites = section(&made("", &body).unwrap(), "lox.literals").unwrap();
    assert!(
      sites.as_array().unwrap().iter().all(|s| s.get("target").is_none()),
      "{binding}: {sites}"
    );
  }
}

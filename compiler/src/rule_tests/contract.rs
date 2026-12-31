//! What a module promises to its host, on the example in `tests/contract`.
//! The schema, the engine and the hosts hold the same files in their tests.

use std::collections::BTreeSet;

use serde_json::{Value, json};
use wasmparser::{ExternalKind, Payload, TypeRef};

use super::yard::{self, Yard, section};
use super::{made_of, made_with, written};
use crate::compile;
use crate::words::{WORDS, reason};

/// Of each format a rule and what its module says about itself.
const RULES: &[(&str, &str, &str)] = &[
  (
    "rules.swing_room",
    include_str!("../../../tests/contract/swing_room-python.txt"),
    include_str!("../../../tests/contract/rule-3.json"),
  ),
  (
    "rules.swing_load",
    include_str!("../../../tests/contract/swing_load-python.txt"),
    include_str!("../../../tests/contract/rule-4.json"),
  ),
  // Its limit has a unit without a table in the layout.
  (
    "rules.swing_bend",
    include_str!("../../../tests/contract/swing_bend-python.txt"),
    include_str!("../../../tests/contract/rule-4-units.json"),
  ),
];
const KINDS: &str = include_str!("../../../tests/contract/kinds-python.txt");

fn answer() -> Value {
  serde_json::from_str(include_str!("../../../tests/contract/answer.json")).unwrap()
}

/// Each rule of the example, with what it has to say. What `lox-schema fill`
/// prints for it is in the section too, but for what only a compiler knows.
fn built() -> impl Iterator<Item = (Vec<u8>, Value)> {
  RULES.iter().map(|(name, source, wanted)| {
    let wanted: Value = serde_json::from_str(wanted).unwrap();
    (compiled(name, source, &wanted), wanted)
  })
}

fn compiled(name: &str, source: &str, wanted: &Value) -> Vec<u8> {
  let files = [
    (name.to_owned(), source.to_owned()),
    ("kinds".to_owned(), KINDS.to_owned()),
  ];
  let mut said = wanted.clone();
  said["measures"]["sag"] = json!("5b1e0c9d7a3f2468");
  said["plain_source"] = json!(loxodrome_digest::digest(source));
  let mut own = vec!["properties", "kinds", "texts", "labels", "files", "reads"];
  if wanted["format"] == 3 {
    own.push("plain_source");
  }
  let all = said.as_object_mut().unwrap();
  all.retain(|name, _| !own.contains(&name.as_str()));
  compile(&files, &said, 1).unwrap()
}

#[test]
fn a_module_says_about_itself_what_the_engine_reads() {
  for (module, wanted) in built() {
    let said = section(&module, "rule").unwrap();
    let names = |all: &Value| all.as_object().unwrap().keys().cloned().collect::<BTreeSet<_>>();
    assert_eq!(names(&said), names(&wanted));
    for (name, value) in wanted.as_object().unwrap() {
      assert_eq!(said[name], *value, "{name}");
    }
  }
}

#[test]
fn a_source_and_what_it_says_have_the_same_limits() {
  let (name, source, wanted) = RULES[1];
  for (path, value) in [
    ("/rule/limit/exact", json!(false)),
    ("/rule/numbers/0/exact", json!(true)),
    ("/rule/numbers/0/round_to/count", json!(2)),
    ("/rule/numbers/1/stricter", json!(1)),
  ] {
    let mut said: Value = serde_json::from_str(wanted).unwrap();
    *said.pointer_mut(path).unwrap() = value;
    let files = [
      (name.to_owned(), source.to_owned()),
      ("kinds".to_owned(), KINDS.to_owned()),
    ];
    said["plain_source"] = json!(loxodrome_digest::digest(source));
    assert!(compile(&files, &said, 1).is_err(), "{path}");
  }
}

#[test]
fn a_module_carries_the_digest_of_the_words_that_it_was_built_with() {
  let words = "from kinds import Post\n\ndef twice(post: Post) -> int:\n    return 2 * post.number\n";
  let source = written("from words import twice\n", "a = twice(post)");
  let files = [
    ("rules.some", source.as_str()),
    ("kinds", yard::KINDS),
    ("words", words),
  ];
  let said = section(&made_with(&files).unwrap(), "rule").unwrap();
  assert_eq!(said["words"], json!({"words.py": loxodrome_digest::digest(words)}));
  assert_eq!(said["files"], json!(["rules/some.py", "kinds.py", "words.py"]));
}

/// Each word as `name(i32, f64) -> i32`.
fn shown(name: &str, takes: &[wasm_encoder::ValType], gives: wasm_encoder::ValType) -> String {
  let of = |kind: &wasm_encoder::ValType| {
    if *kind == wasm_encoder::ValType::F64 {
      "f64"
    } else {
      "i32"
    }
  };
  let takes: Vec<_> = takes.iter().map(of).collect();
  format!("{name}({}) -> {}", takes.join(", "), of(&gives))
}

#[test]
fn a_word_is_asked_as_the_engine_offers_it() {
  let offered: Vec<_> = include_str!("../../../tests/contract/core-3.txt").lines().collect();
  // A new word gets its line there too.
  for word in WORDS {
    let line = shown(word.name, word.takes, word.gives);
    assert!(offered.contains(&line.as_str()), "{line}");
  }
  assert!(WORDS.len() >= 65, "{}", WORDS.len());
}

#[test]
fn a_module_takes_and_gives_only_what_the_page_names() {
  let (module, said) = built().next().unwrap();
  let mut taken = BTreeSet::new();
  for part in wasmparser::Parser::new(0).parse_all(&module) {
    match part.unwrap() {
      Payload::ImportSection(all) => {
        for one in all.into_imports() {
          let one = one.unwrap();
          let kind = match one.ty {
            TypeRef::Func(_) => "function".to_owned(),
            TypeRef::Global(kind) => {
              assert!(!kind.mutable);
              format!("{:?}", kind.content_type).to_lowercase()
            }
            other => panic!("{other:?}"),
          };
          taken.insert((one.module.to_owned(), one.name.to_owned(), kind));
        }
      }
      Payload::ExportSection(all) => {
        let all: Vec<_> = all.into_iter().map(|one| one.unwrap()).collect();
        let all: Vec<_> = all.iter().map(|one| (one.name, one.kind)).collect();
        assert_eq!(all, [("judge", ExternalKind::Func), ("memory", ExternalKind::Memory)]);
      }
      _ => {}
    }
  }
  let mut page = BTreeSet::from([("measure".to_owned(), "sag".to_owned(), "function".to_owned())]);
  let reads = said["reads"].as_array().unwrap().iter();
  page.extend(reads.map(|one| {
    (
      "core".to_owned(),
      one.as_str().unwrap().to_owned(),
      "function".to_owned(),
    )
  }));
  for (from, list, kind) in [
    ("property", "properties", "i32"),
    ("kind", "kinds", "i64"),
    ("text", "texts", "i32"),
  ] {
    let count = said[list].as_array().unwrap().len();
    page.extend((0..count).map(|at| (from.to_owned(), at.to_string(), kind.to_owned())));
  }
  assert_eq!(taken, page);
}

/// Where the host reads something, such as `value`.
fn at(name: &str) -> usize {
  answer()["memory"][name].as_u64().unwrap() as usize
}

fn code_of(name: &str) -> i32 {
  answer()["answers"][name].as_i64().unwrap() as i32
}

fn int(memory: &[u8], at: usize) -> i32 {
  i32::from_le_bytes(memory[at..at + 4].try_into().unwrap())
}

/// Judge the post of the yard with these lines at the end of its rule.
fn answers(lines: &str) -> (Value, i32, Vec<u8>) {
  let module = made_of(&written("", lines)).unwrap();
  let (code, memory) = Yard::open(&module).answer(0);
  (section(&module, "rule").unwrap(), code, memory)
}

#[test]
fn a_count_lies_where_the_host_reads_it() {
  let (_, code, memory) = answers("return Measured(post.walk.pace)");
  assert_eq!(code, code_of("measured"));
  assert_eq!(i64::from_le_bytes(memory[at("value")..][..8].try_into().unwrap()), 70);
  // Without a pin and without another place.
  assert!(int(&memory, at("place")) < 0);
  assert!(int(&memory, at("shown")) < 1);
}

#[test]
fn a_quantity_lies_there_in_its_smallest_unit() {
  let source = written("", "return Measured(post.walk.width / 4)");
  let source = source.replace("AtMost(\"most\")", "AtMost(\"most_mm\", Length)");
  let source = source.replace("    return Measured(1)\n", "");
  let (code, memory) = Yard::open(&made_of(&source).unwrap()).answer(0);
  assert_eq!(code, code_of("measured"));
  assert_eq!(f64::from_le_bytes(memory[at("value")..][..8].try_into().unwrap()), 5e5);
}

#[test]
fn a_pin_and_shown_places_lie_where_the_host_reads_them() {
  let lines = "return Measured(1).at(post.walk.start()).show(foot=post.place(), top=post.walk.end())";
  let (said, code, memory) = answers(lines);
  assert_eq!(code, code_of("measured"));
  assert_eq!(int(&memory, at("place")), 1010);
  let list = &answer()["list of shown places"];
  let part = |name: &str| list[name].as_u64().unwrap() as usize;
  let shown = int(&memory, at("shown")) as usize;
  let entries = int(&memory, shown + part("entries")) as usize;
  let found: Vec<_> = (0..int(&memory, shown + part("count")) as usize)
    .map(|one| entries + one * part("bytes of an entry"))
    .map(|entry| {
      let label = int(&memory, entry + part("label")) as usize;
      (said["labels"][label].clone(), int(&memory, entry + part("place")))
    })
    .collect();
  assert_eq!(found, [(json!("foot"), 1000), (json!("top"), 1013)]);
}

#[test]
fn a_decision_has_its_own_code_and_the_number_of_its_reason() {
  let head = "from loxodrome.rules import Fail, Pass, Result, Skip, rule\nfrom kinds import Post\n\n";
  for (line, name, reason) in [
    ("Pass()", "pass", None),
    ("Fail(\"no walk\", at=post)", "failure", Some("no walk")),
    ("Skip(\"no rope\")", "skip", Some("no rope")),
  ] {
    let source = format!(
      "{head}@rule(\"post.some\", version=1)\ndef some(post: Post) -> Result:\n    \
       if post.number == -1:\n        return Skip(\"nowhere\")\n    return {line}\n"
    );
    let module = made_of(&source).unwrap();
    let (code, memory) = Yard::open(&module).answer(0);
    assert_eq!(code, code_of(name), "{line}");
    let number = int(&memory, at("reason"));
    let texts = section(&module, "rule").unwrap()["texts"].clone();
    match reason {
      Some(reason) => assert_eq!(texts[number as usize], reason, "{line}"),
      None => assert_eq!(number, -1),
    }
  }
}

#[test]
fn a_gap_lies_where_the_host_reads_it() {
  let reasons = answer()["reasons"].clone();
  let abouts = answer()["about"].clone();
  for (lines, wanted_reason, about, subject) in [
    ("a = post.lost", "missing_value", "a thing that lacks a property", "0"),
    (
      "raise NoVerdict(\"missing_link\", \"ladder\")",
      "missing_link",
      "a text",
      "ladder",
    ),
    (
      "raise NoVerdict(\"arithmetic\", post.walk)",
      "arithmetic",
      "a thing",
      "1",
    ),
  ] {
    let (said, code, memory) = answers(lines);
    assert_eq!(code, code_of("no verdict"), "{lines}");
    assert_eq!(reasons[int(&memory, at("reason")) as usize], wanted_reason, "{lines}");
    assert_eq!(abouts[int(&memory, at("about")) as usize], about, "{lines}");
    let number = int(&memory, at("subject"));
    if about == "a text" {
      // The yard numbers the texts of a rule from 100.
      assert_eq!(said["texts"][number as usize - 100], subject);
    } else {
      assert_eq!(number.to_string(), subject, "{lines}");
    }
    if about == "a thing that lacks a property" {
      let property = int(&memory, at("property")) as usize;
      assert_eq!(said["properties"][property], json!(["post", "lost"]));
    }
  }
}

#[test]
fn a_reason_has_the_number_that_the_engine_knows() {
  let all = answer()["reasons"].clone();
  for (number, name) in all.as_array().unwrap().iter().enumerate() {
    // These come from the engine and from a measurement.
    let name = name.as_str().unwrap();
    if !["as a measurement said", "beyond_reach", "horizon"].contains(&name) {
      assert_eq!(reason(name), number as i32, "{name}");
    }
  }
  assert_eq!(all[crate::words::AS_SAID as usize], "as a measurement said");
}

#[test]
fn a_stop_names_its_reason_its_file_and_its_line() {
  let stops = answer()["stops"].clone();
  let words = "from kinds import Post\n\n\ndef part(post: Post) -> int:\n    return 7 // [0][3]\n";
  let source = written("from words import part\n", "a = part(post)");
  let files = [
    ("rules.some", source.as_str()),
    ("kinds", yard::KINDS),
    ("words", words),
  ];
  let (code, _) = Yard::open(&made_with(&files).unwrap()).answer(0);
  assert!(code < 0);
  let code = -code;
  assert_eq!(stops[(code >> 24) as usize - 1], "Index");
  assert_eq!(((code >> 16) & 0xff, code & 0xffff), (2, 5));
}

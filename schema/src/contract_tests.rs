//! What a schema writes for others, on the example in `tests/contract`. The
//! engine, the compiler and the hosts read the same files in their tests.

use serde_json::{Value, json};

use crate::layout::Layout;
use crate::{fill, fill_for_compiler, finish, finish_measures, print};

const FOLDER: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/../tests/contract/");
const KINDS: &str = include_str!("../../tests/contract/kinds-python.txt");
const SAID: &str = include_str!("../../tests/contract/said.json");
/// Of each format what a rule says, the file beside it, and both together.
const RULES: &[(&str, &str, &str)] = &[
  (
    SAID,
    "swing_room.toml",
    include_str!("../../tests/contract/rule-3.json"),
  ),
  (
    include_str!("../../tests/contract/said-4.json"),
    "swing_load.toml",
    include_str!("../../tests/contract/rule-4.json"),
  ),
  (
    include_str!("../../tests/contract/said-4-units.json"),
    "swing_bend.toml",
    include_str!("../../tests/contract/rule-4-units.json"),
  ),
];
const HEAD: &[u8] = b"\0asm\x01\0\0\0";

fn file(name: &str) -> String {
  format!("{FOLDER}{name}")
}

fn json(text: &str) -> Value {
  serde_json::from_str(text).unwrap()
}

/// With the module of `sag` beside it.
fn yard() -> Layout {
  let mut yard = crate::open(&file("schema.toml")).unwrap();
  yard.measures["sag"].edition = Some("5b1e0c9d7a3f2468".into());
  yard
}

fn rule() -> Value {
  json(RULES[0].2)
}

/// A module that has only these sections: a number, and the bytes.
fn module(sections: &[(u8, &[u8])]) -> Vec<u8> {
  let mut all = HEAD.to_vec();
  for (kind, bytes) in sections {
    all.extend([*kind, bytes.len() as u8]);
    all.extend_from_slice(bytes);
  }
  all
}

/// The last eight bytes tie a module to its schema.
fn stamp(yard: &Layout) -> Vec<u8> {
  let stamp = loxodrome_digest::digest(yard.digest() + &yard.declared());
  let stamp = u64::from_str_radix(&stamp, 16).unwrap().to_le_bytes();
  [b"\x05stamp".as_slice(), &stamp].concat()
}

fn section(module: &[u8], name: &str) -> Value {
  serde_json::from_slice(loxodrome_digest::module::section(module, name).unwrap()).unwrap()
}

#[test]
fn a_schema_is_printed_as_the_layout_that_the_engine_reads() {
  let layout = json(include_str!("../../tests/contract/layout.json"));
  assert_eq!(json(&yard().json()), layout);
}

#[test]
fn a_schema_is_printed_as_the_kinds_that_the_compiler_reads() {
  let printed = print("python", &file("schema.toml")).unwrap();
  // Without what a file begins with, and without the words of the engine.
  let kinds = &KINDS[KINDS.find("SCHEMA = ").unwrap()..];
  assert!(printed.contains(kinds), "{printed}");
}

#[test]
fn a_file_beside_a_rule_completes_what_it_says_about_itself() {
  for (said, beside, wanted) in RULES {
    let whole = json(&fill_for_compiler(&yard(), said, &file(beside)).unwrap());
    let wanted = json(wanted);
    for name in ["format", "words_of_core", "schema", "words", "rule", "examples"] {
      assert_eq!(whole[name], wanted[name], "{name}");
    }
    // The compiler keeps those that the rule asks.
    assert_eq!(whole["measures"], json!({"sag": "5b1e0c9d7a3f2468"}));
    // Only the compiler has to know what the measurements take and give.
    assert_eq!(whole.get("declared"), None);
  }
}

#[test]
fn a_new_rule_says_that_its_schema_has_drawings_that_can_lack() {
  let name = "requires_optional_drawings";
  for (said, beside, _) in RULES {
    let whole = json(&fill_for_compiler(&yard(), said, &file(beside)).unwrap());
    assert_eq!(whole[name], json!(true));
    let said = fill(&yard(), said, &file(beside)).unwrap();
    let done = finish(&yard(), &said, &module(&[])).unwrap();
    assert_eq!(section(&done, "rule")[name], json!(true));
  }
  // Without the mat every drawing is there.
  let mut all = yard();
  all.kinds.shift_remove("mat").unwrap();
  let mut said = json(SAID);
  said["schema"] = json!(all.digest());
  let whole = json(&fill_for_compiler(&all, &said.to_string(), &file("swing_room.toml")).unwrap());
  assert_eq!(whole.get(name), None);
}

#[test]
fn a_rule_in_another_language_gets_all_properties_and_no_kinds() {
  // `core.number_of`, `core.kind` and `measure.sag`, all of type 0.
  let imports = b"\x03\x04core\x09number_of\x00\x00\x04core\x04kind\x00\x00\x07measure\x03sag\x00\x00";
  let said = fill(&yard(), SAID, &file("swing_room.toml")).unwrap();
  let done = section(&finish(&yard(), &said, &module(&[(2, imports)])).unwrap(), "rule");
  let of_schema = json(include_str!("../../tests/contract/measures-3.json"));
  for (name, value) in [
    ("rule", rule()["rule"].clone()),
    ("properties", of_schema["properties"].clone()),
    ("kinds", json!([])),
    ("texts", json!(["toddlers", "all"])),
    ("measures", json!({"sag": "5b1e0c9d7a3f2468"})),
    ("reads", json!(["kind", "number_of"])),
  ] {
    assert_eq!(done[name], value, "{name}");
  }
}

#[test]
fn a_module_of_measurements_says_what_the_engine_reads() {
  let yard = yard();
  let exports = b"\x02\x06memory\x02\x00\x0bmeasure.sag\x00\x00";
  let built = module(&[(7, exports), (0, &stamp(&yard))]);
  let done = finish_measures(&yard, "measures/ropes.rs", &built).unwrap();
  let mut said = section(&done, "measures");
  // `1000` and `1000.0` are one number.
  for count in said["quantities"]["Length"].as_object_mut().unwrap().values_mut() {
    *count = json!(count.as_f64().unwrap() as i64);
  }
  assert_eq!(said, json(include_str!("../../tests/contract/measures-3.json")));
}

#[test]
fn an_edition_is_the_digest_of_the_module() {
  let mut yard = yard();
  yard.measures["sag"].edition = None;
  let built = module(&[(7, b"\x01\x0bmeasure.sag\x00\x00"), (0, &stamp(&yard))]);
  let done = finish_measures(&yard, "measures/ropes.rs", &built).unwrap();
  yard.take(&done).unwrap();
  assert_eq!(yard.measures["sag"].edition, Some(loxodrome_digest::digest(&done)));
}

#[test]
fn a_rule_of_an_older_schema_is_built_again() {
  let said = |path: &str, value: Value| {
    let mut said = json(SAID);
    *said.pointer_mut(path).unwrap() = value;
    fill_for_compiler(&yard(), &said.to_string(), &file("swing_room.toml")).unwrap_err()
  };
  assert!(said("/schema", json!("0000000000000000")).contains("yard"));
  assert!(said("/words", json!({"words.py": "0"})).contains("words.py"));
  assert!(said("/declared", json!("0000000000000000")).contains("changed"));
}

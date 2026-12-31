//! Promises of `contract.md` about digests, stop codes and measurements. The
//! examples are those of `tests/contract`: other crates write or read the same.

use serde_json::{Value, json};

use crate::module::{Fault, fault, fits};
use crate::{digest, of_layout, write};

fn read(text: &str) -> Value {
  serde_json::from_str(text).unwrap()
}

fn layout() -> Value {
  read(include_str!("../../tests/contract/layout.json"))
}

fn measures() -> Value {
  read(include_str!("../../tests/contract/measures-3.json"))
}

#[test]
fn a_layout_carries_its_own_digest() {
  assert_eq!(of_layout(&layout()), "981a5e89e111653a");
  assert_eq!(layout()["digest"], "981a5e89e111653a");
}

#[test]
fn a_digest_is_sixteen_small_digits_also_with_zeros_in_front() {
  // From another program.
  for (text, wanted) in [
    ("", "cbf29ce484222325"),
    ("yard", "a0eff7498c7eb219"),
    ("aa", "089c4307b54596b7"),
  ] {
    assert_eq!(digest(text), wanted, "{text}");
  }
}

#[test]
fn a_layout_is_written_in_one_way() {
  for (value, text) in [
    (json!({"b": 1, "a": 2, "B": 3}), r#"{"B":3,"a":2,"b":1}"#),
    (json!({"é": 1, "z": 2}), r#"{"z":2,"é":1}"#),
    (json!([1000.0, -3.0, -0.0]), "[1000,-3,0]"),
    (json!([0.1, 25_400.5, 1e-7]), "[0.1,25400.5,1e-7]"),
    (json!(9_007_199_254_740_991.0), "9007199254740991"),
    (json!("a\"b\\c/dé"), r#""a\"b\\c/dé""#),
    (json!("\n\t\u{1}\u{7f}"), "\"\\n\\t\\u0001\u{7f}\""),
    // Only what has a name can be left out, and what is left stays.
    (json!([null, false, "", [], {}]), r#"[null,false,"",[],{}]"#),
    (
      json!({"a": null, "b": false, "c": "", "d": [], "e": {}, "f": 0}),
      r#"{"f":0}"#,
    ),
    (json!({"a": {"b": null}, "c": [{"d": false}]}), r#"{"a":{},"c":[{}]}"#),
  ] {
    let mut out = String::new();
    write(&value, &mut out);
    assert_eq!(out, text);
  }
}

#[test]
fn a_stop_code_keeps_its_number() {
  use Fault::*;
  let all = [
    Index, Zero, Steps, Memory, Empty, Root, Whole, Unequal, Missing, Count, NoNumber, Measured, Reach, ShortLine,
  ];
  let answer = read(include_str!("../../tests/contract/answer.json"));
  let names = answer["stops"].as_array().unwrap();
  assert_eq!(names.len(), all.len());
  for ((one, name), number) in all.into_iter().zip(names).zip(1..) {
    assert_eq!(
      (format!("{one:?}").as_str(), one as u32),
      (name.as_str().unwrap(), number)
    );
    for file in ["rules/a.py", "rules/a.ts"] {
      assert!(!fault(number, file).contains("code"), "{one:?}");
    }
  }
}

#[test]
fn a_code_that_nobody_knows_is_kept() {
  for number in [0, 100, 127] {
    assert!(fault(number, "rules/a.py").contains(&format!("unknown stop code {number} ")));
  }
  // The producer of a module gives the numbers a meaning.
  for file in ["rules/a.rs", "rules/a.wat", "the rule"] {
    assert_eq!(fault(5, file), "the rule module stopped with code 5");
  }
}

#[test]
fn measurements_fit_the_layout_that_they_were_built_for() {
  assert_eq!(fits(&layout(), &measures()), Ok(()));
  for (path, value, wrong) in [
    ("/schema", json!("0000000000000000"), "built for another schema"),
    ("/schema", json!(null), "it has to say of which schema"),
    ("/measures", json!({}), "measures nothing"),
    (
      "/measures/sag/takes",
      json!(["Swing"]),
      "something else than the schema declares",
    ),
    (
      "/measures/sag/takes",
      json!(["whole number", "Swing"]),
      "something else than",
    ),
    ("/measures/sag/gives", json!("Weight"), "something else than"),
    ("/measures/sag/may_be_none", json!(false), "something else than"),
    ("/quantities", json!({}), "does not say how it counts a Length"),
    (
      "/quantities/Length/mm",
      json!(1),
      "counts Length in mm as another schema does",
    ),
  ] {
    let mut said = measures();
    *said.pointer_mut(path).unwrap() = value;
    let error = fits(&layout(), &said).unwrap_err();
    assert!(error.contains(wrong), "{path}: {error}");
  }
  let mut said = measures();
  said["measures"]["sag"]["at_most"] = json!(1);
  let error = fits(&layout(), &said).unwrap_err();
  assert!(error.contains("something else than"), "{error}");
}

#[test]
fn measurements_without_kinds_fit_every_schema_that_declares_them() {
  let mut said = measures();
  (said["schema"], said["properties"]) = (json!(null), json!([]));
  assert_eq!(fits(&layout(), &said), Ok(()));
}

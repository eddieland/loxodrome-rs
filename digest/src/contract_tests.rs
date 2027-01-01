//! Promises of `contract.md` about digests, stop codes and measurements. The
//! examples are those of `tests/contract`: other crates write or read the same.

use serde_json::{Value, json};

use crate::module::{Fault, fault, fits, valid_reason};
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
  assert_eq!(of_layout(&layout()), "03f8da6f56b12168");
  assert_eq!(layout()["digest"], "03f8da6f56b12168");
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
    Quantity, Key, Changed,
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
    assert!(fault(number, "rules/a.py").contains(&format!(" {number} ")));
  }
  // The producer of a module gives the numbers a meaning.
  for file in ["rules/a.rs", "rules/a.wat", "the rule"] {
    assert!(fault(5, file).ends_with(" 5"));
  }
}

#[test]
fn measurements_fit_the_layout_that_they_were_built_for() {
  assert_eq!(fits(&layout(), &measures()), Ok(()));
  for (path, value, wrong) in [
    ("/schema", json!("0000000000000000"), "schema"),
    ("/schema", json!(null), "schema"),
    ("/measures", json!({}), "measures nothing"),
    ("/measures/sag/takes", json!(["Swing"]), "sag"),
    ("/measures/sag/takes", json!(["whole number", "Swing"]), "sag"),
    ("/measures/sag/gives", json!("Weight"), "sag"),
    ("/measures/sag/may_be_none", json!(false), "sag"),
    ("/quantities", json!({}), "Length"),
    ("/quantities/Length/mm", json!(1), "Length in mm"),
  ] {
    let mut said = measures();
    *said.pointer_mut(path).unwrap() = value;
    let error = fits(&layout(), &said).unwrap_err();
    assert!(error.contains(wrong), "{path}: {error}");
  }
  let mut said = measures();
  said["measures"]["sag"]["at_most"] = json!(1);
  let error = fits(&layout(), &said).unwrap_err();
  assert!(error.contains("sag"), "{error}");
}

#[test]
fn measurements_without_kinds_fit_every_schema_that_declares_them() {
  let mut said = measures();
  (said["schema"], said["properties"]) = (json!(null), json!([]));
  assert_eq!(fits(&layout(), &said), Ok(()));
}

#[test]
fn a_unit_without_a_table_in_the_layout_has_this_scale() {
  let page = read(include_str!("../../tests/contract/units-4.json"));
  assert_eq!(page.as_object().unwrap().len(), crate::units::QUANTITIES.len());
  for (name, scales) in crate::units::QUANTITIES {
    let ours: serde_json::Map<_, _> = scales
      .iter()
      .map(|&(unit, factor)| (unit.to_owned(), json!(factor as i64)))
      .collect();
    assert_eq!(page[name], Value::Object(ours), "{name}");
  }
}

/// The code points of the page: what no reason has, and what is no reason
/// alone.
fn invisible() -> [Vec<std::ops::RangeInclusive<u32>>; 2] {
  let page = include_str!("../../contract.md");
  let list = page.split_once("control characters and line breaks\n").unwrap().1;
  let list = list.split_once("```").unwrap().0;
  let (never, alone) = list.split_once("whitespace\n").unwrap();
  [never, alone].map(|part| {
    let words = part.split_whitespace().filter(|word| *word != "invisible");
    words
      .map(|word| {
        let (from, to) = word.split_once('-').unwrap_or((word, word));
        let [from, to] = [from, to].map(|code| u32::from_str_radix(code, 16).unwrap());
        from..=to
      })
      .collect()
  })
}

#[test]
fn a_reason_is_visible_by_the_list_on_the_page() {
  let [never, alone] = invisible();
  assert!(never.len() == 3 && alone.len() > 30, "{never:?} {alone:?}");
  let holds = |all: &[std::ops::RangeInclusive<u32>], one: char| all.iter().any(|range| range.contains(&(one as u32)));
  let mut wrong = Vec::new();
  for one in '\0'..=char::MAX {
    let is_never = holds(&never, one);
    let is_alone = holds(&alone, one);
    if valid_reason(one.encode_utf8(&mut [0; 4])) == (is_never || is_alone)
      || valid_reason(&format!("a{one}")) == is_never
    {
      wrong.push(format!("{:04X}", one as u32));
    }
  }
  assert!(wrong.is_empty(), "{wrong:?}");
}

#[test]
fn a_reason_has_up_to_512_bytes() {
  for (text, fits) in [
    ("a".repeat(512), true),
    ("a".repeat(513), false),
    ("é".repeat(256), true),
    ("é".repeat(257), false),
    (String::new(), false),
  ] {
    assert_eq!(valid_reason(&text), fits, "{} bytes", text.len());
  }
}

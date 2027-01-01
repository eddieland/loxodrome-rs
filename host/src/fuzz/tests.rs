//! Compare the findings of a Measured rule and a plain check with one changed
//! limit.

use super::*;

const PARK: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/../tests/park/schema.toml");

#[test]
fn a_rewrite_that_slips_at_a_converted_limit() {
  let layout = loxodrome_schema::print("layout", PARK).unwrap();
  let schema: Value = serde_json::from_str(&layout).unwrap();
  let kinds = loxodrome_schema::print("python", PARK).unwrap();
  let mut missed = Vec::new();
  for (kind, reading, old, new) in [
    ("Chute", r#"x.length().count("mm") / 10"#, "< 80", "< 81"),
    ("Slide", r#"2 * x.length().count("mm")"#, "< 900", "< 901"),
    ("Walk", "x.pace * 60", "> 5400", ">= 5400"),
    ("Pit", "x.square_meters()", "< 30", "< 31"),
    (
      "Chute",
      r#"x.geometry.height_at(x.start()).count("cm")"#,
      "< 165",
      "<= 165",
    ),
    (
      "Chute",
      r#"x.length().count("cm") < 75 or x.length().count("cm")"#,
      "> 235",
      "> 234",
    ),
    ("Walk", "x.pace * 60 < 3600 or x.pace * 60", "> 7200", ">= 7200"),
  ] {
    let name = kind.to_lowercase();
    let rules = [
      format!(
        r#"from loxodrome.rules import AtMost, Result, check, limit, rule
from kinds import {kind}
@rule("{name}.probe", version=1, severity="error")
def probe(x: {kind}, max_hits: AtMost[int] = limit(0, why="Check the park")) -> Result:
    """Check the park."""
    if {reading} {new}:
        return check(1 <= max_hits)
    return check(0 <= max_hits)
"#
      ),
      format!(
        r#"from loxodrome.rules import AtMost, Measured, rule
from kinds import {kind}
@rule("{name}.probe", version=1, limit=AtMost("max_hits"))
def probe(x: {kind}) -> Measured:
    """Check the park."""
    if {reading} {old}:
        return Measured(1)
    return Measured(0)
"#
      ),
    ]
    .map(|source| {
      let mut said = json!({
        "format":3, "words_of_core":3, "schema":schema["digest"], "examples":[],
        "rule":{"id":format!("{name}.probe"), "version":1, "kind":name, "link":null,
          "text":"Check the park.", "numbers":[], "exceptions":[],
          "limit":{"name":"max_hits","value":0,"stricter":1,"break_at":false,"why":"Check the park"}}
      });
      if source.contains("-> Result") {
        said["plain_source"] = loxodrome_digest::digest(&source).into();
      }
      let files = [("rules.probe".into(), source), ("kinds".into(), kinds.clone())];
      rule_compiler::compile(&files, &said, 1).unwrap()
    });
    let mut fuzz = Fuzzer::new(&layout, &rules, &[], &BTreeMap::new()).unwrap();
    if !(0..64).any(|i| {
      let map = fuzz.map(1, i, false).to_string();
      let [a, b] = ["whole", "against"].map(|mode| {
        let result = fuzz.run(&map, mode, "", &Default::default()).unwrap();
        assert_eq!(result["invalid"], json!([]));
        result["findings"].as_array().unwrap().len()
      });
      a != b
    }) {
      missed.push(reading);
    }
  }
  assert!(missed.is_empty(), "{missed:?}");
}

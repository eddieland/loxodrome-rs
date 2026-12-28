// Run against the native host of the checkout being measured.
use std::fs;

use loxodrome_host::{Host, Measures, Rule, report_recording};
use serde_json::json;

fn main() {
  let schema = fs::read_to_string("out/schema.json").unwrap();
  let host = Host::new().unwrap();
  let bytes = fs::read("tests/park/measures/park-measures.wasm").unwrap();
  let measures = [Measures::new(&host, &schema, &bytes).unwrap()];
  for file in std::env::args().skip(1) {
    let bytes = fs::read(&file).unwrap();
    let mut rule = Rule::new(&host, &schema, &bytes, &measures).unwrap();
    if rule.id() == "post.counts" {
      rule.allow(3); // tests/park/budgets.toml
    }
    let mut result = json!({"module": file, "examples": rule.check(), "maps": {}});
    for entry in fs::read_dir("tests/park").unwrap() {
      let path = entry.unwrap().path();
      if path.extension().is_some_and(|ext| ext == "json") {
        let rows = fs::read_to_string(&path).unwrap();
        let said = report_recording(&schema, &rows, std::slice::from_mut(&mut rule), "", true).unwrap();
        result["maps"][path.file_stem().unwrap().to_str().unwrap()] = said;
      }
    }
    if let Ok(rows) = fs::read_to_string("dangling.json") {
      result["probe"] = report_recording(&schema, &rows, std::slice::from_mut(&mut rule), "", true).unwrap();
    }
    println!("{result}");
  }
}

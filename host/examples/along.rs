//! Native half of make bench-along. The driver compares every report.

use std::fs;
use std::time::Instant;

use loxodrome_engine::session;
use loxodrome_host::{Host, Rule, open_map};
use serde_json::{Value, json};

fn main() -> Result<(), Box<dyn std::error::Error>> {
  let mut args = std::env::args().skip(1);
  let runs: usize = args.next().ok_or("missing run count")?.parse()?;
  let folder = "target/try/bench/along";
  let schema = fs::read_to_string(format!("{folder}/schema.json"))?;
  let host = Host::new()?;
  for file in args {
    if file == "fall_change" {
      // Give the direct engine call the same limit and property numbers
      // as the hand-written loop. The page loads this same module.
      let bytes = fs::read(format!("{folder}/fall_over.wasm"))?;
      let header = loxodrome_digest::module::section(&bytes, "rule").ok_or("missing rule")?;
      let original: Value = serde_json::from_slice(header)?;
      let section = json!({
        "format": 3, "words_of_core": original["words_of_core"], "schema": original["schema"],
        "rule": original["rule"], "properties": original["properties"], "examples": []
      })
      .to_string();
      let module = wat::parse_str(format!(
        include_str!("../../bench/along/fall_change.wat"),
        section = section
      ))?;
      fs::write(format!("{folder}/{file}.wasm"), module)?;
    }
    let mut rule = Rule::new(&host, &schema, &fs::read(format!("{folder}/{file}.wasm"))?, &[])?;
    for size in [16, 256, 4096] {
      for lines in [1, 8] {
        let input = fs::read_to_string(format!("{folder}/{size}-{lines}.json"))?;
        let map = open_map(&schema, &input)?;
        let mut samples = Vec::new();
        let mut first = None;
        for _ in 0..runs {
          let now = Instant::now();
          let result = rule.all()?;
          samples.push(now.elapsed().as_secs_f64() * 1e6);
          assert_eq!(first.get_or_insert(result.clone()), &result);
        }
        let cost = rule.asked();
        let calls = (cost.judged - 1) as u64;
        println!("{}", json!([samples, first, cost.steps / calls, cost.words / calls]));
        session::drop_map(map);
      }
    }
  }
  Ok(())
}

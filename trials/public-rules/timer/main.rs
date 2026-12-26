//! Measure only Rule::all on the opened map. Python compares the final report.
use std::time::Instant;
use std::{env, fs};

use loxodrome_host::{Host, Rule, open_map};

fn main() -> Result<(), String> {
  let args: Vec<_> = env::args().collect();
  let schema = fs::read_to_string(&args[1]).unwrap();
  let bytes = fs::read(&args[2]).unwrap();
  let rows = fs::read_to_string(&args[3]).unwrap();
  let host = Host::new()?;
  let mut rule = Rule::new(&host, &schema, &bytes, &[])?;
  rule.lay(&schema, "", "")?;
  let errors = rule.check()?;
  if !errors.is_empty() {
    return Err(errors.join("\n"));
  }
  open_map(&schema, &rows)?;
  rule.all()?; // warm up
  for run in 1..=3 {
    let now = Instant::now();
    let result = rule.all()?;
    println!("{}", now.elapsed().as_nanos());
    if run == 3 {
      println!("{result}");
    }
  }
  Ok(())
}

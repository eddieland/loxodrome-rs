//! Native half of `make bench`. The page runs the same modules on the same
//! files.

use std::fs;
use std::time::Instant;

use loxodrome_engine::{rows, session};
use loxodrome_host::{Host, Rule, open_map, report_open};

fn main() -> Result<(), Box<dyn std::error::Error>> {
  let mut args = std::env::args().skip(1);
  let runs: usize = args.next().ok_or("missing run count")?.parse()?;
  let schema = fs::read_to_string("target/bench/schema.json")?;
  let host = Host::new()?;
  let mut rules = Vec::new();
  for file in args {
    let mut rule = Rule::new(&host, &schema, &fs::read(file)?, &[])?;
    let wrong = rule.check()?;
    assert!(wrong.is_empty(), "{wrong:?}");
    rules.push(rule);
  }
  for size in ["small", "medium", "large"] {
    let path = format!("target/bench/{size}");
    let input = fs::read_to_string(format!("{path}.json"))?;
    let edit = fs::read_to_string(format!("{path}.edit.json"))?;
    let mut first = None;
    let mut samples = Vec::new();
    for _ in 0..runs {
      let start = Instant::now();
      let number = open_map(&schema, &input)?;
      let opened = Instant::now();
      let before = report_open(&mut rules, "")?;
      let judged = Instant::now();
      let changed = session::with(|session| rows::edit(session.map_mut().ok_or("no map")?, &edit))?;
      let edited = Instant::now();
      samples.push([opened - start, judged - opened, edited - judged].map(|time| time.as_secs_f64() * 1000.0));

      let answer = serde_json::to_vec(&(before, changed, report_open(&mut rules, "")?))?;
      session::drop_map(number);
      if let Some(expected) = &first {
        assert!(&answer == expected, "native answers differ on {size}");
      } else {
        fs::write(format!("{path}.report.json"), &answer)?;
        first = Some(answer);
      }
    }
    println!("{}", serde_json::to_string(&samples)?);
  }
  Ok(())
}

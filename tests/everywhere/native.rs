//! The native half of the generated tests. Share Wasmtime compilation across
//! parks, but start each map with fresh guest memory and normal fuel limits.
use std::fs;
use std::path::PathBuf;

use loxodrome_engine::{judge, session};
use serde::Deserialize;
use serde_json::{Value, json};

use crate::{Host, Rule, open_map, report_open_recording};

#[derive(Deserialize)]
struct Batch {
  schema: String,
  groups: Vec<Group>,
}

#[derive(Deserialize)]
struct Group {
  path: String,
  #[serde(default)]
  check: bool,
  cases: Vec<Case>,
}

#[derive(Deserialize)]
struct Case {
  profile: String,
  park: String,
}

#[test]
#[ignore = "run with the generated maps in tests/everywhere/hosts.mjs"]
fn parks() -> Result<(), Box<dyn std::error::Error>> {
  let dir = PathBuf::from(std::env::var("LOX_TEST_BATCH")?);
  let Batch { schema, groups } = serde_json::from_slice(&fs::read(dir.join("in.json"))?)?;
  let host = Host::new()?;
  let mut results = Vec::new();
  for Group { path, check, cases } in groups {
    let bytes = fs::read(&path).map_err(|error| format!("{path}: {error}"))?;
    let loaded = Rule::new(&host, &schema, &bytes, &[]).and_then(|mut rule| {
      if check {
        let wrong = rule.check()?;
        if !wrong.is_empty() {
          return Err(wrong.join("\n"));
        }
      }
      Ok(rule)
    });
    let mut rule = match loaded {
      Ok(rule) => rule,
      Err(error) => {
        results.extend(cases.iter().map(|_| json!({ "refused": true, "error": error })));
        continue;
      }
    };
    let mut current = String::new();
    for Case { profile, park } in cases {
      let result = (|| {
        if profile != current {
          rule.lay(&schema, "", &profile)?;
          current.clone_from(&profile);
        }
        let map = open_map(&schema, &park)?;
        let result = observe(&mut rule, &profile);
        session::drop_map(map);
        result
      })();
      results.push(result.unwrap_or_else(|error| json!({ "error": error })));
    }
  }
  fs::write(dir.join("out.json"), serde_json::to_vec(&results)?)?;
  Ok(())
}

fn observe(rule: &mut Rule, profile: &str) -> Result<Value, String> {
  let report = report_open_recording(std::slice::from_mut(rule), profile, true)?;
  // The report is authoritative. As in the source and page hosts, replay
  // completed maps with dependencies enabled, draining them once per owner.
  let reads = if report["stopped"] == json!([]) {
    judge::judge_reads(rule.number, 1);
    let result = dependencies(rule);
    judge::judge_reads(rule.number, 0);
    result?
  } else {
    Value::Null
  };
  Ok(json!({ "report": report, "reads": reads }))
}

fn dependencies(rule: &mut Rule) -> Result<Value, String> {
  rule.start()?;
  let subjects = session::with(|s| s.map().unwrap().subjects(&rule.first_kinds()));
  let mut result = json!({});
  for first in subjects {
    rule.on_things(vec![first])?;
    let said = judge::judge_said(rule.number)?;
    let rows: Vec<u32> = serde_json::from_value(said["reads"].clone()).map_err(|e| e.to_string())?;
    session::with(|s| {
      let map = s.map().unwrap();
      let mut ids: Vec<_> = rows.iter().map(|&n| map.id(n)).collect();
      ids.sort_unstable();
      result[map.id(first)] = json!(ids);
    });
  }
  Ok(result)
}

//! What changed since another run or another edition of a rule, and whether the
//! difference is more than what two runs of the same differ by.

use std::time::Duration;

use serde_json::{Value, json};

use crate::measure::{Before, Differs};
use crate::report::{middle, round};

/// Two editions that ran in turns, on the same computer in the same minute: a
/// smaller difference is not told.
const IN_TURNS: f64 = 0.05;
/// Two runs at two times.
const APART: f64 = 0.15;

/// With an older module, which was judged beside the new one. `runs` are those
/// of the new one.
pub fn with_module(rule: &Value, runs: &[Duration], before: &Before) -> Value {
  let (ms, noise) = middle(&before.runs);
  let mut out = told(
    rule,
    &json!({ "ms": round(ms), "noise": noise, "steps": before.steps, "version": before.facts["rule"]["version"] }),
    IN_TURNS,
    2.0,
    Some(before.differs),
  );
  // Something else on this computer can slow down half of the runs, but hardly
  // the faster edition in every turn.
  let slower = runs.iter().zip(&before.runs).filter(|(now, was)| now > was).count();
  if slower != 0 && slower != runs.len() {
    out["is_clear"] = json!(false);
    out["text"] = json!("no difference that can be told: now one is faster, now the other");
  }
  out
}

/// With what was written down at another time, if the rule is in it.
pub fn with_report(report: &Value, rule: &Value, before: &Value) -> Option<Value> {
  let rules = before["rules"].as_array()?;
  let old = rules.iter().find(|one| one["id"] == rule["id"])?;
  // On another map every number is another one, and a rule that stopped did
  // only a part of it.
  if before["map"]["things"] != report["map"]["things"] || !old["stopped"].is_null() {
    return None;
  }
  let mut out = told(rule, old, APART, 3.0, None);
  let calls = |of: &Value, word: &Value| {
    let all = of["words"].as_array().into_iter().flatten();
    let found = all.clone().find(|one| one["word"] == *word);
    found.map_or(0, |one| one["calls"].as_u64().unwrap_or(0))
  };
  let mut words: Vec<Value> = Vec::new();
  for one in [old, rule]
    .iter()
    .flat_map(|one| one["words"].as_array().into_iter().flatten())
  {
    let word = &one["word"];
    let (was, now) = (calls(old, word), calls(rule, word));
    if was != now && !words.iter().any(|one| one["word"] == *word) {
      words.push(json!({ "word": word, "was": was, "now": now }));
    }
  }
  words.sort_by_key(|one| {
    let count = |name: &str| one[name].as_u64().unwrap_or(0);
    std::cmp::Reverse(count("was").abs_diff(count("now")))
  });
  words.truncate(5);
  out["calls"] = json!(words);
  Some(out)
}

fn told(rule: &Value, old: &Value, least: f64, noises: f64, differs: Option<Differs>) -> Value {
  let number = |of: &Value, name: &str| of[name].as_f64().unwrap_or(0.0);
  let (was, now) = (number(old, "ms"), number(rule, "ms"));
  let noise = number(old, "noise").max(number(rule, "noise"));
  let sure = (noises * noise).max(least);
  // As a ratio, so that twice as fast and twice as slow are equally far.
  let ratio = now.max(1e-9) / was.max(1e-9);
  let is_clear = ratio.max(1.0 / ratio) > 1.0 + sure;
  let text = if !is_clear {
    format!(
      "no difference that can be told, as it is less than {:.0} %",
      sure * 100.0
    )
  } else if ratio < 1.0 {
    format!("{} times as fast", times(1.0 / ratio))
  } else {
    format!("{} times as slow", times(ratio))
  };
  json!({
    "was_ms": was, "now_ms": now, "is_clear": is_clear, "sure_from": round(sure), "text": text,
    "was_steps": old["steps"], "now_steps": rule["steps"], "was_version": old["version"], "now_version": rule["version"],
    "finds_the_same": differs.map(|differs| differs == Differs::default()),
    "differs": differs.map(|Differs { findings, no_verdict, not_in_data }| json!({
      "findings": { "only_before": findings[0], "only_now": findings[1] },
      "no_verdict": { "only_before": no_verdict[0], "only_now": no_verdict[1] },
      "not_in_data": { "only_before": not_in_data[0], "only_now": not_in_data[1] },
    })),
  })
}

fn times(ratio: f64) -> String {
  if ratio < 10.0 {
    format!("{ratio:.1}")
  } else {
    format!("{ratio:.0}")
  }
}

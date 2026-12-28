//! Present only completed comparisons. Build failures arrive after judging.
use serde_json::{Value, json};

const SCOPE: &str =
  "All rounded limits use full readings together. Even zero changes on this map give no guarantee for another map.";

pub(super) fn finish(report: &mut Value) {
  let mut unavailable = Vec::new();
  for (group, trial) in [(&*report, false), (&report["tried"], true)] {
    for stopped in group["stopped"].as_array().into_iter().flatten() {
      let mut item = stopped.clone();
      item["trial"] = trial.into();
      unavailable.push(item);
    }
  }
  let mut rules = Vec::new();
  if let Value::Array(previews) = report["exact_preview"].take() {
    for mut rule in previews {
      if let Some(why) = rule.as_object_mut().unwrap().remove("unavailable") {
        rule["why"] = why;
        unavailable.push(rule);
      } else {
        rules.push(rule);
      }
    }
  }
  report["exact_preview"] = json!({"scope":SCOPE});
  report["exact_preview"]["rules"] = rules.into();
  report["exact_preview"]["unavailable"] = unavailable.into();
}

fn text(value: &Value) -> &str {
  value.as_str().unwrap_or_default()
}

fn verdict(value: &Value) -> String {
  match text(&value["status"]) {
    "finding" => {
      let name = text(&value["limit"]["name"]);
      let severity = text(&value["severity"]);
      let possible = if value["certain"] == true { "" } else { "possible " };
      let others = value["alternatives"]
        .as_array()
        .into_iter()
        .flatten()
        .map(text)
        .collect::<Vec<_>>();
      let also = if others.is_empty() {
        String::new()
      } else {
        format!(", possibly also {}", others.join(", "))
      };
      format!("finding ({possible}{name}, {severity}{also})")
    }
    "gap" => format!("gap ({} {})", text(&value["reason"]), text(&value["about"])),
    _ => "pass".into(),
  }
}

fn names(limit: &Value) -> String {
  let name = text(&limit["name"]);
  match limit["upper"]["name"].as_str() {
    Some(upper) => format!("{name}, {upper}"),
    None => name.to_owned(),
  }
}

fn trial(rule: &Value) -> &'static str {
  if rule["trial"] == true { " (trial)" } else { "" }
}

pub(super) fn lines(preview: &Value) -> String {
  let mut out = format!("\nExact preview. {SCOPE}\n");
  for rule in preview["unavailable"].as_array().into_iter().flatten() {
    let name = rule["rule"].as_str().unwrap_or_else(|| text(&rule["file"]));
    out += &format!("{name}{} could not be compared. {}\n", trial(rule), text(&rule["why"]));
  }
  for rule in preview["rules"].as_array().into_iter().flatten() {
    out += &format!(
      "{}{}   passes {}, findings {}, gaps {}\n",
      text(&rule["rule"]),
      trial(rule),
      rule["passes"],
      rule["findings"],
      rule["gaps"]
    );
    for (name, count) in rule["not_in_data"].as_object().into_iter().flatten() {
      out += &format!("  No verdict {count} times because the map has no {name}.\n");
    }
    for limit in rule["limits"].as_array().into_iter().flatten() {
      let summary = match text(&limit["comparison"]) {
        "count" => "whole count".into(),
        "exact" => "already exact".into(),
        _ if limit["changed"].is_null() => "no readings to compare on this map".into(),
        _ if limit["changed"] == 0 => format!("no changes in {} comparisons on this map", rule["compared"]),
        _ => format!("{} of {} comparisons change", limit["changed"], rule["compared"]),
      };
      out += &format!("  {}  {summary}\n", names(limit));
    }
    for change in rule["changes"].as_array().into_iter().flatten() {
      out += &format!(
        "  {} (reading {})  {} -> {}\n",
        text(&change["key"]),
        change["occurrence"],
        verdict(&change["before"]),
        verdict(&change["exact"])
      );
      for limit in change["limits"].as_array().into_iter().flatten() {
        let unit = text(&limit["unit"]);
        let condition = if let Some(upper) = limit["upper"].get("value") {
          format!("at most {} or at least {upper}", limit["value"])
        } else {
          format!("{} {}", text(&limit["sense"]).replace('_', " "), limit["value"])
        };
        out += &format!(
          "    {} at {}  {}{} {unit} rounds to {} {unit}, {condition} {unit}  {} -> {}\n",
          names(limit),
          text(&limit["end"]),
          super::bound(limit),
          limit["measured"],
          limit["rounded"],
          text(&limit["before"]),
          text(&limit["exact"])
        );
      }
    }
  }
  out
}

//! Join a comparison to the rows of the survey. No source of a rule is read.

use std::collections::{HashMap, HashSet};

use serde_json::{Map, Value, json};

use crate::spelling::{repr, truthy};

const LENGTHS: [&str; 2] = ["line_length", "geometry_length"];
const NEAR: [&str; 3] = ["near_thing", "near_thing_drawn", "near_thing_if_covered"];
const HEIGHTS: [&str; 2] = ["geometry_height", "vertex_height"];

/// Table and one-based row by id.
type Rows<'a> = HashMap<&'a str, (&'a str, usize)>;

pub fn is(read: &Value, ops: &[&str]) -> bool {
  read["op"].as_str().is_some_and(|op| ops.contains(&op))
}

/// Each object of a list, or none.
pub fn list<'a>(value: &'a Value, name: &str) -> &'a [Value] {
  value[name].as_array().map_or(&[], Vec::as_slice)
}

/// The limit of a rule and its other numbers. A decision has no limit.
pub fn limits(rule: &Value) -> impl Iterator<Item = &Value> {
  rule.get("limit").into_iter().chain(list(rule, "numbers"))
}

/// The same to change them. Never adds a field that is not there.
pub fn list_mut<'a>(value: &'a mut Value, name: &str) -> &'a mut [Value] {
  let all = value.get_mut(name).and_then(Value::as_array_mut);
  all.map_or(&mut [], Vec::as_mut_slice)
}

/// Add row locators, separate a missing id from an empty return and name the
/// missing field.
pub fn complete(result: &mut Value, ids: &[String], data: &Value, layout: &Value) {
  let mut rows = Rows::new();
  for kind in list(layout, "kinds") {
    let name = kind["name"].as_str().unwrap_or_default();
    for (n, row) in list(data, name).iter().enumerate() {
      if let Some(id) = row["id"].as_str() {
        rows.insert(id, (name, n + 1));
      }
    }
  }
  if matches!(result["status"].as_str(), Some("not_judged" | "no_comparison")) {
    let absent: Vec<_> = ids.iter().filter(|id| !rows.contains_key(id.as_str())).collect();
    if !absent.is_empty() {
      result["status"] = "unknown_id".into();
      result["unknown"] = json!(absent);
      result["occurrences"] = json!([]);
      return;
    }
  }
  let link = result["link"].clone();
  for answer in list_mut(result, "occurrences") {
    occurrence(answer, &link, ids, &rows);
  }
}

fn occurrence(answer: &mut Value, link: &Value, ids: &[String], rows: &Rows) {
  for thing in list_mut(answer, "things") {
    if let Some((_, row)) = thing["id"].as_str().and_then(|id| rows.get(id)) {
      thing["row"] = json!(row);
    }
  }
  let mut reads = answer["reads"].as_array().cloned().unwrap_or_default();
  if truthy(link) && ids.len() >= 2 && list(answer, "ends").len() == 2 {
    reads.insert(0, json!({"op":"each","property":link,"id":ids[0],"value":ids[1]}));
  }
  // Multiple property probes, or a label at an already recorded place, give
  // the same evidence. Retain the first code location.
  let mut seen = HashSet::new();
  reads.retain(|read| {
    let mut key = read.as_object().cloned().unwrap_or_default();
    key.shift_remove("code");
    seen.insert(repr(&key.into()))
  });
  for read in &mut reads {
    if is(read, &NEAR) || is(read, &LENGTHS) {
      let thing = list(answer, "things").iter().find(|thing| thing["id"] == read["id"]);
      let points = thing.map_or(&[][..], |thing| list(thing, "points"));
      match points {
        [one] if is(read, &NEAR) => read["at"] = one.clone(),
        [first, .., last] if is(read, &LENGTHS) => {
          read["at"] = first.clone();
          read["to"] = last.clone();
        }
        _ => {}
      }
    }
    if is(read, &["rule_also"]) && truthy(&read["code"]) {
      for reading in list_mut(answer, "readings") {
        if reading["name"] == read["property"] {
          reading["code"] = read["code"].clone();
        }
      }
    }
  }
  answer["reads"] = reads.into();
  if matches!(answer["status"].as_str(), Some("finding" | "pass")) {
    // The judge probes readings. It never solves for map coordinates or edits
    // to links.
    answer["map_edit"] = Value::Null;
  }
  if truthy(&answer["readings"]) && !truthy(&answer["code"]) {
    answer["source_help"] = "No source line recorded — rerun lox explain with --rule pointing to the Python source or \
                             use make explain with rule=FILE for Rust or TypeScript."
      .into();
  }
  if answer.get("gap").is_some() {
    answer["missing"] = missing(answer, rows);
  }
  let mut reads = std::mem::take(&mut answer["reads"]);
  for end in list_mut(answer, "ends") {
    selectors(&mut reads, end);
    for case in list_mut(end, "cases") {
      let limits = list(case, "limits");
      let result = if truthy(&case["off"]) || truthy(&case["switch"]["value"]) {
        "off"
      } else if limits.first().is_some_and(|limit| limit.get("result").is_some()) {
        ["finding", "gap", "pass"]
          .into_iter()
          .find(|status| limits.iter().any(|limit| limit["result"] == **status))
          .unwrap_or_default()
      } else {
        continue;
      };
      case["result"] = result.into();
    }
  }
  answer["reads"] = reads;
}

/// Drop an unknown only if varying it never changes even the source of an
/// edge, holding every other selector fixed.
fn selectors(reads: &mut Value, end: &mut Value) {
  let Some(reads) = reads.as_array_mut() else { return };
  let given = reads.clone();
  for selector in given {
    if !is(&selector, &["selector"]) || selector["id"] != end["id"] || truthy(&selector["known"]) {
      continue;
    }
    let name = selector["property"].as_str().unwrap_or_default();
    let mut unique: Vec<(String, Value)> = Vec::new();
    let mut same = true;
    for case in list(end, "cases") {
      let mut when = case["when"].as_object().cloned().unwrap_or_default();
      when.shift_remove(name);
      let when = Value::from(when);
      let key = repr(&when);
      let mut case = case.clone();
      case["when"] = when;
      match unique.iter().find(|one| one.0 == key) {
        Some((_, before)) if *before != case => {
          same = false;
          break;
        }
        Some(_) => {}
        None => unique.push((key, case)),
      }
    }
    if same {
      end["cases"] = unique.into_iter().map(|(_, case)| case).collect();
      if let Some(at) = reads.iter().position(|read| *read == selector) {
        reads.remove(at);
      }
    }
  }
}

fn missing(answer: &Value, rows: &Rows) -> Value {
  let gap = &answer["gap"];
  let (reason, about) = (gap["reason"].as_str().unwrap_or_default(), &gap["about"]);
  let reads = list(answer, "reads");
  if let Some(problem) = answer.get("problem") {
    let mut location = json!({"kind":problem["kind"],"row":problem["row"],"property":problem["property"]});
    if problem["rule"] == "schema.height" {
      let samples: Vec<_> = reads
        .iter()
        .filter(|read| is(read, &HEIGHTS) && read["id"] == *about && read["known"] == false && truthy(&read["at"]))
        .collect();
      if let [sample] = samples[..] {
        location["id"] = about.clone();
        location["sample"] = "height".into();
        location["at"] = sample["at"].clone();
      }
    }
    return location;
  }
  let locate = |missing: &mut Map<String, Value>| {
    if let Some((kind, row)) = missing.get("id").and_then(Value::as_str).and_then(|id| rows.get(id)) {
      missing.insert("kind".into(), json!(kind));
      missing.insert("row".into(), json!(row));
    }
  };
  let mut missing = answer["missing"].as_object().cloned().unwrap_or_default();
  if !missing.is_empty() {
    locate(&mut missing);
    return missing.into();
  }
  if matches!(reason, "missing_table" | "outside_coverage") {
    missing.insert("table".into(), about.clone());
  }
  let here = |read: &&Value| {
    read["known"] == false
      && (read["id"] == *about || read["property"] == *about || list(read, "tables").contains(about))
  };
  if reason == "unknown_incoming" {
    missing.insert("id".into(), about.clone());
  } else if let Some(read) = reads.iter().rfind(here) {
    for name in ["id", "property", "at", "within_mm"] {
      if let Some(value) = read.get(name) {
        missing.insert(name.into(), value.clone());
      }
    }
    if is(read, &HEIGHTS) {
      missing.insert("sample".into(), "height".into());
    }
  } else if matches!(
    reason,
    "missing_link" | "missing_value" | "not_in_data" | "cannot_measure" | "arithmetic" | "too_short" | "horizon"
  ) {
    let subjects = list(answer, "subjects");
    if about.as_str().is_some_and(|about| rows.contains_key(about)) {
      missing.insert("id".into(), about.clone());
    } else if matches!(reason, "missing_link" | "missing_value" | "not_in_data") && !subjects.is_empty() {
      missing.insert("id".into(), subjects[0].clone());
      missing.insert("property".into(), about.clone());
    }
  }
  locate(&mut missing);
  missing.into()
}

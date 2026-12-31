use std::borrow::Cow;
use std::collections::{BTreeMap, BTreeSet};

use loxodrome_engine::VERSION;
use serde_json::Value;

// Preserve multiplicity, equal-key order, active/trial and pass/fail status.
fn by_key(report: &Value) -> BTreeMap<&str, Vec<(&str, &str, &Value)>> {
  let mut keys = BTreeMap::<_, Vec<_>>::new();
  for (group, part) in [("", report), ("tried", &report["tried"])] {
    for field in ["findings", "gaps", "passed", "skipped", "pass_readings", "problems"] {
      for item in part[field].as_array().into_iter().flatten() {
        if let Some(key) = item.as_str().or_else(|| item["key"].as_str()) {
          keys.entry(key).or_default().push((group, field, item));
        }
      }
    }
  }
  keys
}

// An older writer did not know these fields. Only disregard additions
// in their exact positions. If the saved report has a code it must match.
fn as_saved<'a>(old: &Value, new: &'a Value) -> Cow<'a, Value> {
  let mut result = Cow::Borrowed(new);
  for path in ["", "/tried"] {
    let (Some(before), Some(after)) = (old.pointer(path), new.pointer(path)) else {
      continue;
    };
    if before.get("not_in_data_code").is_none()
      && after.get("not_in_data_code").is_some()
      && let Some(part) = result.to_mut().pointer_mut(path).and_then(Value::as_object_mut)
    {
      part.remove("not_in_data_code");
    }
    for field in ["stopped", "gaps"] {
      let (Some(saved), Some(current)) = (before[field].as_array(), after[field].as_array()) else {
        continue;
      };
      for (i, (a, b)) in saved.iter().zip(current).enumerate() {
        if a.get("code").is_none()
          && b.get("code").is_some()
          && let Some(part) = result.to_mut().pointer_mut(path)
          && let Some(entry) = part[field][i].as_object_mut()
        {
          entry.remove("code");
        }
      }
    }
  }
  result
}

pub(super) fn answers(old: &Value, fresh: &Value, engine: &str) -> (bool, String) {
  let comparable = as_saved(old, fresh);
  let new = comparable.as_ref();
  let same = old == new;
  let mut line = if same {
    "Same answer".to_owned()
  } else {
    let (before, after) = (by_key(old), by_key(new));
    let mut names: BTreeSet<_> = before
      .keys()
      .chain(after.keys())
      .filter(|k| before.get(**k) != after.get(**k))
      .copied()
      .collect();
    for (label, first, last) in [("", old, new), ("tried.", &old["tried"], &new["tried"])] {
      for field in [
        "stopped",
        "not_in_data",
        "notes",
        "missing_tables",
        "builds",
        "map_digest",
      ] {
        if first[field] != last[field] {
          names.insert(if label.is_empty() { field } else { "tried" });
        }
      }
    }
    if names.is_empty() {
      names.insert("report");
    }
    format!(
      "Different answer for {}",
      names
        .into_iter()
        .map(|s| s.escape_debug().to_string())
        .collect::<Vec<_>>()
        .join(", ")
    )
  };
  // Give the repair once per newly stopped rule, without repeating the
  // example at all four origins or changing the saved comparison.
  for (before, after) in [(old, new), (&old["tried"], &new["tried"])] {
    if same || before["stopped"] == after["stopped"] {
      continue;
    }
    for stop in after["stopped"].as_array().into_iter().flatten() {
      let why = stop["why"].as_str().unwrap_or_default();
      if let Some(detail) = why.lines().find(|s| s.contains(": expected a schema gap on "))
        && !before["stopped"].as_array().is_some_and(|saved| saved.contains(stop))
      {
        let file = stop["file"].as_str().unwrap_or_default();
        let example = detail.strip_prefix(&format!("{file}: ")).unwrap_or(detail);
        line.push_str(&format!(". Example {}", example.trim_end_matches('.').escape_debug()));
      }
    }
  }
  if engine != VERSION {
    line.push_str(&format!(". Different engine (saved {engine}, now {VERSION})"));
  } else {
    line.push_str(&format!(". Same engine ({VERSION})"));
  }
  (same, line)
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  #[test]
  fn old_reports_can_lack_codes_but_existing_fields_still_count() {
    let old = json!({"not_in_data":{"shed.height":2},"gaps":[{"key":"mower/M","reason":"missing_value"}],
      "tried":{"stopped":[{"rule":"shed","why":"stopped"}]}});
    let mut fresh = old.clone();
    fresh["gaps"][0]["code"] = json!("G001");
    fresh["not_in_data_code"] = json!("G006");
    fresh["tried"]["stopped"][0]["code"] = json!("S018");
    assert!(super::answers(&old, &fresh, "earlier").0);
    assert!(!super::answers(&fresh, &old, "earlier").0);
    let current = fresh.clone();
    fresh["gaps"][0]["code"] = json!("G002");
    assert!(!super::answers(&current, &fresh, "earlier").0);
    fresh["tried"]["stopped"][0]["why"] = json!("stopped elsewhere");
    assert!(!super::answers(&old, &fresh, "earlier").0);
  }

  #[test]
  fn a_pass_is_not_a_trial_and_repeats_count() {
    let old = json!({"passed":["r/B","r/A","r/A"],"tried":{"passed":[]}});
    let new = json!({"passed":["r/A"],"tried":{"passed":["r/B"]}});
    let (same, line) = super::answers(&old, &new, "earlier");
    assert!(!same);
    assert!(line.contains("r/A, r/B") && line.contains("Different engine"));
    assert_eq!(line.lines().count(), 1);
  }
}

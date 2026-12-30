//! What single rules may take more than others, and why: `budgets.toml` beside
//! the schema.
//!
//! A budget is for mistakes. A rule that has a reason to take more says so
//! here, where whoever reviews it sees the number and the reason together.

use std::collections::BTreeMap;
use std::fs;
use std::path::Path;

use toml::de::{DeTable, DeValue};

/// Largest accepted multiplier for steps and memory. WebAssembly's
/// address space limits how far a rule's memory can grow.
pub const MOST: u32 = 100;

/// Override for one rule. Omit the entry to use the ordinary allowance.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Budget {
  /// Whole multiplier from 2 through [`MOST`] for steps and memory.
  /// Elapsed time still depends on the work and machine.
  pub times: u32,
  /// Nonblank reason shown to the reviewer. Surrounding whitespace is retained.
  pub why: String,
}

/// Read a UTF-8 file into a sorted map keyed by rule id. A missing path
/// gives an empty map. For in-memory TOML use [`crate::read_budgets`].
///
/// # Errors
/// Unreadable file or invalid budget declaration.
pub fn budgets(file: &str) -> Result<BTreeMap<String, Budget>, String> {
  if !Path::new(file).exists() {
    return Ok(BTreeMap::new());
  }
  let text = fs::read_to_string(file).map_err(|error| format!("{file}: {error}"))?;
  read(&text).map_err(|error| format!("{file}: {error}"))
}

/// Read `budgets.toml` beside the named schema and look up `rule.id`
/// from the declaration JSON. A missing entry defaults to 1.
///
/// # Errors
/// Invalid JSON or an error from [`budgets`].
pub fn times(schema: &str, said: &str) -> Result<u32, String> {
  let said: serde_json::Value =
    loxodrome_digest::json::read(said).map_err(|error| format!("what the rule says is no JSON: {error}"))?;
  let file = Path::new(schema).with_file_name("budgets.toml");
  let all = budgets(&file.to_string_lossy())?;
  let id = said["rule"]["id"].as_str().unwrap_or_default();
  Ok(all.get(id).map_or(1, |budget| budget.times))
}

/// Suggest ten times the current positive allowance, capped at [`MOST`].
/// At the cap the message recommends changing the rule. Writes no files.
pub fn how_to_ask(id: &str, times: u32) -> String {
  if times >= MOST {
    return format!("It may take {times} times as much as others already, and there is no more. Change the rule");
  }
  format!(
    "If it has a reason to take so much, ask for more in budgets.toml beside the schema, where a reviewer sees it: \
     [\"{id}\"] with times = {} and why = \"…\". Then build it again",
    times.saturating_mul(10).min(MOST)
  )
}

/// Read a table per quoted rule id. Empty input gives no overrides.
///
/// ```
/// use loxodrome_schema::read_budgets;
/// let text = r#"["gate.steps"]
/// times = 2
/// why = "Check both approaches."
/// "#;
/// let grants = read_budgets(text).unwrap();
/// assert_eq!(grants["gate.steps"].times, 2);
/// assert!(read_budgets(&text.replace("= 2", "= 1")).is_err());
/// ```
///
/// # Errors
/// Bad TOML, unknown keys, nested tables, multiplier outside 2 through
/// 100 or a blank reason.
pub fn read(text: &str) -> Result<BTreeMap<String, Budget>, String> {
  let parsed = DeTable::parse(text).map_err(|error| format!("this is no TOML: {}", error.message()))?;
  let one = |(id, said): (_, &toml::Spanned<DeValue<'_>>)| {
    let wrong = |what: &str| format!("[\"{id}\"] {what}");
    let said = said
      .get_ref()
      .as_table()
      .ok_or_else(|| wrong("is a table with `times` and `why`"))?;
    if let Some((name, _)) = said.iter().find(|(_, one)| one.get_ref().is_table()) {
      return Err(format!(
        "an id has a point in it, so write it with quotes: [\"{id}.{}\"]",
        name.get_ref()
      ));
    }
    let known = |name: &str| ["times", "why"].contains(&name);
    if let Some((name, _)) = said.iter().find(|(name, _)| !known(name.get_ref())) {
      return Err(wrong(&format!(
        "has `{}`, and there are only `times` and `why`",
        name.get_ref()
      )));
    }
    let times = said
      .get("times")
      .and_then(|times| loxodrome_engine::settings::whole(times.get_ref()))
      .and_then(|n| u32::try_from(n).ok());
    let times = times
      .filter(|times| (2..=MOST).contains(times))
      .ok_or_else(|| wrong(&format!("needs `times`, a whole number from 2 to {MOST}")))?;
    let why = said.get("why").and_then(|why| why.get_ref().as_str());
    let why = why
      .filter(|why| !why.trim().is_empty())
      .ok_or_else(|| wrong("needs `why`, for whoever reviews it"))?;
    let why = why.to_owned();
    Ok(Budget { times, why })
  };
  let all = parsed.get_ref().iter();
  all
    .map(|(id, said)| Ok((id.get_ref().to_string(), one((id.get_ref(), said))?)))
    .collect()
}

#[cfg(test)]
mod tests {
  use super::{Budget, MOST, budgets, how_to_ask, read};

  #[test]
  fn a_rule_that_asks_for_more() {
    let said = read("[\"post.near\"]\ntimes = 10\nwhy = \"It looks at all pairs.\"").unwrap();
    let budget = Budget {
      times: 10,
      why: "It looks at all pairs.".to_owned(),
    };
    assert_eq!(said.get("post.near"), Some(&budget));
    for n in ["10.0", "1e1", "1.0e1"] {
      let text = format!("[\"post.near\"]\ntimes = {n}\nwhy = \"It looks at all pairs.\"");
      assert_eq!(read(&text).unwrap(), said);
    }
    assert!(budgets("no/such/budgets.toml").unwrap().is_empty());
  }

  #[test]
  fn what_does_not_fit_is_told_with_what_to_write() {
    for (text, wrong) in [
      ("[post.near]\ntimes = 10", "write it with quotes: [\"post.near\"]"),
      ("[\"a.b\"]\ntimes = 10", "needs `why`"),
      ("[\"a.b\"]\ntimes = 10\nwhy = \" \"", "needs `why`"),
      ("[\"a.b\"]\nwhy = \"So\"", "from 2 to 100"),
      ("[\"a.b\"]\ntimes = 1000\nwhy = \"So\"", "from 2 to 100"),
      ("[\"a.b\"]\ntimes = 1.5\nwhy = \"So\"", "a whole number"),
      ("[\"a.b\"]\ntime = 10\nwhy = \"So\"", "has `time`"),
      ("\"a.b\" = 10", "is a table"),
      ("[", "this is no TOML"),
    ] {
      let said = read(text).unwrap_err();
      assert!(said.contains(wrong), "{text}: {said}");
    }
  }

  #[test]
  fn it_asks_for_more_than_it_has() {
    assert!(how_to_ask("a.b", 1).contains("[\"a.b\"] with times = 10 "));
    assert!(!how_to_ask("a.b", MOST).contains("times ="));
    assert!(how_to_ask("a.b", 20).contains(&format!("times = {MOST} ")));
  }
}

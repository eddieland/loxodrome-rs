//! The standalone commands: their words, and what they print. Their programs
//! and the Python entry share this.

use crate::trying::{Coverage, inspect};

/// `lox-try` with the words after its name. Prints the report and returns the
/// exit status. `coverage` adds the branch sides that the examples reach.
pub fn try_rule(mut given: Vec<String>, coverage: Option<Coverage>) -> u8 {
  let before = given.len();
  given.retain(|one| one != "--json");
  let as_json = given.len() < before;
  let Some(told) = inspect(given, coverage, !as_json) else {
    eprintln!("usage: lox-try [--json] [--budgets FILE] SCHEMA.json MAP.json RULE.wasm [MEASURES.wasm…]");
    return 2;
  };
  let status = told.status();
  if as_json {
    println!("{:#}", told.into_report());
  } else {
    print!("{told}");
  }
  status
}

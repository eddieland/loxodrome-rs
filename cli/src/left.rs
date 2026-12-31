//! The files of a rule folder that an answer says nothing about.

use std::fs;
use std::path::Path;

use loxodrome_digest::module::single_section;
use loxodrome_host::Measures;
use serde_json::{Value, json};

use crate::folder::{files, join, rules_in, whole};
use crate::schemas::beside;

/// The id that a module says, or an empty one if it holds measurements. None
/// if nobody can tell.
pub fn module_id(file: &str) -> Option<String> {
  let bytes = fs::read(file).ok()?;
  if Measures::said_in(&bytes).1.is_empty() {
    declared(&bytes)
  } else {
    Some(String::new())
  }
}

/// The id of a compiled rule. The host has the words for a module without one.
pub fn declared(module: &[u8]) -> Option<String> {
  let section = single_section(module, "rule").ok().flatten()?;
  let said: Value = serde_json::from_slice(section).ok()?;
  said["rule"]["id"].as_str().map(str::to_owned)
}

/// Begin with every file and take off only what was looked at for this very
/// question.
///
/// `loaded` has a file from elsewhere or one that the caller read, with its id.
/// Modules are read here as well, and nobody can load a source without Python
/// or a compiler. A file comes off if it holds measurements, if its rule is one
/// of those `answered`, or if it is not the one that was `asked` for. Whatever
/// is still there has to be named beside the answer, with any options.
pub fn left_out(
  folder: &str,
  loaded: &[(String, String)],
  answered: &[String],
  asked: Option<&str>,
) -> Result<Option<Value>, String> {
  let (mut all, sources) = rules_in(&join(folder, "rules"))?;
  all.extend(sources);
  if all.is_empty() {
    // Without rules/ it is what lox compile --out wrote.
    all = files(folder, "wasm")?;
  }
  all.sort();
  let known: Vec<_> = loaded.iter().map(|(file, id)| (whole(file), id)).collect();
  let ids: Vec<_> = all
    .iter()
    .map(|file| {
      let path = whole(file);
      let id = known.iter().find(|(other, _)| *other == path);
      id.map(|(_, id)| (*id).clone())
        .or_else(|| file.ends_with(".wasm").then(|| module_id(file)).flatten())
    })
    .collect();
  let id = |file: &str| all.iter().position(|one| one == file).and_then(|at| ids[at].as_deref());
  let is_off = |id: &str| id.is_empty() || answered.iter().any(|one| one == id) || asked.is_some_and(|one| one != id);
  let left: Vec<_> = all
    .iter()
    .filter(|file| {
      // Its module stands for a source in Rust or TypeScript. Measurements
      // say nothing about the source beside them.
      let is_foreign = Path::new(file)
        .extension()
        .is_some_and(|end| end == "rs" || end == "ts");
      let id = match id(file) {
        None if is_foreign => id(&beside(file, "wasm")).filter(|id| !id.is_empty()),
        id => id,
      };
      !id.is_some_and(is_off)
    })
    .map(String::as_str)
    .collect();
  if left.is_empty() {
    return Ok(None);
  }
  let (it, one) = if left.len() == 1 { ("it", "it") } else { ("them", "one") };
  let mut why = format!("Left out: {}. This answer says nothing about {it}", left.join(", "));
  why += &asked.map_or(".".into(), |_| format!(", and {one} may be a rule with this id."));
  if left.iter().any(|file| file.ends_with(".rs") || file.ends_with(".ts")) {
    why += " Compile Rust or TypeScript with make in a checkout.";
  }
  Ok(Some(json!({"files":left,"why":why})))
}

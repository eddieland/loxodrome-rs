//! The one list of rules and modules in a folder, and what becomes of each
//! file on it.

use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::{fs, io};

use loxodrome_digest::module::single_section;
use loxodrome_host::Measures;
use rule_compiler::command::rule_id;
use serde_json::{Value, json};

use crate::folder::{join, whole};
use crate::outcome::Failure;
use crate::schemas::beside;

/// Extensions of rules that someone has to compile first.
const SOURCES: [&str; 3] = ["py", "rs", "ts"];

/// Every source and compiled module of `rules/`, listed once for a whole
/// command. A link to nothing and a folder with such a name are on the list, so
/// whoever takes one has to say what is wrong with it.
pub struct Files {
  pub modules: Vec<String>,
  pub sources: Vec<String>,
  /// Without `rules/` the modules that `lox compile --out` wrote.
  pub all: Vec<String>,
}

impl Files {
  /// Both kinds are in the order in which `lox` builds and judges them: by
  /// name without the ending, so that `gate` comes before `gate-low`.
  pub fn of(folder: &str) -> Result<Self, Failure> {
    let rules = join(folder, "rules");
    let stem = |file: &String| Path::new(file).with_extension("");
    let mut modules = listed(&rules, "wasm")?;
    modules.sort_by_key(stem);
    let mut sources = Vec::new();
    for ending in SOURCES {
      sources.extend(listed(&rules, ending)?);
    }
    let package = join(&rules, "__init__.py");
    sources.retain(|file| *file != package);
    sources.sort_by_key(stem);
    let mut all = [&modules[..], &sources].concat();
    if all.is_empty() {
      all = listed(folder, "wasm")?;
    }
    all.sort();
    Ok(Self { modules, sources, all })
  }

  /// The files that nobody can read, in a sentence.
  pub fn unread(&self) -> Option<String> {
    let dead = self.all.iter().filter(|file| read(file).is_none());
    let dead: Vec<_> = dead.map(String::as_str).collect();
    let it = if dead.len() == 1 { "it" } else { "them" };
    (!dead.is_empty()).then(|| format!("Cannot read {}. Correct or remove {it}", dead.join(", ")))
  }

  /// Say beside an answer what `unseen` names.
  pub fn left_out(&self, judged: &[(String, String)], asked: Option<&str>, chosen: bool) -> Option<Value> {
    let left = self.unseen(judged, asked, chosen);
    if left.is_empty() {
      return None;
    }
    let (it, one) = if left.len() == 1 { ("it", "it") } else { ("them", "one") };
    let mut why = format!("Left out: {}. This answer says nothing about {it}", named(&left));
    why += &asked.map_or(".".into(), |_| format!(", and {one} may be a rule with this id."));
    if left.iter().any(|(_, why)| why == "not compiled") {
      why += " Compile Rust or TypeScript with make in a checkout.";
    }
    let files: Vec<_> = left.iter().map(|(file, _)| file).collect();
    Some(json!({"files":files,"why":why}))
  }

  /// Say which sources in Python have an id that nobody can read beside a
  /// module that was judged. `unseen` takes them for one rule. But the module
  /// can be an old one of a rule with a new name. Nobody reads an id in Rust or
  /// TypeScript, where the module always says it.
  pub fn unread_ids(&self, judged: &[(String, String)]) -> Option<Value> {
    let answers: HashMap<PathBuf, &str> = judged.iter().map(|(file, id)| (place(file), id.as_str())).collect();
    let is_unread = |file: &&String| {
      let module = answers.get(&place(&beside(file, "wasm")));
      file.ends_with(".py")
        && !answers.contains_key(&place(file))
        && module.is_some_and(|id| !id.is_empty())
        && read(file).is_some()
        && rule_id(file).is_none()
    };
    let found: Vec<_> = self.all.iter().filter(is_unread).map(String::as_str).collect();
    let why = format!(
      "Cannot read the id in {}. This answer is from the module of the same name, \
       which could be an old build of another rule.",
      found.join(", ")
    );
    (!found.is_empty()).then(|| json!({"files":found,"why":why}))
  }

  /// Every file with a reason that is not one of these:
  ///
  /// - one of those `judged`, by its path and whatever id another file has,
  /// - the source or the compiled form of one that was judged. That is every
  ///   file with the same name, unless an id that can be read says that it is
  ///   another rule,
  /// - no rule but measurements, or
  /// - known to be another rule than the one that was `asked` for. If the
  ///   person has `chosen` a file for that id, the others with this id were not
  ///   wanted.
  ///
  /// What nobody can read is always named. Nobody loads a source without Python
  /// or a compiler.
  pub fn unseen(&self, judged: &[(String, String)], asked: Option<&str>, chosen: bool) -> Vec<(&String, String)> {
    let answers: HashMap<PathBuf, &str> = judged.iter().map(|(file, id)| (place(file), id.as_str())).collect();
    let answer = |file: &str| answers.get(&place(file)).copied();
    let id = |file: &String| {
      let read = || file.ends_with(".wasm").then(|| module_id(file)).flatten();
      answer(file).map(str::to_owned).or_else(read)
    };
    let ids: HashMap<_, _> = self.all.iter().map(|file| (file.clone(), id(file))).collect();
    let mut left = Vec::new();
    for file in self.all.iter().filter(|file| answer(file).is_none()) {
      if read(file).is_none() {
        left.push((file, "cannot be read".to_owned()));
        continue;
      }
      let forms = ["py", "rs", "ts", "wasm"].map(|ending| beside(file, ending));
      let own = forms.iter().find_map(|form| answer(form));
      let ending = Path::new(file).extension().unwrap_or_default().to_string_lossy();
      let mut id = ids[file].clone();
      if id.is_none() && matches!(&*ending, "rs" | "ts") {
        // Another form speaks for one that nobody built.
        let mut speaking = forms.iter().filter_map(|form| ids.get(form)?.clone());
        id = speaking.find(|id| !id.is_empty());
      } else if id.is_none() && asked.is_none() {
        let own = own.filter(|id| !id.is_empty()).map(str::to_owned);
        let read = || (ending == "py").then(|| rule_id(file)).flatten();
        id = own.map(|own| read().unwrap_or(own));
      }
      let is_other = |id: &str| asked.is_some_and(|asked| id != asked || chosen);
      match id {
        Some(id) if id.is_empty() || Some(&*id) == own || is_other(&id) => {}
        Some(id) => left.push((file, id)),
        None => {
          let why = match &*ending {
            "py" => "not loaded",
            "wasm" => "no id",
            _ => "not compiled",
          };
          left.push((file, why.to_owned()));
        }
      }
    }
    left
  }
}

pub fn named(left: &[(&String, String)]) -> String {
  let said: Vec<_> = left.iter().map(|(file, why)| format!("{file} ({why})")).collect();
  said.join(", ")
}

fn read(file: &str) -> Option<Vec<u8>> {
  // Never wait for a pipe.
  Path::new(file).is_file().then(|| fs::read(file).ok())?
}

/// Where a file lies, without following the file itself. Two links to one
/// target are two entries.
fn place(file: &str) -> PathBuf {
  let file = Path::new(file);
  let folder = file
    .parent()
    .map(|folder| whole(&folder.display().to_string()))
    .unwrap_or_default();
  folder.join(file.file_name().unwrap_or_default())
}

/// The id that a module says, or an empty one if it holds measurements. None
/// if nobody can tell.
pub fn module_id(file: &str) -> Option<String> {
  let bytes = read(file)?;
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

/// Everything in a folder with this ending, in the order of the names. All
/// of `lox-rs` lists a folder here, whether for maps, rules or measurements.
///
/// A folder that is not there is empty. One that cannot be read is an error,
/// because an answer could otherwise look complete.
pub fn listed(folder: &str, ending: &str) -> Result<Vec<String>, Failure> {
  let refused = |error: &io::Error| Failure::file(error, folder);
  let entries = match fs::read_dir(folder) {
    Ok(entries) => entries,
    Err(error) if error.kind() == io::ErrorKind::NotFound && !Path::new(folder).is_symlink() => return Ok(Vec::new()),
    Err(error) => return Err(refused(&error)),
  };
  let ending = format!(".{ending}");
  let mut all = Vec::new();
  for entry in entries {
    let name = entry.map_err(|error| refused(&error))?.file_name();
    if !name.as_encoded_bytes().ends_with(ending.as_bytes()) {
      continue;
    }
    let Some(name) = name.to_str() else {
      return Err(format!("{folder}: {} is not UTF-8", name.display()).into());
    };
    all.push(join(folder, name));
  }
  all.sort();
  Ok(all)
}

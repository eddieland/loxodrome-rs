//! Find compiled rules, their schema and a map. Sources are never skipped.

use std::collections::BTreeMap;
use std::ffi::OsString;
use std::fs;
use std::path::{Component, Path, PathBuf};

use loxodrome_host::Measures;
use serde_json::{Value, json};

use crate::Failure;
use crate::left::module_id;
use crate::schemas::beside;

/// Extensions of rules that someone has to compile first.
const SOURCES: [&str; 3] = ["py", "rs", "ts"];

pub struct Folder {
  /// Relative to the working directory if it lies inside.
  pub path: String,
  /// The layout as JSON, and the file that it came from.
  pub layout: String,
  pub schema: String,
  /// Rules in the order of their names, then measurements.
  pub modules: Vec<String>,
  /// How many of the modules are rules.
  count: usize,
  /// Rust and TypeScript rules, whether or not a module lies beside them.
  sources: Vec<String>,
  /// Modules in `rules/` that nobody can read, such as a link to nothing.
  unread: Vec<String>,
}

impl Folder {
  /// A folder to judge: at least one compiled rule, and no source that could
  /// be newer than its module.
  pub fn open(given: &str) -> Result<Self, Failure> {
    Self::compiled(given, |_| true)
  }

  /// A folder to report on. As in lox, a module stands for the Rust or
  /// TypeScript source beside it.
  pub fn with_sources(given: &str) -> Result<Self, Failure> {
    Self::compiled(given, |file| {
      file.ends_with(".py") || !Path::new(&beside(file, "wasm")).is_file()
    })
  }

  fn compiled(given: &str, refused: impl Fn(&str) -> bool) -> Result<Self, Failure> {
    let folder = Self::read(given, refused)?;
    if let Some(file) = folder.unread.first() {
      let error = fs::read(file).err().map_or_else(String::new, |error| error.to_string());
      return Err(format!("{file}: {error}").into());
    }
    // Nothing judged would look like a map without findings.
    if folder.count == 0 {
      let place = if folder.schema.ends_with(".toml") {
        join(&folder.path, "rules")
      } else {
        folder.path
      };
      return Err(format!("{place} has no compiled rules. Run lox compile FOLDER --out DIR").into());
    }
    Ok(folder)
  }

  /// A folder to explain. As in lox, a module stands for the Rust or
  /// TypeScript source beside it. `chosen` has its rule from elsewhere.
  pub fn inspect(given: &str, chosen: bool) -> Result<Self, Failure> {
    Self::read(given, |source| !chosen && source.ends_with(".py"))
  }

  fn read(given: &str, refused: impl Fn(&str) -> bool) -> Result<Self, Failure> {
    let path = relative(given);
    let at = |name: &str| join(&path, name);
    let (toml, json) = (at("schema.toml"), at("schema.json"));
    let from_toml = Path::new(&toml).is_file();
    if !from_toml && !Path::new(&json).is_file() {
      return Err(format!("{path} has no schema.toml").into());
    }
    let rules = at("rules");
    let (inside, sources) = rules_in(&rules)?;
    if let Some(source) = sources.iter().find(|file| refused(file)) {
      return Err(Failure::source(source, &path));
    }
    let (mut modules, mut unread) = (Vec::new(), Vec::new());
    let mut measures = files(&at("measures"), "wasm")?;
    let found = if from_toml { inside } else { flat(&path, &inside)? };
    for file in found {
      let bytes = fs::read(&file).unwrap_or_else(|_| {
        unread.push(file.clone());
        Vec::new()
      });
      if Measures::are_in(&bytes) {
        &mut measures
      } else {
        &mut modules
      }
      .push(file);
    }
    let count = modules.len();
    modules.append(&mut measures);
    let (schema, layout) = if from_toml {
      let layout = loxodrome_schema::open(&toml)?.json();
      (toml, layout)
    } else {
      let layout = fs::read_to_string(&json).map_err(|error| format!("{json}: {error}"))?;
      (json, layout)
    };
    Ok(Self {
      path,
      layout,
      schema,
      modules,
      count,
      sources,
      unread,
    })
  }

  pub fn rules(&self) -> &[String] {
    &self.modules[..self.count]
  }

  /// The rules that `lox judge` takes: of a folder with sources only their
  /// modules. Any other is left over, as from a rule with a new name.
  pub fn judged(&self) -> Vec<&String> {
    let has_source = |file: &String| self.sources.iter().any(|source| beside(source, "wasm") == *file);
    let all = self.rules().iter();
    all.filter(|file| self.sources.is_empty() || has_source(file)).collect()
  }

  /// Neither a source nor a module.
  pub fn is_empty(&self) -> bool {
    self.sources.is_empty() && self.rules().is_empty()
  }

  /// The compiled rules that have this id, in the order of the files.
  pub fn called(&self, id: &str) -> Vec<&String> {
    let mut found = Vec::new();
    for file in self.judged() {
      if module_id(file).as_deref() == Some(id) {
        found.push(file);
      }
    }
    found.sort();
    found
  }

  /// Those of `measures/`, or of a flat folder. As in `lox`, one that lies
  /// beside the sources in `rules/` does not count for a single rule.
  pub fn measures(&self) -> impl Iterator<Item = &String> {
    let inside = join(&self.path, "rules/");
    let is_flat = self.schema.ends_with(".json");
    let all = self.modules[self.count..].iter();
    all.filter(move |file| is_flat || !file.starts_with(&inside))
  }

  /// The ids of all rules here.
  pub fn ids(&self) -> Vec<String> {
    self.rules().iter().filter_map(|file| module_id(file)).collect()
  }

  /// Old modules of a rule that judge takes.
  fn old(&self) -> Vec<&String> {
    let taken = self.judged();
    let ids: Vec<_> = taken.iter().map(|file| module_id(file)).collect();
    let is_old = |file: &&String| !taken.contains(file) && module_id(file).is_some_and(|id| ids.contains(&Some(id)));
    self.rules().iter().filter(is_old).collect()
  }

  /// Rules that share an id, as entries for `stopped`. None of them can be
  /// judged, on trial or not, because a key would not say which one it means.
  pub fn twins(&self) -> Result<Vec<Value>, String> {
    let mut named: BTreeMap<String, Vec<&str>> = BTreeMap::new();
    // The words name them in the order of the files, as in lox.
    let old = self.old();
    let mut files: Vec<_> = self.rules().iter().filter(|file| !old.contains(file)).collect();
    files.sort();
    for file in files {
      if let Some(id) = module_id(file) {
        named.entry(id).or_default().push(file);
      }
    }
    let mut twins = Vec::new();
    for (id, files) in named.iter().filter(|(_, files)| files.len() > 1) {
      let what = if files.len() == 2 {
        "two rules are called"
      } else {
        "duplicate id"
      };
      let why = format!("{what} {id}: {}", files.join(", "));
      twins.extend(files.iter().map(|file| (*file, id, why.clone())));
    }
    twins.sort_unstable();
    let entry = |(file, id, why)| json!({"file": file, "rule": id, "why": why});
    Ok(twins.into_iter().map(entry).collect())
  }

  /// As [`Self::twins`], and say so as `lox` does.
  pub fn set_aside(&self) -> Result<Vec<Value>, String> {
    let twins = self.twins()?;
    for entry in &twins {
      let word = |name: &str| entry[name].as_str().unwrap_or_default();
      eprintln!("{}: set aside: {}", word("file"), word("why"));
    }
    Ok(twins)
  }

  /// The modules without those that were set aside and without old ones.
  pub fn left(&self, aside: &[Value]) -> impl Iterator<Item = &String> {
    let is_aside = |file: &String| aside.iter().any(|entry| entry["file"] == **file);
    let old = self.old();
    self
      .modules
      .iter()
      .filter(move |file| !is_aside(file) && !old.contains(file))
  }

  /// Refuse to write over anything that the command reads.
  pub fn separate(&self, file: &str, given: &[Option<&String>], what: &str) -> Result<(), String> {
    let target = whole(file);
    // These count even before they exist: the file would become an input.
    let settings = ["schema.toml", "budgets.toml"].map(|name| join(&self.path, name));
    let beside = self.modules.iter().map(|name| beside(name, "toml"));
    let inputs = self.modules.iter().cloned().chain(beside).chain(settings);
    let given = given.iter().copied().flatten().chain([&self.schema]).cloned();
    if inputs.chain(given).any(|name| whole(&name) == target) {
      return Err(format!("Choose a separate output file for the {what}."));
    }
    Ok(())
  }

  /// The map that was asked for, or the first one of the folder.
  pub fn map(&self, given: Option<&str>) -> Result<String, String> {
    if let Some(given) = given {
      let given = crate::spelling::path(given);
      return if Path::new(&given).is_file() {
        Ok(given)
      } else {
        Err(format!("there is no map {given}"))
      };
    }
    let data = join(&self.path, "data");
    let mut maps = files(&data, "json")?;
    let here = Path::new(&self.path);
    if let (Some(above), Some(name)) = (here.parent(), here.file_name()) {
      let other = above.join("data").join(name);
      let other = format!("{}.json", other.display());
      maps.extend(Path::new(&other).is_file().then_some(other));
    }
    let none = || format!("there is no map. Add --map FILE, or put one into {data}");
    maps.into_iter().next().ok_or_else(none)
  }
}

pub fn join(folder: &str, name: &str) -> String {
  if folder == "." {
    name.to_owned()
  } else {
    format!("{}/{name}", folder.trim_end_matches('/'))
  }
}

/// A file by its full path, to tell whether two names mean the same one.
/// Follows links and `..` even to a file that does not exist yet.
pub fn whole(name: &str) -> PathBuf {
  let parts = |path: &Path| -> Vec<OsString> {
    let parts = path.components().map(|part| part.as_os_str().to_owned());
    parts.collect::<Vec<_>>().into_iter().rev().collect()
  };
  let here = std::env::current_dir().unwrap_or_default();
  let mut path = here.canonicalize().unwrap_or(here);
  // As many links as Linux follows. A loop stays as it is.
  let mut links = 40;
  let mut ahead = parts(Path::new(name));
  while let Some(part) = ahead.pop() {
    let next = path.join(&part);
    match Path::new(&part).components().next() {
      Some(Component::ParentDir) => {
        path.pop();
      }
      Some(Component::CurDir) => {}
      _ => match fs::read_link(&next) {
        Ok(target) if links > 0 => {
          links -= 1;
          ahead.extend(parts(&target));
        }
        _ => path = next,
      },
    }
  }
  path
}

fn relative(given: &str) -> String {
  let inside = || {
    let here = std::env::current_dir().ok()?.canonicalize().ok()?;
    let path = PathBuf::from(given).canonicalize().ok()?;
    Some(path.strip_prefix(here).ok()?.to_str()?.to_owned())
  };
  crate::spelling::path(&inside().unwrap_or_else(|| given.to_owned()))
}

/// Everything in a folder with this ending, in the order of the names. All
/// of `lox-rs` lists a folder here, whether for maps, rules or measurements.
///
/// A link to nothing counts, and so does a folder with such a name. Whoever
/// reads it then says what is wrong. Without it the rest would be judged alone
/// and could look like a pass.
pub fn files(folder: &str, ending: &str) -> Result<Vec<String>, String> {
  let entries = match fs::read_dir(folder) {
    Ok(entries) => entries,
    Err(_) if !Path::new(folder).is_dir() => return Ok(Vec::new()),
    Err(error) => return Err(format!("{folder}: {error}")),
  };
  let ending = format!(".{ending}");
  let mut all = Vec::new();
  for entry in entries {
    let name = entry.map_err(|error| format!("{folder}: {error}"))?.file_name();
    if !name.as_encoded_bytes().ends_with(ending.as_bytes()) {
      continue;
    }
    let Some(name) = name.to_str() else {
      return Err(format!("{folder}: {} is not UTF-8", name.display()));
    };
    all.push(join(folder, name));
  }
  all.sort();
  Ok(all)
}

/// The modules and the sources of a folder with rules, in the order in which
/// `lox` builds and judges them: by name without the ending, so that `gate`
/// comes before `gate-low`.
pub fn rules_in(rules: &str) -> Result<(Vec<String>, Vec<String>), String> {
  let stem = |file: &String| Path::new(file).with_extension("");
  let mut modules = files(rules, "wasm")?;
  modules.sort_by_key(stem);
  let mut sources = Vec::new();
  for ending in SOURCES {
    sources.extend(files(rules, ending)?);
  }
  let package = join(rules, "__init__.py");
  sources.retain(|file| *file != package);
  sources.sort_by_key(stem);
  Ok((modules, sources))
}

/// Whether a folder has compiled rules and no source of one.
pub fn is_compiled(folder: &str) -> bool {
  let flat = || files(folder, "wasm").is_ok_and(|modules| !modules.is_empty());
  rules_in(&join(folder, "rules")).is_ok_and(|(modules, sources)| sources.is_empty() && (!modules.is_empty() || flat()))
}

/// The modules that `lox compile --out` wrote beside `schema.json`.
fn flat(folder: &str, inside: &[String]) -> Result<Vec<String>, String> {
  let mut modules = files(folder, "wasm")?;
  if !modules.is_empty() && !inside.is_empty() {
    return Err(format!(
      "{folder} has compiled rules in rules/ and beside schema.json. Keep them in one place"
    ));
  }
  modules.extend_from_slice(inside);
  modules.sort_by_key(|file| Path::new(file).with_extension(""));
  Ok(modules)
}

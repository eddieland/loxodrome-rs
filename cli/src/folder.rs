//! Find compiled rules, their schema and a map. Sources are never skipped.

use std::fs;
use std::path::{Path, PathBuf};

use loxodrome_host::Measures;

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
  /// A Rust or TypeScript rule has no module beside it.
  pub has_sources: bool,
}

impl Folder {
  /// A folder to judge: at least one compiled rule, and no source that could
  /// be newer than its module.
  pub fn open(given: &str) -> Result<Self, String> {
    let folder = Self::read(given, |_| true)?;
    // Nothing judged would look like a map without findings.
    if folder.count == 0 {
      let place = if folder.schema.ends_with(".toml") {
        join(&folder.path, "rules")
      } else {
        folder.path
      };
      return Err(format!(
        "{place} has no compiled rules. Run lox compile FOLDER --out DIR"
      ));
    }
    Ok(folder)
  }

  /// A folder to look into. As in lox, a module stands for the Rust or
  /// TypeScript source beside it. `chosen` has its rule from elsewhere.
  pub fn inspect(given: &str, chosen: bool) -> Result<Self, String> {
    Self::read(given, |source| !chosen && source.ends_with(".py"))
  }

  fn read(given: &str, refused: impl Fn(&str) -> bool) -> Result<Self, String> {
    let path = relative(given);
    let at = |name: &str| join(&path, name);
    let (toml, json) = (at("schema.toml"), at("schema.json"));
    let from_toml = Path::new(&toml).is_file();
    if !from_toml && !Path::new(&json).is_file() {
      return Err(format!("{path} has no schema.toml"));
    }
    let rules = at("rules");
    let mut sources = files(&rules, &SOURCES)?;
    sources.retain(|file| !file.ends_with("__init__.py"));
    if let Some(source) = sources.iter().find(|file| refused(file)) {
      return Err(format!(
        "{source}: lox-rs judges compiled rules. Run lox judge, or compile them with lox compile {} --out DIR",
        crate::spelling::shell(&[&path])
      ));
    }
    let mut modules = Vec::new();
    let mut measures = files(&at("measures"), &["wasm"])?;
    for file in files(if from_toml { &rules } else { &path }, &["wasm"])? {
      let bytes = fs::read(&file).map_err(|error| format!("{file}: {error}"))?;
      if Measures::are_in(&bytes) {
        &mut measures
      } else {
        &mut modules
      }
      .push(file);
    }
    let count = modules.len();
    let compiled = |source: &str| modules.contains(&Path::new(source).with_extension("wasm").display().to_string());
    let has_sources = sources.iter().any(|source| !compiled(source));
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
      has_sources,
    })
  }

  pub fn rules(&self) -> &[String] {
    &self.modules[..self.count]
  }

  pub fn measures(&self) -> &[String] {
    &self.modules[self.count..]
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
    let mut maps = files(&data, &["json"])?;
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
pub fn whole(name: &str) -> PathBuf {
  let path = Path::new(name);
  let parent = || Some(path.parent()?.canonicalize().ok()?.join(path.file_name()?));
  let here = || Some(std::env::current_dir().ok()?.join(path));
  let beside = path.parent().is_none_or(|parent| parent.as_os_str().is_empty());
  let named = || if beside { here() } else { parent() };
  path
    .canonicalize()
    .ok()
    .or_else(named)
    .unwrap_or_else(|| path.to_owned())
}

fn relative(given: &str) -> String {
  let inside = || {
    let here = std::env::current_dir().ok()?.canonicalize().ok()?;
    let path = PathBuf::from(given).canonicalize().ok()?;
    Some(path.strip_prefix(here).ok()?.to_str()?.to_owned())
  };
  crate::spelling::path(&inside().unwrap_or_else(|| given.to_owned()))
}

/// Files with one of these endings, in the order of their names without it.
pub fn files(folder: &str, endings: &[&str]) -> Result<Vec<String>, String> {
  let entries = match fs::read_dir(folder) {
    Ok(entries) => entries,
    Err(_) if !Path::new(folder).is_dir() => return Ok(Vec::new()),
    Err(error) => return Err(format!("{folder}: {error}")),
  };
  let mut all = Vec::new();
  for entry in entries {
    let name = entry.map_err(|error| format!("{folder}: {error}"))?.file_name();
    let Some(name) = name.to_str() else {
      return Err(format!("{folder}: {} is not UTF-8", name.display()));
    };
    let file = join(folder, name);
    if let Some((stem, ending)) = name.rsplit_once('.')
      && endings.contains(&ending)
      && Path::new(&file).is_file()
    {
      all.push((stem.to_owned(), file));
    }
  }
  all.sort();
  Ok(all.into_iter().map(|(_, file)| file).collect())
}

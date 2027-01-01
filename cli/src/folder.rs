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
}

impl Folder {
  pub fn open(given: &str) -> Result<Self, String> {
    let path = relative(given);
    let at = |name: &str| join(&path, name);
    let (toml, json) = (at("schema.toml"), at("schema.json"));
    let from_toml = Path::new(&toml).is_file();
    if !from_toml && !Path::new(&json).is_file() {
      return Err(format!("{path} has no schema.toml"));
    }
    let rules = at("rules");
    if let Some(source) = files(&rules, &SOURCES)?
      .into_iter()
      .find(|file| !file.ends_with("__init__.py"))
    {
      return Err(format!(
        "{source}: lox-rs judges compiled rules. Run lox judge, or compile them with lox compile {} --out DIR",
        crate::spelling::shell(&[&path])
      ));
    }
    let beside = if from_toml { &rules } else { &path };
    let mut found = Vec::new();
    let mut measures = files(&at("measures"), &["wasm"])?;
    for file in files(beside, &["wasm"])? {
      let bytes = fs::read(&file).map_err(|error| format!("{file}: {error}"))?;
      if Measures::are_in(&bytes) {
        &mut measures
      } else {
        &mut found
      }
      .push(file);
    }
    // Nothing judged would look like a map without findings.
    if found.is_empty() {
      return Err(format!(
        "{beside} has no compiled rules. Run lox compile FOLDER --out DIR"
      ));
    }
    found.append(&mut measures);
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
      modules: found,
    })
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

fn relative(given: &str) -> String {
  let inside = || {
    let here = std::env::current_dir().ok()?.canonicalize().ok()?;
    let path = PathBuf::from(given).canonicalize().ok()?;
    Some(path.strip_prefix(here).ok()?.to_str()?.to_owned())
  };
  crate::spelling::path(&inside().unwrap_or_else(|| given.to_owned()))
}

/// Files with one of these endings, in the order of their names without it.
fn files(folder: &str, endings: &[&str]) -> Result<Vec<String>, String> {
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

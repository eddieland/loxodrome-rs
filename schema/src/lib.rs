//! What there is on a map: kinds, properties, units, links, choices, and what
//! may be unknown.
//!
//! A person writes it as a TOML file. [`Layout`] is the same as plain data, and
//! the only thing that everybody else reads: the engine, a page, and whoever
//! prints types for a language. Nothing here knows a kind by name.

mod budgets;
mod layout;
mod module;
mod numbers;
mod python;
mod rust;
mod tables;
mod typescript;

use std::fs;
use std::path::Path;

pub use budgets::{Budget, MOST, budgets, how_to_ask, read as read_budgets, times};
pub use layout::{Held, Kind, Layout, Measure, Property};
pub use module::{fill, fill_for_compiler, finish, finish_measures, finish_with_lines};

/// Read a schema, and what lies beside it: `words.py`, and `words.` with any
/// other ending, and in the folder `measures` built modules of measurements.
/// One of these that does not fit any more counts as not built: whoever needs
/// it says so.
///
/// # Errors
/// As [`read`], if a file cannot be read, and if two modules measure the same.
pub fn open(file: &str) -> Result<Layout, String> {
  let text = |path: &Path| fs::read_to_string(path).map_err(|error| format!("{}: {error}", path.display()));
  let mut layout = read(file, &text(Path::new(file))?)?;
  let folder = Path::new(file).parent().filter(|folder| !folder.as_os_str().is_empty());
  let folder = folder.unwrap_or(Path::new("."));
  let wrong = |path: &Path, error: std::io::Error| format!("{}: {error}", path.display());
  for entry in fs::read_dir(folder).map_err(|error| wrong(folder, error))? {
    let path = entry.map_err(|error| wrong(folder, error))?.path();
    let name = path.file_name().and_then(|name| name.to_str()).unwrap_or_default();
    if name.starts_with("words.") && path.is_file() {
      let bytes = fs::read(&path).map_err(|error| wrong(&path, error))?;
      layout.words.insert(name.to_owned(), loxodrome_digest::digest(bytes));
    }
  }
  layout.words.sort_keys();
  let folder = folder.join("measures");
  let mut built = Vec::new();
  if folder.is_dir() {
    for entry in fs::read_dir(&folder).map_err(|error| wrong(&folder, error))? {
      let path = entry.map_err(|error| wrong(&folder, error))?.path();
      if path.extension().is_some_and(|ending| ending == "wasm") {
        built.push(path);
      }
    }
  }
  built.sort();
  for path in built {
    let bytes = fs::read(&path).map_err(|error| wrong(&path, error))?;
    layout
      .take(&bytes)
      .map_err(|error| format!("{}: {error}", path.display()))?;
  }
  Ok(layout)
}

/// Print a schema: as `layout`, which is plain data, or for a language of
/// rules.
///
/// # Errors
/// As [`open`], and if there is no such form.
pub fn print(what: &str, file: &str) -> Result<String, String> {
  // A proposal needs no generated files, helpers or measurement modules.
  if what == "source" {
    let text = fs::read_to_string(file).map_err(|error| format!("{file}: {error}"))?;
    let (layout, lines) = source(file, &text)?;
    return Ok(serde_json::json!({"layout": layout.whole(), "lines": lines}).to_string());
  }
  let layout = open(file)?;
  match what {
    "layout" => Ok(layout.json()),
    "python" => Ok(python::print(&layout)),
    "rust" => Ok(rust::print(&layout)),
    "typescript" => Ok(typescript::print(&layout)),
    _ => Err(format!(
      "a schema is printed as layout, python, rust or typescript, and not as {what:?}"
    )),
  }
}

/// Read a schema from its text. `file` is only for messages.
///
/// # Errors
/// Says the file, the line, and what to write instead.
pub fn read(file: &str, text: &str) -> Result<Layout, String> {
  source(file, text).map(|(layout, _)| layout)
}

fn source(file: &str, text: &str) -> Result<(Layout, tables::Lines), String> {
  let (mut layout, lines) = tables::read(file, text)?;
  layout.settle();
  layout.check().map_err(|(name, error)| {
    // What a kind has from another one is written there.
    let kind = name.split('.').next().unwrap_or_default();
    let line = lines.get(&name).or_else(|| lines.get(kind)).copied().unwrap_or(1);
    format!("{file}:{line}: {error}")
  })?;
  if !layout.shared.is_empty() {
    loxodrome_engine::schema::Schema::read(&layout.json()).map_err(|e| format!("{file}: {e}"))?;
  }
  Ok((layout, lines))
}

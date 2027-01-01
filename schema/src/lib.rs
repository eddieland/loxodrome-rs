//! Read a park schema and print the layout shared by the hosts and rule
//! authors.
//!
//! Start with [`Layout`], [`Kind`], [`Property`] and [`Measure`]. This
//! crate checks declarations. Use `loxodrome-engine` to read actual rows
//! and `loxodrome-host` to judge them.
//!
//! ```
//! use loxodrome_schema::read;
//! # fn main() -> Result<(), String> {
//! let park = read(
//!   "park.toml",
//!   r#"
//! name = "park"
//! version = 1
//! crs = "OGC:CRS84"
//!
//! [kind.Gate]
//! about = "Entrance to the garden."
//!
//! [kind.Gate.steps]
//! about = "Steps on the approach."
//! holds = "whole number"
//! "#,
//! )?;
//! assert_eq!(park.kinds["gate"].properties["steps"].holds, "int");
//! assert!(park.json().contains(&park.digest()));
//! # Ok(())
//! # }
//! ```
//!
//! [`read`] needs only the TOML. [`open`] also looks for neighbouring
//! source and measurement files. Use [`print()`] to regenerate kinds.
//! [`Layout::json_schema`] describes a map file for a JSON Schema validator.
//! See [surveyed geometry](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md),
//! [changes to a schema](https://github.com/eddieland/loxodrome-rs/blob/main/docs/schema-change.md) and
//! [the build contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md).

#![deny(
  missing_docs,
  rustdoc::broken_intra_doc_links,
  rustdoc::private_intra_doc_links,
  rustdoc::invalid_codeblock_attributes
)]

mod angles;
mod budgets;
#[cfg(test)]
mod contract_tests;
mod json_schema;
mod layout;
mod module;
mod numbers;
mod python;
mod rows;
mod rust;
#[cfg(test)]
mod schema_tests;
mod source;
mod tables;
mod typescript;

use std::fs;
use std::path::Path;

pub use budgets::{Budget, MOST, budgets, how_to_ask, read as read_budgets, times};
pub use layout::{Held, Kind, Layout, Measure, Property};
use loxodrome_engine::schema::{Crs, Schema};
pub use module::{fill, fill_for_compiler, finish, finish_measures, finish_with_lines};
pub use rows::{ascii, refuse_flat};
pub use source::add_fuzz_targets;

/// Load the schema and digest neighbouring `words.*` files. Read
/// `measures/*.wasm` in path order. A missing directory is fine.
/// [`Layout::take`] records editions for matching declarations. Files
/// without a matching `measures` section contribute no editions.
///
/// A recorded [`Measure::edition`] identifies the bytes found here.
/// Discovery rejects incompatible format and core revisions. The engine
/// checks both again when it [opens the module](../loxodrome_engine/measures/fn.open_measures.html).
///
/// # Errors
/// As for [`read`]. Also reports file and directory errors, incompatible
/// revisions and two matching modules that export the same measurement.
pub fn open(file: &str) -> Result<Layout, String> {
  load(file, true)
}

fn load(file: &str, discover_measurements: bool) -> Result<Layout, String> {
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
  if !discover_measurements {
    return Ok(layout);
  }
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

/// Use `layout` for numbered JSON, or `python`, `rust` or `typescript`
/// for generated source. Rust kinds need the words but no compiled
/// measurements, so stale editions can be rebuilt. Python, TypeScript and
/// layout use [`open`]. `json-schema` reads only the TOML and prints
/// [`Layout::json_schema`]. `source` reads just this file and returns JSON with
/// `layout` and the source `lines` for review. `engine` returns the built-in
/// measurement declarations as a layout, ignoring the file. No file is written.
///
/// # Errors
/// Unknown format, unreadable input or invalid schema. Loading neighbours
/// can also fail as for [`open`].
pub fn print(what: &str, file: &str) -> Result<String, String> {
  if what == "engine" {
    return read("engine.toml", include_str!("engine.toml")).map(|layout| layout.json());
  }
  // Map input and proposals depend only on the declarations.
  if matches!(what, "source" | "json-schema") {
    let text = fs::read_to_string(file).map_err(|error| format!("{file}: {error}"))?;
    let (layout, lines) = source(file, &text)?;
    if what == "json-schema" {
      return Ok(format!("{:#}\n", layout.json_schema()?));
    }
    return Ok(serde_json::json!({"layout": layout.whole(), "lines": lines}).to_string());
  }
  let layout = load(file, what != "rust")?;
  match what {
    "layout" => Ok(layout.json()),
    "python" => Ok(python::print(&layout)),
    "python-0.1.0" => Ok(python::released(&layout)),
    "rust" => Ok(rust::print(&layout)),
    "typescript" => Ok(typescript::print(&layout)),
    _ => Err(format!(
      "a schema is printed as layout, json-schema, python, rust or typescript, and not as {what:?}"
    )),
  }
}

/// Check TOML in memory. The file name labels diagnostics only.
/// Inherited columns and units are resolved before returning. For
/// measurement editions and helper digests use [`open`] instead.
///
/// # Errors
/// Malformed TOML or an inconsistent declaration. Diagnostics identify
/// the file and, where available, its one-based line.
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
    // Shared numbers hold for any crs. The engine does not open a flat one yet.
    let mut numbers = layout.clone();
    numbers.crs = Crs::Wgs84;
    Schema::read(&numbers.json()).map_err(|e| format!("{file}: {e}"))?;
  }
  Ok((layout, lines))
}

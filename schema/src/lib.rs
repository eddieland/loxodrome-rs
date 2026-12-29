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
//! See [surveyed geometry](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md),
//! [changes to a schema](https://github.com/eddieland/loxodrome-rs/blob/main/docs/schema-change.md) and
//! [the build contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md).

#![deny(
  missing_docs,
  rustdoc::broken_intra_doc_links,
  rustdoc::private_intra_doc_links,
  rustdoc::invalid_codeblock_attributes
)]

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
/// measurements, so stale editions can be rebuilt. The other forms use
/// [`open`]. `source` reads just this file and returns JSON with `layout` and
/// the source `lines` for review. No file is written.
///
/// # Errors
/// Unknown format, unreadable input or invalid schema. Loading neighbours
/// can also fail as for [`open`].
pub fn print(what: &str, file: &str) -> Result<String, String> {
  // A proposal needs no generated files, helpers or measurement modules.
  if what == "source" {
    let text = fs::read_to_string(file).map_err(|error| format!("{file}: {error}"))?;
    let (layout, lines) = source(file, &text)?;
    return Ok(serde_json::json!({"layout": layout.whole(), "lines": lines}).to_string());
  }
  let layout = load(file, what != "rust")?;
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
  layout.check().map_err(|errors| {
    errors
      .into_iter()
      .map(|(name, error)| {
        // A missing key has no line of its own. Point to its table.
        let parent = name.rsplit_once('.').map_or(name.as_str(), |(table, _)| table);
        let line = lines.get(&name).or_else(|| lines.get(parent)).copied().unwrap_or(1);
        format!("{file}:{line}: {error}")
      })
      .collect::<Vec<_>>()
      .join("\n")
  })?;
  if !layout.shared.is_empty() {
    loxodrome_engine::schema::Schema::read(&layout.json()).map_err(|e| format!("{file}: {e}"))?;
  }
  Ok((layout, lines))
}

#[cfg(test)]
mod tests {
  use super::read;

  #[test]
  fn report_independent_fields_at_their_keys() {
    let text = include_str!("../../example/nightly/schema.toml")
      .replace("unit = \"mm\"", "unit = \"kg\"")
      .replace("link = \"Pit\"", "link = \"Pool\"");
    let error = read("nightly", &text).unwrap_err();
    assert_eq!(error.lines().count(), 3, "{error}");
    for (line, field) in [(15, "Pit.depth"), (28, "Chute.into"), (35, "Search.pit")] {
      assert!(error.contains(&format!("nightly:{line}: {field}")), "{error}");
    }
  }

  #[test]
  fn an_unknown_target_is_one_mistake_even_with_inheritance_and_a_reverse_link() {
    let text = include_str!("../../tests/park/schema.toml").replace("links = \"Post\"", "links = \"Pole\"");
    let error = read("park", &text).unwrap_err();
    assert_eq!(error.lines().count(), 1, "{error}");
    assert!(error.contains("Frame.posts links to \"pole\""), "{error}");
    assert!(error.contains("Post"), "{error}");
  }

  #[test]
  fn point_to_the_parent_without_suggesting_geometry() {
    let text = include_str!("../../tests/park/schema.toml").replace("is = \"Frame\"", "is = \"Net\"");
    let error = read("park", &text).unwrap_err();
    assert!(error.starts_with("park:50: Net cannot be its own parent"), "{error}");
  }

  #[test]
  fn a_bad_reverse_link_still_names_its_own_key() {
    let text = include_str!("../../tests/park/schema.toml").replace("reverse = \"posts\"", "reverse = \"poles\"");
    let error = read("park", &text).unwrap_err();
    assert!(error.contains("Post.carries turns Frame.poles around"), "{error}");
    assert!(error.contains("reverse"), "{error}");
  }
}

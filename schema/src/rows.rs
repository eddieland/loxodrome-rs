//! What follows from a layout for whoever supplies the rows: a page to read
//! and TypeScript types. `lox describe` and `lox types` print the same.

use std::collections::BTreeSet;
use std::fmt::Write;

use loxodrome_engine::schema::Crs;

use crate::layout::{Kind, Layout, Property};

/// For a command that reads a layout without the engine, which refuses a flat
/// one, and then speaks of positions or compares them.
///
/// ```
/// use loxodrome_engine::schema::Crs;
/// assert!(loxodrome_schema::refuse_flat("lawn", &Crs::Wgs84, "lox describe").is_ok());
/// ```
///
/// # Errors
/// The schema has a flat frame.
pub fn refuse_flat(schema: &str, crs: &Crs, command: &str) -> Result<(), String> {
  let Crs::Flat { flat, .. } = crs else {
    return Ok(());
  };
  Err(format!(
    "The schema {schema} uses the flat frame {flat:?}. {command} cannot say what its positions mean yet. \
     Use a schema with crs = \"OGC:CRS84\"."
  ))
}

impl Layout {
  /// A page in Markdown for people who use the schema.
  ///
  /// # Errors
  /// As [`refuse_flat`], in the name of the command.
  pub fn describe(&self, command: &str) -> Result<String, String> {
    refuse_flat(&self.name, &self.crs, command)?;
    let mut out = format!("# The schema {}, version {}\n\n", self.name, self.version);
    out += "Written by `lox describe`. Do not change it here.\n\n\
      Maps and edits require `\"crs\":\"OGC:CRS84\"`. Give longitude then latitude in nanodegrees.\n\n\
      For a window give `covers.shell` in those coordinates. Override individual tables with `covers.kinds`.\n\n";
    for (table, kind) in self.with_rows() {
      let place = match kind.shape.as_str() {
        "none" => "It has no place.".to_owned(),
        shape => format!("In the data it is a {shape}."),
      };
      let _ = write!(out, "## `{table}`\n\n{} {place}\n\n", line(&kind.about));
      if kind.properties.is_empty() {
        continue;
      }
      out += "| Property | Type | Unit | If it is empty | Meaning |\n|---|---|---|---|---|\n";
      for (name, one) in &kind.properties {
        let _ = writeln!(
          out,
          "| `{name}` | {} | {} | {} | {} |",
          words(one),
          one.unit.as_deref().filter(|_| has_unit(one)).unwrap_or_default(),
          empty(one),
          meaning(self, one)
        );
      }
      out.push('\n');
    }
    Ok(out.trim_end().to_owned() + "\n")
  }

  /// TypeScript types for the rows of a map or an edit.
  ///
  /// # Errors
  /// As [`refuse_flat`], in the name of `lox types`.
  pub fn row_types(&self) -> Result<String, String> {
    refuse_flat(&self.name, &self.crs, "lox types")?;
    let mut out = format!(
      "// Rows of the schema {}, version {}. Written by `lox types`.\n\n\
       /** Longitude and latitude in units of 10⁻⁹ degrees. */\nexport type Position = [number, number];\n\n",
      self.name, self.version
    );
    let mut units = Vec::new();
    for (table, kind) in self.with_rows() {
      let _ = write!(
        out,
        "/** {} */\nexport interface {} {{\n  id: string;\n",
        line(&kind.about),
        kind.class
      );
      let mut own = Vec::new();
      for (name, one) in &kind.properties {
        if one.geometry().is_none()
          && let Some(unit) = &one.unit
        {
          own.push(format!("{}: {}", ascii(name), ascii(unit)));
        }
        if one.reverse_of.is_some() {
          continue;
        }
        let unit = one.unit.as_deref().unwrap_or_default();
        let unit = match &one.datum {
          Some(datum) => format!(" Heights in {unit} above {datum}."),
          None if unit.is_empty() || !has_unit(one) => String::new(),
          None => format!(" In {unit}."),
        };
        let _ = write!(
          out,
          "  /** {}{unit} */\n  {name}{}: {};\n",
          meaning(self, one),
          if one.required { "" } else { "?" },
          held(one)
        );
      }
      out += "}\n\n";
      if !own.is_empty() {
        units.push(format!("{}: {{{}}}", ascii(table), own.join(", ")));
      }
    }
    let either = |all: Vec<String>| {
      if all.is_empty() {
        "never".to_owned()
      } else {
        all.join(" | ")
      }
    };
    let kinds = either(self.with_rows().map(|(table, _)| ascii(table)).collect());
    let incoming: BTreeSet<_> = self
      .with_rows()
      .flat_map(|(_, kind)| kind.properties.values())
      .filter_map(|one| Some(format!("{}.{}", self.declares(one)?, one.reverse_of.as_ref()?)))
      .collect();
    let links = either(incoming.iter().map(|one| ascii(one)).collect());
    let _ = write!(
      out,
      "/** Units of the numbers above. A map says them once. */\nexport const UNITS = {{{}}} as const;\n\n\
       export interface Rows {{\n  crs: \"OGC:CRS84\";\n  units?: Record<string, Record<string, string>>;\n  \
       covers?: {{\n    shell: Position[];\n    \
       kinds?: Partial<Record<{kinds}, {{ shell: Position[] }} | \"world\">>;\n    \
       incoming_m?: Partial<Record<{links}, number>>;\n  }} | null;\n  \
       /** Only an edit may use null to withdraw a table. */\n",
      units.join(", ")
    );
    for (table, kind) in self.with_rows() {
      let _ = writeln!(out, "  {table}?: {}[] | null;", kind.class);
    }
    Ok(out + "  /** Ids to remove. */\n  removed?: string[];\n}\n")
  }

  /// A kind that others extend has no rows of its own.
  fn with_rows(&self) -> impl Iterator<Item = (&String, &Kind)> {
    self
      .kinds
      .iter()
      .filter(|(table, _)| !self.kinds.values().any(|kind| kind.is.contains(table)))
  }

  /// The kind in whose declaration a reverse property finds its links.
  fn declares<'a>(&'a self, reverse: &'a Property) -> Option<&'a str> {
    let forward = reverse.reverse_of.as_ref()?;
    self
      .kinds
      .get(&reverse.holds)?
      .properties
      .get(forward)
      .map(|one| one.of.as_str())
  }
}

/// A line without a datum has no height, so its unit says nothing.
fn has_unit(one: &Property) -> bool {
  one.geometry().is_none() || one.datum.is_some()
}

fn meaning(layout: &Layout, one: &Property) -> String {
  let text = line(&one.about);
  match (&one.reverse_of, one.link.as_str()) {
    (Some(forward), _) => format!(
      "{text} Each source of `{}.{forward}` once, in ascending map ID byte order.",
      layout.declares(one).unwrap_or(&one.holds)
    ),
    (None, "several") => text + " Forward links in written order, including repeats.",
    _ => text,
  }
}

fn words(one: &Property) -> String {
  if one.geometry().is_some() {
    return match &one.datum {
      Some(datum) => format!("`{}` above {}", one.holds, line(datum)),
      None => format!("`{}`", one.holds),
    };
  }
  match (one.link.as_str(), &one.choices) {
    ("several", _) => format!("links to `{}`", one.holds),
    ("", Some(choices)) => {
      let choices: Vec<_> = choices.iter().map(|one| format!("`{one}`")).collect();
      choices.join(" or ")
    }
    ("", None) => match one.holds.as_str() {
      "str" => "text".to_owned(),
      "int" => "whole number".to_owned(),
      "float" => "number".to_owned(),
      "bool" => "yes or no".to_owned(),
      quantity => quantity.to_lowercase(),
    },
    _ => format!("a link to `{}`", one.holds),
  }
}

fn empty(one: &Property) -> &'static str {
  if one.required {
    "schema finding"
  } else if one.reverse_of.is_some() {
    "follows from the links; not in the data"
  } else if one.optional || one.geometry().is_some() || (one.link == "several" && one.minimum() == 0) {
    "it has none"
  } else {
    "not known, so no verdict"
  }
}

fn held(one: &Property) -> String {
  let plain = match (one.holds.as_str(), one.link.as_str(), &one.choices) {
    ("point", "", _) => "Position".to_owned(),
    ("line", "", _) => "Position[]".to_owned(),
    ("line_z", "", _) => "[number, number, number][]".to_owned(),
    ("line_maybe_z", "", _) => "[number, number, number | null][]".to_owned(),
    ("polygon", "", _) => "{ shell: Position[] }".to_owned(),
    (_, "several", _) if one.required => "[string, ...string[]]".to_owned(),
    (_, "several", _) => "string[]".to_owned(),
    (_, "one", _) | ("str", _, None) => "string".to_owned(),
    (_, _, Some(choices)) => choices.iter().map(|one| ascii(one)).collect::<Vec<_>>().join(" | "),
    ("bool", ..) => "boolean".to_owned(),
    _ => "number".to_owned(),
  };
  let none = one.optional || (one.geometry().is_some() && !one.required);
  plain + if none { " | null" } else { "" }
}

/// The first paragraph on one line.
fn line(text: &str) -> String {
  let first = text.trim_start().split("\n\n").next().unwrap_or_default();
  first.split_whitespace().collect::<Vec<_>>().join(" ")
}

/// A text in quotes as `json.dumps` of Python writes it.
///
/// ```
/// assert_eq!(loxodrome_schema::ascii("5 °"), r#""5 \u00b0""#);
/// ```
pub fn ascii(text: &str) -> String {
  let mut out = String::new();
  for letter in serde_json::json!(text).to_string().chars() {
    if letter.is_ascii() && letter != '\u{7f}' {
      out.push(letter);
    } else {
      for unit in letter.encode_utf16(&mut [0; 2]) {
        let _ = write!(out, "\\u{unit:04x}");
      }
    }
  }
  out
}

//! A schema as `find` and `schema-change` look at it: inherited columns by
//! table and by slot, and the rules that were built for it.

use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fs;
use std::path::Path;

use loxodrome_host::Measures;
use loxodrome_profile::expectations;
use serde_json::{Map, Value, json};

use crate::Failure;
use crate::explain::list;
use crate::files::{Files, listed};
use crate::folder::join;
use crate::spelling::{Dump, read_file, truthy};

/// Column types that hold a drawing.
pub const GEOMETRY: [&str; 5] = ["point", "line", "line_maybe_z", "line_z", "polygon"];

pub fn text(value: &Value) -> &str {
  value.as_str().unwrap_or_default()
}

pub fn is_drawing(column: &Value) -> bool {
  GEOMETRY.contains(&text(&column["type"]))
}

pub struct Schema {
  pub folder: String,
  pub file: String,
  /// Only a source has lines.
  pub lines: Map<String, Value>,
  pub layout: Value,
  /// Names in the order of the schema.
  pub names: Vec<String>,
  pub kinds: BTreeMap<String, Value>,
  pub tables: BTreeSet<String>,
  /// Columns with their `owner`, by number.
  pub slots: BTreeMap<u64, Value>,
  pub fields: BTreeMap<String, Map<String, Value>>,
}

impl Schema {
  /// The source of a schema, or the file itself.
  pub fn open(given: &str) -> Result<Self, String> {
    let file = if Path::new(given).is_dir() {
      join(given, "schema.toml")
    } else {
      given.to_owned()
    };
    let source = loxodrome_schema::print("source", &file)?;
    let mut source: Value = serde_json::from_str(&source).map_err(|error| error.to_string())?;
    let lines = source["lines"].as_object().cloned().unwrap_or_default();
    Ok(Self::of(given, file, source["layout"].take(), lines))
  }

  /// The layout that compile wrote.
  pub fn compiled(folder: &str) -> Result<Self, Failure> {
    let file = join(folder, "schema.json");
    let text = read_file(&file)?;
    let wrong = |error: String| format!("{folder}/schema.json: invalid compiled schema ({error})");
    let layout: Value = serde_json::from_str(&text).map_err(|error| wrong(error.to_string()))?;
    if !layout["kinds"].is_array() {
      return Err(wrong("no kinds".into()).into());
    }
    Ok(Self::of(folder, file, layout, Map::new()))
  }

  fn of(folder: &str, file: String, layout: Value, lines: Map<String, Value>) -> Self {
    let mut schema = Self {
      folder: folder.to_owned(),
      file,
      lines,
      names: Vec::new(),
      kinds: BTreeMap::new(),
      tables: BTreeSet::new(),
      slots: BTreeMap::new(),
      fields: BTreeMap::new(),
      layout,
    };
    for kind in list(&schema.layout, "kinds") {
      let name = text(&kind["name"]).to_owned();
      if !kind["number"].is_null() {
        schema.tables.insert(name.clone());
      }
      let parent = list(kind, "is").first().map(text);
      let mut fields = parent
        .and_then(|parent| schema.fields.get(parent))
        .cloned()
        .unwrap_or_default();
      for column in list(kind, "properties") {
        let mut column = column.clone();
        column["owner"] = name.as_str().into();
        if let Some(number) = column["number"].as_u64() {
          schema.slots.insert(number, column.clone());
        }
        fields.insert(text(&column["name"]).to_owned(), column);
      }
      schema.fields.insert(name.clone(), fields);
      schema.kinds.insert(name.clone(), kind.clone());
      schema.names.push(name);
    }
    schema
  }

  /// The name of a kind in a rule.
  pub fn class<'a>(&'a self, kind: &'a str) -> &'a str {
    self.kinds.get(kind).map_or(kind, |kind| text(&kind["class"]))
  }

  /// A column, or null.
  pub fn column(&self, kind: &str, name: &str) -> &Value {
    let fields = self.fields.get(kind);
    fields.and_then(|fields| fields.get(name)).unwrap_or(&Value::Null)
  }

  pub fn line(&self, key: &str) -> Option<&Value> {
    self.lines.get(key)
  }

  /// Concrete tables included in a kind.
  pub fn below(&self, kind: &str) -> BTreeSet<&str> {
    let tables = self.tables.iter().map(String::as_str);
    tables
      .filter(|table| *table == kind || list(&self.kinds[*table], "is").iter().any(|one| one == kind))
      .collect()
  }

  /// Whether some table belongs to both.
  pub fn overlap(&self, one: &str, other: &str) -> bool {
    !self.below(one).is_disjoint(&self.below(other))
  }

  /// The enclosing place that a setting can follow.
  pub fn parent(&self, kind: &str) -> Option<&str> {
    let mut fields = self.fields.get(kind)?.iter();
    let up = |column: &Value| column["link"] == "one" && self.below(text(&column["type"])).contains(kind);
    fields.find(|(_, column)| up(column)).map(|(name, _)| name.as_str())
  }

  /// The judged kind and, for each link, the one at the other end.
  pub fn ends(&self, rule: &Value) -> Vec<String> {
    let subject = text(&rule["kind"]);
    let link = rule["link"].as_str().filter(|link| !link.is_empty());
    let other = link.map(|link| text(&self.column(subject, link)["type"]).to_owned());
    std::iter::once(subject.to_owned()).chain(other).collect()
  }

  /// The most general kinds covered by a set of concrete search targets.
  pub fn searched(&self, numbers: &Value) -> BTreeSet<String> {
    let numbers = numbers.as_array().map_or(&[][..], Vec::as_slice);
    let tables = self.tables.iter().map(String::as_str);
    let tables: BTreeSet<_> = tables
      .filter(|table| numbers.contains(&self.kinds[*table]["number"]))
      .collect();
    let covered: BTreeSet<_> = self
      .names
      .iter()
      .filter(|kind| self.below(kind).is_subset(&tables))
      .collect();
    let most = |kind: &&&String| {
      let above = list(&self.kinds[kind.as_str()], "is").iter().map(text);
      !above.into_iter().any(|above| covered.iter().any(|one| *one == above))
    };
    covered.iter().filter(most).map(|kind| (*kind).clone()).collect()
  }

  /// Kinds that a measurement accepts or can give back.
  pub fn measured(&self, name: &str) -> Vec<String> {
    let said = &self.layout["measures"][name];
    let scalar = |held: &Value| text(held.get("list").unwrap_or(held)).to_owned();
    let of_class = |class: String| self.names.iter().find(|kind| self.class(kind) == class).cloned();
    let result = scalar(&said["gives"]);
    let mut kinds: Vec<_> = list(said, "takes").iter().map(scalar).collect();
    kinds.push(result.clone());
    let mut kinds: Vec<_> = kinds.into_iter().filter_map(of_class).collect();
    // A result can be any thing of the declared shape. The shared compiler
    // imports the matching kind masks, but Rust has no imports.
    let shapes: &[&str] = match result.as_str() {
      "Thing" => {
        kinds.extend(self.names.iter().cloned());
        return kinds;
      }
      "Line" => &["line", "line_z", "line_maybe_z"],
      "Point" => &["point"],
      "Area" => &["polygon"],
      _ => return kinds,
    };
    let has = |kind: &&String| {
      let mut columns = self.fields[kind.as_str()].values();
      columns.any(|column| shapes.contains(&text(&column["type"])))
    };
    kinds.extend(self.names.iter().filter(has).cloned());
    kinds
  }
}

/// Columns of either end that can change a limit.
pub fn selectors(rule: &Value) -> BTreeSet<&str> {
  let tests = list(rule, "exceptions")
    .iter()
    .filter_map(|one| one["where"].as_object());
  tests.flat_map(|tests| tests.keys().map(String::as_str)).collect()
}

/// Whether a computed operand of one of these operations could refer to this
/// column.
pub fn possible(column: &Value, words: &[Value]) -> bool {
  let has = |all: &[&str]| words.iter().any(|word| all.contains(&text(word)));
  if truthy(&column["link"]) {
    has(&["incoming", "link_at", "link_count", "written", "links_to"])
  } else if is_drawing(column) {
    has(&["geometry_of", "drawing_state", "near", text(&column["type"])])
  } else if column["type"] == "str" {
    has(&["text_of"])
  } else {
    has(&["number_of"])
  }
}

/// Modules of a folder that hold rules, or the refusal of a source. Nobody can
/// tell a helper from a rule in a file that cannot be read.
pub fn rules(folder: &str, files: &Files) -> Result<Vec<String>, String> {
  if let Some(dead) = files.unread() {
    return Err(dead);
  }
  let modules = &files.modules;
  let mut sources = files.sources.clone();
  sources.retain(|file| !modules.contains(&beside(file, "wasm")));
  let is_rule = |file: &&String| file.ends_with(".py") || Path::new(&beside(file, "toml")).is_file();
  if let Some(source) = sources.iter().find(is_rule) {
    return Err(format!(
      "{source}: lox-rs reads compiled rules. Run lox, or compile them with lox compile {} --out DIR",
      crate::spelling::shell(&[folder])
    ));
  }
  if modules.is_empty() && !sources.is_empty() {
    return Err(format!(
      "{} has sources but no matching rule settings in @rule or .toml",
      join(folder, "rules")
    ));
  }
  Ok(modules.clone())
}

pub fn beside(file: &str, ending: &str) -> String {
  Path::new(file).with_extension(ending).display().to_string()
}

/// What the modules say and read. `lenient` fills in what a schema alone
/// cannot know about helper files and measurements. `extra` has measurements
/// from outside the folder `measures`.
pub fn sections(
  schema: &Schema,
  files: &[String],
  extra: &[Vec<u8>],
  lenient: bool,
) -> Result<Vec<(String, Value)>, Failure> {
  if files.is_empty() {
    return Ok(Vec::new());
  }
  let read = |file: &String| fs::read(file).map_err(|error| Failure::file(&error, file));
  let from_toml = schema.file.ends_with(".toml");
  let layout = if from_toml {
    loxodrome_schema::print("layout", &join(&schema.folder, "schema.toml"))
  } else {
    Ok(schema.layout.to_string())
  };
  let mut measures: Vec<Vec<u8>> = listed(&join(&schema.folder, "measures"), "wasm")?
    .iter()
    .map(read)
    .collect::<Result<_, _>>()?;
  measures.extend_from_slice(extra);
  let mut ids: HashMap<String, &String> = HashMap::new();
  let mut found = Vec::new();
  for file in files {
    let module = read(file)?;
    let one = || {
      let layout = layout.clone()?;
      let layout = if lenient && from_toml {
        filled(&layout, &module, &measures)?
      } else {
        layout
      };
      let section = expectations::read(&layout, &module, &measures)?;
      let section: Value = serde_json::from_str(&section).map_err(|error| error.to_string())?;
      if section["schema"] == schema.layout["digest"] {
        Ok(section)
      } else {
        Err("this rule belongs to another schema".to_owned())
      }
    };
    let section = one().map_err(|error| format!("{file}: {error}"))?;
    let id = text(&section["rule"]["id"]).to_owned();
    if let Some(other) = ids.get(&id) {
      return Err(format!("two rules are called {id}: {other}, {file}").into());
    }
    ids.insert(id, file);
    found.push((file.clone(), section));
  }
  Ok(found)
}

/// A schema alone has no record of absent helper files. Their code is already
/// in the rule. Keep every digest that the folder does supply.
fn filled(layout: &str, module: &[u8], measures: &[Vec<u8>]) -> Result<String, String> {
  let parse = |text: &str| serde_json::from_str::<Value>(text).map_err(|error| error.to_string());
  let mut layout = parse(layout)?;
  let said = parse(&loxodrome_host::says(module)?)?;
  for (file, digest) in said["words"].as_object().into_iter().flatten() {
    if layout["words"].get(file).is_none() {
      layout["words"][file] = digest.clone();
    }
  }
  // A flat build may have its measurement modules outside measures/.
  for bytes in measures {
    let (edition, names) = Measures::said_in(bytes);
    for name in names {
      if let Some(known) = layout["measures"].get_mut(&name)
        && !truthy(&known["edition"])
      {
        known["edition"] = json!(edition);
      }
    }
  }
  Ok(Dump::default().text(&layout))
}

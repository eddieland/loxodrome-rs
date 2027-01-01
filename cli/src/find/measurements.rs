//! What a Python rule can measure, before any rule does.

use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};

use loxodrome_schema::Kind;
use serde_json::{Value, json};

use super::words::{calls, terms};
use crate::explain::list;
use crate::schemas::{Schema, is_drawing, text};
use crate::spelling::truthy;

/// Signatures and synonyms from the Python library, written by
/// `cli/library.py`.
const LIBRARY: &str = include_str!("library.json");
const LIBRARY_NAME: &str = "loxodrome.rules";
const OWN: &str = "measures/";
const GENERATED: &str = "kinds.py";
const TEXT: [(&str, &str, &str); 3] = [
  (
    "text_contains",
    "part in text",
    "Look for an exact substring anywhere in the text.",
  ),
  (
    "text_starts_with",
    "text.startswith(part)",
    "Test for an exact prefix at the start of the text.",
  ),
  (
    "text_ends_with",
    "text.endswith(part)",
    "Test for an exact suffix at the end of the text.",
  ),
];

/// A rule by the spelling of each call that it makes.
pub type Examples = HashMap<String, String>;
/// Classes of the schema by what they have.
type Groups = BTreeMap<String, BTreeSet<String>>;
type Words = BTreeSet<String>;

/// One Python spelling, with an example from the searched build if known.
#[derive(Clone)]
pub struct Measurement {
  pub name: String,
  pub signature: String,
  pub about: String,
  pub unit: String,
  pub kinds: Vec<String>,
  pub source: &'static str,
  pub rule: Option<String>,
}

impl Measurement {
  pub fn json(&self) -> Value {
    json!({"name":self.name,"signature":self.signature,"about":self.about,"unit":self.unit,"kinds":self.kinds,
      "source":self.source,"rule":self.rule})
  }

  fn spelling(&self) -> &str {
    self.signature.split('(').next().unwrap_or_default()
  }
}

/// For the presence of a plan recommend `is_drawn`. A known null has no plan.
fn property_words(column: &Value) -> &'static [&'static str] {
  let several = match column["link"].as_str().unwrap_or_default() {
    "" if is_drawing(column) => return &[],
    "" => None,
    link => Some(link == "several"),
  };
  rule_compiler::property_words(several, !column["reverse_of"].is_null())
}

/// Keep resolved library calls and direct imports of generated measurements.
pub fn remember(examples: &mut Examples, schema: &Schema, section: &Value) {
  let rule = text(&section["rule"]["id"]);
  let mut add = |key: String| {
    examples.entry(key).or_insert_with(|| rule.to_owned());
  };
  for call in calls(section) {
    if call != "Thing.knows" || is_an_example_of_knows(schema, section) {
      add(call.to_owned());
    }
  }
  // Generated functions have their own imports, even in older modules. An
  // engine operation can never stand in for a method of the library.
  for site in list(section, "sites").iter().filter(|site| site["via"] == "judge") {
    for space in ["measure", "word"] {
      if let Some(name) = site[space].as_str() {
        add(format!("{space}:{name}"));
      }
    }
  }
}

/// Every property tested must qualify. Ordinary reads prove nothing here.
fn is_an_example_of_knows(schema: &Schema, section: &Value) -> bool {
  let (tested, properties) = (list(section, "known_properties"), list(section, "properties"));
  let qualifies = |slot: &Value| {
    let slot = slot.as_u64().and_then(|slot| usize::try_from(slot).ok());
    let one = slot.and_then(|slot| properties.get(slot));
    one.is_some_and(|one| property_words(schema.column(text(&one[0]), text(&one[1]))).contains(&"knows"))
  };
  !tested.is_empty() && tested.iter().all(qualifies)
}

/// Rank declarations separately from the rules, even in an empty folder.
pub fn search(schema: &Schema, question: &str, examples: &Examples) -> Vec<Measurement> {
  let library: Value = serde_json::from_str(LIBRARY).expect("a test writes it");
  let groups = groups(schema);
  let query = terms(question);
  let scorer = Scorer {
    aliases: &library["aliases"],
    subjects: &library["subjects"],
    located: terms(&joined(groups.get("located").into_iter().flatten())),
    context: terms("which two between along"),
    question,
    query: &query,
  };
  let slope = terms("slope grade gradient steepest");
  let mut hits = Vec::new();
  let mut all = generated(schema, &groups);
  all.extend(core(&library, &groups, examples));
  all.extend(texts(&groups));
  for mut word in all {
    let is_core = word.source == LIBRARY_NAME;
    if is_core && matches!(word.name.as_str(), "max_rate" | "rate_at") && !query.is_disjoint(&slope) {
      // A rate can also describe a gap, but a slope needs a survey.
      word.kinds = groups.get("survey").into_iter().flatten().cloned().collect();
      if word.kinds.is_empty() {
        continue;
      }
    }
    let score = if question.is_empty() { 1 } else { scorer.score(&word) };
    if score == 0 {
      continue;
    }
    if !is_core {
      finish(&mut word, examples);
    }
    hits.push((score, word));
  }
  // A custom description alone is a fallback. For "every drawn position"
  // prefer places() to a measurement of the drop between positions.
  if hits.iter().any(|hit| hit.0 > 1) {
    hits.retain(|hit| hit.0 > 1);
  }
  hits.sort_by(|one, other| other.0.cmp(&one.0).then_with(|| one.1.name.cmp(&other.1.name)));
  hits.into_iter().map(|hit| hit.1).collect()
}

fn joined<'a>(words: impl Iterator<Item = &'a String>) -> String {
  words.map(String::as_str).collect::<Vec<_>>().join(" ")
}

fn finish(word: &mut Measurement, examples: &Examples) {
  let is_generated = word.source == GENERATED;
  if is_generated && word.name == "nearest_pin" {
    // Keep the warning and the size of the tie on the same line.
    word.about = word.about.split_whitespace().collect::<Vec<_>>().join(" ");
  } else {
    let first = word.about.split(". ").next().unwrap_or_default();
    word.about = format!("{}.", first.trim_end_matches('.'));
  }
  if is_generated && word.name == "crossings" {
    word.about += " An overlap includes each drawn position on the shared stretch.";
  }
  let example = |prefix: &str| examples.get(&format!("{prefix}{}", word.name)).cloned();
  word.rule = if word.source == OWN {
    example("measure:")
  } else {
    example("kinds.").or_else(|| example("word:"))
  };
}

struct Scorer<'a> {
  aliases: &'a Value,
  /// Subjects can qualify a question, but cannot establish a match by
  /// themselves. A pin can be inside an area. It cannot have a width.
  subjects: &'a Value,
  located: Words,
  context: Words,
  question: &'a str,
  query: &'a Words,
}

impl Scorer<'_> {
  fn score(&self, word: &Measurement) -> usize {
    let (query, own) = (self.query, word.source == OWN);
    let question = self.question.to_lowercase();
    if question == word.name || question == word.spelling().to_lowercase() {
      return 1000;
    }
    let aliases = if own { "" } else { text(&self.aliases[&word.name]) };
    let (names, meaning) = (terms(&word.name), terms(aliases));
    let direct: Words = query
      .iter()
      .filter(|one| names.contains(*one) || meaning.contains(*one))
      .cloned()
      .collect();
    let about = terms(word.about.split(". ").next().unwrap_or_default());
    if !query.is_empty() && *query == about {
      return 500;
    }
    // A shared object is not enough. The declaration must account for the
    // rest of the question too, including an unfamiliar quantity.
    let mut missing: Words = query - &direct;
    missing.retain(|one| !about.contains(one));
    if direct.is_empty() {
      // Custom declarations have no curated synonyms. Look in their
      // description when it accounts for the entire question.
      return usize::from(own && missing.is_empty() && !query.is_subset(&self.context));
    }
    if !own {
      let subjects = self.subjects.get(word.spelling()).unwrap_or(&self.subjects[&word.name]);
      let subjects = terms(text(subjects));
      missing.retain(|one| !subjects.contains(one));
      match word.name.as_str() {
        // The pin can come from any other drawing.
        "holds" => missing.retain(|one| !self.located.contains(one)),
        // Show both ways to measure a width, with the named one first.
        "nearest_gap" | "paired_gap" if direct.contains("width") || direct.contains("gap") => {
          let either = terms("paired nearest");
          missing.retain(|one| !either.contains(one));
        }
        _ => {}
      }
    }
    // "How far along" asks for a length along the line. A straight distance
    // to it cannot answer that question.
    if query.contains("far") && missing.contains("along") {
      return 0;
    }
    missing.retain(|one| !self.context.contains(one));
    if !missing.is_subset(&terms(&joined(word.kinds.iter()))) {
      return 0;
    }
    let common = |all: &Words| query.intersection(all).count();
    10 * direct.len() + 3 * common(&names) + common(&about)
  }
}

/// Resolve parameter types, including inherited and named drawings.
fn groups(schema: &Schema) -> Groups {
  let mut groups = Groups::new();
  for key in &schema.names {
    let (kind, name, fields) = (&schema.kinds[key], schema.class(key), &schema.fields[key]);
    let mut add = |group: &str| {
      groups.entry(group.to_owned()).or_default().insert(name.to_owned());
    };
    add("Thing");
    add(name);
    for parent in list(kind, "is") {
      add(schema.class(text(parent)));
    }
    for column in fields.values() {
      let (shape, link) = (text(&column["type"]), truthy(&column["link"]));
      if !link && shape == "str" {
        add("str");
      }
      if !column["reverse_of"].is_null() {
        add("reverse");
      }
      for method in property_words(column) {
        add(&format!("Thing.{method}"));
      }
      if link || !is_drawing(column) {
        continue;
      }
      add(shape);
      add("located");
      if !truthy(&column["required"]) {
        add("optional_drawing");
      }
      // Python subclasses inherit the spatial base of their root.
      let root = list(kind, "is").last().map_or(key.as_str(), text);
      let taken = schema.fields[root]
        .keys()
        .any(|name| Kind::PLAN_METHODS.contains(&name.as_str()));
      if column["owner"] == root && !taken {
        add(match shape {
          "point" => "Point",
          "polygon" => "Area",
          _ => "Line",
        });
        add("Place");
        if truthy(&column["datum"]) {
          add("survey");
        }
      }
    }
  }
  groups
}

fn kinds<'a>(groups: &Groups, types: impl IntoIterator<Item = &'a str>) -> Vec<String> {
  let all = types.into_iter().filter_map(|key| groups.get(key)).flatten();
  let all: BTreeSet<_> = all.cloned().collect();
  all.into_iter().collect()
}

fn scalar(held: &Value) -> &str {
  text(held.get("list").unwrap_or(held))
}

fn annotation(held: &Value, collection: &str) -> String {
  let value = match scalar(held) {
    "number" => "float",
    "whole number" => "int",
    "yes or no" => "bool",
    name => name,
  };
  if held.is_string() {
    value.to_owned()
  } else {
    format!("{collection}[{value}]")
  }
}

/// `name.title()` without underscores.
fn title(name: &str) -> String {
  let mut after = false;
  let mut out = String::new();
  for letter in name.chars() {
    if after {
      out.extend(letter.to_lowercase());
    } else {
      out.extend(letter.to_uppercase());
    }
    after = letter.is_alphabetic();
  }
  out.replace('_', "")
}

fn units(schema: &Schema, quantity: &str) -> String {
  let units = schema.layout["quantities"][quantity].as_object();
  units.map_or(String::new(), |units| {
    units.keys().map(String::as_str).collect::<Vec<_>>().join(", ")
  })
}

/// The layout carries the custom declarations. Those of the engine lie outside
/// of the layout and its digest.
fn generated(schema: &Schema, groups: &Groups) -> Vec<Measurement> {
  let engine = loxodrome_schema::print("engine", "").expect("the engine declares its own measurements");
  let engine: Value = serde_json::from_str(&engine).expect("a layout is JSON");
  let none = serde_json::Map::new();
  let of = |layout: &Value| layout["measures"].as_object().unwrap_or(&none).clone();
  let (mut all, custom) = (of(&engine), of(&schema.layout));
  let overrides: HashSet<_> = custom.keys().map(|name| title(name)).collect();
  let mut found = Vec::new();
  // As Layout::angles, even in a flat build without kinds.py or schema.toml.
  let angle = &schema.layout["quantities"]["Angle"];
  let counts = |unit: &str, value: f64| angle[unit].as_f64() == Some(value);
  let taken = ["Turns", "AngleBetween", "VertexTurnDeg", "TurnDeg"];
  if counts("deg", 1000.0) && counts("mdeg", 1.0) && !taken.iter().any(|name| overrides.contains(*name)) {
    let mut add = |name: &str, signature: &str, about: &str, kinds: Vec<String>| {
      found.push(Measurement {
        name: name.into(),
        signature: signature.into(),
        about: about.into(),
        unit: units(schema, "Angle"),
        kinds,
        source: GENERATED,
        rule: None,
      });
    };
    let lines = kinds(groups, ["Line"]);
    if !lines.is_empty() {
      add(
        "turns",
        "turns(line: Line) -> list[tuple[Place, Angle]]",
        "Signed turn at each corner of a line, positive to the right.",
        lines,
      );
    }
    add(
      "angle_between",
      "angle_between(before: float, after: float) -> Angle",
      "Smaller unsigned angle between two directions given as bearings in degrees.",
      kinds(groups, ["Thing"]),
    );
  }
  all.extend(custom.clone());
  for (name, said) in &all {
    let own = custom.contains_key(name);
    if own || !overrides.contains(&title(name)) {
      found.extend(declared(schema, groups, name, said, own));
    }
  }
  found
}

fn declared(schema: &Schema, groups: &Groups, name: &str, said: &Value, own: bool) -> Option<Measurement> {
  let quantities = &schema.layout["quantities"];
  let is_scalar = |one: &str| matches!(one, "number" | "whole number" | "yes or no") || quantities.get(one).is_some();
  let takes = list(said, "takes");
  let types: BTreeSet<_> = takes.iter().map(scalar).filter(|one| !is_scalar(one)).collect();
  let kinds = match name {
    // These take Thing, including a named line or polygon without shortcuts of
    // its owner. A point alone cannot cross anything.
    "crossings" | "own_crossings" if !own => kinds(groups, ["line", "line_z", "line_maybe_z", "polygon"]),
    _ if !types.iter().all(|one| groups.contains_key(*one)) => return None,
    // A point gives itself. A thing without geometry has no pin.
    "nearest_pin" if !own => kinds(groups, ["located"]),
    // Report the main arguments, not every source of an auxiliary pin.
    _ => {
      let main: Vec<_> = types.iter().copied().filter(|one| *one != "Place").collect();
      let types = if main.is_empty() {
        types.into_iter().collect()
      } else {
        main
      };
      kinds(groups, if types.is_empty() { vec!["Thing"] } else { types })
    }
  };
  if kinds.is_empty() {
    return None;
  }
  let arguments = list(said, "names").iter().zip(takes);
  let arguments: Vec<_> = arguments
    .map(|(name, held)| format!("{}: {}", text(name), annotation(held, "Iterable")))
    .collect();
  let gives = &said["gives"];
  let none = if truthy(&said["may_be_none"]) { " | None" } else { "" };
  let mut unit = units(schema, scalar(gives));
  if !own && name.ends_with("_deg") {
    unit = "deg".into();
  } else if unit.is_empty() {
    unit = "none".into();
  }
  Some(Measurement {
    name: name.to_owned(),
    signature: format!(
      "{name}({}) -> {}{none}",
      arguments.join(", "),
      annotation(gives, "list")
    ),
    about: text(&said["about"]).to_owned(),
    unit,
    kinds,
    source: if own { OWN } else { GENERATED },
    rule: None,
  })
}

/// Python syntax for text fields and choices, including inherited ones.
fn texts(groups: &Groups) -> Vec<Measurement> {
  let kinds = kinds(groups, ["str"]);
  if kinds.is_empty() {
    return Vec::new();
  }
  let one = |(name, expression, about): (&str, &str, &str)| Measurement {
    name: name.into(),
    signature: format!("{expression} -> bool"),
    about: about.into(),
    unit: "none".into(),
    kinds: kinds.clone(),
    source: "Python",
    rule: None,
  };
  TEXT.into_iter().map(one).collect()
}

fn core(library: &Value, groups: &Groups, examples: &Examples) -> Vec<Measurement> {
  let mut found = Vec::new();
  for word in list(library, "words") {
    let kinds = kinds(groups, list(word, "types").iter().map(text));
    if kinds.is_empty() {
      continue;
    }
    let (name, spelling) = (text(&word["name"]), text(&word["spelling"]));
    let mut about = text(&word["about"]).to_owned();
    if spelling.starts_with("GeoLineZ.") {
      let surveys = [("line_z", "GeoLineZ"), ("line_maybe_z", "GeoLineMaybeZ")];
      let surveys: Vec<_> = surveys
        .iter()
        .filter(|one| groups.contains_key(one.0))
        .map(|one| one.1)
        .collect();
      about += &format!(" Use a {}.", surveys.join(" or "));
    }
    if name == "knows" {
      about += " Skip reverse links.";
      if groups.contains_key("optional_drawing") {
        about += " Use is_drawn to check for a plan.";
      }
    }
    found.push(Measurement {
      name: name.to_owned(),
      signature: text(&word["signature"]).to_owned(),
      about,
      unit: text(&word["unit"]).to_owned(),
      kinds,
      source: LIBRARY_NAME,
      rule: examples.get(spelling).cloned(),
    });
  }
  found
}

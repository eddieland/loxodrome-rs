//! The terms of a search, such as `direct:Swing.seats` or `search:near`.

use std::collections::{HashMap, HashSet};

use super::uses::Use;
use crate::explain::list;
use crate::schemas::{Schema, text};
use crate::spelling::truthy;

const PREFIXES: [&str; 18] = [
  "judge", "report", "kind", "field", "link", "forward", "required", "reverse", "direct", "via", "geometry", "height",
  "angle", "measure", "text", "search", "setting", "limit",
];

#[derive(Default)]
pub struct Terms {
  pub all: Vec<String>,
  pub any: Vec<String>,
  pub only: Vec<String>,
  pub without: Vec<String>,
}

pub struct Query {
  terms: Terms,
  /// Classes by the lowercase name of a kind or a class.
  names: HashMap<String, String>,
  /// Classes that share a table, and those within a class.
  pub related: HashMap<String, HashSet<String>>,
  included: HashMap<String, HashSet<String>>,
  /// Every spelling of a column with its declaration.
  columns: HashMap<String, String>,
  required_links: HashSet<String>,
}

fn split(name: &str) -> (&str, Option<&str>) {
  name.split_once('.').map_or((name, None), |(one, two)| (one, Some(two)))
}

impl Query {
  pub fn new(schema: &Schema, terms: Terms) -> Result<Self, String> {
    for term in terms
      .all
      .iter()
      .chain(&terms.any)
      .chain(&terms.without)
      .chain(&terms.only)
    {
      if let Some((prefix, key)) = term.split_once(':')
        && (key.is_empty() || !PREFIXES.contains(&prefix))
      {
        return Err(format!("unknown find term {term}"));
      }
    }
    let mut names = HashMap::new();
    let (mut related, mut included) = (HashMap::new(), HashMap::new());
    let mut columns = HashMap::new();
    let mut required_links = HashSet::new();
    let tables: Vec<_> = schema
      .names
      .iter()
      .map(|kind| (schema.class(kind), schema.below(kind)))
      .collect();
    for (kind, (class, below)) in schema.names.iter().zip(&tables) {
      names.insert(kind.to_lowercase(), (*class).to_owned());
      names.insert(class.to_lowercase(), (*class).to_owned());
      let (mut sharing, mut within) = (HashSet::new(), HashSet::new());
      for (other, tables) in &tables {
        if !tables.is_disjoint(below) {
          sharing.insert((*other).to_owned());
        }
        if tables.is_subset(below) {
          within.insert((*other).to_owned());
        }
      }
      related.insert((*class).to_owned(), sharing);
      included.insert((*class).to_owned(), within);
      for (name, column) in &schema.fields[kind] {
        let owner = schema.class(text(&column["owner"]));
        columns.insert(format!("{class}.{name}"), format!("{owner}.{name}"));
      }
      for column in list(&schema.kinds[kind], "properties") {
        if truthy(&column["link"]) && truthy(&column["required"]) {
          required_links.insert(format!("{class}.{}", text(&column["name"])));
        }
      }
    }
    Ok(Self {
      terms,
      names,
      related,
      included,
      columns,
      required_links,
    })
  }

  fn is_related(&self, one: &str, other: &str) -> bool {
    self.related.get(one).is_some_and(|all| all.contains(other))
  }

  fn matches(&self, term: &str, u: &Use) -> bool {
    let (mut category, name) = term.rsplit_once(':').unwrap_or(("", term));
    if u.what == "text" && category == "measure" {
      return name.strip_prefix("text_") == Some(&u.name);
    }
    let (owner, column) = split(name);
    let one = self.names.get(&owner.to_lowercase()).map_or(owner, String::as_str);
    let key = column.map_or_else(|| one.to_owned(), |column| format!("{one}.{column}"));
    if category.is_empty() {
      category = match column {
        Some(_) if u.direction.is_empty() => "field",
        Some(_) => "link",
        None if self.related.contains_key(one) => "kind",
        None => "",
      };
    }
    match category {
      "required" => {
        if u.what != "link" || !self.required_links.contains(&u.name) {
          return false;
        }
        if name == "link" {
          return true;
        }
      }
      "forward" | "reverse" if u.direction != category => return false,
      "forward" | "reverse" => {}
      "direct" | "via" if !u.is_column() || (category == "direct") != (u.path.len() == 2) => return false,
      "" | "direct" | "via" => {}
      _ if category != u.what => return false,
      _ => {}
    }
    let declared = || self.columns.get(&key).unwrap_or(&key);
    match u.what {
      "kind" | "judge" | "report" if column.is_none() => self.is_related(&u.name, &key),
      _ if u.is_column() || (category == "judge" && column.is_some()) => {
        *declared() == u.name && (u.on.is_empty() || self.is_related(&u.on, one))
      }
      "search" => name == u.name || self.is_related(&u.target, &key),
      "angle" => name == "angle" || (category == "angle" && name == u.name),
      "height" => {
        let place = || name == u.datum || *declared() == u.name || self.is_related(&u.on, &key);
        name == "height" || (category == "height" && place())
      }
      _ => name == u.name,
    }
  }

  fn covers(&self, term: &str, u: &Use) -> bool {
    let class = self.names.get(&term.to_lowercase());
    self.matches(term, u) || class.is_some_and(|class| self.is_related(u.owner(), class))
  }

  /// Whether a declaration belongs to the part that was asked for.
  pub fn includes(&self, u: &Use) -> bool {
    let covers = |term: &String| self.covers(term, u);
    let terms = &self.terms;
    terms.all.iter().all(covers)
      && (terms.any.is_empty() || terms.any.iter().any(covers))
      && !terms.without.iter().any(covers)
  }

  /// The uses that fulfil each term, or none if the rule does not match.
  pub fn select(&self, facts: &[Use]) -> Option<Vec<Use>> {
    let terms = &self.terms;
    let of = |all: &[String]| -> Vec<Use> {
      let matching = facts.iter().filter(|u| all.iter().any(|term| self.matches(term, u)));
      matching.cloned().collect()
    };
    if !of(&terms.without).is_empty() {
      return None;
    }
    let mut groups: Vec<_> = terms.all.iter().map(|term| of(std::slice::from_ref(term))).collect();
    if !terms.any.is_empty() {
      groups.push(of(&terms.any));
    }
    if groups.iter().any(Vec::is_empty) {
      return None;
    }
    if !terms.only.is_empty() {
      let inputs: Vec<_> = facts.iter().filter(|u| u.is_column()).collect();
      // The two names for a reverse traversal describe one input.
      let within = |term: &String, u: &Use| {
        let class = self.names.get(&term.to_lowercase());
        let owner = if u.on.is_empty() { u.owner() } else { &u.on };
        class.is_some_and(|class| self.included[class].contains(owner))
      };
      let allowed = inputs
        .iter()
        .filter(|u| terms.only.iter().any(|term| self.matches(term, u) || within(term, u)));
      let allowed: HashSet<_> = allowed.map(|u| (&u.path, u.direction)).collect();
      if inputs.iter().any(|u| !allowed.contains(&(&u.path, u.direction))) {
        return None;
      }
      groups.push(inputs.into_iter().cloned().collect());
    }
    let mut seen = HashSet::new();
    let matched = groups.into_iter().flatten().filter(|u| seen.insert(u.clone()));
    Some(matched.collect())
  }
}

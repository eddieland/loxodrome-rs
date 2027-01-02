//! Resolve compiled operands against the layout, without opening a map.

use std::collections::{BTreeSet, HashSet, VecDeque};

use serde_json::{Value, json};

use crate::explain::{limits, list};
use crate::schemas::{Schema, is_drawing, possible, selectors, text};
use crate::spelling::truthy;

const HEIGHT: [&str; 3] = ["geometry_height", "knows_height", "vertex_height"];
const SEARCH: [&str; 7] = [
  "near_pair",
  "near_place",
  "near_place_drawn",
  "near_place_if_covered",
  "near_thing",
  "near_thing_drawn",
  "near_thing_if_covered",
];
/// Bookkeeping, as distinct from operations an author can ask for.
const INTERNAL: [&str; 27] = [
  "why",
  "unknown",
  "name",
  "kind",
  "rule_input",
  "along_budget",
  "along_steps",
  "rule_also",
  "rule_bound",
  "search_bound",
  "number_of",
  "text_of",
  "link_at",
  "link_count",
  "links_to",
  "written",
  "geometry_of",
  "drawing_state",
  "emit",
  "emit_begin",
  "emit_gap",
  "emit_show",
  "precedes",
  "list_at",
  "list_count",
  "list_new",
  "list_add",
];

/// One reason why a rule can match. A property includes the declaring kind.
#[derive(Clone, Default, PartialEq, Eq, Hash)]
pub struct Use {
  pub what: &'static str,
  pub name: String,
  pub when: When,
  pub path: Vec<String>,
  pub via: String,
  pub file: String,
  pub line: Option<u64>,
  pub direction: &'static str,
  pub target: String,
  pub on: String,
  pub datum: String,
}

impl Use {
  pub fn json(&self) -> Value {
    json!({"type":self.what,"name":self.name,"when":self.when.name(),"path":self.path,"via":self.via,
      "file":self.file,"line":self.line,"direction":self.direction,"target":self.target,"on":self.on,
      "datum":self.datum})
  }

  pub fn is_column(&self) -> bool {
    matches!(self.what, "field" | "link")
  }

  /// The kind that declares it.
  pub fn owner(&self) -> &str {
    self.name.split('.').next().unwrap_or_default()
  }
}

/// From sure to unsure.
#[derive(Clone, Copy, Default, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub enum When {
  Always,
  Branch,
  #[default]
  Possible,
  Unused,
}

impl When {
  fn of(name: &Value) -> Self {
    match name.as_str() {
      Some("always") => Self::Always,
      Some("branch") => Self::Branch,
      _ => Self::Possible,
    }
  }

  fn name(self) -> &'static str {
    match self {
      Self::Always => "always",
      Self::Branch => "branch",
      Self::Possible => "possible",
      Self::Unused => "unused",
    }
  }
}

/// The declarations against which to check coverage.
pub fn inventory(schema: &Schema) -> Vec<Use> {
  let mut all = Vec::new();
  for kind in &schema.names {
    let class = schema.class(kind);
    let line = |key: &str| schema.line(key).and_then(Value::as_u64);
    let one = |what, name: String, direction| Use {
      what,
      when: When::Unused,
      line: line(&name),
      name,
      file: schema.file.clone(),
      direction,
      ..Use::default()
    };
    all.push(one("kind", class.to_owned(), ""));
    for column in list(&schema.kinds[kind], "properties") {
      let what = if truthy(&column["link"]) { "link" } else { "field" };
      let name = format!("{class}.{}", text(&column["name"]));
      all.push(one(what, name, direction(column)));
    }
  }
  all
}

/// All candidates, including reads that the engine makes outside of judge.
pub fn dependencies(schema: &Schema, file: &str, section: &Value) -> Result<Vec<Use>, String> {
  let rule = &section["rule"];
  let rule = Rule {
    schema,
    file,
    section,
    rule,
    ends: schema.ends(rule),
    columns: Ordered::default(),
    words: Ordered::default(),
    measures: Ordered::default(),
    roots: VecDeque::new(),
    found: Vec::new(),
  };
  rule.collect()
}

fn direction(column: &Value) -> &'static str {
  match (truthy(&column["link"]), truthy(&column["reverse_of"])) {
    (false, _) => "",
    (true, true) => "reverse",
    (true, false) => "forward",
  }
}

/// Where in the module something is read.
#[derive(Clone)]
struct Site {
  when: When,
  via: String,
  target: Option<usize>,
}

impl Site {
  fn new(when: When, via: &str) -> Self {
    Self {
      when,
      via: via.to_owned(),
      target: None,
    }
  }

  fn possible(self) -> Self {
    Self {
      when: When::Possible,
      ..self
    }
  }

  fn via(self, via: &str) -> Self {
    Self {
      via: via.to_owned(),
      ..self
    }
  }
}

/// The surest of them, and the first of those.
fn best(sites: &[Site]) -> Site {
  let best = sites.iter().min_by_key(|site| site.when);
  best.cloned().unwrap_or_else(|| Site::new(When::Possible, "judge"))
}

/// Lists by key in the order in which the keys appeared.
struct Ordered<K, V>(Vec<(K, Vec<V>)>);

impl<K, V> Default for Ordered<K, V> {
  fn default() -> Self {
    Self(Vec::new())
  }
}

impl<K: PartialEq, V> Ordered<K, V> {
  fn at(&mut self, key: K) -> &mut Vec<V> {
    let at = self.0.iter().position(|one| one.0 == key).unwrap_or_else(|| {
      self.0.push((key, Vec::new()));
      self.0.len() - 1
    });
    &mut self.0[at].1
  }

  fn get(&self, key: &K) -> Option<&[V]> {
    let found = self.0.iter().find(|one| one.0 == *key);
    found.map(|one| one.1.as_slice())
  }
}

struct Rule<'a> {
  schema: &'a Schema,
  file: &'a str,
  section: &'a Value,
  rule: &'a Value,
  ends: Vec<String>,
  columns: Ordered<u64, Site>,
  words: Ordered<String, Site>,
  measures: Ordered<String, Site>,
  roots: VecDeque<(String, Vec<String>, Site)>,
  found: Vec<Use>,
}

type Paths = Ordered<String, Vec<String>>;

impl Rule<'_> {
  fn add(&mut self, what: &'static str, name: &str, site: &Site, path: &[String]) -> &mut Use {
    self.found.push(Use {
      what,
      name: name.to_owned(),
      when: site.when,
      path: path.to_vec(),
      via: site.via.clone(),
      file: self.file.to_owned(),
      ..Use::default()
    });
    self.found.last_mut().expect("just pushed")
  }

  fn class(&self, kind: &str) -> String {
    self.schema.class(kind).to_owned()
  }

  fn collect(mut self) -> Result<Vec<Use>, String> {
    let schema = self.schema;
    let root = self.ends[0].clone();
    let start = vec![self.class(&root)];
    let judged = Site::new(When::Always, "judgement");
    self.roots.push_back((root.clone(), start.clone(), judged.clone()));
    self.add("judge", &start[0], &judged, &start);
    self.add("report", &start[0], &judged, &start);
    if let Some(link) = self.rule["link"].as_str().filter(|link| !link.is_empty()) {
      let column = schema.column(&root, link);
      self
        .columns
        .at(column["number"].as_u64().unwrap_or_default())
        .push(judged.clone());
      let path = [start[0].clone(), link.to_owned()];
      let name = format!("{}.{link}", self.class(text(&column["owner"])));
      self.add("judge", &name, &judged, &path);
      let other = self.class(&self.ends[1]);
      self.add("report", &other, &judged, &path);
    }
    self.settings();
    self.operands()?;
    self.searches();
    self.routes();
    let mut seen = HashSet::new();
    self.found.retain(|one| seen.insert(one.clone()));
    Ok(self.found)
  }

  /// Compiled declarations decide which keys and selectors matter.
  fn settings(&mut self) {
    let (schema, rule) = (self.schema, self.rule);
    let site = Site::new(When::Possible, "settings");
    let limits = limits(rule);
    for limit in limits.chain(list(rule, "ends")) {
      let name = text(&limit["name"]);
      self.add("setting", name, &site, &[]);
      if limit["of"] == "Angle" || limit["value"]["of"] == "Angle" {
        self.add("angle", name, &site, &[]);
      }
      if truthy(&limit["stricter"]) {
        self.add("limit", name, &site, &[]);
      }
      if truthy(&limit["shared"]) {
        self.add("setting", text(&limit["shared"]), &site, &[]);
      }
    }
    for name in ["severity", "trial", "when", "range", "reach", "horizon"] {
      if rule.get(name).is_some() {
        self.add("setting", name, &site, &[]);
      }
    }
    for key in selectors(rule) {
      self.add("setting", key, &site, &[]);
      for end in self.ends.clone() {
        for kind in schema.below(&end) {
          let Some(number) = schema.column(kind, key)["number"].as_u64() else {
            continue;
          };
          self.columns.at(number).push(site.clone());
          let column = schema.column(kind, key);
          if !truthy(&column["link"]) {
            continue;
          }
          for table in schema.below(text(&column["type"])) {
            if let Some(parent) = schema.parent(table)
              && let Some(number) = schema.column(table, parent)["number"].as_u64()
            {
              self.columns.at(number).push(site.clone());
            }
          }
        }
      }
    }
  }

  fn operands(&mut self) -> Result<(), String> {
    let (schema, section) = (self.schema, self.section);
    let sites = list(section, "sites");
    let read = |site: &Value| Site {
      when: When::of(&site["when"]),
      via: site["via"].as_str().unwrap_or("judge").to_owned(),
      target: site["target"].as_u64().and_then(|one| usize::try_from(one).ok()),
    };
    for site in sites {
      if let Some(measure) = site["measure"].as_str() {
        self.measures.at(measure.to_owned()).push(read(site));
      }
    }
    for name in section["measures"].as_object().into_iter().flatten().map(|one| one.0) {
      let site = best(self.measures.at(name.clone()));
      self.add("measure", name, &site, &[]);
    }
    let properties = list(section, "properties").iter();
    let properties = properties.map(|one| schema.column(text(&one[0]), text(&one[1]))["number"].as_u64());
    let properties: Vec<_> = properties.map(Option::unwrap_or_default).collect();
    for one in sites {
      let mut site = read(one);
      if site.via != "judge" {
        let call = best(self.measures.at(site.via.clone()));
        site.when = site.when.max(call.when);
        site.target = site.target.or(call.target);
      }
      let property = one["property"]
        .as_u64()
        .and_then(|n| properties.get(usize::try_from(n).ok()?));
      for number in property.copied().into_iter().chain(one["slot"].as_u64()) {
        self.columns.at(number).push(site.clone());
      }
      if let Some(word) = one["word"].as_str() {
        self.words.at(word.to_owned()).push(site);
      }
    }
    // Never depend on the availability of a site to include a field.
    for number in properties {
      self.columns.at(number);
    }
    for slot in list(section, "slots") {
      match slot.as_u64().filter(|slot| schema.slots.contains_key(slot)) {
        Some(number) => self.columns.at(number),
        None => return Err(format!("{}: unknown property number {slot}", self.file)),
      };
    }
    let unknown = list(section, "uncertain");
    for name in &schema.names {
      for column in list(&schema.kinds[name], "properties") {
        if possible(column, unknown)
          && let Some(number) = column["number"].as_u64()
        {
          let site = Site::new(When::Possible, "computed operand");
          self.columns.at(number).push(site);
        }
      }
    }
    self.operations();
    Ok(())
  }

  fn operations(&mut self) {
    let words: Vec<_> = self
      .words
      .0
      .iter()
      .map(|(word, sites)| (word.clone(), best(sites)))
      .collect();
    for (word, site) in words {
      if let "text_contains" | "text_starts_with" | "text_ends_with" = word.as_str() {
        self.add("text", &word["text_".len()..], &site, &[]);
      } else if !INTERNAL.contains(&word.as_str()) && !SEARCH.contains(&word.as_str()) {
        self.add("measure", &word, &site, &[]);
      }
      if word == "along_change" {
        self.add("measure", "change_over", &site.clone().via("along_change"), &[]);
      }
      if let "direction_deg" | "line_direction_deg" | "turn_deg" | "vertex_turn_deg" = word.as_str() {
        self.add("angle", &word, &site, &[]);
      }
    }
    if let Some(site) = self.called("vertex_turn_deg") {
      self.add("measure", "turns", &site, &[]);
    }
    // Generated helpers share calls to the core with hand-written rules.
    if let Some(site) = self.called("turn_deg") {
      self.add("measure", "angle_between", &site, &[]);
      let parts = ["direction_deg", "position_count", "place_on"];
      if parts.iter().all(|word| self.words.get(&(*word).to_owned()).is_some()) {
        self.add("measure", "turns", &site, &[]);
      }
    }
  }

  /// A site for what an author wrote, if the module makes this call for it.
  fn called(&self, word: &str) -> Option<Site> {
    let sites = self.words.get(&word.to_owned()).filter(|sites| !sites.is_empty())?;
    Some(best(sites).possible().via(word))
  }

  fn searches(&mut self) {
    let (schema, section) = (self.schema, self.section);
    let kinds = list(section, "kinds");
    let tables = schema.searched(&section["search"]);
    let has_drawing = |kind: &&String| schema.fields[kind.as_str()].values().any(is_drawing);
    let unknown = list(section, "uncertain").iter().any(|word| word == "near");
    for word in SEARCH {
      let sites = self.words.get(&word.to_owned()).unwrap_or_default().to_vec();
      let name = word.replace("_thing", "").replace("_place", "");
      for site in sites {
        let (targets, site) = if let Some(target) = site.target {
          (
            kinds
              .get(target)
              .map(|kind| text(kind).to_owned())
              .into_iter()
              .collect(),
            site,
          )
        } else if !tables.is_empty() && !unknown {
          (tables.iter().cloned().collect::<Vec<_>>(), site.possible())
        } else {
          let all = schema.tables.iter().filter(has_drawing).cloned().collect();
          (all, site.possible().via("computed target"))
        };
        for kind in targets {
          let class = self.class(&kind);
          let path = vec![self.class(&self.ends[0]), format!("{name}({class})")];
          self.add("search", &name, &site, &path).target = class;
          self.roots.push_back((kind, path, site.clone()));
        }
      }
    }
  }

  /// Breadth first, so that cycles have a finite explanation. Separate routes
  /// to a field stay when the owner can also be the judged thing.
  fn routes(&mut self) {
    let schema = self.schema;
    let mut paths = Paths::default();
    let mut todo = std::mem::take(&mut self.roots);
    let mut seen = HashSet::new();
    while let Some((kind, path, site)) = todo.pop_front() {
      if !seen.insert((kind.clone(), path.last().cloned())) {
        continue;
      }
      paths.at(kind.clone()).push(path.clone());
      let class = self.class(&kind);
      self.add("kind", &class, &site, &path);
      for (number, sites) in &self.columns.0 {
        let column = &schema.slots[number];
        if truthy(&column["link"]) && schema.overlap(&kind, text(&column["owner"])) {
          let mut path = path.clone();
          path.push(text(&column["name"]).to_owned());
          todo.push_back((text(&column["type"]).to_owned(), path, best(sites)));
        }
      }
    }

    let mut scope: BTreeSet<String> = list(self.section, "kinds")
      .iter()
      .map(|kind| text(kind).to_owned())
      .collect();
    for (measure, _) in &self.measures.0 {
      scope.extend(schema.measured(measure));
    }
    let owners = self
      .columns
      .0
      .iter()
      .map(|(number, _)| text(&schema.slots[number]["owner"]).to_owned());
    scope.extend(owners);
    for kind in scope {
      if !paths.0.iter().any(|(one, _)| schema.overlap(one, &kind)) {
        let class = self.class(&kind);
        paths.at(kind).push(vec![class.clone()]);
        self.add("kind", &class, &Site::new(When::Possible, "compiled kind"), &[]);
      }
    }

    // An inherited judgement can use a drawing introduced on a concrete
    // table. Neither the default pin nor owner methods need its property.
    for (kind, _) in &paths.0 {
      for table in schema.below(kind) {
        for column in schema.fields[table].values().filter(|column| is_drawing(column)) {
          let number = column["number"].as_u64().unwrap_or_default();
          if self.columns.get(&number).is_none() {
            let site = Site::new(When::Possible, "drawing or pin");
            self.columns.at(number).push(site);
          }
        }
      }
    }
    self.reports(&paths);
    self.profiles();
    let columns = std::mem::take(&mut self.columns);
    for (number, sites) in columns.0 {
      self.column(&schema.slots[&number], &sites, &paths);
    }
  }

  /// One column on each way to it.
  fn column(&mut self, column: &Value, sites: &[Site], paths: &Paths) {
    let schema = self.schema;
    let owner = text(&column["owner"]);
    let name = format!("{}.{}", self.class(owner), text(&column["name"]));
    let receivers = paths.0.iter().filter(|(kind, _)| schema.overlap(kind, owner));
    let receivers: Vec<_> = receivers
      .flat_map(|(kind, ways)| ways.iter().map(move |way| (kind, way)))
      .collect();
    let several = receivers.len() > 1;
    let unsure = |site: Site| if several { site.possible() } else { site };
    let what = text(&column["type"]);
    for (kind, path) in receivers {
      let on = self.class(kind);
      let site = unsure(best(sites));
      let mut full = path.clone();
      full.push(text(&column["name"]).to_owned());
      if truthy(&column["link"]) {
        let target = self.class(what);
        let link = self.add("link", &name, &site, &full);
        link.direction = direction(column);
        link.target.clone_from(&target);
        link.on = on;
        if truthy(&column["reverse_of"]) {
          let owner = self.class(owner);
          let reverse = format!("{target}.{}", text(&column["reverse_of"]));
          let link = self.add("link", &reverse, &site, &full);
          link.direction = "reverse";
          link.target = owner;
        }
        continue;
      }
      self.add("field", &name, &site, &full).on.clone_from(&on);
      if !is_drawing(column) {
        continue;
      }
      self.add("geometry", what, &site, &full);
      if !truthy(&column["datum"]) {
        continue;
      }
      for word in HEIGHT {
        if let Some(sites) = self.words.get(&word.to_owned()) {
          let height = unsure(best(sites));
          let height = self.add("height", &name, &height, &full);
          height.on.clone_from(&on);
          text(&column["datum"]).clone_into(&mut height.datum);
        }
      }
    }
  }

  /// All four operations compile to the same call. The selector may be
  /// computed, so keep the possible names and require a survey for heights.
  fn profiles(&mut self) {
    let Some(site) = self.called("along_open") else {
      return;
    };
    for name in ["nearest_gap", "paired_gap"] {
      self.add("measure", name, &site, &[]);
    }
    let mut columns = self.columns.0.iter();
    if columns.any(|(number, _)| truthy(&self.schema.slots[number]["datum"])) {
      for name in ["heights", "height_above"] {
        self.add("measure", name, &site, &[]);
      }
      self.words.at("geometry_height".to_owned()).push(site);
    }
  }

  fn reports(&mut self, paths: &Paths) {
    let schema = self.schema;
    for word in ["emit", "name"] {
      let calls = |word: &str| self.words.get(&word.to_owned()).filter(|calls| !calls.is_empty());
      let calls = calls(word).or_else(|| calls("emit_begin").filter(|_| word == "emit"));
      let Some(mut site) = calls.map(|calls| best(calls).via(word)) else {
        continue;
      };
      let targets = list(self.section, "reports").iter().filter(|one| one[0] == word);
      let mut targets: BTreeSet<_> = targets.map(|one| text(&one[1]).to_owned()).collect();
      if targets.is_empty() || !targets.iter().all(|one| schema.kinds.contains_key(one)) {
        // Native modules and older builds only have the operation.
        targets = paths.0.iter().map(|one| one.0.clone()).collect();
        site = site.possible();
      }
      for target in targets
        .iter()
        .filter(|target| !self.ends.contains(target))
        .cloned()
        .collect::<Vec<_>>()
      {
        let class = self.class(&target);
        let mut ways = paths.0.iter().filter(|(kind, _)| schema.overlap(kind, &target));
        let route = ways.find_map(|(_, ways)| ways.first()).cloned();
        let route = route.unwrap_or_else(|| vec![class.clone()]);
        self.add("report", &class, &site, &route);
      }
    }
  }
}

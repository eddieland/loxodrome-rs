//! `schema-change`: compare the declarations of an old build with a proposed
//! schema. No module is ever bound to the proposal.

use std::collections::BTreeSet;

use clap::ArgMatches;
use serde_json::{Map, Value, json};

use crate::envelope::{Answer, problem};
use crate::explain::{limits, list};
use crate::files::{Files, module_id, named};
use crate::folder::join;
use crate::format::{Format, Mode};
use crate::outcome::{Done, Failure};
use crate::outside::Outside;
use crate::schemas::{Schema, is_drawing, possible, rules, sections, selectors, text};
use crate::spelling::{Dump, general, path, plain, quoted, repr, truthy};

const FITS: &str = "FITS";
const LOOK: &str = "LOOK AT IT";
const EDIT: &str = "BUILD AGAIN CANNOT HELP";
const BLIND: &str =
  "Cannot see new meanings in unchanged words, external profiles or every computed read. Rebuild and test every rule.";
const MEND: &str = "Build or correct what is a rule and remove the rest";

pub fn run(given: &ArgMatches, format: &Format, outside: &mut Outside) -> Result<Done, Failure> {
  let word = |name: &str| path(given.get_one::<String>(name).expect("clap requires both schemas"));
  let (old, new) = (word("old"), word("new"));
  let (before, after) = (
    Side {
      side: "OLD",
      schema: Schema::open(&old)?,
    },
    Side {
      side: "NEW",
      schema: Schema::open(&new)?,
    },
  );
  // Nothing below asks the engine, which refuses a flat schema.
  for side in [&before, &after] {
    let layout = &side.schema.layout;
    let crs = serde_json::from_value(layout["crs"].clone()).map_err(|error| error.to_string())?;
    loxodrome_schema::refuse_flat(text(&layout["name"]), &crs, "lox schema-change")?;
  }
  let (mut found, mut unread) = (Vec::new(), None);
  if std::path::Path::new(&old).is_dir() {
    let files = Files::of(&old)?;
    let modules = rules(&old, &files)?;
    // A rule that nobody looked at could be the one that the change breaks. A
    // module without an id is no answer.
    let said = modules.iter().filter_map(|file| Some((file.clone(), module_id(file)?)));
    let said: Vec<_> = said.collect();
    let left = files.unseen(&said, None, false);
    if !left.is_empty() {
      let why = format!(
        "Cannot tell whether {old} fits the new schema without {}. {MEND}",
        named(&left)
      );
      return Err(why.into());
    }
    unread = files.unread_ids(&said);
    found = sections(&before.schema, &modules, &[], false)?;
  }
  let mut reports = Vec::new();
  for (_, section) in found {
    reports.push(Rule::new(&before, &after, &section).check()?);
  }
  reports.sort_by(|one, other| text(&one["id"]).cmp(text(&other["id"])));
  let data = data(&before, &after);
  let must = |change: &&Value| matches!(change["action"].as_str(), Some("give" | "refuse"));
  let status = u8::from(reports.iter().any(|one| one["status"] == EDIT) || data.iter().any(|one| must(&one)));
  if format.mode != Mode::Json && !format.is_local() && !given.get_flag("json") {
    outside.print(&lines(&reports, &data))?;
    if let Some(unread) = unread {
      outside.print(&format!("Warning · {}\n", text(&unread["why"])))?;
    }
    return Ok(Done::Printed(status));
  }
  let mut answer = Answer {
    status,
    ..Answer::default()
  };
  if status == 1 {
    let file = |given: &str| {
      if std::path::Path::new(given).is_dir() {
        join(given, "schema.toml")
      } else {
        given.to_owned()
      }
    };
    for one in reports.iter().filter(|one| one["status"] == EDIT) {
      for note in list(one, "reasons") {
        let file = file(if note["schema"] == "OLD" { &old } else { &new });
        let action = "Update the rule or amend the proposal.";
        let mut issue = problem(text(&note["reason"]), action, Some(&file), one["id"].as_str());
        issue["line"] = note["line"].clone();
        answer.issues.push(issue);
      }
    }
    for change in data.iter().filter(must) {
      let mut issue = problem(
        text(&change["reason"]),
        "Adapt the data before switching schemas.",
        None,
        None,
      );
      issue["line"] = change["line"].clone();
      answer.issues.push(issue);
    }
  }
  let fields = [
    ("rules", reports.into()),
    ("data", data.into()),
    ("limitations", BLIND.into()),
  ];
  answer.data = fields
    .map(|(name, value)| (name.to_owned(), value))
    .into_iter()
    .collect();
  if let Some(unread) = unread {
    answer.data.insert("unread_ids".into(), unread);
  }
  if format.mode == Mode::Json {
    return Ok(Done::Answer(Box::new(answer)));
  }
  let spaced = Dump {
    spaced: true,
    ..Dump::default()
  };
  outside.print(&(spaced.text(&answer.data.into()) + "\n"))?;
  Ok(Done::Printed(status))
}

fn lines(reports: &[Value], data: &[Value]) -> String {
  let said = |note: &Value| format!("{}:{}  {}", text(&note["schema"]), note["line"], text(&note["reason"]));
  let mut out = Vec::new();
  for rule in reports {
    let mut heading = format!("{}  {}", text(&rule["status"]), text(&rule["id"]));
    for reason in list(rule, "reasons") {
      out.push(format!("{heading}  {}", said(reason)));
      heading = " ".into();
    }
  }
  out.push(if data.is_empty() { "No loader changes." } else { "Data" }.into());
  out.extend(data.iter().map(|change| format!("  {}", said(change))));
  out.push(format!("{BLIND}\n"));
  out.join("\n")
}

struct Side {
  side: &'static str,
  schema: Schema,
}

impl std::ops::Deref for Side {
  type Target = Schema;

  fn deref(&self) -> &Schema {
    &self.schema
  }
}

impl Side {
  /// A note at the line of a declaration.
  fn at(&self, key: &str, part: &str, reason: impl Into<String>) -> Value {
    let (kind, rest) = key.split_at(key.find('.').unwrap_or(key.len()));
    let key = format!("{}{rest}", self.class(kind));
    let line = self.line(&format!("{key}.{part}")).or_else(|| self.line(&key));
    let line = line.cloned().unwrap_or(1.into());
    json!({"schema":self.side,"line":line,"subject":key,"attribute":part,"reason":reason.into()})
  }
}

fn key(column: &Value) -> String {
  format!("{}.{}", text(&column["owner"]), text(&column["name"]))
}

fn holds(column: &Value) -> String {
  let what = text(&column["type"]);
  if truthy(&column["link"]) {
    if truthy(&column["reverse_of"]) {
      return format!("reverse of {what}.{}", text(&column["reverse_of"]));
    }
    let many = if column["link"] == "one" {
      "one link to"
    } else {
      "several links to"
    };
    return format!("{many} {what}");
  }
  if truthy(&column["choices"]) {
    return "choice".into();
  }
  match what {
    "int" => "whole number",
    "float" => "number",
    "bool" => "yes or no",
    "str" => "text",
    other => other,
  }
  .into()
}

fn part(column: &Value) -> &'static str {
  match column["link"].as_str() {
    Some("one") => "link",
    Some("several") => "links",
    _ if truthy(&column["choices"]) => "choice",
    _ => "holds",
  }
}

fn set(of: BTreeSet<&str>) -> BTreeSet<String> {
  of.into_iter().map(str::to_owned).collect()
}

/// Entries of the first list that the second one lacks, sorted.
fn missing(of: &Value, from: &Value) -> Vec<String> {
  let all = |value: &Value| -> BTreeSet<String> {
    let all = value.as_array().into_iter().flatten();
    all.map(|one| text(one).to_owned()).collect()
  };
  all(of).difference(&all(from)).cloned().collect()
}

struct Rule<'a> {
  old: &'a Side,
  new: &'a Side,
  section: &'a Value,
  rule: &'a Value,
  notes: Vec<Value>,
  status: &'static str,
  scope: BTreeSet<String>,
  columns: BTreeSet<String>,
  units: BTreeSet<(String, String)>,
}

impl<'a> Rule<'a> {
  fn new(old: &'a Side, new: &'a Side, section: &'a Value) -> Self {
    let units = list(section, "units").iter();
    Self {
      old,
      new,
      section,
      rule: &section["rule"],
      notes: Vec::new(),
      status: FITS,
      scope: BTreeSet::new(),
      columns: BTreeSet::new(),
      units: units.map(|one| (text(&one[0]).into(), text(&one[1]).into())).collect(),
    }
  }

  /// Something to look at.
  fn look(&mut self, note: Value) {
    if !self.notes.contains(&note) {
      self.notes.push(note);
    }
    if self.status == FITS {
      self.status = LOOK;
    }
  }

  /// Something that keeps the rule from building.
  fn edit(&mut self, note: Value) {
    self.look(note);
    self.status = EDIT;
  }

  fn note(&mut self, note: Value, edit: bool) {
    if edit { self.edit(note) } else { self.look(note) }
  }

  fn check(mut self) -> Result<Value, String> {
    let (old, section, rule) = (self.old, self.section, self.rule);
    let subject = text(&rule["kind"]);
    let ends = old.ends(rule);
    if truthy(&rule["link"]) {
      self.read(subject, text(&rule["link"]));
    }
    self.scope.extend(ends.iter().cloned());
    self
      .scope
      .extend(list(section, "kinds").iter().map(|kind| text(kind).to_owned()));
    if truthy(&section["search"]) {
      self.scope.extend(old.searched(&section["search"]));
    }
    self.limits(&ends)?;
    for one in list(section, "properties") {
      self.read(text(&one[0]), text(&one[1]));
    }
    for name in section["measures"].as_object().into_iter().flatten().map(|one| one.0) {
      self.measure(name);
    }
    for slot in list(section, "slots") {
      let Some(column) = slot.as_u64().and_then(|slot| old.slots.get(&slot)) else {
        return Err(format!("unknown property number {slot} in {}", text(&rule["id"])));
      };
      self.read(text(&column["owner"]), text(&column["name"]));
    }
    for kind in self.scope.clone() {
      self.cover(&kind);
    }
    self.examples();
    for (quantity, unit) in self.units.clone() {
      self.conversion(&quantity, &unit)?;
    }
    self.uncertain();
    if self.notes.is_empty() {
      self.notes.push(self.new.at(subject, "", "Nothing it reads changed."));
    }
    Ok(json!({"id":rule["id"],"status":self.status,"reasons":self.notes}))
  }

  /// An embedded number computed at run time identifies no single column.
  /// Only report changed candidates, and never claim a definite read.
  fn uncertain(&mut self) {
    let words = list(self.section, "uncertain");
    let (old, new) = (self.old, self.new);
    if words.iter().any(|word| word == "near") {
      let has_drawing = |kind: &str| {
        let mut columns = old.fields[kind].values();
        columns.any(|one| is_drawing(one) && !truthy(&one["link"]))
      };
      let others = old
        .kinds
        .keys()
        .filter(|kind| !self.scope.contains(*kind) && has_drawing(kind));
      for kind in others.cloned().collect::<Vec<_>>() {
        let (before, after) = (old.below(&kind), new.below(&kind));
        for table in after.difference(&before) {
          let why = format!("A search may cover {kind}, which now includes {table}.");
          self.look(new.at(table, "is", why));
        }
        if !before.is_subset(&after) {
          let why = format!("A search may cover {kind}. Check its changed population.");
          self.look(old.at(&kind, "", why));
        }
      }
    }
    for column in old.slots.values() {
      let key = key(column);
      if self.columns.contains(&key) || !possible(column, words) {
        continue;
      }
      let now = new.column(text(&column["owner"]), text(&column["name"]));
      if now.is_null() {
        let why = format!(
          "A compiled read may use {key}, which is gone. {}",
          self.replacement(column)
        );
        self.look(old.at(&key, "", why));
        continue;
      }
      let mut renumbered = column.clone();
      renumbered["number"] = now["number"].clone();
      if renumbered != *now {
        let why = format!("A compiled read may use {key}. Check the change.");
        self.look(new.at(&key, "", why));
      }
    }
  }

  fn replacement(&self, column: &Value) -> String {
    let kind = text(&column["owner"]);
    let after = self.new.fields.get(kind).into_iter().flatten().map(|one| one.0);
    let added: Vec<_> = after
      .filter(|name| !self.old.fields[kind].contains_key(*name))
      .collect();
    if let [name] = added[..] {
      return format!("Check whether to write {kind}.{name} instead.");
    }
    "Use a current property or restore it.".into()
  }

  fn cover(&mut self, kind: &str) {
    let (old, new) = (self.old, self.new);
    if !new.kinds.contains_key(kind) {
      let why = format!("{kind} is gone. Name a current kind or restore {kind}.");
      self.edit(old.at(kind, "", why));
      return;
    }
    let (before, after) = (old.below(kind), new.below(kind));
    for table in after.difference(&before) {
      let why = format!("{kind} now includes {table}. Check whether the rule applies.");
      self.look(new.at(table, "is", why));
    }
    for table in before.difference(&after).filter(|table| **table != kind) {
      let why = format!("{kind} no longer includes {table}. Check the rule's scope.");
      self.look(old.at(table, "", why));
    }
    let mut names: BTreeSet<_> = before.intersection(&after).copied().collect();
    names.insert(kind);
    for name in names {
      let (was, now) = (&old.kinds[name], &new.kinds[name]);
      self.about(name, was, now);
      for parent in list(was, "is").iter().filter(|parent| list(now, "is").contains(parent)) {
        let parent = text(parent);
        self.about(parent, &old.kinds[parent], &new.kinds[parent]);
      }
      if was["is"] != now["is"] {
        let (was, now) = (repr(&was["is"]), repr(&now["is"]));
        let why = format!("{name} changed parents from {was} to {now}. Check inherited reads.");
        self.look(new.at(name, "is", why));
      }
      // Owner methods and the default pin need no property import.
      let drawings = |side: &'a Side| {
        let columns = side.fields[name].iter();
        columns.filter(|(_, one)| is_drawing(one) && !truthy(&one["link"]))
      };
      for (column, _) in drawings(old) {
        self.read(name, column);
      }
      for (column, one) in drawings(new).filter(|(column, _)| !old.fields[name].contains_key(*column)) {
        self.look(new.at(
          &key(one),
          "",
          format!("{name} now has a drawing {column}. Check the pin."),
        ));
      }
    }
  }

  fn about(&mut self, key: &str, was: &Value, now: &Value) {
    if was["about"] != now["about"] {
      let (was, now) = (repr(&was["about"]), repr(&now["about"]));
      let note = self
        .new
        .at(key, "about", format!("{key} about changed from {was} to {now}"));
      self.look(note);
    }
  }

  fn read(&mut self, kind: &str, name: &str) {
    let (old, new) = (self.old, self.new);
    let was = old.column(kind, name);
    let key = key(was);
    if !self.columns.insert(key.clone()) {
      return;
    }
    let of = text(&was["type"]);
    if truthy(&was["link"]) {
      self.scope.insert(of.to_owned());
      if truthy(&was["reverse_of"]) {
        self.read(of, text(&was["reverse_of"]));
      }
    }
    if truthy(&was["unit"]) && !truthy(&was["datum"]) {
      self.units.insert((of.to_owned(), text(&was["unit"]).to_owned()));
    }
    let now = new.column(text(&was["owner"]), name);
    if now.is_null() {
      let why = format!("{key} is gone. {}", self.replacement(was));
      self.edit(old.at(&key, "", why));
      return;
    }
    let place = self::key(now);
    if now["owner"] != was["owner"] {
      let owner = text(&now["owner"]);
      let why = format!("{key} is now declared by {owner}. Check inherited reads.");
      self.look(new.at(&place, "", why));
    }
    let (before, after) = (holds(was), holds(now));
    if before != after {
      let why = if was["link"] == "one" && now["link"] == "several" {
        format!("{key} now takes several ids. Loop over {key} and handle an empty list.")
      } else if now["type"] == "line_maybe_z" {
        format!("{key} changed from {before} to {after}. Handle an unmeasured height at each vertex.")
      } else {
        format!("{key} changed from {before} to {after}. Read {after} instead.")
      };
      self.edit(new.at(&place, part(now), why));
      return;
    }
    self.about(&key, was, now);
    self.choices(&key, name, was, now);
    self.attributes(&key, was, now);
  }

  fn choices(&mut self, key: &str, name: &str, was: &Value, now: &Value) {
    for choice in missing(&now["choices"], &was["choices"]) {
      let why = format!(
        "{key} now allows {}. Check the default case and limits.",
        quoted(&choice)
      );
      self.look(self.new.at(key, "choice", why));
    }
    for choice in missing(&was["choices"], &now["choices"]) {
      let mut exceptions = list(self.rule, "exceptions").iter();
      // Format 4 marks a text that cannot be a reason, such as an empty one.
      let used = list(self.section, "texts")
        .iter()
        .any(|one| *one == choice || one["literal"] == choice)
        || exceptions.any(|one| one["where"][name] == choice);
      let why = format!(
        "{key} lost {}. Update cases, exceptions and examples that name it.",
        quoted(&choice)
      );
      self.note(self.new.at(key, "choice", why), used);
    }
  }

  fn attributes(&mut self, key: &str, was: &Value, now: &Value) {
    for name in [
      "optional",
      "required",
      "unit",
      "datum",
      "severity",
      "height_severity",
      "at_least",
    ] {
      let usual = if name == "severity" {
        json!("error")
      } else {
        json!(false)
      };
      let of = |column: &Value| column.get(name).unwrap_or(&usual).clone();
      let (before, after) = (of(was), of(now));
      if before == after {
        continue;
      }
      let on = truthy(&after);
      let (part, why, edit) = match name {
        "optional" if on => ("may_be_none", format!("{key} now allows none. Handle null."), true),
        "optional" => {
          let why = format!("{key} no longer allows none. Remove the null case.");
          ("may_be_none", why, true)
        }
        "required" => {
          let file = text(&self.section["files"][0]);
          let edit = is_drawing(was) || file.ends_with(".rs");
          let (state, hint) = if on {
            ("required", " Read it directly.")
          } else {
            ("optional", " Handle a missing value.")
          };
          let hint = if edit { hint } else { "" };
          (name, format!("{key} is now {state}.{hint}"), edit)
        }
        _ => {
          let why = format!("{key} {name} changed from {} to {}.", plain(&before), plain(&after));
          (name, why, false)
        }
      };
      self.note(self.new.at(key, part, why), edit);
    }
  }

  fn limits(&mut self, ends: &[String]) -> Result<(), String> {
    let (old, new, rule) = (self.old, self.new, self.rule);
    let by = selectors(rule);
    let order = |side: &'a Side| -> Vec<&'a str> { list(&side.layout, "limits_by").iter().map(text).collect() };
    let (before, after) = (order(old), order(new));
    for name in by.iter().filter(|name| !after.contains(name)) {
      let why = format!("Restore {name} in limits_by or rewrite the exception.");
      self.edit(old.at("limits_by", "", why));
    }
    let used = |all: &[&'a str]| -> Vec<&'a str> { all.iter().copied().filter(|name| by.contains(name)).collect() };
    if by.iter().all(|name| after.contains(name)) && used(&before) != used(&after) {
      let why = "The order in limits_by changed. Check which exception wins.";
      self.look(new.at("limits_by", "", why));
    }
    let kinds: BTreeSet<_> = ends.iter().flat_map(|end| old.below(end)).collect();
    let added: BTreeSet<_> = after.iter().filter(|name| !before.contains(name)).copied().collect();
    for kind in kinds {
      for name in &by {
        let (was, now) = (old.column(kind, name), new.column(kind, name));
        if !was.is_null() {
          self.read(kind, name);
          if truthy(&was["link"]) {
            self.enclosing(text(&was["type"]));
          }
        } else if !now.is_null() {
          let why = format!("The exception now tests {kind}.{name} too. Check the limit on this end.");
          self.look(new.at(&key(now), "", why));
        }
      }
      for name in added.iter().filter(|name| !new.column(kind, name).is_null()) {
        let why = format!("limits_by now allows {kind}.{name}. Check local limits.");
        self.look(new.at("limits_by", "", why));
      }
    }
    let limits = limits(rule);
    for limit in limits.chain(list(rule, "ends")) {
      self.limit(limit)?;
    }
    Ok(())
  }

  fn limit(&mut self, limit: &Value) -> Result<(), String> {
    let (old, new) = (self.old, self.new);
    let value = &limit["value"];
    if value.is_object() {
      let unit = (text(&value["of"]).to_owned(), text(&value["unit"]).to_owned());
      self.units.insert(unit);
    } else if let Some(of) = limit["of"].as_str().filter(|of| !of.is_empty()) {
      for unit in units(old, of).keys() {
        let ending = format!("_{}", unit.replace('/', "_per_").to_lowercase());
        if text(&limit["name"]).ends_with(&ending) {
          self.units.insert((of.to_owned(), unit.clone()));
        }
      }
    }
    if let Some(shared) = limit["shared"].as_str().filter(|shared| !shared.is_empty()) {
      let (was, now) = (&old.layout["shared"][shared], &new.layout["shared"][shared]);
      let key = format!("shared.{shared}");
      if was == now {
      } else if now.is_null() || was["of"] != now["of"] {
        let why = format!("Restore {key} or name a shared value in {}.", plain(&was["of"]));
        self.edit(old.at(&key, "", why));
      } else {
        let why = format!("{key} changed. Check the limit and its range.");
        self.look(new.at(&key, "", why));
      }
    }
    Ok(())
  }

  fn enclosing(&mut self, target: &str) {
    for table in set(self.old.below(target)) {
      let (before, after) = (self.old.parent(&table), self.new.parent(&table));
      if let Some(before) = before {
        self.read(&table, before);
      }
      if let Some(after) = after.filter(|after| before != Some(*after)) {
        let key = key(self.new.column(&table, after));
        let why = format!("Limits now follow {key}. Check the enclosing place.");
        self.look(self.new.at(&key, "", why));
      }
    }
  }

  fn conversion(&mut self, quantity: &str, unit: &str) -> Result<(), String> {
    let of = |side: &Side| units(side, quantity).get(unit).and_then(Value::as_f64);
    let Some(was) = of(self.old) else {
      return Err(format!("unknown unit {quantity}.{unit} in the old build"));
    };
    match of(self.new) {
      None => {
        let why = format!("Restore {quantity}.{unit} or convert the value and rename the unit.");
        self.edit(self.old.at(quantity, "units", why));
      }
      Some(now) if now.to_bits() != was.to_bits() => {
        let (now, was) = (general(now), general(was));
        let why = format!("{quantity}.{unit} counts {now} instead of {was} base units. Check conversions.");
        self.look(self.new.at(quantity, "units", why));
      }
      Some(_) => {}
    }
    Ok(())
  }

  fn measure(&mut self, name: &str) {
    let (old, new) = (self.old, self.new);
    let key = format!("measure {name}");
    let (was, now) = (&old.layout["measures"][name], &new.layout["measures"][name]);
    if now.is_null() {
      let why = format!("Restore {name} or replace the call to it.");
      self.edit(old.at(&key, "", why));
      return;
    }
    self.about(&key, was, now);
    for part in ["takes", "gives", "may_be_none", "names"] {
      if was[part] == now[part] {
        continue;
      }
      let note = if part == "may_be_none" {
        let (part, result) = if truthy(&now[part]) {
          (part, "can now return None")
        } else {
          ("gives", "must now return a value")
        };
        let why = format!("{name} {result}. Update the measurement implementation and its callers.");
        new.at(&key, part, why)
      } else {
        let (was, now) = (plain(&was[part]), plain(&now[part]));
        new.at(
          &key,
          part,
          format!("{name} changed {part} from {was} to {now}. Update the call."),
        )
      };
      self.edit(note);
    }
    self.scope.extend(old.measured(name));
  }

  /// Examples can supply a property that no path through judge reads.
  fn examples(&mut self) {
    let (old, new) = (self.old, self.new);
    let things = list(self.section, "examples")
      .iter()
      .flat_map(|one| list(one, "things"));
    for row in things {
      let kind = text(&row["kind"]);
      if !new.kinds.contains_key(kind) {
        if !self.scope.contains(kind) {
          let why = format!("{kind} is gone. Draw a current kind in the examples.");
          self.edit(old.at(kind, "", why));
        }
        continue;
      }
      for (name, value) in row["values"].as_object().into_iter().flatten() {
        let (was, now) = (old.column(kind, name), new.column(kind, name));
        if was.is_null() {
          continue;
        }
        let choices = list(now, "choices");
        let lost = !value.is_null() && !choices.is_empty() && !choices.contains(value);
        if !now.is_null() && holds(was) == holds(now) && !lost {
          continue;
        }
        if self.columns.contains(&key(was)) {
          if lost {
            self.status = EDIT;
          }
        } else if now.is_null() {
          let why = format!("Remove or rename {kind}.{name} in the examples.");
          self.edit(old.at(&key(was), "", why));
        } else {
          let why = format!("Update {kind}.{name} in the examples to match {}.", holds(now));
          self.edit(new.at(&key(now), part(now), why));
        }
      }
    }
  }
}

/// Compare the columns a loader writes, including inherited ones but not
/// reverse links.
fn data(old: &Side, new: &Side) -> Vec<Value> {
  let mut loader = Loader {
    old,
    new,
    notes: Vec::new(),
  };
  for table in old.tables.difference(&new.tables) {
    let choices: Vec<_> = new.below(table).into_iter().collect();
    let hint = if choices.is_empty() {
      "Move or remove that table.".to_owned()
    } else {
      format!("Move rows to {}.", choices.join(", "))
    };
    let why = format!("Maps with the {table} table are refused. {hint}");
    loader.add("refuse", old.at(table, "", why));
  }
  for table in &new.tables {
    loader.table(table);
  }
  loader.notes
}

struct Loader<'a> {
  old: &'a Side,
  new: &'a Side,
  notes: Vec<Value>,
}

impl Loader<'_> {
  fn add(&mut self, action: &str, note: Value) {
    let mut fields = Map::from_iter([("action".to_owned(), action.into())]);
    fields.extend(note.as_object().cloned().unwrap_or_default());
    self.notes.push(fields.into());
  }

  fn table(&mut self, table: &str) {
    let (old, new) = (self.old, self.new);
    let known = old.tables.contains(table);
    let mut previous = table;
    if !known {
      let mut parents = list(&new.kinds[table], "is").iter().map(text);
      previous = parents.find(|parent| old.tables.contains(*parent)).unwrap_or(table);
      self.add(
        "table",
        new.at(table, "", format!("Supply {table} as [] if known empty.")),
      );
    }
    let written = |side: &Side, table: &str| -> BTreeSet<String> {
      let fields = side.fields.get(table).into_iter().flatten();
      let fields = fields.filter(|(_, one)| !truthy(&one["reverse_of"]));
      fields.map(|(name, _)| name.clone()).collect()
    };
    let (before, after) = (written(old, previous), written(new, table));
    for name in before.union(&after) {
      let column = format!("{table}.{name}");
      let was = if before.contains(name) {
        old.column(previous, name)
      } else {
        &Value::Null
      };
      if !after.contains(name) {
        let units = if truthy(&was["unit"]) && !truthy(&was["datum"]) {
          format!(" Remove units.{column} too.")
        } else {
          String::new()
        };
        let why = format!("Stop giving {column}. Rows with it are refused.{units}");
        self.add("refuse", old.at(&key(was), "", why));
        continue;
      }
      let now = new.column(table, name);
      self.presence(&column, was, now, known, now["owner"] == table);
      if !was.is_null() {
        self.values(&column, was, now);
      }
    }
  }

  /// Whether rows must or may give the column.
  fn presence(&mut self, column: &str, was: &Value, now: &Value, known: bool, own: bool) {
    let key = key(now);
    let (before, after) = (truthy(&was["required"]), truthy(&now["required"]));
    if after && !before {
      let reason = if truthy(&now["link"]) {
        "Rows without at least one written id give schema.required_link and are refused."
      } else if now["type"] == "int" {
        "Missing counts give schema.required."
      } else {
        "Rows without it are refused."
      };
      let why = format!("Give {column} ({}). {reason}", holds(now));
      self.add(if known { "give" } else { "table" }, self.new.at(&key, "required", why));
    } else if was.is_null() && (known || own) {
      let why = format!("May omit {column} ({}).", holds(now));
      self.add("may_omit", self.new.at(&key, "", why));
    } else if before && !after {
      let why = format!("May stop giving {column}.");
      self.add("may_omit", self.new.at(&key, "required", why));
    }
  }

  /// What the values of a column in both schemas have to become.
  fn values(&mut self, column: &str, was: &Value, now: &Value) {
    let (old, new) = (self.old, self.new);
    let key = key(now);
    if truthy(&now["choices"]) {
      for value in missing(&was["choices"], &now["choices"]) {
        let why = format!("Rows with {column} = {} are refused.", quoted(&value));
        self.add("refuse", new.at(&key, "choice", why));
      }
    }
    let linked = truthy(&was["link"]) && truthy(&now["link"]);
    if linked {
      let (before, after) = (old.below(text(&was["type"])), new.below(text(&now["type"])));
      let lost = before.difference(&after).filter(|table| new.tables.contains(**table));
      let lost: Vec<_> = lost.copied().collect();
      if !lost.is_empty() {
        let (lost, to) = (lost.join(", "), text(&now["type"]));
        let why = format!("Rows linking {column} to {lost} are refused. Link to {to}.");
        self.add("refuse", new.at(&key, part(now), why));
      }
    }
    if holds(was) != holds(now) && !(linked && was["link"] == now["link"]) {
      let (action, why) = representation(column, was, now);
      self.add(action, new.at(&key, part(now), why));
    }
    self.units(column, was, now);
    if truthy(&was["datum"]) && truthy(&now["datum"]) && was["datum"] != now["datum"] {
      let (was, now) = (text(&was["datum"]), text(&now["datum"]));
      let why = format!("Refer {column} heights to {now} instead of {was}.");
      self.add("convert", new.at(&key, "datum", why));
    }
    if was["optional"] != now["optional"] && was["link"] == now["link"] {
      let meaning = if truthy(&now["optional"]) { "none" } else { "unknown" };
      let why = format!("A null {column} now means {meaning}.");
      self.add("check", new.at(&key, "may_be_none", why));
    }
    if now["at_least"].as_i64() > was["at_least"].as_i64() {
      let why = format!("Fewer than {} links in {column} can give a gap.", now["at_least"]);
      self.add("check", new.at(&key, "at_least", why));
    }
  }

  fn units(&mut self, column: &str, was: &Value, now: &Value) {
    let (old, new) = (self.old, self.new);
    let key = key(now);
    let (before, after) = (text(&was["unit"]), text(&now["unit"]));
    let quantity = text(&was["type"]);
    let of = |side: &Side, quantity: &str, unit: &str| side.layout["quantities"][quantity][unit].as_f64();
    if !before.is_empty() && !after.is_empty() && before != after {
      if truthy(&was["datum"]) && truthy(&now["datum"]) {
        let lengths = of(old, "Length", before).zip(of(new, "Length", after));
        let factor = general(lengths.map_or(f64::NAN, |(before, after)| before / after));
        let why = format!("Multiply {column} heights by {factor} ({before} to {after}).");
        self.add("convert", new.at(&key, "unit", why));
      } else if was["type"] == now["type"] {
        let why = format!("{column} now uses {after}. Keep the actual unit in units.{column}.");
        self.add("convert", new.at(&key, "unit", why));
      }
    }
    if was["type"] != now["type"] || before.is_empty() || truthy(&was["datum"]) {
      return;
    }
    for (unit, factor) in old.layout["quantities"][quantity].as_object().into_iter().flatten() {
      let factor = factor.as_f64().unwrap_or_default();
      match of(new, quantity, unit) {
        None => {
          let why = format!("Convert {column} from {unit}. That unit now gives schema.invalid_unit.");
          self.add("convert", old.at(quantity, "units", why));
        }
        Some(now) if now.to_bits() != factor.to_bits() => {
          let (now, was) = (general(now), general(factor));
          let why = format!("Check {column} in {unit}. Each {unit} now counts {now} instead of {was}.");
          self.add("convert", new.at(quantity, "units", why));
        }
        Some(_) => {}
      }
    }
  }
}

/// The units of a quantity in base units. A schema only lists those that a
/// column or a measurement of its own uses.
fn units(side: &Side, quantity: &str) -> Map<String, Value> {
  let own = side.layout["quantities"][quantity].as_object().cloned();
  own.unwrap_or_else(|| {
    let scales = loxodrome_digest::units::scales(quantity).unwrap_or_default();
    scales
      .iter()
      .map(|&(unit, count)| (unit.to_owned(), count.into()))
      .collect()
  })
}

fn representation(column: &str, was: &Value, now: &Value) -> (&'static str, String) {
  if truthy(&was["link"]) && truthy(&now["link"]) {
    return if was["link"] == "one" && now["link"] == "several" {
      ("check", format!("Give a list for {column}. A single id still works."))
    } else {
      (
        "refuse",
        format!("Rows with several ids in {column} are refused. Give one."),
      )
    };
  }
  let height = match now["type"].as_str() {
    Some("line_maybe_z") => Some("a height or null"),
    Some("line_z") => Some("a height"),
    _ => None,
  };
  if let Some(height) = height.filter(|_| text(&was["type"]).starts_with("line")) {
    let unit = plain(&now["unit"]);
    let why = format!("Give {height} in {unit} at each {column} vertex. Pairs give a height finding.");
    return ("check", why);
  }
  if truthy(&was["choices"]) && now["type"] == "str" {
    return ("check", format!("{column} now accepts free text."));
  }
  if was["type"] == "int" && now["type"] == "float" {
    return ("check", format!("{column} now accepts fractions."));
  }
  let (now, was) = (holds(now), holds(was));
  let why = format!("Give {column} as {now}. Rows with incompatible {was} values are refused.");
  ("refuse", why)
}

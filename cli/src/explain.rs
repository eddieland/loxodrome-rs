//! `explain`: judge one key again and show what its answer rests on.

mod facts;
mod page;
mod text;

use std::fs;
use std::path::Path;

use clap::ArgMatches;
use loxodrome_host::keep::Run;
use loxodrome_host::says;
use loxodrome_profile::explain::{kept, run as judge};
use serde_json::{Map, Value, json};

pub use self::facts::list;
use self::facts::list_mut;
use crate::envelope::Answer;
use crate::folder::{Folder, join};
use crate::format::{Format, Mode};
use crate::spelling::{Dump, path, read_file, truthy};
use crate::{Done, Failure, replay};

/// Where one key can be judged: on files, or in a kept run.
type Judge<'a> = dyn Fn(&str) -> Result<Value, String> + 'a;

pub fn run(given: &ArgMatches, format: &Format) -> Result<Done, Failure> {
  let word = |name: &str| given.get_one::<String>(name).map(|word| path(word));
  let key = given.get_one::<String>("key").expect("clap requires a key");
  let (use_, report, rule) = (word("folder").unwrap_or(".".into()), word("report"), word("rule"));
  let html = word("html");
  let map = word("map");
  let result = if let Some(file) = replay::is_named(&use_, report.as_deref()) {
    let alone = map.is_none() && word("profile").is_none() && rule.is_none();
    let run = replay::alone(&file, alone && (report.is_none() || use_ == "."), html.as_deref())?;
    explain_kept(key, &file, &run)?
  } else {
    let (mut folder, mut rule) = (use_, rule);
    let above = |file: &str| {
      let rules = Path::new(file).parent()?;
      rules
        .ends_with("rules")
        .then(|| path(&rules.parent().unwrap_or(rules).display().to_string()))
    };
    if Path::new(&folder).is_file()
      && let Some(parent) = above(&folder)
    {
      rule = Some(std::mem::replace(&mut folder, parent));
    } else if folder == "."
      && let Some(parent) = rule.as_deref().and_then(above)
    {
      folder = parent;
    }
    let call = Call {
      map: map.clone(),
      profile: word("profile"),
      rule,
      report,
      key,
    };
    call.explain(&folder)?
  };
  if let Some(file) = html {
    fs::write(&file, page::page(&result)).map_err(|error| Failure::file(&error, &file))?;
  }
  let status = match result["status"].as_str() {
    Some("refused") => 3,
    Some("stopped") => 1,
    _ => 0,
  };
  let text = if format.mode == Mode::Json {
    let Value::Object(data) = result else {
      unreachable!("an explanation is an object")
    };
    return Ok(Done::Answer(Box::new(Answer {
      status,
      data,
      map,
      ..Answer::default()
    })));
  } else if format.is_local() || given.get_flag("json") {
    Dump {
      indented: true,
      ..Dump::default()
    }
    .text(&result)
  } else {
    text::lines(&result).join("\n")
  };
  crate::print(&(text + "\n"))?;
  Ok(Done::Printed(status))
}

/// Observe the compiled comparison of a kept run.
fn explain_kept(key: &str, file: &str, run: &Run) -> Result<Value, String> {
  let (selected, ids) = parts(key)?;
  let inside = |error: String| format!("Could not inspect the kept run. {error}");
  let mut result = kept(run, &selected, key, None).map_err(inside)?;
  let profile = (!run.profile.is_empty()).then_some("kept profile");
  let named = json!({"format":1,"key":key,"map":file,"profile":profile});
  update(&mut result, named);
  if matches!(result["status"].as_str(), Some("refused" | "schema" | "unknown_rule")) {
    return Ok(result);
  }
  let source: Value = serde_json::from_str(&run.map).map_err(|error| inside(error.to_string()))?;
  let layout = serde_json::from_str(&run.schema).map_err(|error| inside(error.to_string()))?;
  let judge = |rows: &str| {
    let mut changed = source.clone();
    changed["rows"] = serde_json::from_str(rows).map_err(|error| error.to_string())?;
    kept(run, &selected, key, Some(&changed.to_string()))
  };
  details(&mut result, &ids, &source["rows"], &layout, &judge).map_err(inside)?;
  // The original ordinals include rejected rows and edits.
  let ordinal = |item: &Value| item["id"].as_str().and_then(|id| source["ordinals"].get(id)).cloned();
  for answer in list_mut(&mut result, "occurrences") {
    for thing in list_mut(answer, "things") {
      if let Some(row) = ordinal(thing) {
        thing["row"] = row;
      }
    }
    if let Some(missing) = answer.get_mut("missing")
      && let Some(row) = ordinal(missing)
    {
      missing["row"] = row;
    }
  }
  if let Some(stop) = result.get_mut("stop") {
    for item in list_mut(stop, "rows") {
      if let Some(row) = ordinal(item) {
        item["row"] = row;
      }
    }
  }
  Ok(result)
}

struct Call<'a> {
  key: &'a str,
  map: Option<String>,
  profile: Option<String>,
  rule: Option<String>,
  report: Option<String>,
}

impl Call<'_> {
  /// The same evidence for text, JSON and the page.
  fn explain(&self, folder: &str) -> Result<Value, Failure> {
    let chosen = self.rule.as_deref();
    if let Some(rule) = chosen {
      if !Path::new(rule).is_file() {
        return Err(format!("there is no rule {rule}").into());
      }
      if !rule.ends_with(".wasm") {
        return Err(format!("{rule}: lox-rs explains compiled rules. Run lox explain").into());
      }
    }
    let folder = Folder::inspect(folder, chosen.is_some())?;
    let map = folder.map(self.map.as_deref())?;
    if let Some(profile) = self.profile.as_ref().filter(|file| !Path::new(file).is_file()) {
      return Err(format!("there is no profile {profile}").into());
    }
    let (selected, ids) = parts(self.key)?;
    let previous = self.previous(&selected)?;
    let raw = read_file(&map)?;
    let source = |file: &str| Ok::<_, Failure>(json!({"file":file,"text":read_file(file)?}));
    let mut files = json!({});
    if let Some(profile) = &self.profile {
      files["profile"] = source(profile)?;
    }
    // Only the source has lines. What compile wrote is the layout alone.
    if folder.schema.ends_with(".toml") {
      files["schema"] = source(&folder.schema)?;
    }
    let (mut modules, mut times) = (Vec::new(), 1);
    let mut current = Map::new();
    let schema_rule = selected.starts_with("schema.");
    if !schema_rule && let Some((file, module)) = find(&folder, &selected, chosen)? {
      let beside = Path::new(&file).with_extension("toml").display().to_string();
      if Path::new(&beside).is_file() {
        files["override"] = source(&beside)?;
        files["rule"] = files["override"].clone();
      }
      let budgets = loxodrome_schema::budgets(&join(&folder.path, "budgets.toml"))?;
      times = budgets.get(&selected).map_or(1, |budget| budget.times);
      if self.report.is_some() {
        current.insert(
          "version".into(),
          declaration(&file, &module)?["rule"]["version"].clone(),
        );
        current.insert("module".into(), loxodrome_digest::digest(&module).into());
      }
      modules.push(module);
      for file in folder.measures() {
        modules.push(fs::read(file).map_err(|error| Failure::file(&error, file))?);
      }
    }
    let answer = |rows: &str| judge(&folder.layout, rows, self.key, &modules, &files, times);
    let mut result = answer(&raw)?;
    update(
      &mut result,
      json!({"format":1,"key":self.key,"map":map,"profile":self.profile}),
    );
    let left = folder.uncompiled();
    if !schema_rule && !left.is_empty() {
      result["left_out"] = left_out(&left);
    }
    if let Some(report) = self.report.as_ref().filter(|_| !current.is_empty()) {
      let before = |name: &str| previous.get(name).filter(|value| !value.is_null());
      let changed = current
        .iter()
        .filter(|(name, now)| before(name).is_some_and(|was| was != *now));
      let changed: Vec<_> = changed.map(|(name, _)| name.as_str()).collect();
      let warning = if !changed.is_empty() {
        let changed = changed.join(", ");
        Some(format!("{report} used a different build of {selected} ({changed})."))
      } else if previous.is_empty() {
        Some(format!("{report} has no recorded build for {selected}."))
      } else {
        None
      };
      result["build"] = current.into();
      if let Some(warning) = warning {
        result["warning"] = warning.into();
      }
    }
    if result["status"] != "refused" {
      let parse = |text: &str| serde_json::from_str(text).map_err(|error| error.to_string());
      details(&mut result, &ids, &parse(&raw)?, &parse(&folder.layout)?, &answer)?;
    }
    Ok(result)
  }

  /// What a saved report says about the build of this rule.
  fn previous(&self, selected: &str) -> Result<Map<String, Value>, Failure> {
    let Some(report) = &self.report else {
      return Ok(Map::new());
    };
    let saved: Value =
      serde_json::from_str(&read_file(report)?).map_err(|error| format!("{report} is not JSON: {error}"))?;
    let builds = match saved.as_object().map(|saved| saved.get("builds")) {
      Some(None) => return Ok(Map::new()),
      Some(Some(Value::Object(builds))) => builds,
      _ => return Err(format!("{report} is not a judge report").into()),
    };
    match builds.get(selected) {
      None => Ok(Map::new()),
      Some(Value::Object(build)) => Ok(build.clone()),
      Some(_) => Err(format!("invalid build for {selected} in {report}").into()),
    }
  }
}

/// Rules without a module could have any id, so an answer has to name them.
fn left_out(files: &[&String]) -> Value {
  let names: Vec<_> = files.iter().map(|file| file.as_str()).collect();
  let (it, one) = if names.len() == 1 {
    ("it", "It")
  } else {
    ("them", "One")
  };
  let why = format!(
    "Not compiled: {}. This answer leaves {it} out. {one} could be another rule with this id. The wheel compiles Python rules. For Rust or TypeScript use make in a checkout.",
    names.join(", ")
  );
  json!({"files":names,"why":why})
}

fn update(result: &mut Value, fields: Value) {
  if let (Value::Object(result), Value::Object(fields)) = (result, fields) {
    result.extend(fields);
  }
}

fn declaration(file: &str, module: &[u8]) -> Result<Value, String> {
  let said: Value = serde_json::from_str(&says(module)?).map_err(|error| error.to_string())?;
  if said["rule"].is_object() {
    Ok(said)
  } else {
    Err(format!("{file} has no rule declaration"))
  }
}

/// The module of a rule. A matching filename is only a hint, the declared id
/// decides.
fn find(folder: &Folder, selected: &str, chosen: Option<&str>) -> Result<Option<(String, Vec<u8>)>, Failure> {
  if chosen.is_none() {
    let mut files = folder.called(selected)?.into_iter().map(String::as_str);
    if let (Some(last), true) = (files.next_back(), files.len() > 0) {
      let first = files.collect::<Vec<_>>().join(", ");
      return Err(
        format!("The id {selected} is not clear because {first} and {last} share it. Choose one with --rule FILE.")
          .into(),
      );
    }
  }
  let mut files: Vec<_> = chosen.map_or_else(
    || folder.judged().into_iter().cloned().collect(),
    |file| vec![file.to_owned()],
  );
  let hint = selected.replace('.', "_");
  files.sort_by_key(|file| Path::new(file).file_stem().is_none_or(|stem| *stem != *hint));
  for file in &files {
    let module = fs::read(file).map_err(|error| Failure::file(&error, file))?;
    if declaration(file, &module)?["rule"]["id"] == selected {
      return Ok(Some((file.clone(), module)));
    }
  }
  Ok(None)
}

fn details(result: &mut Value, ids: &[String], data: &Value, layout: &Value, judge: &Judge) -> Result<(), String> {
  if let Some(stop) = result.get_mut("stop").filter(|stop| stop.get("example").is_none()) {
    for row in list_mut(stop, "rows") {
      let table = row["kind"].as_str().unwrap_or_default();
      let mut all = list(data, table).iter().enumerate();
      if let Some((n, item)) = all.find(|(_, item)| item.is_object() && item["id"] == row["id"]) {
        let mut values = item.as_object().cloned().unwrap_or_default();
        values.shift_remove("id");
        row["row"] = (n + 1).into();
        row["values"] = values.into();
      }
    }
  }
  if matches!(
    result["status"].as_str(),
    Some("refused" | "schema" | "unknown_rule" | "stopped")
  ) {
    return Ok(());
  }
  facts::complete(result, ids, data, layout);
  if result["status"] == "gap"
    && let [answer] = list_mut(result, "occurrences")
    && let Some(outcomes) = alternatives(answer, data, layout, judge)?
  {
    answer["alternatives"] = outcomes;
  }
  Ok(())
}

/// Try one missing flag or small choice on copies. Other jobs can still stop
/// the rule.
fn alternatives(answer: &Value, data: &Value, layout: &Value, judge: &Judge) -> Result<Option<Value>, String> {
  let missing = &answer["missing"];
  let (Some(row), Some(name)) = (missing["row"].as_u64(), missing["property"].as_str()) else {
    return Ok(None);
  };
  if answer["gap"]["reason"] != "missing_value" {
    return Ok(None);
  }
  let table = missing["kind"].as_str().unwrap_or_default();
  let index = usize::try_from(row).unwrap_or_default().saturating_sub(1);
  if data[table][index].get(name).is_some() {
    return Ok(None);
  }
  let kinds = list(layout, "kinds");
  let of = |table: &str| kinds.iter().find(|kind| kind["name"] == table).unwrap_or(&Value::Null);
  let parents = list(of(table), "is").iter().filter_map(Value::as_str);
  let mut columns = std::iter::once(table)
    .chain(parents)
    .flat_map(|kind| list(of(kind), "properties"));
  let Some(column) = columns.find(|column| column["name"] == name) else {
    return Ok(None);
  };
  let mut values = if column["type"] == "bool" {
    vec![json!(false), json!(true)]
  } else {
    list(column, "choices").to_vec()
  };
  if values.is_empty() || values.len() > 4 {
    return Ok(None);
  }
  if truthy(&column["optional"]) {
    values.push(Value::Null);
  }
  let mut outcomes = Vec::new();
  for value in values {
    let mut changed = data.clone();
    changed[table][index][name] = value.clone();
    let trial = judge(&changed.to_string())?;
    let mut outcome = json!({"value":value,"status":trial["status"]});
    if trial["status"] == "gap" {
      outcome["reason"] = trial["occurrences"][0]["gap"]["reason"].clone();
    }
    if trial["status"] == "stopped" {
      outcome["why"] = trial["why"].clone();
    }
    outcomes.push(outcome);
  }
  Ok(Some(outcomes.into()))
}

/// The rule and the ids in a key. Reserved characters in an id are decoded
/// exactly once, after splitting.
pub fn parts(key: &str) -> Result<(String, Vec<String>), String> {
  let (identity, station) = key.split_once('#').map_or((key, None), |(one, two)| (one, Some(two)));
  let (judged, targets) = identity
    .split_once('@')
    .map_or((identity, None), |(one, two)| (one, Some(two)));
  if targets.is_some_and(|targets| targets.contains('@'))
    || station.is_some_and(|station| targets.is_none() || !is_station(station))
  {
    return Err("give a comparison key with its exact @target and #station".into());
  }
  let (rule, ids) = judged
    .split_once('/')
    .map_or((judged, None), |(one, two)| (one, Some(two)));
  let ids = ids.into_iter().chain(targets).flat_map(|ids| ids.split('/'));
  let ids: Option<Vec<_>> = ids.map(decoded).collect();
  match (decoded(rule), ids) {
    (Some(rule), Some(ids)) if !rule.is_empty() && !ids.is_empty() => Ok((rule, ids)),
    _ => Err("give a key such as post.near/L/R, escaping %, /, @ and # inside ids".into()),
  }
}

fn is_station(text: &str) -> bool {
  let digits = |text: &str| !text.is_empty() && text.bytes().all(|letter| letter.is_ascii_digit());
  let signed = |text: &str| digits(text.strip_prefix('-').unwrap_or(text));
  match text.split(':').collect::<Vec<_>>()[..] {
    [number] => digits(number),
    [number, lon, lat] => digits(number) && signed(lon) && signed(lat),
    _ => false,
  }
}

fn decoded(text: &str) -> Option<String> {
  let mut pieces = text.split('%');
  let mut out = pieces.next().unwrap_or_default().to_owned();
  for piece in pieces {
    let known = [("25", '%'), ("2F", '/'), ("40", '@'), ("23", '#')];
    let (code, letter) = known.into_iter().find(|(code, _)| piece.starts_with(code))?;
    out.push(letter);
    out += &piece[code.len()..];
  }
  Some(out)
}

#[cfg(test)]
mod tests {
  use super::parts;

  #[test]
  fn keys() {
    let ids = |ids: &[&str]| ids.iter().map(|id| (*id).to_owned()).collect();
    assert_eq!(
      parts("post.near/P%2F%25/Q"),
      Ok(("post.near".into(), ids(&["P/%", "Q"])))
    );
    assert_eq!(
      parts("a.b/P@Q/%2525#0:-3:4"),
      Ok(("a.b".into(), ids(&["P", "Q", "%25"])))
    );
    for wrong in [
      "",
      "a.b",
      "/P",
      "a.b/P@Q@R",
      "a.b/P#0",
      "a.b/P@Q#x",
      "a.b/P@Q#1:2",
      "a.b/%41",
      "a.b/P%",
    ] {
      assert!(parts(wrong).is_err(), "{wrong}");
    }
  }
}

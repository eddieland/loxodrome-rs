//! `report`: capture a whole judgement in a single offline inspection file.

mod data;

use std::fs;
use std::io::Write;
use std::path::Path;

use clap::ArgMatches;
use clap::parser::ValueSource;
use flate2::Compression;
use flate2::write::ZlibEncoder;
use loxodrome_digest::digest;
use loxodrome_host::command::request;
use loxodrome_host::judging::{Request, outcome};
use loxodrome_host::keep::Run;
use loxodrome_host::{Recording, says};
use serde_json::{Map, Value, json};

use self::data::snapshot;
use crate::envelope::Answer;
use crate::explain::{limits, list};
use crate::folder::{Folder, join};
use crate::outcome::{Done, Failure};
use crate::outside::Outside;
use crate::spelling::{Dump, path, tags};
use crate::{brand, replay, spelling};

macro_rules! assets {
  ($($name:literal)*) => {
    [$(include_str!(concat!("../../loxodrome/src/loxodrome/rules/report/", $name))),*].join("\n")
  };
}

/// Payloads beyond this many letters are compressed.
const PLAIN: usize = 3_000_000;

/// Options that need the Python package, which has the MCP client.
pub const PUBLISHING: [&str; 6] = ["to", "address", "title", "artifact", "allow-http", "dry-run"];

pub fn run(given: &ArgMatches, outside: &mut Outside) -> Result<Done, Failure> {
  let word = |name: &str| given.get_one::<String>(name).map(|word| path(word));
  let use_ = word("folder").unwrap_or(".".into());
  let (map, saved, profile) = (word("map"), word("report"), word("profile"));
  let asked = Recording {
    passes: given.get_flag("record-passes"),
    skips: given.get_flag("record-skips"),
  };
  let is_given = |name: &str| given.value_source(name) == Some(ValueSource::CommandLine);
  let call = Call {
    out: word("out").unwrap_or("report.html".into()),
    time: given.get_one::<String>("time").cloned().unwrap_or_default(),
    publish: PUBLISHING.into_iter().any(is_given),
    louvre: is_given("to"),
  };
  if let Some(file) = replay::is_named(&use_, saved.as_deref()) {
    let alone = map.is_none() && profile.is_none() && (saved.is_none() || use_ == ".");
    let run = replay::alone(&file, alone, Some(&call.out))?;
    return call.kept(&file, &run, asked);
  }
  let map = match (map, &saved) {
    (Some(map), _) => map,
    (None, Some(saved)) => Path::new(saved).with_file_name("map.json").display().to_string(),
    (None, None) => return Err("Give the map to judge with --map FILE.".to_owned().into()),
  };
  let folder = Folder::with_sources(&use_)?;
  let map = folder.map(Some(&map))?;
  if let Some(profile) = profile.as_ref().filter(|file| !Path::new(file).is_file()) {
    return Err(format!("there is no profile {profile}").into());
  }
  call.check()?;
  let budgets = Some(join(&folder.path, "budgets.toml")).filter(|file| Path::new(file).is_file());
  folder.separate(&call.out, &[Some(&map), saved.as_ref(), profile.as_ref()], "report")?;
  let aside = folder.set_aside(outside);
  let left = folder.files.left_out(&folder.answered(), None, false);
  if let Some(left) = &left {
    outside.warn(format_args!("Warning · {}\n", left["why"].as_str().unwrap_or_default()));
  }
  let saved = saved.map(|file| read(&file)).transpose()?;
  // A saved report decides what this run records.
  let holds = |name: &str, asked: bool| saved.as_ref().map_or(asked, |saved| saved.contains_key(name));
  let (passes, skips) = (holds("passed", asked.passes), holds("skipped", asked.skips));
  if asked.skips && !skips {
    return Err("This report was saved without --record-skips.".to_owned().into());
  }

  let mut flags = Vec::new();
  for (option, file) in [("--budgets", &budgets), ("--profile", &profile)] {
    flags.extend(file.iter().flat_map(|file| [option.to_owned(), file.clone()]));
  }
  for (option, on) in [("--record-passes", passes), ("--record-skips", skips)] {
    flags.extend(on.then(|| option.to_owned()));
  }
  flags.extend(["--".to_owned(), folder.schema.clone(), map.clone()]);
  flags.extend(folder.left(&aside).cloned());
  let request = Request {
    layout: Some(folder.layout.clone()),
    failed: aside.clone(),
    map_digest: true,
    ..request(flags)?
  };
  let run = outcome(request)?.into_report();
  let raw = fs::read(&map).map_err(|error| Failure::file(&error, &map))?;
  if run["map_digest"] != digest(&raw) {
    let why = "The map changed while it was being judged. Run the report again.";
    return Err(why.to_owned().into());
  }
  if let Some(saved) = saved {
    check(saved, &run)?;
  }
  let (mut rows, mut rules) = (json!({}), json!({}));
  if list(&run, "problems").is_empty() {
    rows = serde_json::from_slice(&raw).map_err(|error| format!("{map}: {error}"))?;
    // Those of the measurements declare no rule.
    let modules = folder.left(&aside);
    let modules: Result<Vec<_>, Failure> = modules
      .map(|file| fs::read(file).map_err(|error| Failure::file(&error, file)))
      .collect();
    rules = declarations(modules?.iter().map(Vec::as_slice), &run["builds"]);
  }
  let layout = serde_json::from_str(&folder.layout).map_err(|error| error.to_string())?;
  let profile = profile.map_or(String::new(), |file| last(&file));
  let mut result = result(&call.out, &run, Some(&map));
  let mut data = snapshot(run, &layout, &rows, rules, None);
  if let Some(left) = left {
    data["left_out"] = left.clone();
    result.data.insert("left_out".into(), left);
  }
  call.finish(data, &map, &profile, result)
}

struct Call {
  out: String,
  time: String,
  publish: bool,
  louvre: bool,
}

impl Call {
  /// Reject the options that belong to publishing before writing a file.
  fn check(&self) -> Result<(), Failure> {
    match (self.louvre, self.publish) {
      (true, _) => Err(Failure::Source(
        "lox-rs alone writes the file and does not publish it.".into(),
      )),
      (false, true) => Err("Use publishing options with --to louvre.".to_owned().into()),
      _ => Ok(()),
    }
  }

  /// Draw only live rows. The original ordinals include rejected rows and
  /// edits.
  fn kept(&self, file: &str, run: &Run, asked: Recording) -> Result<Done, Failure> {
    let inside = |error: String| format!("Could not inspect the kept run. {error}");
    let fresh = run.replay_with(1)?;
    let (same, line) = run.compare(&fresh);
    if !same {
      return Err(line.into());
    }
    self.check()?;
    for (list, option, on) in [
      ("skipped", "--record-skips", asked.skips),
      ("passed", "--record-passes", asked.passes),
    ] {
      if on && fresh.get(list).is_none() {
        return Err(format!("This run was kept without {option}.").into());
      }
    }
    let parse = |text: &str| serde_json::from_str::<Value>(text).map_err(|error| inside(error.to_string()));
    let mut source = json!({});
    let mut rules = json!({});
    if list(&fresh, "problems").is_empty() {
      rules = declarations(run.modules(), &fresh["builds"]);
    }
    if !run.refused() {
      source = parse(&run.map)?;
    }
    let profile = if run.profile.is_empty() { "" } else { "kept profile" };
    let result = result(&self.out, &fresh, None);
    let data = snapshot(
      fresh,
      &parse(&run.schema)?,
      &source["rows"],
      rules,
      Some(&source["ordinals"]),
    );
    self.finish(data, file, profile, result)
  }

  fn finish(&self, mut data: Value, named: &str, profile: &str, result: Answer) -> Result<Done, Failure> {
    let name = Path::new(named).file_stem().unwrap_or_default().to_string_lossy();
    data["name"] = name.into();
    data["profile"] = profile.into();
    data["time"] = self.time.as_str().into();
    fs::write(&self.out, page(&data)).map_err(|error| Failure::file(&error, &self.out))?;
    Ok(Done::Written(Box::new(result)))
  }
}

fn last(file: &str) -> String {
  Path::new(file).file_name().unwrap_or_default().to_string_lossy().into()
}

fn result(out: &str, run: &Value, map: Option<&str>) -> Answer {
  let empty = |name| list(run, name).is_empty();
  let status = if !empty("problems") {
    3
  } else if !empty("stopped") {
    1
  } else if !empty("findings") {
    4
  } else {
    0
  };
  let fields = [
    ("file", out.into()),
    ("findings", list(run, "findings").len().into()),
    ("stopped", run["stopped"].clone()),
    ("problems", run["problems"].clone()),
  ];
  Answer {
    status,
    data: fields
      .map(|(name, value)| (name.to_owned(), value))
      .into_iter()
      .collect(),
    next: matches!(status, 0 | 4).then(|| "lox help explain".to_owned()),
    map: map.map(str::to_owned),
    ..Answer::default()
  }
}

/// All input is in one inert text node. Both hashes cover only packaged
/// sources.
fn page(data: &Value) -> String {
  let style = brand::palette(false) + &assets!("report.css" "list.css" "table.css" "map.css" "sheet.css");
  let script = assets!("report.js" "plan.js" "list.js" "table.js" "map.js" "sheet.js");
  let script = format!("\"use strict\";\n(async () => {{\n{script}\n}})();\n");
  let sorted = Dump {
    sorted: true,
    ..Dump::default()
  };
  let mut payload = sorted.text(data);
  let packed = payload.chars().count() > PLAIN;
  if packed {
    let mut encoder = ZlibEncoder::new(Vec::new(), Compression::default());
    let bytes = encoder.write_all(payload.as_bytes()).and_then(|()| encoder.finish());
    payload = brand::base64(&bytes.expect("memory takes every byte"));
  }
  format!(
    r#"<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; img-src data:; style-src '{}'; script-src '{}'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{} · Inspection</title>{}
<style>{style}</style>
<body class="table">
<noscript>Enable JavaScript to read this inspection.</noscript>
<template id="mark">{}</template>
<template id="snapshot" data-packed="{}">{}</template>
<script>{script}</script>
</body>
</html>
"#,
    brand::sha256(&style),
    brand::sha256(&script),
    spelling::html(data["name"].as_str().unwrap_or_default()),
    brand::favicon(),
    brand::title_mark(),
    u8::from(packed),
    tags(&payload),
  )
}

/// A report of judge, to compare with this run.
fn read(file: &str) -> Result<Map<String, Value>, Failure> {
  let bytes = fs::read(file).map_err(|error| Failure::file(&error, file))?;
  let saved = serde_json::from_slice::<Value>(&bytes);
  let Ok(Value::Object(mut saved)) = saved else {
    return Err(
      "Give a JSON report from lox judge with its recorded builds."
        .to_owned()
        .into(),
    );
  };
  if !saved.get("builds").is_some_and(Value::is_object) {
    return Err(
      "Give a JSON report from lox judge with its recorded builds."
        .to_owned()
        .into(),
    );
  }
  match saved.shift_remove("cli") {
    Some(Value::Object(cli)) if cli.get("page").is_some_and(spelling::truthy) => {
      return Err(
        "This report is a page. Save lox judge with --json --full first."
          .to_owned()
          .into(),
      );
    }
    None | Some(Value::Object(_)) => {}
    Some(_) => {
      return Err(
        "Invalid report metadata. Save lox --json judge again."
          .to_owned()
          .into(),
      );
    }
  }
  saved.shift_remove("unmeasured");
  saved.shift_remove("left_out");
  Ok(saved)
}

fn check(mut saved: Map<String, Value>, run: &Value) -> Result<(), String> {
  let map = &run["map_digest"];
  if saved.get("map_digest").is_some_and(|one| one != map) {
    return Err("The saved run belongs to a different map.".into());
  }
  if saved["builds"] != run["builds"] {
    return Err("The saved run used different rule builds. Use the original folder and map.".into());
  }
  // Older reports carry no map identity. Compare every occurrence as well,
  // including repeated keys, stops, trial results and profile notes.
  saved.insert("map_digest".into(), map.clone());
  if Value::from(saved) != *run {
    return Err("The saved results do not match this map and profile.".into());
  }
  Ok(())
}

/// The text of each rule that judged, and the sense of its limits.
fn declarations<'a>(modules: impl Iterator<Item = &'a [u8]>, builds: &Value) -> Value {
  let mut rules = Map::new();
  for module in modules {
    // The host reports a module that it could not open under stopped.
    let said = says(module)
      .ok()
      .and_then(|text| serde_json::from_str::<Value>(&text).ok());
    let Some(rule) = said.map(|mut said| said["rule"].take()).filter(Value::is_object) else {
      continue;
    };
    let id = rule["id"].as_str().unwrap_or_default();
    if builds[id]["module"] != digest(module) {
      continue;
    }
    let limits = limits(&rule);
    let sense = limits.map(|one| {
      (
        one["name"].as_str().unwrap_or_default().to_owned(),
        one["stricter"].clone(),
      )
    });
    let sense: Map<_, _> = sense.collect();
    let text = rule["text"].as_str().unwrap_or_default();
    rules.insert(id.to_owned(), json!({"text":text,"sense":sense}));
  }
  rules.into()
}

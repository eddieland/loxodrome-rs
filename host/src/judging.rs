//! `lox-judge [--text] [--record-passes] [--cost] [--timings] [--packed]
//! [--spill DIR] [--jobs N|auto] [--rule-steps [ID=]N] [--budgets FILE]
//! [--grants N] [--profile FILE] SCHEMA.json MAP.json MODULE.wasm…`: checks the
//! examples of each rule, judges the map, and prints the report, with `--text`
//! as lines for people. The modules are rules, and the measurements that they
//! call. `--cost` says on the error output what each rule asked of each of them
//! on the map. `--jobs N` judges up to N whole rules at once on the same map.
//! `--rule-steps [ID=]N` lowers the aggregate guest fuel ceiling.
//! `--packed` reads a LOXROW1 file instead of JSON.
//! `--spill DIR` sends batches to scratch files before merging JSON.
//! `--timings` writes one JSON line per stage or rule to stderr. `--budgets` is
//! `budgets.toml`, which says what single rules may take more than others, and
//! why. `--grants 5` sets aside whatever asks there for more than five times
//! the usual; without it each rule gets what it asks for. `--profile` sets
//! limits and severities of the rules for one project. If
//! `some.toml` lies beside `some.wasm`, it holds in place of what the module
//! was built with.
//!
//! A rule that cannot be read, whose examples do not hold, that has the name of
//! another one, or that stops, is set aside: the report says so in `stopped`,
//! and has what the others found. A file that cannot be read has no `rule`
//! there. The command then ends with 1. A rule on trial never does that: what
//! it says stands in `tried`.

use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::Path;

use loxodrome_engine::rows;
use loxodrome_engine::schema::Schema;
use loxodrome_engine::session::{drop_map, with};
use loxodrome_engine::settings::strangers;
use serde_json::{Value, json};

use crate::spill::Spill;
use crate::timing::Clock;
use crate::{Budgets, Host, Measures, Rule, budgets_given, grants_given, profile_given, timed_report};

const USAGE: &str = "usage: lox-judge [--text] [--record-passes] [--cost] [--timings] [--packed] [--spill DIR] [--jobs N|auto] [--rule-steps [ID=]N] [--budgets FILE] [--grants N] [--profile FILE] SCHEMA.json MAP.json MODULE.wasm…\n\
    Exit codes in priority order\n  2  usage or setup error\n  3  refused map (fatal JSON report)\n  1  rule set aside\n  4  findings\n  0  no findings\n\
    Trial rules do not affect status. Check problems, gaps, not_in_data and missing_tables even on 0.";

/// Run the command with the arguments after its name and return its exit
/// status.
pub fn command(given: Vec<String>) -> u8 {
  with_sources(given, &BTreeMap::new())
}

/// As [command], with digests supplied by the builder for this invocation's
/// modules.
pub fn with_sources(mut given: Vec<String>, sources: &BTreeMap<String, String>) -> u8 {
  if given == ["--help"] || given == ["-h"] {
    println!("{USAGE}");
    return 0;
  }
  let before = given.len();
  given.retain(|one| one != "--cost");
  let cost = given.len() < before;
  let before = given.len();
  given.retain(|one| one != "--text");
  let as_text = given.len() < before;
  let before = given.len();
  given.retain(|one| one != "--record-passes");
  let record_passes = given.len() < before;
  let timings = given.iter().any(|one| one == "--timings");
  let has_budgets = given.iter().any(|one| one == "--budgets");
  let mut spill = None;
  let prepare = || {
    if let Some(dir) = crate::value_given(&mut given, "--spill")? {
      if as_text {
        return Err("--spill needs JSON output".into());
      }
      spill = Some(Spill::new(dir)?);
    }
    judge_files(given, sources, cost, record_passes, spill.as_mut())
  };
  match prepare() {
    Ok(mut said) => {
      if said["problems"][0]["fatal"] == true {
        println!("{said:#}");
        return 3;
      }
      let output = timings.then(|| Clock::start(false));
      let findings = !said["findings"][0].is_null() || spill.as_ref().is_some_and(Spill::has_findings);
      if let Some(spill) = &mut spill {
        if let Err(error) = spill.write(&mut said, std::io::stdout().lock()) {
          eprintln!("cannot finish report: {error}");
          return 2;
        }
      } else if as_text {
        print!("{}", lines(&said));
      } else {
        println!("{said:#}");
      }
      if let Some(clock) = output {
        clock.end("write", None);
      }
      if !has_budgets && said["stopped"].to_string().contains("budgets.toml") {
        eprintln!("lox-judge: it reads budgets.toml only if you name it: --budgets FILE");
      }
      // A stopped module already has its explanation in the report.
      if !said["stopped"][0].is_null() {
        1
      } else if findings {
        4
      } else {
        0
      }
    }
    Err(error) => {
      eprintln!("{error}");
      2
    }
  }
}

/// Tie the displayed threshold to its limit and explain a variable breach.
pub(crate) fn describe_limit(limit: &Value, threshold: &str) -> String {
  let name = limit["name"].as_str().unwrap_or_default();
  let (name, threshold) = if let Some(upper) = limit["upper"]["name"].as_str() {
    let unit = threshold.split_once(' ').map_or("", |(_, unit)| unit);
    (
      format!("{name}, {upper}"),
      format!("between {threshold} and {} {unit}", limit["upper"]["value"])
        .trim_end()
        .to_owned(),
    )
  } else {
    (name.to_owned(), threshold.to_owned())
  };
  let threshold = if limit["break_at"] == true {
    format!("{threshold} (equality fails)")
  } else {
    threshold
  };
  let others = limit["alternatives"].as_array().expect("a list of limits");
  let names: Vec<_> = others.iter().filter_map(Value::as_str).collect();
  if limit["certain"] == true {
    if names.is_empty() {
      format!("{threshold} ({name})")
    } else {
      format!("{threshold} ({name}, possibly also {})", names.join(", "))
    }
  } else {
    let mut description = format!("{threshold} ({name}, possible breach). At least one limit is broken.");
    if !names.is_empty() {
      description += &format!(" Other possible breaches include {}.", names.join(", "));
    }
    description
  }
}

/// Qualify the reading in both the judgement and the author's map preview.
pub(crate) fn bound(finding: &Value) -> &'static str {
  match finding["bound"].as_str() {
    Some("lower") => "at least ",
    Some("upper") => "at most ",
    _ => "",
  }
}

fn lines(report: &Value) -> String {
  let mut absent = BTreeSet::new();
  if let Some(tables) = report["missing_tables"].as_object() {
    absent.extend(tables.keys().cloned());
  }
  let text = |value: &Value| value.as_str().map_or_else(|| value.to_string(), str::to_owned);
  let list = |value: &Value| value.as_array().cloned().unwrap_or_default();
  let (mut out, mut sums) = (String::new(), String::new());
  for one in list(&report["notes"]) {
    out += &format!("note: {}: {}\n", text(&one["rule"]), text(&one["text"]));
  }
  for one in list(&report["problems"]) {
    out += &format!("{}\n", text(&one["text"]));
  }
  for (said, on_trial) in [(report, ""), (&report["tried"], ", on trial")] {
    let (findings, gaps, stopped) = (list(&said["findings"]), list(&said["gaps"]), list(&said["stopped"]));
    for one in &stopped {
      let rule = one["rule"].as_str().unwrap_or("a file");
      out += &format!("stopped{on_trial}: {rule}: {}\n", text(&one["why"]));
    }
    for one in &findings {
      let subjects: Vec<_> = list(&one["subjects"]).iter().map(text).collect();
      let at = &one["at"];
      let place = match (at["lon_ndeg"].as_f64(), at["lat_ndeg"].as_f64()) {
        (Some(lon), Some(lat)) => format!("longitude {:.9}°, latitude {:.9}°", lon / 1e9, lat / 1e9),
        _ => "place unknown".to_owned(),
      };
      let unit = format!(" {}", text(&one["unit"]));
      let unit = unit.trim_end();
      let bound = bound(one);
      out += &format!(
        "{}{on_trial}: {}: {}: {place}: {bound}{}{unit}, {} {}\n",
        text(&one["severity"]),
        text(&one["rule"]),
        subjects.join(", "),
        one["measured"],
        if one["limit"]["certain"] == true {
          "the limit is"
        } else {
          "a possible limit is"
        },
        describe_limit(&one["limit"], &format!("{}{unit}", one["limit"]["value"])),
      );
    }
    for one in &gaps {
      let about = text(&one["about"]);
      if one["reason"] == "missing_table" {
        absent.insert(about.clone());
      }
      out += &format!(
        "no verdict{on_trial}: {}: {}: {}{}\n",
        text(&one["rule"]),
        list(&one["subjects"]).iter().map(text).collect::<Vec<_>>().join(", "),
        text(&one["reason"]),
        if about.is_empty() || about == "null" {
          String::new()
        } else {
          format!(" ({about})")
        },
      );
    }
    for (what, count) in said["not_in_data"].as_object().into_iter().flatten() {
      out += &format!("no verdict{on_trial}: {count} times, because the map has no {what}\n");
    }
    if on_trial.is_empty() || findings.len() + gaps.len() + stopped.len() > 0 {
      sums += &format!(
        "findings{on_trial}: {}, without a verdict: {}, rules that stopped: {}\n",
        findings.len(),
        gaps.len(),
        stopped.len()
      );
    }
  }
  for table in absent {
    sums += &format!("The {table} table is absent from the map. Supply it or write \"{table}\": [] if it is empty.\n");
  }
  out + &sums
}

/// Judge the same files for a command that consumes the result in memory.
///
/// # Errors
/// Invalid arguments, configuration or unreadable modules. A refused map
/// gives a report, just as it does on the command line.
pub fn from_files(
  given: Vec<String>,
  sources: &BTreeMap<String, String>,
  cost: bool,
  record_passes: bool,
) -> Result<Value, String> {
  judge_files(given, sources, cost, record_passes, None)
}

fn judge_files(
  mut given: Vec<String>,
  sources: &BTreeMap<String, String>,
  cost: bool,
  record_passes: bool,
  spill: Option<&mut Spill>,
) -> Result<Value, String> {
  let timings = given.iter().any(|one| one == "--timings");
  given.retain(|one| one != "--timings");
  let jobs = match crate::value_given(&mut given, "--jobs")?.as_deref() {
    None => 1,
    Some("auto") => std::thread::available_parallelism().map_or(1, usize::from),
    Some(n) => n
      .parse::<usize>()
      .ok()
      .filter(|&n| n > 0)
      .ok_or("--jobs needs a positive integer or auto")?,
  };
  let mut limits = BTreeMap::new();
  while let Some(value) = crate::value_given(&mut given, "--rule-steps")? {
    let (id, n) = match value.rsplit_once('=') {
      Some(("", _)) => return Err("give a rule id before =".into()),
      Some(pair) => pair,
      None => ("", value.as_str()),
    };
    let steps = n
      .parse::<u64>()
      .ok()
      .filter(|&n| n > 0)
      .ok_or("--rule-steps needs [ID=]N with N positive")?;
    if limits.insert(id.to_owned(), steps).is_some() {
      return Err(format!("repeated --rule-steps for {id:?}"));
    }
  }
  let packed = given.iter().any(|one| one == "--packed");
  given.retain(|one| one != "--packed");
  if packed && !sources.is_empty() {
    return Err("--packed is for compiled modules with lox-judge".into());
  }
  let asked = (budgets_given(&mut given)?, grants_given(&mut given)?);
  let profile = profile_given(&mut given)?;
  let [schema, rows, modules @ ..] = given.as_slice() else {
    return Err(USAGE.into());
  };
  run(
    schema,
    rows,
    (modules, sources),
    Options {
      cost,
      timings,
      packed,
      jobs,
      limits,
      spill,
      record_passes,
    },
    &asked,
    &profile,
  )
}

struct Options<'a> {
  spill: Option<&'a mut Spill>,
  cost: bool,
  timings: bool,
  packed: bool,
  jobs: usize,
  limits: BTreeMap<String, u64>,
  record_passes: bool,
}

fn run(
  schema: &str,
  map_file: &str,
  (modules, sources): (&[String], &BTreeMap<String, String>),
  Options {
    cost,
    timings,
    packed,
    jobs,
    mut limits,
    spill,
    record_passes,
  }: Options<'_>,
  (budgets, grants): &(Budgets, u32),
  profile: &str,
) -> Result<Value, String> {
  let start = || timings.then(|| Clock::start(false));
  let setup = start();
  let text = |name: &str| fs::read_to_string(name).map_err(|error| format!("{name}: {error}"));
  let schema = text(schema)?;
  let layout = Schema::read(&schema)?;
  strangers(profile, &[])?;
  let host = Host::new()?;
  let mut pool = (jobs > 1).then(|| crate::parallel::Pool {
    jobs,
    schema: &schema,
    measures: Vec::new(),
    settings: Vec::new(),
  });
  let (mut measures, mut rules) = (Vec::new(), Vec::new());
  for name in modules {
    let bytes = fs::read(name).map_err(|error| format!("{name}: {error}"))?;
    if Measures::are_in(&bytes) {
      let one = Measures::new(&host, &schema, &bytes).map_err(|error| format!("{name}: {error}"))?;
      if let Some(pool) = &mut pool {
        pool.measures.push((one.0.part.module.clone(), bytes));
      }
      measures.push(one);
    } else {
      rules.push((name, bytes));
    }
  }
  let mut all: Vec<Rule> = Vec::new();
  let (mut aside, mut tried) = (Vec::new(), Vec::new());
  let mut stopped_builds = BTreeMap::new();
  for (name, bytes) in rules {
    let beside = Path::new(name).with_extension("toml");
    let beside = if beside.is_file() {
      text(&beside.to_string_lossy())?
    } else {
      String::new()
    };
    let mut read = Rule::new(&host, &schema, &bytes, &measures);
    if let Ok(rule) = &mut read
      && let Some(source) = sources.get(name)
    {
      rule.build["source"] = source.clone().into();
    }
    let build = read
      .as_ref()
      .ok()
      .map(|rule| (rule.id().to_owned(), rule.build.clone()));
    let read = read.and_then(|mut rule| {
      rule.allow(budgets.get(rule.id()).map_or(1, |budget| budget.times));
      rule.lay(&schema, &beside, profile)?;
      Ok(rule)
    });
    // One that its files do not fit is on no trial: that is the fault of the
    // files.
    let on_trial = read.as_ref().is_ok_and(Rule::is_on_trial);
    let granted = |rule: Rule| match budgets.get(rule.id()) {
      Some(budget) if budget.times > *grants => Err(format!(
        "it asks for {} times the usual budget, and this run grants {grants}. Its reason: {}",
        budget.times, budget.why
      )),
      _ => Ok(rule),
    };
    let read = read.and_then(granted);
    if let Ok(rule) = &read
      && all.iter().any(|other| other.id() == rule.id())
    {
      let list = if on_trial { &mut tried } else { &mut aside };
      list.push(json!({"rule":rule.id(),"why":format!("another rule is called {} too. Give one of them another id", rule.id())}));
      continue;
    }
    match read.and_then(sound) {
      Ok(mut rule) => {
        if cost {
          rule.count();
        }
        if let Some(pool) = &mut pool {
          pool.settings.push(beside);
        }
        all.push(rule);
      }
      Err(why) => {
        let id = build.map(|(id, build)| {
          stopped_builds.insert(id.clone(), build);
          id
        });
        let list = if on_trial { &mut tried } else { &mut aside };
        list.push(json!({ "rule": id, "file": name, "why": format!("{name}: {why}") }));
      }
    }
  }
  let default = limits.remove("");
  for rule in &mut all {
    rule.step_limit = limits.remove(rule.id()).or(default);
  }
  if let Some(id) = limits.keys().find(|id| !stopped_builds.contains_key(*id)) {
    return Err(format!("--rule-steps names no loaded rule {id}"));
  }
  if let Some(clock) = setup {
    clock.end("setup", None);
  }
  let load = start();
  let before_links = || {
    let links = start();
    move || {
      if let Some(clock) = links {
        clock.end("links", None);
      }
    }
  };
  let mut digest = None;
  let map = if packed {
    let opened = fs::File::open(map_file)
      .map_err(|error| format!("{map_file}: {error}"))
      .and_then(|file| rows::packed::open(layout, std::io::BufReader::new(file), before_links));
    match opened {
      Ok(map) => map,
      Err(error) => return Ok(crate::refused(rows::fatal(&error), record_passes)),
    }
  } else {
    let data = match text(map_file) {
      Ok(text) => text,
      Err(error) => return Ok(crate::refused(rows::fatal(&error), record_passes)),
    };
    // Identify the exact bytes even on a refusal, then release the text.
    digest = (!sources.is_empty()).then(|| loxodrome_digest::digest(data.as_bytes()));
    match rows::open(layout, &data, before_links) {
      Ok(map) => map,
      Err(error) => {
        let mut report = crate::refused(rows::refused(&schema, &data, &error), record_passes);
        if let Some(value) = digest {
          report["map_digest"] = value.into();
        }
        return Ok(report);
      }
    }
  };
  if let Some(clock) = load {
    clock.end("load_including_links", None);
    let tree = Clock::start(false);
    map.tree();
    tree.end("tree", None);
  }
  let map = with(|session| session.hold_map(map));
  let said = timed_report(&mut all, profile, record_passes, timings, pool.as_ref(), spill);
  drop_map(map);
  let mut said = said?;
  for (id, build) in stopped_builds {
    if said["builds"][&id].is_null() {
      said["builds"][&id] = build;
    }
  }
  if let Some(notes) = said["notes"].as_array_mut() {
    // It is here, and there is more to say about it.
    notes.retain(|note| aside.iter().chain(&tried).all(|one| one["rule"] != note["rule"]));
  }
  if let Some(stopped) = said["stopped"].as_array_mut() {
    stopped.splice(0..0, aside);
  }
  if let Some(stopped) = said["tried"]["stopped"].as_array_mut() {
    stopped.splice(0..0, tried);
  }
  for rule in &mut all {
    for one in rule.costs() {
      eprintln!(
        "{} asks {}: {} calls, {} words, {} steps, {:.1} µs each",
        rule.id(),
        one.name,
        one.calls,
        one.words,
        one.steps,
        one.time.as_secs_f64() * 1e6 / one.calls.max(1) as f64
      );
    }
  }
  if let Some(value) = digest {
    said["map_digest"] = value.into();
  }
  Ok(said)
}

/// A rule that says what its examples expect.
fn sound(mut rule: Rule) -> Result<Rule, String> {
  let wrong = rule.check()?;
  if wrong.is_empty() {
    Ok(rule)
  } else {
    Err(wrong.join("\n"))
  }
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::{describe_limit, lines};

  #[test]
  fn each_finding_gives_its_own_place_when_known() {
    let mut one = json!({"subjects":["P"],"rule":"post.room","severity":"error","measured":0,"unit":"mm",
      "limit":{"name":"room_mm","value":500,"certain":true,"alternatives":[]},
      "at":{"lon_ndeg":-12345678901_i64,"lat_ndeg":34000000000_i64}});
    let mut report = json!({"findings":[one]});
    one["at"] = json!(null);
    report["findings"].as_array_mut().unwrap().push(one.clone());
    one["at"] = json!({"lon_ndeg":1,"lat_ndeg":2});
    report["tried"] = json!({"findings":[one]});
    let printed = lines(&report);
    assert!(printed.contains("P: longitude -12.345678901°, latitude 34.000000000°"));
    assert!(printed.contains("P: place unknown"));
    assert!(printed.contains("on trial: post.room: P: longitude 0.000000001°, latitude 0.000000002°"));
  }

  #[test]
  fn missing_tables_are_named_once_beside_the_counts() {
    let gap = json!({"rule":"frame.posts","subjects":["S"],"reason":"missing_table","about":"post"});
    let report = json!({"gaps":[gap,gap],"tried":{"gaps":[gap]},
      "missing_tables":{"post":["post.load"],"slide":["frame.posts"]}});
    let printed = lines(&report);
    assert!(printed.contains("without a verdict: 2"));
    assert_eq!(printed.matches("post table is absent").count(), 1);
    assert!(printed.contains("write \"post\": [] if it is empty"));
    assert!(printed.contains("slide table is absent"));
  }

  #[test]
  fn a_conditional_limit_label_explains_the_certain_finding() {
    let limit = json!({"name":"max_start_mm", "certain":false, "alternatives":["max_end_mm"]});
    assert_eq!(
      describe_limit(&limit, "1900 mm"),
      "1900 mm (max_start_mm, possible breach). At least one limit is broken. Other possible breaches include max_end_mm."
    );
  }
}

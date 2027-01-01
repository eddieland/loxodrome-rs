//! `lox-judge [--text] [--record-passes] [--record-skips] [--cost] [--timings]
//! [--packed] [--spill DIR] [--jobs N|auto] [--rule-steps [ID=]N] [--budgets
//! FILE] [--grants N] [--profile FILE] SCHEMA.json MAP.json MODULE.wasm…`:
//! checks the examples of each rule, judges the map, and prints the report,
//! with `--text` as lines for people. The modules are rules, and the
//! measurements that they call. `--cost` says on the error output what each
//! rule asked of each of them on the map. `--jobs N` judges up to N whole rules
//! at once on the same map. `--rule-steps [ID=]N` lowers the aggregate guest
//! fuel ceiling. `--packed` reads a LOXROW1 file instead of JSON.
//! `--spill DIR` sends batches to scratch files before merging JSON.
//! `LOX_PAGING=always` keeps the map itself in scratch files, in that folder
//! or the usual one, for a map that does not fit into the free memory.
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

pub mod paged;

use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::io::{self, Write};
use std::path::Path;

use loxodrome_engine::map::Map;
use loxodrome_engine::rows;
use loxodrome_engine::schema::{Crs, Schema};
use loxodrome_engine::session::{drop_map, with};
use loxodrome_engine::settings::strangers;
use serde_json::{Value, json};

use self::paged::Paging;
use crate::spill::Spill;
use crate::timing::Clock;
use crate::{Budgets, Host, Measures, Rule, timed_report};

const USAGE: &str = "usage: lox-judge [--text] [--record-passes] [--record-skips] [--cost] [--timings] [--packed] [--spill DIR] [--jobs N|auto] [--rule-steps [ID=]N] [--budgets FILE] [--grants N] [--profile FILE] SCHEMA.json MAP.json MODULE.wasm…\n\
    Exit codes in priority order\n  2  usage or setup error\n  3  refused map (fatal JSON report)\n  1  rule set aside\n  4  findings\n  0  no findings\n\
    Trial rules do not affect status. Check problems, gaps, not_in_data and missing_tables even on 0.";

/// Validate one complete disk report and retain only what the command
/// needs for diagnostics and the next explanation.
///
/// # Errors
/// Unreadable file, missing report fields, invalid JSON or trailing data.
pub fn spill_summary(path: &str) -> Result<Value, String> {
  use serde::de::{Deserializer, IgnoredAny, SeqAccess, Visitor};

  fn first<'de, D: Deserializer<'de>>(d: D) -> Result<Vec<Value>, D::Error> {
    struct First;
    impl<'de> Visitor<'de> for First {
      type Value = Vec<Value>;
      fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
        f.write_str("an array of verdicts")
      }
      fn visit_seq<S: SeqAccess<'de>>(self, mut seq: S) -> Result<Self::Value, S::Error> {
        let head = seq.next_element::<Value>()?;
        while seq.next_element::<IgnoredAny>()?.is_some() {}
        Ok(head.into_iter().collect())
      }
    }
    d.deserialize_seq(First)
  }

  #[derive(serde::Deserialize, serde::Serialize)]
  struct Verdicts {
    #[serde(deserialize_with = "first")]
    findings: Vec<Value>,
    #[serde(deserialize_with = "first")]
    gaps: Vec<Value>,
    stopped: Vec<Value>,
    #[serde(default)]
    problems: Vec<Value>,
    tried: Option<Box<Verdicts>>,
  }
  let file = fs::File::open(path).map_err(|e| e.to_string())?;
  let summary: Verdicts = serde_json::from_reader(std::io::BufReader::new(file)).map_err(|e| e.to_string())?;
  Ok(json!(summary))
}

/// Pass arguments after the executable name. Writes the report or a
/// diagnostic. Exit priority is 2 for setup, 3 for refusal, 1 for a
/// stopped rule, 4 for findings, then 0. Trials do not set the status.
/// Check gaps and missing tables even on zero.
pub fn command(given: Vec<String>) -> u8 {
  with_sources(given, &BTreeMap::new())
}

/// As [command], with digests supplied by the builder for this invocation's
/// modules.
pub fn with_sources(given: Vec<String>, sources: &BTreeMap<String, String>) -> u8 {
  with_build(given, sources, Vec::new())
}

#[derive(Default)]
struct Arguments {
  files: Vec<String>,
  jobs: usize,
  limits: BTreeMap<String, u64>,
  budgets: Option<Budgets>,
  grants: u32,
  profile: String,
  spill: Option<Spill>,
  cost: bool,
  timings: bool,
  packed: bool,
  coverage: bool,
  text: bool,
  human: bool,
  passes: bool,
  skips: bool,
}

impl Arguments {
  // The builder puts -- before paths. Keep accepting interspersed options
  // for direct callers, consuming each option's value exactly once.
  fn parse(given: Vec<String>) -> Result<Self, String> {
    let mut args = Self {
      jobs: 1,
      grants: u32::MAX,
      ..Self::default()
    };
    let mut words = given.into_iter();
    while let Some(word) = words.next() {
      let mut next = || words.next().ok_or_else(|| format!("{word} needs something after it"));
      match word.as_str() {
        "--" => {
          args.files.extend(words);
          break;
        }
        "--cost" => args.cost = true,
        "--timings" => args.timings = true,
        "--packed" => args.packed = true,
        "--record-skips" => args.skips = true,
        "--record-passes" => args.passes = true,
        "--text" => args.text = true,
        "--human" => {
          args.human = true;
          args.text = true;
        }
        "--coverage" => args.coverage = true,
        "--jobs" => args.jobs = workers(&next()?)?,
        "--spill" => args.spill = Some(Spill::new(next()?)?),
        "--grants" => args.grants = crate::grants(&next()?)?,
        "--profile" | "--budgets" => {
          let file = next()?;
          if !std::path::Path::new(&file).is_file() {
            return Err(format!("there is no file {file}"));
          }
          if word == "--profile" {
            args.profile = text(&file)?;
          } else {
            args.budgets = Some(loxodrome_schema::budgets(&file)?);
          }
        }
        "--rule-steps" => {
          let value = next()?;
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
          if args.limits.insert(id.to_owned(), steps).is_some() {
            return Err(format!("repeated --rule-steps for {id:?}"));
          }
        }
        _ => args.files.push(word),
      }
    }
    if args.text && args.spill.is_some() {
      return Err("--spill needs JSON output".into());
    }
    Ok(args)
  }
}

/// What a command knows about its files that the files do not say.
#[derive(Default)]
pub struct Known {
  /// The layout as JSON. The name of the schema file then only labels it.
  pub layout: Option<String>,
  /// Digests of the source files, by the path of the module built from each.
  pub sources: BTreeMap<String, String>,
  /// Files the builder set aside, as entries for `stopped`.
  pub failed: Vec<Value>,
  /// Identify the bytes of the map in the report.
  pub map_digest: bool,
}

/// A finished or refused judgement, before anything is printed.
pub struct Outcome {
  report: Value,
  spill: Option<Spill>,
  status: u8,
  text: bool,
  human: bool,
  timings: bool,
  has_budgets: bool,
  /// Last, so that it is dropped last.
  _scratch: Scratch,
}

impl Outcome {
  /// The exit status in the priority order of [`command`].
  pub fn status(&self) -> u8 {
    self.status
  }

  /// The report. With `--spill` its lists stay on disk until [`Self::write`].
  pub fn into_report(self) -> Value {
    self.report
  }

  /// Whether a report that cannot be written is an error to explain. That is
  /// so for one that is streamed from scratch files. Others end with the
  /// stream, and so does a refused map, which has nothing on disk.
  pub fn explains_writing(&self) -> bool {
    self.spill.is_some() && self.status != 3
  }

  /// Write the report as `--text`, `--human` or JSON, whichever was asked for.
  ///
  /// # Errors
  /// The writer or a scratch file fails.
  pub fn write(&mut self, mut to: impl Write) -> io::Result<()> {
    if self.status == 3 {
      // The original --text protocol also returns a portable refusal.
      // In a terminal the diagnostic on stderr is enough.
      return if self.human {
        Ok(())
      } else {
        writeln!(to, "{:#}", self.report)
      };
    }
    let clock = self.timings.then(|| Clock::start(false));
    let said = &mut self.report;
    if let Some(spill) = &mut self.spill {
      spill.write(said, to)?;
    } else if self.text {
      write!(to, "{}", lines(said))?;
      if self.human
        && let Some(key) = said["findings"][0]["key"]
          .as_str()
          .or_else(|| said["tried"]["findings"][0]["key"].as_str())
      {
        writeln!(to, "First finding key: {key} (lox help explain)")?;
      }
    } else {
      writeln!(to, "{said:#}")?;
    }
    if let Some(clock) = clock {
      clock.end("write", None);
    }
    Ok(())
  }

  /// Why a rule may have run out of its budget, for the error output.
  pub fn hint(&self) -> Option<&'static str> {
    (self.status != 3 && !self.has_budgets && self.report["stopped"].to_string().contains("budgets.toml"))
      .then_some("lox-judge: it reads budgets.toml only if you name it: --budgets FILE")
  }
}

/// Judge with the arguments of [`command`] and leave the printing to the
/// caller. A refused map is an outcome too.
///
/// # Errors
/// What [`command`] prints before it ends with 2.
pub fn outcome(given: Vec<String>, known: Known) -> Result<Outcome, String> {
  let mut scratch = Scratch::default();
  let done = judged(given, known, &mut scratch)?;
  Ok(Outcome {
    _scratch: scratch,
    ..done
  })
}

fn judged(given: Vec<String>, mut known: Known, scratch: &mut Scratch) -> Result<Outcome, String> {
  let mut args = Arguments::parse(given)?;
  scratch.timings = args.timings;
  let failed = std::mem::take(&mut known.failed);
  let mut spill = args.spill.take();
  let (text, human, timings, has_budgets) = (args.text, args.human, args.timings, args.budgets.is_some());
  let mut report = judge_files(args, &known, spill.as_mut(), scratch)?;
  let status = if report["problems"][0]["fatal"] == true {
    3
  } else {
    if let Some(stopped) = report["stopped"].as_array_mut() {
      stopped.splice(0..0, failed);
    }
    // A stopped module already has its explanation in the report.
    if !report["stopped"][0].is_null() {
      1
    } else if !report["findings"][0].is_null() || spill.as_ref().is_some_and(Spill::has_findings) {
      4
    } else {
      0
    }
  };
  Ok(Outcome {
    report,
    spill,
    status,
    text,
    human,
    timings,
    has_budgets,
    _scratch: Scratch::default(),
  })
}

/// As [with_sources], including files the builder set aside before judging.
pub fn with_build(given: Vec<String>, sources: &BTreeMap<String, String>, failed: Vec<Value>) -> u8 {
  if given == ["--help"] || given == ["-h"] {
    println!("{USAGE}");
    return 0;
  }
  let known = Known {
    map_digest: !sources.is_empty(),
    sources: sources.clone(),
    failed,
    layout: None,
  };
  // Dropped last, after the report or the error was written.
  let mut scratch = Scratch::default();
  let mut outcome = match judged(given, known, &mut scratch) {
    Ok(outcome) => outcome,
    Err(error) => {
      eprintln!("{error}");
      return 2;
    }
  };
  if let Err(error) = outcome.write(io::stdout().lock()) {
    assert!(outcome.explains_writing(), "failed printing to stdout: {error}");
    eprintln!("cannot finish report: {error}");
    return 2;
  }
  if let Some(hint) = outcome.hint() {
    eprintln!("{hint}");
  }
  outcome.status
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
  let threshold = match limit["comparison"].as_str() {
    Some(mode) => format!("{threshold} ({mode})"),
    None => threshold,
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

pub(crate) fn describe_pass(reading: &Value) -> (String, String) {
  let unit = reading["unit"].as_str().unwrap_or_default();
  let amount = |n: &Value| format!("{n} {unit}").trim_end().to_owned();
  let measured = format!("{}{}", bound(reading), amount(&reading["measured"]));
  let sense = reading["sense"].as_str().unwrap_or_default().replace('_', " ");
  let limits = reading["limits"]
    .as_array()
    .into_iter()
    .flatten()
    .map(|limit| {
      let low = amount(&limit["value"]);
      if let Some(upper) = limit.get("upper") {
        format!("at most {low} or at least {}", amount(upper))
      } else {
        format!("{sense} {low}")
      }
    })
    .collect::<Vec<_>>()
    .join(", ");
  let name = reading["name"].as_str().unwrap_or_default();
  let mode = reading["comparison"].as_str().unwrap_or_default();
  (measured, format!("{limits} ({name}, {mode})"))
}

pub(crate) fn lines(report: &Value) -> String {
  let mut absent = BTreeSet::new();
  if let Some(tables) = report["missing_tables"].as_object() {
    absent.extend(tables.keys().cloned());
  }
  let text = |value: &Value| value.as_str().map_or_else(|| value.to_string(), str::to_owned);
  let list = |value: &Value| value.as_array().cloned().unwrap_or_default();
  let (mut out, mut sums) = (String::new(), String::new());
  for id in list(&report["unmeasured"]) {
    out += &format!(
      "{}: No measurements on this map. Check subjects, switches and empty returns.\n",
      text(&id)
    );
  }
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
      if one["rule"].as_str().is_some_and(|rule| rule.starts_with("schema."))
        && let Some(detail) = one["detail"].as_str()
      {
        out += &format!("{}: {}: {detail}\n", text(&one["severity"]), text(&one["rule"]));
        continue;
      }
      let subjects: Vec<_> = list(&one["subjects"]).iter().map(text).collect();
      let at = &one["at"];
      let place = match (at["lon_ndeg"].as_f64(), at["lat_ndeg"].as_f64()) {
        (Some(lon), Some(lat)) => format!("longitude {:.9}°, latitude {:.9}°", lon / 1e9, lat / 1e9),
        _ if one["no_place"] == true => "no place".to_owned(),
        _ => "place unknown".to_owned(),
      };
      if let Some(reason) = one["reason"].as_str() {
        out += &format!(
          "{}{on_trial}: {}: {}: {place}: {reason}\n",
          text(&one["severity"]),
          text(&one["rule"]),
          subjects.join(", ")
        );
        continue;
      }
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
    for skip in list(&said["skipped"]) {
      out += &format!("skipped{on_trial}: {}: {}\n", text(&skip["key"]), text(&skip["reason"]));
    }
    for pass in list(&said["pass_readings"]) {
      for reading in list(&pass["readings"]) {
        let (measured, limit) = describe_pass(&reading);
        out += &format!("pass{on_trial}: {}: {measured}, {limit}\n", text(&pass["key"]));
      }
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
    sums += &absent_table(&table);
    sums.push('\n');
  }
  out + &sums
}

pub(crate) fn absent_table(table: &str) -> String {
  format!("The {table} table is absent from the map. Supply it or write \"{table}\": [] if it is empty.")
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
  let mut args = Arguments::parse(given)?;
  args.cost = cost;
  args.passes = record_passes;
  let known = Known {
    map_digest: !sources.is_empty(),
    sources: sources.clone(),
    ..Known::default()
  };
  let mut scratch = Scratch::new(args.timings);
  judge_files(args, &known, None, &mut scratch)
}

/// The paging of one run, if somebody asked for it. Keep it longer than the
/// map, all workers and the report. At its end it says what went wrong.
#[derive(Default)]
struct Scratch {
  paging: Option<Paging>,
  timings: bool,
}

impl Scratch {
  fn new(timings: bool) -> Self {
    Self { paging: None, timings }
  }

  /// On stderr, as a line of its own form where a program reads each line.
  fn note(&self, text: &str) {
    if self.timings {
      eprintln!("{}", json!({"stage":"note","rule":null,"text":text}));
    } else {
      eprintln!("note: {text}");
    }
  }
}

impl Drop for Scratch {
  fn drop(&mut self) {
    if let Some(text) = self.paging.take().and_then(Paging::finish) {
      self.note(&format!("{text}."));
    }
  }
}

fn opened(file: &str, layout: &str) -> Result<Schema, String> {
  Schema::read(layout).map_err(|error| {
    let flat = error.ends_with(Crs::NOT_BUILT);
    let advice = if flat {
      ""
    } else {
      ". Rebuild the schema and rules together."
    };
    format!("{file}: {error}{advice}")
  })
}

fn judge_files(
  args: Arguments,
  known: &Known,
  spill: Option<&mut Spill>,
  paging: &mut Scratch,
) -> Result<Value, String> {
  let (timings, packed, as_text) = (args.timings, args.packed, args.text);
  let mut unmeasured = Vec::new();
  let asked = (args.budgets.unwrap_or_default(), args.grants);
  let [schema, rows, modules @ ..] = args.files.as_slice() else {
    return Err(USAGE.into());
  };
  let setup = timings.then(|| Clock::start(false));
  let schema_file = schema;
  let schema = known.layout.clone().map_or_else(|| text(schema_file), Ok)?;
  let layout = opened(schema_file, &schema)?;
  let modules = modules
    .iter()
    .map(|name| Module::read(name, known.sources.get(name).cloned()))
    .collect::<Result<Vec<_>, _>>()?;
  let scratch = spill.as_ref().map(|spill| spill.dir.clone());
  let options = Options {
    unmeasured: args.coverage.then_some(&mut unmeasured),
    source: as_text.then_some(rows),
    cost: args.cost,
    setup,
    jobs: args.jobs,
    limits: args.limits,
    spill,
    record_passes: args.passes,
    record_skips: args.skips,
  };
  let is_paged = paged::is_asked()?;
  let mut identity = None;
  let mut report = judge(&schema, &modules, options, &asked, &args.profile, || {
    let start = || timings.then(|| Clock::start(false));
    if is_paged {
      match paged::begin(rows, scratch.as_deref()) {
        Ok(begun) => paging.paging = Some(begun),
        Err(why) => paging.note(&format!("The map stays in memory: {why}.")),
      }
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
    let map = if packed {
      let file = fs::File::open(rows)
        .map_err(|e| rows::packed::refused(&format!("{rows}: {e}. Supply a readable LOXROW1 packed map.")))?;
      let input = std::io::BufReader::new(file);
      if !known.map_digest {
        rows::packed::open(layout, input, before_links)
      } else {
        let mut reader = loxodrome_digest::Reader::new(input);
        let result = rows::packed::open(layout, &mut reader, before_links);
        if result.is_ok() {
          identity = Some(reader.digest());
        }
        result
      }
      .map_err(|e| rows::packed::refused(&e))?
    } else {
      let data = text(rows).map_err(|error| rows::fatal(&error))?;
      if known.map_digest {
        identity = Some(loxodrome_digest::digest(data.as_bytes()));
      }
      rows::open(layout, &data, before_links).map_err(|error| rows::refused(&schema, &data, &error))?
    };
    if let Some(clock) = load {
      clock.end("load_including_links", None);
      let tree = Clock::start(false);
      map.tree();
      tree.end("tree", None);
    } else if paging.paging.is_some() {
      // Workers do not page. Build here what all of them share.
      map.tree();
    }
    Ok(Some(map))
  })?;
  if !unmeasured.is_empty() {
    report["unmeasured"] = unmeasured.into();
  }
  if as_text && report["problems"][0]["fatal"] == true {
    eprintln!("{}", crate::diagnostics::refusal(rows, &report["problems"][0], packed));
  }
  if let Some(digest) = identity {
    report["map_digest"] = digest.into();
  }
  Ok(report)
}

/// `auto` uses available parallelism, falling back to one. An explicit
/// count need not match the number of rules.
///
/// ```
/// use loxodrome_host::judging::workers;
/// assert_eq!(workers("2"), Ok(2));
/// assert!(workers("0").is_err());
/// ```
/// Worker count for a command or a kept run.
///
/// # Errors
/// The argument must be a positive integer or `auto`.
pub fn workers(value: &str) -> Result<usize, String> {
  if value == "auto" {
    return Ok(std::thread::available_parallelism().map_or(1, usize::from));
  }
  value
    .parse::<usize>()
    .ok()
    .filter(|&n| n > 0)
    .ok_or_else(|| "--jobs needs a positive integer or auto".into())
}

#[derive(Default)]
pub(crate) struct Options<'a> {
  pub source: Option<&'a str>,
  pub spill: Option<&'a mut Spill>,
  pub unmeasured: Option<&'a mut Vec<String>>,
  pub cost: bool,
  pub setup: Option<Clock>,
  pub jobs: usize,
  pub limits: BTreeMap<String, u64>,
  pub record_passes: bool,
  pub record_skips: bool,
}

fn text(name: &str) -> Result<String, String> {
  fs::read_to_string(name).map_err(|error| format!("{name}: {error}"))
}

/// After this boundary no module name is used as a path.
#[derive(serde::Serialize, serde::Deserialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct Module {
  pub name: String,
  #[serde(skip)]
  pub bytes: Vec<u8>,
  pub source: Option<String>,
  pub beside: String,
}

impl Module {
  pub fn read(name: &str, source: Option<String>) -> Result<Self, String> {
    let bytes = fs::read(name).map_err(|error| format!("{name}: {error}"))?;
    let beside = Path::new(name).with_extension("toml");
    let beside = if !Measures::are_in(&bytes) && beside.is_file() {
      text(&beside.to_string_lossy())?
    } else {
      String::new()
    };
    Ok(Self {
      name: name.into(),
      bytes,
      source,
      beside,
    })
  }
}

pub(crate) fn on<T>(map: Map, judge: impl FnOnce() -> Result<T, String>) -> Result<T, String> {
  let before = loxodrome_engine::session::selected();
  let handle = with(|session| session.hold_map(map));
  let said = judge();
  drop_map(handle);
  loxodrome_engine::session::select(before);
  said
}

pub(crate) fn judge(
  schema: &str,
  modules: &[Module],
  Options {
    source,
    cost,
    setup,
    jobs,
    mut limits,
    spill,
    unmeasured,
    record_passes,
    record_skips,
  }: Options<'_>,
  (budgets, grants): &(Budgets, u32),
  profile: &str,
  input: impl FnOnce() -> Result<Option<Map>, Value>,
) -> Result<Value, String> {
  let timings = setup.is_some();
  strangers(profile, &[])?;
  let host = Host::new()?.cached();
  let mut pool = (jobs > 1).then(|| crate::parallel::Pool {
    jobs,
    schema,
    measures: Vec::new(),
    settings: Vec::new(),
  });
  let (mut measures, mut rules) = (Vec::new(), Vec::new());
  for module in modules {
    if Measures::are_in(&module.bytes) {
      let one = Measures::new(&host, schema, &module.bytes).map_err(|error| format!("{}: {error}", module.name))?;
      if let Some(pool) = &mut pool {
        pool.measures.push((one.0.part.module.clone(), &module.bytes));
      }
      measures.push(one);
    } else {
      rules.push(module);
    }
  }
  let mut all: Vec<Rule> = Vec::new();
  let (mut aside, mut tried) = (Vec::new(), Vec::new());
  let mut stopped_builds = BTreeMap::new();
  for Module {
    name,
    bytes,
    source,
    beside,
  } in rules
  {
    let mut read = Rule::new(&host, schema, bytes, &measures);
    if let Ok(rule) = &mut read
      && let Some(source) = source
    {
      rule.build["source"] = source.clone().into();
    }
    let build = read
      .as_ref()
      .ok()
      .map(|rule| (rule.id().to_owned(), rule.build.clone()));
    let read = read.and_then(|mut rule| {
      rule.allow(budgets.get(rule.id()).map_or(1, |budget| budget.times));
      rule.lay(schema, beside, profile)?;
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
  let evaluate = || {
    let report = timed_report(
      &mut all,
      profile,
      crate::Recording {
        passes: record_passes,
        skips: record_skips,
      },
      timings,
      pool.as_ref(),
      spill,
      unmeasured,
    )?;
    if let Some(file) = source {
      let findings = report["findings"].as_array().map_or(&[][..], Vec::as_slice);
      crate::diagnostics::advise(file, findings, &report);
    }
    Ok(report)
  };
  let mut said = match input() {
    Err(problem) => {
      return Ok(crate::refused(
        problem,
        crate::Recording {
          passes: record_passes,
          skips: record_skips,
        },
      ));
    }
    Ok(Some(map)) => on(map, evaluate)?,
    Ok(None) => evaluate()?,
  };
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

  use super::{describe_limit, lines, opened};

  #[test]
  fn only_a_schema_that_a_build_can_mend_asks_for_one() {
    let refused = |crs| {
      let layout = json!({"format":loxodrome_engine::FORMAT,"crs":crs,"name":"lawn","version":1,"digest":"",
        "limits_by":[],"quantities":{},"kinds":[]});
      opened("lawn.json", &layout.to_string()).unwrap_err()
    };
    assert!(refused(json!("OGC:CRS84")).ends_with(". Rebuild the schema and rules together."));
    if !cfg!(feature = "flat-maps") {
      let said = refused(json!({"flat":"mower","resolution_um":1000}));
      assert!(
        said.starts_with("lawn.json: The schema lawn uses the flat frame \"mower\""),
        "{said}"
      );
      assert!(said.ends_with(". Use a schema with crs = \"OGC:CRS84\""), "{said}");
    }
  }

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

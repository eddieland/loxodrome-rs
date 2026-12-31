//! Run compiled WebAssembly rules against a map on this thread.
//!
//! Start with [`Host`], [`Rule`], [`Measures`] and [`report_recording`].
//! Use `loxodrome-rules` to write a Rust rule and `loxodrome-engine` for
//! the columns and measurements. The host does not compile rule source.
//!
//! A report can contain a fatal refusal even when the call succeeds.
//! Here the park data ends before the first gate.
//!
//! ```
//! use loxodrome_host::report;
//! # fn main() -> Result<(), String> {
//! # let mut layout = serde_json::json!({"format":3, "crs":"OGC:CRS84", "name":"park",
//! #     "version":1, "limits_by":[], "quantities":{}, "kinds":[]});
//! # layout["digest"] = serde_json::json!(loxodrome_digest::of_layout(&layout));
//! # let layout = layout.to_string();
//! let incomplete = r#"{"crs":"OGC:CRS84","gate":["#;
//! let result = report(&layout, incomplete, &mut [], "")?;
//! assert_eq!(result["problems"][0]["code"], "invalid_json");
//! assert_eq!(result["problems"][0]["fatal"], true);
//! # Ok(())
//! # }
//! ```
//!
//! For a [complete gate rule](report_recording), compile once and check
//! its examples before loading real rows. Inspect `problems`, `stopped`,
//! `missing_tables` and `gaps` before drawing conclusions from `findings`.
//! Trials appear separately under `tried`. See
//! [results](https://github.com/eddieland/loxodrome-rs/blob/main/docs/results.md), [kept runs](https://github.com/eddieland/loxodrome-rs/blob/main/docs/keep.md)
//! and [large maps](https://github.com/eddieland/loxodrome-rs/blob/main/docs/large-maps.md).

#![deny(
  missing_docs,
  rustdoc::broken_intra_doc_links,
  rustdoc::private_intra_doc_links,
  rustdoc::invalid_codeblock_attributes
)]

mod diagnostics;
pub mod fuzz;
pub mod judging;
pub mod keep;
#[cfg(test)]
#[path = "../../bench/full_size/nights.rs"]
mod nights;
mod parallel;
pub mod pieces;
mod running;
mod spill;
mod timing;
pub mod trying;
mod watch;

use std::marker::PhantomData;
use std::sync::Arc;

use loxodrome_digest::codes::{Code, Diagnostic};
use loxodrome_engine::map::Map;
use loxodrome_engine::schema::Schema;
use loxodrome_engine::session::{self, with};
use loxodrome_engine::{example, judge, measures, rows};
use running::{Alone, Running};
pub use running::{Cost, State, asked, charge_profile, checked_read, limit_profile};
use serde_json::{Value, json};
pub use wasmtime;
use wasmtime::{Config, Engine, ExternType, Module, ValType};
pub use watch::Watch;

/// Longest module, in bytes.
const LONGEST: usize = 4 << 20;
/// Most steps for one thing, about as many as instructions of the module.
const STEPS: u64 = 5_000_000_000;
/// Base fuel allowance per subject averaged over a map. A call can use
/// up to 5 billion steps before multipliers. Each core word costs 5,000
/// steps plus any metered profile work. Elapsed time varies by machine.
/// See the [host limits](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/running.rs).
pub const STEPS_EACH: u64 = 100_000_000;

/// How a module says that a limit of its own is used up, if it is from the
/// compiler of rules in Python and TypeScript (see
/// `loxodrome_digest::module::Fault`). Another compiler can mean something else
/// by these numbers.
const OWN_FAULTS: std::ops::RangeInclusive<u32> = 3..=4;

// What `judge` of a module gives, and where its memory then has the answer.
const MEASURED: i32 = 0;
const NOTHING: i32 = 1;
const NO_VERDICT: i32 = 2;
const VALUE: usize = 16;
const PLACE: usize = 24;
const SHOWN: usize = 28;
const REASON: usize = 32;
const ABOUT: usize = 36;
const SUBJECT: usize = 40;
const PROPERTY: usize = 44;
const SHOWN_EACH: usize = 16;
/// From `judge_at`: go on with the next one.
const NEXT: i32 = -2;

/// Select a new map in this thread's engine session. Give layout JSON and
/// named rows, with longitude then latitude in integer nanodegrees and
/// the optional height in the declared unit. Check validation even after
/// success. A rejected row can coexist with live rows.
///
/// ```
/// # fn main() -> Result<(), String> {
/// use loxodrome_engine::session;
/// use loxodrome_host::{open_map, report_open};
/// # let mut layout = serde_json::json!({"format":3,"crs":"OGC:CRS84","name":"park",
/// #     "version":1,"limits_by":[],"quantities":{},"kinds":[]});
/// # layout["digest"] = serde_json::json!(loxodrome_digest::of_layout(&layout));
/// # let layout = layout.to_string();
/// let previous = session::selected();
/// let map = open_map(&layout, r#"{"crs":"OGC:CRS84"}"#)?;
/// let report = report_open(&mut [], "");
/// session::drop_map(map);
/// session::select(previous);
/// assert!(report?["findings"].as_array().unwrap().is_empty());
/// # Ok(())
/// # }
/// ```
///
/// # Errors
/// Incompatible layout or fatal input error. The previous selection survives.
pub fn open_map(schema: &str, rows: &str) -> Result<i32, String> {
  let mut map = Map::new(Schema::read(schema)?)?;
  rows::edit(&mut map, rows)?;
  Ok(with(|session| session.hold_map(map)))
}

/// Rule id to reviewed budget multiplier and reason. An absent entry
/// uses the ordinary allowance.
pub type Budgets = std::collections::BTreeMap<String, loxodrome_schema::Budget>;

/// Remove the first `--budgets` and its file name, even on failure.
/// An absent option gives an empty map.
///
/// # Errors
/// The argument is missing or fails the file check. Reading the file
/// can also fail as in [`budgets`](../loxodrome_schema/fn.budgets.html).
pub fn budgets_given(given: &mut Vec<String>) -> Result<Budgets, String> {
  let file = file_given(given, "--budgets")?;
  file.map_or_else(|| Ok(Budgets::new()), |file| loxodrome_schema::budgets(&file))
}

/// Remove the first `--profile` and its file name, even on failure.
/// Return the UTF-8 text without parsing it. Absence gives `""`.
///
/// # Errors
/// The argument is missing or the file cannot be read as UTF-8.
pub fn profile_given(given: &mut Vec<String>) -> Result<String, String> {
  let file = file_given(given, "--profile")?;
  file.map_or_else(
    || Ok(String::new()),
    |file| std::fs::read_to_string(&file).map_err(|error| format!("{file}: {error}")),
  )
}

/// Cap the budget multiplier for this run. Remove the first `--grants`
/// and its value even on failure. Absence gives `u32::MAX`.
///
/// ```
/// use loxodrome_host::grants_given;
/// let mut args = vec!["--grants".into(), "2".into(), "gate.wasm".into()];
/// assert_eq!(grants_given(&mut args), Ok(2));
/// assert_eq!(args, ["gate.wasm"]);
/// ```
///
/// # Errors
/// Missing argument or a value outside 1 through 4,294,967,295.
/// Use decimal digits with no surrounding whitespace.
pub fn grants_given(given: &mut Vec<String>) -> Result<u32, String> {
  let Some(times) = value_given(given, "--grants")? else {
    return Ok(u32::MAX);
  };
  grants(&times)
}

fn grants(times: &str) -> Result<u32, String> {
  let wrong = || format!("--grants {times}: write how many times the usual budget a rule may have, from 1");
  times.parse().ok().filter(|times| *times > 0).ok_or_else(wrong)
}

fn file_given(given: &mut Vec<String>, option: &str) -> Result<Option<String>, String> {
  let file = value_given(given, option)?;
  match file {
    Some(file) if !std::path::Path::new(&file).is_file() => Err(format!("there is no file {file}")),
    file => Ok(file),
  }
}

fn value_given(given: &mut Vec<String>, option: &str) -> Result<Option<String>, String> {
  let Some(at) = given.iter().position(|one| one == option) else {
    return Ok(None);
  };
  let mut both = given.drain(at..(at + 2).min(given.len())).skip(1);
  let value = both.next();
  value
    .map(Some)
    .ok_or_else(|| format!("{option} needs something after it"))
}

/// Read the original UTF-8 declaration of a rule module. Check the
/// WebAssembly, the declaration and the presence of a `judge` function.
/// [`Rule::new`] also checks imports, signatures and the layout.
///
/// ```
/// use loxodrome_host::says;
/// # let bytes = wat::parse_str(r#"(module (@custom "rule" "?"))"#).unwrap();
/// assert!(says(&bytes).unwrap_err().contains("Rebuild"));
/// ```
///
/// # Errors
/// The bytes are too long, the module or declaration is malformed,
/// or the module lacks a rule section or a `judge` function.
pub fn says(bytes: &[u8]) -> Result<String, String> {
  let text = rule_section(bytes)?;
  loxodrome_engine::rule::Section::parse(text)?;
  Module::validate(Host::new()?.engine(), bytes)
    .map_err(|error| format!("Rebuild the rule module. Invalid WebAssembly: {error}"))?;
  if !loxodrome_digest::module::exports(bytes).is_some_and(|names| names.iter().any(|name| name == "judge")) {
    return Err("Rebuild the rule module with an exported judge function.".into());
  }
  Ok(text.to_owned())
}

// Rule::new already compiles the module and checks the declaration against
// its schema. Keep that path to a single validation.
fn rule_section(bytes: &[u8]) -> Result<&str, String> {
  short_enough(bytes)?;
  let section = loxodrome_digest::module::single_section(bytes, "rule")?
    .ok_or("this module does not say which rule it is. Rebuild it with a rule section.")?;
  std::str::from_utf8(section).map_err(|error| format!("Rebuild the rule with UTF-8 text. {error}"))
}

/// Counts from the most recent run. A stopped run can leave partial
/// counts. Check the report before comparing costs.
#[derive(Debug, Clone, Copy, Default)]
pub struct Asked {
  /// Starting subjects, including rejected ids that need a gap.
  pub things: usize,
  /// Calls made to the module. One subject can have many links or
  /// none. An exception can switch off a call before it starts.
  pub judged: usize,
  /// Calls that returned no reading and emitted no candidates.
  /// These count as neither passes nor findings.
  pub nothing: usize,
  /// Unresolved answers during calls, including blocked reads and
  /// uncertain limits. One call can emit more than one gap.
  pub no_verdict: usize,
  /// Steps of the module, without the first call, which can do more. Each word
  /// counts as 5,000.
  pub steps: u64,
  /// Words that it asked, without those of the first call.
  pub words: u64,
  /// Steps of the first call, without the words.
  pub first: u64,
}

impl Asked {
  /// Subtract 5,000 steps per core word from the calls after the first.
  /// Metered profile charges can still be included.
  ///
  /// # Panics
  /// An inconsistent hand-built counter can overflow in checked builds.
  pub fn own_steps(&self) -> u64 {
    self.steps - self.words * running::WORD
  }
}

/// Compiles modules, once for as many rules as you like.
pub struct Host(Engine, Option<Watch>);

impl Host {
  /// Create a Wasmtime engine with fuel accounting and no guest backtrace.
  /// Reuse the same host for related rules and their measurements.
  ///
  /// # Errors
  /// Wasmtime cannot initialise this configuration on the current machine.
  pub fn new() -> Result<Self, String> {
    let mut config = Config::new();
    config.consume_fuel(true).wasm_backtrace_max_frames(None);
    Engine::new(&config).map(|engine| Self(engine, None)).map_err(said)
  }

  /// One whose rules somebody looks at while they run. `config` is up to
  /// whoever looks, but steps are counted in any case.
  ///
  /// # Errors
  /// As [`new`](Self::new).
  pub fn watched(mut config: Config, watch: Watch) -> Result<Self, String> {
    let frames = watch.replay.and_then(|_| std::num::NonZeroUsize::new(128));
    config.consume_fuel(true).wasm_backtrace_max_frames(frames);
    Engine::new(&config)
      .map(|engine| Self(engine, Some(watch)))
      .map_err(said)
  }

  /// Borrow the configured Wasmtime engine for compatible linkers and stores.
  pub const fn engine(&self) -> &Engine {
    &self.0
  }
}

/// A rule from its module, for maps on a schema. It belongs to the thread that
/// made it, as the maps do, and cannot go to another one. Ask
/// [`check`](Self::check) before you believe what it says of a map.
///
/// ```compile_fail,E0277
/// fn moved<T: Send>() {}
/// moved::<loxodrome_host::Rule>();
/// ```
pub struct Rule {
  number: i32,
  /// What it says about itself.
  section: String,
  build: Value,
  part: Part,
  /// The place in the module's list of properties, to the number in the schema.
  properties: Vec<i32>,
  /// The modules with the measurements that it calls.
  measures: Vec<Arc<Opened>>,
  running: Running,
  /// What it asked of them, if somebody wants to know.
  costs: Option<Vec<Cost>>,
  asked: Asked,
  watch: Option<Watch>,
  times: u32,
  // Optional ceiling on a full run, applied after examples.
  step_limit: Option<u64>,
  batch: Option<spill::Batch>,
  /// What its examples are called.
  examples: Vec<String>,
  /// `number` means something on this thread only.
  here: PhantomData<*const ()>,
}

/// A module, and what the core says about it.
struct Part {
  module: Module,
  facts: Value,
}

/// Measurements that rules call, from the bytes of their module. It belongs to
/// a thread, as a rule does.
#[derive(Clone)]
pub struct Measures(Arc<Opened>, PhantomData<*const ()>);

struct Opened {
  number: i32,
  part: Part,
}

impl Measures {
  /// Compile one measurement module, at most 4 MiB. Check its edition
  /// and exported signatures against the layout before using it from a rule.
  ///
  /// # Errors
  /// Oversized or invalid module, incompatible declarations or exports.
  pub fn new(host: &Host, schema: &str, bytes: &[u8]) -> Result<Self, String> {
    short_enough(bytes)?;
    let number = measures::open_measures(schema, bytes)?;
    let part = Module::new(&host.0, bytes).map_err(said).and_then(|module| {
      let facts = measures::measures_facts(number)?;
      as_declared(&module, bytes)?;
      Ok(Part { module, facts })
    });
    let part = part.inspect_err(|_| {
      measures::drop_measures(number);
    })?;
    Ok(Self(Arc::new(Opened { number, part }), PhantomData))
  }

  /// Start it alone for the open map, for a rule that is no module and asks by
  /// itself. Start it anew for another map, and after an edit. That rule has
  /// this id, and may take so many times the usual budget for each question.
  ///
  /// # Errors
  /// Says why the module does not start.
  pub fn start(&self, id: &str, times: u32) -> Result<Started, String> {
    let texts = measures::measures_texts(self.0.number)?;
    let running = Alone::start(&self.0.part, texts, id, times)?;
    Ok(Started {
      opened: Arc::clone(&self.0),
      running,
      here: PhantomData,
    })
  }

  /// Test for a `measures` section only. [`Self::new`] validates its contents.
  pub fn are_in(bytes: &[u8]) -> bool {
    loxodrome_digest::module::section(bytes, "measures").is_some()
  }

  /// Return the digest of the entire byte slice and the declared measurement
  /// names. A missing or unreadable section gives an empty name list.
  pub fn said_in(bytes: &[u8]) -> (String, Vec<String>) {
    let said = loxodrome_digest::module::section(bytes, "measures");
    let said: Option<Value> = said.and_then(|said| serde_json::from_slice(said).ok());
    (
      loxodrome_digest::digest(bytes),
      said.iter().flat_map(names).cloned().collect(),
    )
  }
}

/// Live measurement instance bound to one map revision. Start again
/// after an edit or map switch.
pub struct Started {
  opened: Arc<Opened>,
  running: Alone,
  here: PhantomData<*const ()>,
}

impl Started {
  /// Invoke an export using base units. Thing, list and place handles and
  /// boolean flags must fit exactly in `i32`. A returned NaN can carry an
  /// unknown reading. See the [module contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md).
  ///
  /// # Errors
  /// Missing export, wrong arity or type, or a stopped module. A trap stops
  /// further calls on this instance. An argument error can be corrected.
  pub fn call(&mut self, name: &str, given: &[f64]) -> Result<f64, String> {
    self.running.call(name, given).map_err(|(why, line)| {
      let why = why.unwrap_or_default();
      format!("{name} stopped: {}{why}", place(&self.opened.part, line))
    })
  }
}

/// Whether each function has the type that belongs to what it is declared as.
/// Between modules of WebAssembly the runtime looks, but not if Python calls
/// one, and a wrong one gives numbers that seem to mean something. The rest is
/// what would stop every map.
fn as_declared(module: &Module, bytes: &[u8]) -> Result<(), String> {
  let section = loxodrome_digest::module::section(bytes, "measures").unwrap_or_default();
  let section: Value = serde_json::from_slice(section).map_err(|error| error.to_string())?;
  let is_wide = |held: &Value| {
    let plain = |name: &str| ["number", "whole number"].contains(&name) || !section["quantities"][name].is_null();
    held.as_str().is_some_and(plain)
  };
  let fits = |held: &Value, kind: &ValType| if is_wide(held) { kind.is_f64() } else { kind.is_i32() };
  for (name, one) in section["measures"].as_object().into_iter().flatten() {
    let made = module.get_export(name);
    let made = made.as_ref().and_then(ExternType::func);
    let made = made.ok_or_else(|| format!("the module does not export {name}"))?;
    let takes = one["takes"].as_array().map_or(&[][..], Vec::as_slice);
    let all = made.params().len() == takes.len() && made.results().len() == 1;
    if !all
      || !made.params().zip(takes).all(|(kind, held)| fits(held, &kind))
      || !made.results().all(|kind| fits(&one["gives"], &kind))
    {
      return Err(format!(
        "{name} has another type in the module than what it takes and gives"
      ));
    }
  }
  if module.get_export("memory").is_none_or(|one| one.memory().is_none()) {
    return Err("the module exports no memory".to_owned());
  }
  if let Some(one) = module.imports().find(|one| one.module() == "measure") {
    return Err(format!(
      "it calls {}, and a measurement can call no other one",
      one.name()
    ));
  }
  Ok(())
}

impl Drop for Opened {
  fn drop(&mut self) {
    measures::drop_measures(self.number);
  }
}

fn short_enough(bytes: &[u8]) -> Result<(), String> {
  if bytes.len() > LONGEST {
    return Err(format!(
      "this module has {} bytes, and can have {LONGEST} at most",
      bytes.len()
    ));
  }
  Ok(())
}

impl Rule {
  /// Compile at most 4 MiB of WebAssembly. Match measurements by name
  /// and edition. The layout must be the JSON used to build the module.
  /// Run [`Self::check`] before production use. See [`report_recording`].
  /// Read a rule from the bytes of its module. Of `measures` it takes those
  /// that it calls.
  ///
  /// # Errors
  /// Says why this is no rule, why it does not fit the schema, or which
  /// measurement it misses.
  pub fn new(host: &Host, schema: &str, bytes: &[u8], measures: &[Measures]) -> Result<Self, String> {
    Self::load(host, schema, bytes, measures).map_err(String::from)
  }

  fn load(host: &Host, schema: &str, bytes: &[u8], measures: &[Measures]) -> Result<Self, Diagnostic> {
    let section = rule_section(bytes).map_err(|e| {
      let kind = if bytes.starts_with(b"\0asm") {
        Code::Section
      } else {
        Code::Module
      };
      kind.error(e)
    })?;
    Self::saying(
      Module::new(&host.0, bytes).map_err(|e| Code::Module.error(said(e)))?,
      json!({"module":loxodrome_digest::digest(bytes)}),
      schema,
      section,
      measures,
      host.1,
    )
  }

  /// The same code, but with another text of what the rule says about itself,
  /// such as one with another limit: to see whether its examples notice.
  ///
  /// # Errors
  /// As [`new`](Self::new).
  pub fn again(&self, schema: &str, section: &str) -> Result<Self, String> {
    let measures: Vec<_> = self
      .measures
      .iter()
      .map(|one| Measures(Arc::clone(one), PhantomData))
      .collect();
    let mut again = Self::saying(
      self.part.module.clone(),
      self.build.clone(),
      schema,
      section,
      &measures,
      self.watch,
    )?;
    again.times = self.times;
    Ok(again)
  }

  fn saying(
    module: Module,
    mut build: Value,
    schema: &str,
    section: &str,
    measures: &[Measures],
    watch: Option<Watch>,
  ) -> Result<Self, Diagnostic> {
    let number = judge::open_diagnostic(schema, section, "", "")?;
    let text = section.to_owned();
    let section: Value = serde_json::from_str(section).unwrap_or_default();
    let examples = section["examples"].as_array().into_iter().flatten();
    let examples = examples.map(|one| one["name"].as_str().unwrap_or_default().to_owned());
    let ready = judge::rule_facts(number)
      .map_err(|e| Code::Bind.error(e))
      .and_then(|facts| {
        let mut reads: Vec<_> = module
          .imports()
          .filter(|i| i.module() == "core")
          .map(|i| i.name())
          .collect();
        reads.sort_unstable();
        if !facts["reads"].is_null() && facts["reads"] != serde_json::json!(reads) {
          return Err(Code::Reads.error(Code::Reads.sentence()));
        }
        let properties = whole_numbers(&facts["properties"]);
        let measures = called(&facts, measures).map_err(|e| Code::Measure.error(e))?;
        let part = Part { module, facts };
        // No map yet, so none of the texts is there.
        let running = Running::start(
          &part,
          absent(&part),
          &with_texts(&measures, |one| Ok(absent(&one.part))).map_err(|e| Code::Measure.error(e))?,
          false,
          // Nobody has said yet how much it may take. It judges nothing before
          // it is started again.
          loxodrome_schema::MOST,
          watch,
        )
        .map_err(|e| Code::Start.error(e))?;
        Ok((part, properties, measures, running))
      });
    let (part, properties, measures, running) = ready.inspect_err(|_| {
      judge::drop_rule(number);
    })?;
    build["version"] = part.facts["version"].clone();
    Ok(Self {
      number,
      section: text,
      build,
      part,
      properties,
      measures,
      running,
      costs: None,
      asked: Asked::default(),
      watch,
      times: 1,
      step_limit: None,
      batch: None,
      examples: examples.collect(),
      here: PhantomData,
    })
  }

  /// Keep readings for later calls to `lay` and `all` on this map. False
  /// releases them.
  pub fn remember(&self, yes: bool) {
    judge::judge_remember(self.number, i32::from(yes));
  }

  /// Replace settings without recompiling the module. Use empty strings
  /// for absent TOML files. The original examples still use their built
  /// settings. Enable [`Self::remember`] before the first run to reuse
  /// eligible measurements on the same map.
  ///
  /// # Errors
  /// The layout, settings or profile do not fit this declaration.
  /// A failure opening the replacement leaves the old rule selected.
  pub fn lay(&mut self, schema: &str, file: &str, profile: &str) -> Result<(), String> {
    self.apply(schema, file, profile).map_err(String::from)
  }

  /// As [`Self::lay`], with a diagnostic for reporting a refused override.
  ///
  /// # Errors
  /// Returns the setting or module refusal without replacing the rule.
  pub fn apply(&mut self, schema: &str, file: &str, profile: &str) -> Result<(), Diagnostic> {
    let number = judge::open_diagnostic(schema, &self.section, file, profile)?;
    judge::judge_reuse(self.number, number);
    judge::drop_rule(std::mem::replace(&mut self.number, number));
    self.part.facts = judge::rule_facts(number).map_err(|e| Code::Bind.error(e))?;
    Ok(())
  }

  /// True when findings go under `tried` and do not affect command status.
  pub fn is_on_trial(&self) -> bool {
    self.part.facts["trial"] == true
  }

  /// Read profile warnings after the whole map. An unused exception
  /// can simply mean its selector matched no rows. An unavailable rule
  /// and a run with no notes both give an empty list.
  pub fn notes(&self) -> Vec<String> {
    judge::rule_notes(self.number).unwrap_or_default()
  }

  /// Multiply the step and memory allowances for subsequent starts.
  /// Zero becomes one. This setter accepts values above the file limit
  /// of 100. Validate the grant with [`budgets`](../loxodrome_schema/fn.budgets.html).
  pub fn allow(&mut self, times: u32) {
    self.times = times.max(1);
  }

  /// Start collecting measurement costs. This adds work to each call.
  /// Calling again clears the accumulated totals.
  pub fn count(&mut self) {
    self.costs = Some(Vec::new());
  }

  /// Collect pending counts by export name and clone the cumulative totals.
  /// Returns an empty vector before counting. Reading does not reset totals.
  pub fn costs(&mut self) -> Vec<Cost> {
    self.keep_costs();
    self.costs.clone().unwrap_or_default()
  }

  /// Every start counts for itself.
  fn keep_costs(&mut self) {
    let Some(costs) = &mut self.costs else { return };
    for one in self.running.take_costs() {
      match costs.iter_mut().find(|other| other.name == one.name) {
        Some(other) => other.add(&one),
        None => costs.push(one),
      }
    }
  }

  /// Declared key for profiles, budgets and findings, independent of the file
  /// name.
  pub fn id(&self) -> &str {
    self.part.facts["id"].as_str().unwrap_or_default()
  }

  /// Use [`open_map`] on this thread first. Each call starts another
  /// instance. Use [`report_open`] to include schema findings and trial status.
  /// Judge the open map. Gives findings, gaps, and which properties the map
  /// does not have at all.
  ///
  /// # Errors
  /// Says where the rule stopped, or what is wrong with its answer. Then there
  /// is no part of an answer either.
  pub fn all(&mut self) -> Result<Value, String> {
    self.all_recording(false)
  }

  /// Observe one comparison on this open rule. Returns its engine handle
  /// for the watch. A stopped rule must discard all observations.
  ///
  /// # Errors
  /// The settings sources are unreadable.
  pub fn observe(&self, key: &str, files: &Value) -> Result<i32, String> {
    judge::explain::start(self.number, key, files)?;
    Ok(self.number)
  }

  /// As [Self::all], optionally returning the keys of passing comparisons.
  ///
  /// # Errors
  /// As [Self::all].
  pub fn all_recording(&mut self, recording: impl Into<Recording>) -> Result<Value, String> {
    self.recorded(recording.into()).map_err(String::from)
  }

  fn recorded(&mut self, recording: Recording) -> Result<Value, Diagnostic> {
    judge::judge_passes(self.number, i32::from(recording.passes));
    judge::judge_skips(self.number, i32::from(recording.skips));
    self.start().map_err(|e| Code::Start.error(e))?;
    self.everything(false)?;
    judge::judge_result(self.number)
  }

  /// Visit subjects in reverse order with pass recording off. Compare
  /// against [`Self::all`] by key. A changed answer can expose state
  /// carried from one subject to another.
  ///
  /// # Errors
  /// As for [`Self::all`].
  pub fn all_backwards(&mut self) -> Result<Value, String> {
    judge::judge_passes(self.number, 0);
    judge::judge_skips(self.number, 0);
    self.start()?;
    self.everything(true)?;
    judge::judge_said(self.number)
  }

  /// What it was asked on the last map, or in the last example.
  pub fn asked(&self) -> Asked {
    self.asked
  }

  /// Draw and judge the examples in both directions to detect retained
  /// state. Uses the module's original settings even after [`Self::lay`].
  /// `Ok` can contain disagreements. Only an empty vector means success.
  ///
  /// # Errors
  /// As for [`Self::all`], or an example cannot be drawn.
  pub fn check(&mut self) -> Result<Vec<String>, String> {
    Ok(
      self
        .problems()?
        .into_iter()
        .map(|(_, problem)| problem.message)
        .collect(),
    )
  }

  /// Each example with its differences, including an empty list for a pass.
  ///
  /// # Errors
  /// As [Self::check].
  pub fn check_examples(&mut self) -> Result<Vec<(String, Vec<String>)>, String> {
    Ok(
      self
        .example_problems()?
        .into_iter()
        .map(|(name, problems)| (name, problems.into_iter().map(|problem| problem.message).collect()))
        .collect(),
    )
  }

  /// Each example with the reasons for its differences.
  ///
  /// # Errors
  /// As [`Self::check_examples`].
  pub fn example_problems(&mut self) -> Result<Vec<(String, Vec<Diagnostic>)>, Diagnostic> {
    let mut examples: Vec<_> = self.examples.iter().map(|name| (name.clone(), Vec::new())).collect();
    for (index, error) in self.problems()? {
      examples[index].1.push(error);
    }
    Ok(examples)
  }

  fn problems(&mut self) -> Result<Vec<(usize, Diagnostic)>, Diagnostic> {
    let count = example::example_count(self.number).map_err(|e| {
      let code = if self.examples.is_empty() {
        Code::EmptySuite
      } else {
        Code::NoFailure
      };
      code.error(e)
    })?;
    self.check_drawings(count, |_| {})
  }

  fn check_drawings(
    &mut self,
    count: usize,
    mut observe: impl FnMut(&mut Self),
  ) -> Result<Vec<(usize, Diagnostic)>, Diagnostic> {
    let before = with(|session| session.selected());
    let mut wrong = Vec::new();
    for at in 0..count {
      let map = example::example_open(self.number, at).map_err(|e| Code::Drawing.error(e))?;
      let both = self.start().map_err(|e| Code::Start.error(e)).and_then(|()| {
        [false, true]
          .into_iter()
          .map(|backwards| {
            self.everything(backwards)?;
            example::difference(self.number, at).map_err(|e| Code::ExampleRun.error(e))
          })
          .collect::<Result<Vec<_>, _>>()
      });
      session::drop_map(map);
      session::select(before);
      if both.is_ok() {
        observe(self);
      }
      // Each is drawn at several places, one after the other.
      let index = at * self.examples.len() / count.max(1);
      let name = || self.examples.get(index);
      let both = both.map_err(|why| {
        if let Some(watch) = self.watch {
          (watch.failed_example)(index);
        }
        why.code.error(format!(
          "example {}: {}",
          name().map_or("", String::as_str),
          why.message
        ))
      });
      for differs in both?.into_iter().flatten() {
        if !wrong.iter().any(|(_, text)| *text == differs) {
          wrong.push((index, differs));
        }
      }
    }
    Ok(wrong)
  }

  fn start(&mut self) -> Result<(), String> {
    // Refuses a map on another schema. Each map has other numbers for the same
    // texts, and the module can ask for them as it starts.
    let texts = judge::report_texts(self.number)?;
    self.keep_costs();
    let measures = with_texts(&self.measures, |one| measures::measures_texts(one.number))?;
    self.running = Running::start(
      &self.part,
      texts,
      &measures,
      self.costs.is_some(),
      self.times,
      self.watch,
    )?;
    Ok(())
  }

  fn everything(&mut self, backwards: bool) -> Result<(), Diagnostic> {
    let done = self.each(backwards);
    if done.is_err() {
      // It is no part of an answer.
      let _ = judge::judge_said(self.number);
    }
    done
  }

  fn first_kinds(&self) -> Vec<u8> {
    whole_numbers(&self.part.facts["kinds"])
      .into_iter()
      .map(|k| k as u8)
      .collect()
  }

  fn each(&mut self, backwards: bool) -> Result<(), Diagnostic> {
    let kinds = self.first_kinds();
    let mut things: Vec<_> = with(|session| {
      let map = session.map()?;
      Some(map.subjects(&kinds))
    })
    .ok_or_else(|| Code::Bind.error("no map is open"))?;
    if backwards {
      things.reverse();
    }
    self.on_things(things)
  }

  fn on_things(&mut self, things: Vec<u32>) -> Result<(), Diagnostic> {
    self.asked = Asked {
      things: things.len(),
      ..Asked::default()
    };
    self.running.expect(things.len());
    if let Some(steps) = self.step_limit {
      self.running.cap(steps);
    }
    for (index, thing) in things.into_iter().enumerate() {
      let thing = thing as i32;
      for at in 0..judge::judge_begin(self.number, thing) {
        let other = judge::judge_at(self.number, thing, at);
        if other != NEXT
          && let Err(why) = self.one(thing, other)
        {
          if let Some(replay) = self.watch.and_then(|w| w.replay) {
            let fuel = self.running.budget().2 + self.running.steps;
            if self.start().is_ok() && judge::judge_at(self.number, thing, at) == other {
              self.running.replay([thing, other], fuel, replay);
            }
          }
          return Err(why);
        }
      }
      if let Some(batch) = &mut self.batch
        && ((index + 1).is_multiple_of(4096) || index + 1 == self.asked.things)
      {
        batch
          .add(judge::judge_batch(self.number).map_err(|e| Code::Answer.error(e))?)
          .map_err(|e| Code::Files.error(e))?;
      }
    }
    Ok(())
  }

  fn one(&mut self, first: i32, second: i32) -> Result<(), Diagnostic> {
    let Self {
      number, running, asked, ..
    } = self;
    let number = *number;
    let answer = running.judge(first, second);
    if asked.judged > 0 {
      asked.steps += running.steps;
      asked.words += running.words;
    } else {
      asked.first = running.steps - running.words * running::WORD;
    }
    asked.judged += 1;
    if loxodrome_engine::session::read_status() == 1 {
      asked.no_verdict += 1;
      taken(number, judge::judge_nothing(number))?;
      // A trapped guest has not restored its stack or its allocator.
      let budget = running.budget();
      self.start().map_err(|e| Code::Start.error(e))?;
      self.running.restore_budget(budget);
      return Ok(());
    }
    let code = match answer {
      Ok(code) => code,
      Err(error) => {
        let (at, (why, line)) = running.stopped();
        let part = at.map_or(&self.part, |at| &self.measures[at].part);
        let kind = if running.out_of_fuel {
          Code::Fuel
        } else if session::read_status() == 2 {
          Code::View
        } else {
          Code::Trap
        };
        let mut said = self.stopped(part, first, &why.unwrap_or(error), line, kind);
        if self.running.is_used_up() {
          said.message = format!("{}. {}", said.message, self.running.how_to_ask(self.id()));
        }
        return Err(said);
      }
    };
    match code {
      NOTHING => {
        let (done, empty) = judge::finish_emissions(number);
        self.asked.nothing += usize::from(empty);
        self.asked.no_verdict += done.saturating_sub(1).max(0) as usize;
        taken(number, if done == 0 { judge::judge_nothing(number) } else { done })
      }
      NO_VERDICT => {
        self.asked.no_verdict += 1;
        let property = usize::try_from(running.int(PROPERTY)?).ok();
        let property = property.and_then(|at| self.properties.get(at)).copied().unwrap_or(-1);
        let [reason, about, subject] = [running.int(REASON)?, running.int(ABOUT)?, running.int(SUBJECT)?];
        taken(number, judge::judge_gap(number, reason, about, subject, property))
      }
      MEASURED | 3..=5 => {
        let shown = running.int(SHOWN)?;
        if shown > 0 {
          let entries = address(running.int(shown as usize + 8)?);
          for at in 0..running.int(shown as usize)?.max(0) as usize {
            let entry = entries.saturating_add(at.saturating_mul(SHOWN_EACH));
            let (label, place) = (running.int(entry)?, running.int(entry.saturating_add(8))?);
            taken(number, judge::judge_shows(number, label, place))?;
          }
        }
        if code != MEASURED {
          let said = judge::judge_decided(number, code, running.int(REASON)?, running.int(PLACE)?);
          self.asked.nothing += usize::from(code == 5 && said == 0);
          self.asked.no_verdict += usize::from(said == NO_VERDICT);
          return taken(number, said);
        }
        let value = u64::from_le_bytes(running.bytes(VALUE)?);
        let is_whole = self.part.facts["whole"] == true;
        let value = if is_whole {
          value.cast_signed() as f64
        } else {
          f64::from_bits(value)
        };
        let said = judge::judge_measured(number, value, running.int(PLACE)?);
        // It measured, and nobody knows which limit holds there.
        self.asked.no_verdict += usize::from(said == NO_VERDICT);
        taken(number, said)
      }
      6.. => Err(self.stopped(
        &self.part,
        first,
        &format!("it answered {code}, which means nothing"),
        0,
        Code::Return,
      )),
      _ => {
        let fault = code.unsigned_abs();
        let (why, line) = (fault >> 24, (fault & 0xff_ffff) as i32);
        let mut said = self.stopped(
          &self.part,
          first,
          &loxodrome_digest::module::fault(why, source(&self.part, line)),
          line,
          loxodrome_digest::module::fault_code(why, source(&self.part, line)),
        );
        if OWN_FAULTS.contains(&why)
          && [".py, line ", ".ts, line "]
            .iter()
            .any(|one| said.message.contains(one))
        {
          said.message = format!("{}. {}", said.message, self.running.how_to_ask(self.id()));
        }
        Err(said)
      }
    }
  }

  fn stopped(&self, part: &Part, thing: i32, why: &str, line: i32, code: Code) -> Diagnostic {
    let id = with(|session| session.map().map(|map| map.ids.name(thing as u32).to_owned())).unwrap_or_default();
    let detail = session::rule_problem(source(part, line)).unwrap_or_else(|| code.error(why));
    detail.code.error(format!(
      "{}: it stopped at {id}: {}{}",
      self.id(),
      place(part, line),
      detail.message
    ))
  }
}

impl Drop for Rule {
  fn drop(&mut self) {
    judge::drop_rule(self.number);
  }
}

/// The modules with what a rule calls, each once.
fn called(facts: &Value, all: &[Measures]) -> Result<Vec<Arc<Opened>>, String> {
  let mut found: Vec<Arc<Opened>> = Vec::new();
  for (name, edition) in facts["measures"].as_object().into_iter().flatten() {
    // Not only the name: they can be open for another edition of the schema.
    let has = |one: &&Measures| one.0.part.facts["measures"][name] == *edition;
    let one = all.iter().find(has).ok_or_else(|| {
      let rule = facts["id"].as_str().unwrap_or_default();
      format!("{rule} calls {name}, and nobody handed over the module that measures it, in the edition {edition}")
    })?;
    if !found.iter().any(|other| other.number == one.0.number) {
      found.push(Arc::clone(&one.0));
    }
  }
  Ok(found)
}

type WithTexts<'a> = (&'a Part, Vec<i32>);

fn with_texts(
  all: &[Arc<Opened>],
  texts: impl Fn(&Opened) -> Result<Vec<i32>, String>,
) -> Result<Vec<WithTexts<'_>>, String> {
  all.iter().map(|one| Ok((&one.part, texts(one)?))).collect()
}

/// The numbers of the texts of a module while there is no map.
fn absent(part: &Part) -> Vec<i32> {
  let count = part.facts["texts"].as_i64().unwrap_or(0) as i32;
  (0..count).map(|at| judge::ABSENT - at).collect()
}

/// Optional lists to retain through a complete judgement or a replay.
#[derive(Clone, Copy, Default)]
pub struct Recording {
  /// Keep passing keys and any exact readings.
  pub passes: bool,
  /// Keep explicit skips and their reasons.
  pub skips: bool,
}

impl From<bool> for Recording {
  fn from(passes: bool) -> Self {
    Self { passes, skips: false }
  }
}

/// What rules said, in one.
#[derive(Default)]
struct Sums {
  passed: Option<Vec<Value>>,
  skipped: Option<Vec<Value>>,
  // A spilled list has no rows left in memory but still needs its field
  // in the report. A rule with no recorded readings omits it entirely.
  pass_readings: Option<Vec<Value>>,
  findings: Vec<Value>,
  gaps: Vec<Value>,
  stopped: Vec<Value>,
  not_in_data: std::collections::BTreeMap<String, u64>,
}

fn sort_key(field: &str, one: &Value) -> Vec<String> {
  let names: &[&str] = match field {
    "findings" | "pass_readings" | "skipped" => &["key"],
    "gaps" => &["rule", "key", "reason", "about"],
    _ => return vec![one.as_str().unwrap_or_default().to_owned()],
  };
  names
    .iter()
    .map(|name| one[name].as_str().unwrap_or_default().to_owned())
    .collect()
}

impl Sums {
  fn new(record_passes: bool) -> Self {
    Self {
      passed: record_passes.then(Vec::new),
      ..Self::default()
    }
  }

  fn add(&mut self, mut said: Value) {
    if let Some(rows) = said.get_mut("skipped").and_then(Value::as_array_mut) {
      self.skipped.get_or_insert_default().append(rows);
    }
    if let Some(keys) = &mut self.passed
      && let Some(more) = said["passed"].as_array_mut()
    {
      keys.append(more);
      if let Some(values) = said.get_mut("pass_readings").and_then(Value::as_array_mut) {
        self.pass_readings.get_or_insert_default().append(values);
      }
    }
    for (what, count) in said["not_in_data"].as_object().into_iter().flatten() {
      *self.not_in_data.entry(what.clone()).or_insert(0) += count.as_u64().unwrap_or(0);
    }
    for (list, all) in [("findings", &mut self.findings), ("gaps", &mut self.gaps)] {
      all.extend(said[list].as_array_mut().map(std::mem::take).unwrap_or_default());
    }
  }

  fn said(mut self) -> Value {
    self.findings.sort_by_cached_key(|one| sort_key("findings", one));
    self.gaps.sort_by_cached_key(|one| sort_key("gaps", one));
    let mut report = json!({});
    if let Some(mut keys) = self.passed {
      keys.sort_unstable_by(|a, b| a.as_str().cmp(&b.as_str()));
      report["passed"] = Value::Array(keys);
      if let Some(mut readings) = self.pass_readings {
        readings.sort_by_cached_key(|one| sort_key("pass_readings", one));
        report["pass_readings"] = Value::Array(readings);
      }
    }
    if let Some(mut rows) = self.skipped {
      rows.sort_by_cached_key(|one| sort_key("skipped", one));
      report["skipped"] = rows.into();
    }
    report["findings"] = Value::Array(self.findings);
    report["gaps"] = Value::Array(self.gaps);
    report["stopped"] = Value::Array(self.stopped);
    if !self.not_in_data.is_empty() {
      report["not_in_data_code"] = Code::NotInData.id().into();
    }
    report["not_in_data"] = json!(self.not_in_data);
    report
  }
}

/// Use [`Rule::lay`] first to apply the supplied profile to each rule.
/// Here the profile also sets validation severity and supplies diagnostics.
/// Passing an empty rule slice still checks the source rows.
/// Judge a map with rules, and give one report: what `example/judge.py` does
/// for rules in Python. Findings include the validation of the source,
/// even without a rule. Only refused maps have `problems`.
///
/// A rule that stops is set aside, and the others go on: `stopped` says which
/// ones and why. What it said before is not in the report. So a report with
/// something there does not say that all is well.
///
/// `tried` has the same lists for the rules that are on trial. `notes` says
/// what is odd about `profile`, which was laid on these rules before.
///
/// # Errors
/// An invalid profile. A refused map gives a fatal report.
pub fn report(schema: &str, rows: &str, rules: &mut [Rule], profile: &str) -> Result<Value, String> {
  report_recording(schema, rows, rules, profile, false)
}

fn refused(mut report: Value, recording: Recording) -> Value {
  if recording.skips {
    report["skipped"] = json!([]);
    report["tried"]["skipped"] = json!([]);
  }
  if recording.passes {
    report["passed"] = json!([]);
    report["tried"]["passed"] = json!([]);
  }
  report
}

/// Open JSON rows and release their map on return. Give a [Recording]
/// for passing keys or explicit skips, including separate trial lists.
/// Passing true still records only passes. Storage grows with the lists.
/// An older map stays allocated but must be selected again.
///
/// In a project beside the `loxodrome-rs` checkout, put these entries
/// under `[dependencies]` in `Cargo.toml`. Use the checkout's Rust toolchain.
///
/// ```toml
/// loxodrome-host = { path = "../loxodrome-rs/host" }
/// loxodrome-digest = { path = "../loxodrome-rs/digest" }
/// serde_json = "1"
/// wat = "1"
/// ```
///
/// Save this program as `src/main.rs` and run `cargo run`. One gate passes
/// at two steps. The other fails at three. The example uses `wat` to build
/// a small module in memory. Its integer conversion assumes a known count.
/// For real rows, use `lox-schema layout` and a compiled rule that handles
/// missing counts. Both inputs must use the same schema.
///
/// ```
/// use loxodrome_host::{Host, Rule, report_recording};
/// use serde_json::json;
///
/// fn main() -> Result<(), String> {
///     let mut layout = json!({
///         "format": 3, "crs": "OGC:CRS84", "name": "park", "version": 1,
///         "limits_by": [], "quantities": {},
///         "kinds": [{"name": "gate", "number": 0, "is": [], "properties": [
///             {"number": 0, "name": "geometry", "type": "point", "optional": false,
///              "link": "", "at_least": 0, "required": true, "severity": "error"},
///             {"number": 1, "name": "steps", "type": "int", "optional": false,
///              "link": "", "at_least": 0}
///         ]}]
///     });
///     layout["digest"] = json!(loxodrome_digest::of_layout(&layout));
///     let section = json!({
///         "format": 3, "words_of_core": 3, "schema": layout["digest"], "words": {},
///         "properties": [["gate", "steps"]], "kinds": [], "texts": [],
///         "labels": [], "files": ["gate.rs"], "examples": [
///             {"name":"two","things":[{"kind":"gate","id":"A","values":{"geometry":[0,0],"steps":2}}],"expect":[]},
///             {"name":"three","things":[{"kind":"gate","id":"B","values":{"geometry":[0,0],"steps":3}}],
///              "expect":[{"on":"B","value":3,"at":[0,0],"shown":{}}]}
///         ],
///         "rule": {"numbers": [], "id": "gate.steps", "version": 1,
///             "text": "Keep the approach short.", "kind": "gate", "link": null,
///             "limit": {"name": "max_steps", "value": 2, "stricter": 1,
///                       "why": "Leave room for a ramp."}, "exceptions": []}
///     });
///     let text: String = section.to_string().bytes().map(|b| format!("\\{b:02x}")).collect();
///     let bytes = wat::parse_str(format!(r#"(module
///         (import "core" "number_of" (func $read (param i32 i32) (result f64)))
///         (import "property" "0" (global $steps i32))
///         (memory (export "memory") 1)
///         (func (export "judge") (param $gate i32) (param i32) (result i32)
///           (i64.store (i32.const 16) (i64.trunc_f64_s (call $read (local.get $gate) (global.get $steps))))
///           (i32.store (i32.const 24) (i32.const -1))
///           (i32.const 0))
///         (@custom "rule" "{text}"))"#)).unwrap();
///     let layout = layout.to_string();
///     let host = Host::new()?;
///     let mut rule = Rule::new(&host, &layout, &bytes, &[])?;
///     assert!(rule.check()?.is_empty());
///     let rows = r#"{"crs":"OGC:CRS84","gate":[
///         {"id":"east","geometry":[10000,0],"steps":2},
///         {"id":"west","geometry":[0,0],"steps":3}
///     ]}"#;
///     let result = report_recording(&layout, rows, &mut [rule], "", true)?;
///     assert_eq!(result["problems"], json!([]));
///     assert_eq!(result["stopped"], json!([]));
///     assert_eq!(result["gaps"], json!([]));
///     assert_eq!(result["passed"], json!(["gate.steps/east"]));
///     assert_eq!(result["findings"][0]["subjects"], json!(["west"]));
///     Ok(())
/// }
/// ```
///
/// # Errors
/// As [`report`]. Refusal is a report, including empty pass lists if requested.
pub fn report_recording(
  schema: &str,
  rows: &str,
  rules: &mut [Rule],
  profile: &str,
  recording: impl Into<Recording>,
) -> Result<Value, String> {
  let recording = recording.into();
  let map = match open_map(schema, rows) {
    Ok(map) => map,
    Err(error) => return Ok(refused(rows::refused(schema, rows, &error), recording)),
  };
  let said = report_open_recording(rules, profile, recording);
  session::drop_map(map);
  said
}

/// Judge the selected map on this thread and leave it selected. With an
/// empty rule slice only schema checks contribute. Inspect `stopped` for
/// individual rule failures as in [`report`].
///
/// # Errors
/// An invalid profile or failure assembling the report.
pub fn report_open(rules: &mut [Rule], profile: &str) -> Result<Value, String> {
  report_open_recording(rules, profile, false)
}

/// As [report_open], optionally including `passed` and `skipped` for active and
/// trial rules.
///
/// # Errors
/// As [report_open].
pub fn report_open_recording(
  rules: &mut [Rule],
  profile: &str,
  recording: impl Into<Recording>,
) -> Result<Value, String> {
  timed_report(rules, profile, recording.into(), false, None, None, None)
}

fn timed_report(
  rules: &mut [Rule],
  profile: &str,
  recording: Recording,
  timings: bool,
  pool: Option<&parallel::Pool<'_>>,
  mut spill: Option<&mut spill::Spill>,
  mut unmeasured: Option<&mut Vec<String>>,
) -> Result<Value, String> {
  let before = timings.then(|| timing::Clock::start(false));
  let (mut counts, mut tried) = (Sums::new(recording.passes), Sums::new(recording.passes));
  if recording.skips {
    counts.skipped = Some(vec![]);
    tried.skipped = Some(vec![]);
  }
  let validation = loxodrome_engine::session::validation(profile)?;
  counts.findings = validation.findings;
  let mut ids: Vec<String> = rules.iter().map(|rule| rule.id().to_owned()).collect();
  ids.extend(validation.ids);
  let mut notes = loxodrome_engine::settings::strangers(profile, &ids)?;
  notes.extend(validation.notes);
  if let Some(clock) = before {
    clock.end("validation", None);
  }
  let judging = timings.then(|| timing::Clock::start(false));
  let dir = spill.as_ref().map(|out| out.dir.clone());
  let mut answers = pool
    .map(|pool| pool.run(rules, profile, recording, timings, dir.as_deref()))
    .transpose()?
    .map(Vec::into_iter);
  for rule in rules.iter_mut() {
    let output = match &mut answers {
      Some(answers) => answers.next().ok_or("missing worker result")?,
      None => parallel::judge(rule, recording, timings, dir.as_deref()),
    };
    if let Some(costs) = output.costs {
      rule.costs = Some(costs);
    }
    let all = if rule.is_on_trial() { &mut tried } else { &mut counts };
    if let Some(error) = output.batch.as_ref().and_then(|batch| batch.error.as_ref()) {
      return Err(error.clone());
    }
    match output.said {
      Ok(mut said) => {
        if output.unmeasured
          && let Some(ids) = &mut unmeasured
        {
          ids.push(rule.id().to_owned());
        }
        if let (Some(out), Some(batch)) = (&mut spill, output.batch) {
          said = out.commit(rule.is_on_trial(), batch, said)?;
        }
        all.add(said);
        notes.extend(output.notes.into_iter().map(|text| (rule.id().to_owned(), text)));
      }
      Err(Diagnostic { code, message: why }) => {
        if output.exhausted {
          // A whole-rule gap is distinct from a completed comparison.
          all.gaps.push(
            json!({"rule": rule.id(), "subjects": [], "key": judge::result_key(rule.id(), [], []),
            "reason":"budget", "code":loxodrome_digest::codes::Code::Budget.id(), "about":null}),
          );
        }
        all
          .stopped
          .push(json!({ "rule": rule.id(), "why": why, "code": code.id() }));
      }
    }
  }
  if let Some(clock) = judging {
    clock.end("rules", None);
  }
  let finish = timings.then(|| timing::Clock::start(false));
  notes.sort();
  let notes = notes
    .into_iter()
    .map(|(rule, text)| json!({ "rule": rule, "text": text }));
  let mut out = counts.said();
  out["builds"] = builds(rules);
  let missing = session::missing_tables(rules.iter().map(|r| (r.id().to_owned(), r.first_kinds())).collect());
  if !missing.is_empty() {
    out["missing_tables"] = json!(missing);
  }
  out["problems"] = json!([]);
  out["tried"] = tried.said();
  out["notes"] = notes.collect();
  with(|session| {
    if let Some(map) = session.map() {
      map.sources(&mut out);
      map.sources(&mut out["tried"]);
    }
  });
  if let Some(clock) = finish {
    clock.end("assemble", None);
  }
  Ok(out)
}

fn builds(rules: &[Rule]) -> Value {
  Value::Object(rules.iter().map(|r| (r.id().to_owned(), r.build.clone())).collect())
}

/// If the core refused an answer, what it says about that.
fn taken(rule: i32, code: i32) -> Result<(), Diagnostic> {
  if code >= 0 {
    return Ok(());
  }
  judge::judge_result(rule).and(Err(Code::Answer.error("the core refused the answer")))
}

/// Names of the measurements in a module, or of those that a rule calls.
fn names(facts: &Value) -> impl Iterator<Item = &String> {
  facts["measures"]
    .as_object()
    .into_iter()
    .flat_map(serde_json::Map::keys)
}

fn source(part: &Part, line: i32) -> &str {
  part.facts["files"][(line >> 16) as usize]
    .as_str()
    .unwrap_or("the rule")
}

/// File and line, as a module says them in one number.
fn place(part: &Part, line: i32) -> String {
  let file = source(part, line);
  let line = line & 0xffff;
  if line == 0 {
    String::new()
  } else {
    format!("{file}, line {line}: ")
  }
}

fn address(at: i32) -> usize {
  at.cast_unsigned() as usize
}

fn whole_numbers(all: &Value) -> Vec<i32> {
  let all = all.as_array().into_iter().flatten();
  all.map(|one| one.as_i64().map_or(-1, |number| number as i32)).collect()
}

fn said(error: wasmtime::Error) -> String {
  format!("{error:#}")
}

//! Build the native extension for the `loxodrome` Python package.
//!
//! This library exports a Python module. It has no public Rust types.
//! Trace a distance through [`Point`](../loxodrome_rs/struct.Point.html), map reads through
//! [`Map`](../loxodrome_engine/map/struct.Map.html) and compiled rules through
//! [`Host`](../loxodrome_host/struct.Host.html). A Rust program can call those crates
//! directly. Keep engine handles on the thread that created them.
#![doc = include_str!("../../engine/src/grid-to-point.md")]
//! See [the Python package](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome/README.md),
//! [map import](https://github.com/eddieland/loxodrome-rs/blob/main/docs/in-and-out.md) and
//! [the build instructions](https://github.com/eddieland/loxodrome-rs/blob/main/CONTRIBUTING.md).

#![deny(
  missing_docs,
  rustdoc::broken_intra_doc_links,
  rustdoc::private_intra_doc_links,
  rustdoc::invalid_codeblock_attributes
)]

mod columns;

use pyo3::prelude::*;

// For `lox judge` with LOX_PAGING=always. Python has its own.
#[global_allocator]
static MEMORY: loxodrome_host::judging::paged::Paged = loxodrome_host::judging::paged::Paged;

#[pymodule]
mod _loxodrome_rs {
  use pyo3::prelude::*;

  #[pymodule_export]
  use super::rules;

  #[pymodule_init]
  fn distances(module: &Bound<'_, PyModule>) -> PyResult<()> {
    loxodrome_rs::python::add_to(module)
  }
}

/// Everything here belongs to one thread: what is handed out lies on its
/// shelves.
#[pymodule(submodule)]
mod rules {
  use std::collections::BTreeMap;

  use loxodrome_digest::json;
  use loxodrome_engine::map::{Map, Thing};
  use loxodrome_engine::schema::Schema;
  use loxodrome_engine::session::with;
  use loxodrome_engine::{each_call, each_step, each_word, example, judge, rows};
  use loxodrome_host::judging::{Request, outcome, workers};
  use loxodrome_host::keep::{Build, Input, Run};
  use loxodrome_host::{Host, Recording};
  use pyo3::exceptions::PyValueError;
  use pyo3::prelude::*;

  /// The words of the core that rules are written for, as a number.
  #[pymodule_export]
  const WORDS_OF_CORE: u32 = loxodrome_engine::rule::WORDS;

  #[pymodule_export]
  const MAX_EXTENT_M: f64 = loxodrome_engine::space::Space::MAX_EXTENT_M;

  /// The macro of the module does not see what another macro makes.
  #[pymodule_init]
  fn words(module: &Bound<'_, PyModule>) -> PyResult<()> {
    macro_rules! add {
      ($($name:ident($($value:ident: $kind:ty),*) -> $gives:ty;)*) => {
        $(module.add_function(wrap_pyfunction!(super::numbers::$name, module)?)?;)*
      };
    }
    each_word!(add);
    each_call!(add);
    each_step!(add);
    Ok(())
  }

  fn on_map<T>(call: impl FnOnce(&mut Map) -> Result<T, String>) -> PyResult<T> {
    with(|session| call(session.map_mut().ok_or("no map is open")?)).map_err(PyValueError::new_err)
  }

  /// Use the module reader's exact rules for literal reasons.
  #[pyfunction]
  fn valid_reason(text: &str) -> bool {
    loxodrome_digest::module::valid_reason(text)
  }

  /// Same digest as the native and page hosts.
  #[pyfunction]
  fn digest(bytes: &[u8]) -> String {
    loxodrome_digest::digest(bytes)
  }

  /// The declaration carried by a compiled module.
  #[pyfunction]
  fn rule_section(module: &[u8]) -> PyResult<String> {
    loxodrome_host::says(module).map_err(PyValueError::new_err)
  }

  /// Evidence for one key, including values that are live only during the call.
  #[pyfunction]
  fn explain(layout: &str, rows: &str, key: &str, modules: Vec<Vec<u8>>, files: &str, times: u32) -> PyResult<String> {
    let files = json::read(files).map_err(invalid)?;
    loxodrome_profile::explain::run(layout, rows, key, &modules, &files, times)
      .map(|v| v.to_string())
      .map_err(PyValueError::new_err)
  }

  /// Validate the manifest before calling the standard library inflater.
  #[pyfunction]
  fn kept_length(line: &str) -> PyResult<usize> {
    loxodrome_host::keep::length(line).map_err(PyValueError::new_err)
  }

  #[derive(FromPyObject)]
  enum Capture<'a> {
    #[pyo3(transparent)]
    Json(Bound<'a, pyo3::types::PyString>),
    #[pyo3(transparent)]
    Packed(std::path::PathBuf),
  }

  #[pyclass]
  struct Kept(Run);

  #[pymethods]
  impl Kept {
    #[new]
    fn new(line: &str, body: &[u8]) -> PyResult<Self> {
      Run::open(line, body).map(Self).map_err(PyValueError::new_err)
    }

    #[staticmethod]
    // Keep the six positional arguments compatible with older Python callers.
    #[expect(clippy::too_many_arguments)]
    #[pyo3(signature = (layout, profile, budgets, passes, modules, rows, *, jobs="1", skips=false))]
    fn capture(
      layout: String,
      profile: String,
      budgets: String,
      passes: bool,
      modules: Vec<Build>,
      rows: Option<Capture<'_>>,
      jobs: &str,
      skips: bool,
    ) -> PyResult<Self> {
      let input = match &rows {
        Some(Capture::Json(text)) => Input::Rows(text.extract()?),
        Some(Capture::Packed(path)) => Input::Packed(path),
        None => Input::Selected,
      };
      let jobs = workers(jobs).map_err(PyValueError::new_err)?;
      Run::capture_with(
        layout,
        input,
        profile,
        budgets,
        Recording { passes, skips },
        modules,
        jobs,
      )
      .map(Self)
      .map_err(PyValueError::new_err)
    }

    fn pack(&self) -> PyResult<(String, Vec<u8>)> {
      self.0.pack().map_err(PyValueError::new_err)
    }

    #[getter]
    fn unmeasured(&self) -> Vec<String> {
      self.0.unmeasured.clone()
    }

    #[getter]
    fn first_finding(&self) -> Option<&str> {
      let report = &self.0.report;
      report["findings"][0]["key"]
        .as_str()
        .or_else(|| report["tried"]["findings"][0]["key"].as_str())
    }

    fn output(&self, text: bool) -> (u8, String) {
      self.0.output(text)
    }

    fn explain(&self, id: &str, key: &str, changed: Option<&str>) -> PyResult<String> {
      loxodrome_profile::explain::kept(&self.0, id, key, changed)
        .map(|v| v.to_string())
        .map_err(PyValueError::new_err)
    }

    #[pyo3(signature = (*, jobs="1"))]
    fn replay(&self, jobs: &str) -> PyResult<(bool, String, String)> {
      let jobs = workers(jobs).map_err(PyValueError::new_err)?;
      let report = self.0.replay_with(jobs).map_err(PyValueError::new_err)?;
      let (same, line) = self.0.compare(&report);
      Ok((same, line, report.to_string()))
    }

    #[getter]
    fn schema(&self) -> &str {
      &self.0.schema
    }
    #[getter]
    fn snapshot(&self) -> Option<&str> {
      (!self.0.refused()).then_some(&self.0.map)
    }
    #[getter]
    fn profile(&self) -> &str {
      &self.0.profile
    }
    #[getter]
    fn modules(&self) -> Vec<&[u8]> {
      self.0.modules().collect()
    }
  }

  #[pyfunction]
  fn spill_summary(file: &str) -> PyResult<String> {
    loxodrome_host::judging::spill_summary(file)
      .map(|v| v.to_string())
      .map_err(PyValueError::new_err)
  }

  /// Keep the judgement in memory for the standalone HTML writer.
  #[pyfunction]
  fn judge_files(
    args: Vec<String>,
    sources: std::collections::BTreeMap<String, String>,
    passes: bool,
  ) -> PyResult<String> {
    loxodrome_host::command::request(args)
      .and_then(|request| {
        outcome(Request {
          map_digest: !sources.is_empty(),
          sources,
          recording: Recording {
            passes,
            ..request.recording
          },
          cost: false,
          spill: None,
          ..request
        })
      })
      .map(|done| done.into_report().to_string())
      .map_err(PyValueError::new_err)
  }

  /// Check one rule for a folder report, with the same coverage as the
  /// single-file command.
  #[pyfunction]
  fn try_files(args: Vec<String>) -> PyResult<String> {
    loxodrome_host::trying::inspect(args, Some(loxodrome_profile::branches::examples), false)
      .map(|told| told.into_report().to_string())
      .ok_or_else(|| PyValueError::new_err("give a schema, a map and a rule"))
  }

  /// Include every local import read by the compiler in a folder build's cache
  /// key.
  #[pyfunction]
  fn compiler_sources(file: &str) -> PyResult<Vec<(String, String)>> {
    rule_compiler::command::sources(file).map_err(PyValueError::new_err)
  }

  /// The id of the rule in a source, without running it.
  #[pyfunction]
  fn rule_id(file: &str) -> Option<String> {
    rule_compiler::command::rule_id(file)
  }

  /// Run the compiler's source checks before importing a plain rule.
  #[pyfunction]
  fn check_plain(file: &str, kinds: &str) -> PyResult<String> {
    rule_compiler::command::check_plain(file, kinds).map_err(PyValueError::new_err)
  }

  /// The source digest and the compiler’s choice of arithmetic.
  #[pyfunction]
  fn check_source(file: &str, kinds: &str) -> PyResult<(String, bool)> {
    rule_compiler::command::check_source(file, kinds).map_err(PyValueError::new_err)
  }

  /// Which library methods can take a field in the compiled layout.
  #[pyfunction]
  fn property_words(link: &str, reverse: bool) -> &'static [&'static str] {
    let several = match link {
      "" => None,
      "one" => Some(false),
      "several" => Some(true),
      _ => return &[],
    };
    rule_compiler::property_words(several, reverse)
  }

  #[pymodule_export]
  const PLAN_METHODS: &[&str] = loxodrome_schema::Kind::PLAN_METHODS;

  /// Run the same commands as the standalone tools, with their exit codes.
  #[pyfunction]
  #[pyo3(signature = (name, args, sources=None, stopped=Vec::new()))]
  fn command(
    name: &str,
    args: Vec<String>,
    sources: Option<std::collections::BTreeMap<String, String>>,
    stopped: Vec<std::collections::BTreeMap<String, Option<String>>>,
  ) -> PyResult<u8> {
    Ok(match name {
      "compile" => rule_compiler::command::command(args),
      "try" => loxodrome_host::command::try_rule(args, Some(loxodrome_profile::branches::examples)),
      "judge" => loxodrome_host::command::judge(
        args,
        sources.unwrap_or_default(),
        stopped.into_iter().map(|one| serde_json::json!(one)).collect(),
      ),
      "profile" => loxodrome_profile::command::command(args),
      _ => return Err(PyValueError::new_err(format!("no such command: {name}"))),
    })
  }

  /// A schema that is written as TOML, as `python` or as `layout`.
  #[pyfunction]
  fn print_schema(what: &str, file: &str) -> PyResult<String> {
    loxodrome_schema::print(what, file).map_err(PyValueError::new_err)
  }

  /// Refuse a layout whose positions this command cannot explain yet.
  /// A schema made from its classes alone has none.
  #[pyfunction]
  fn refuse_flat(layout: &str, command: &str) -> PyResult<()> {
    if layout.is_empty() {
      return Ok(());
    }
    let layout: serde_json::Value = serde_json::from_str(layout).map_err(invalid)?;
    let crs = serde_json::from_value(layout["crs"].clone()).map_err(invalid)?;
    let name = layout["name"].as_str().unwrap_or_default();
    loxodrome_schema::refuse_flat(name, &crs, command).map_err(PyValueError::new_err)
  }

  #[pyfunction]
  fn expectations(layout: &str, module: &[u8], measures: Vec<Vec<u8>>) -> PyResult<String> {
    loxodrome_profile::expectations::read(layout, module, &measures).map_err(PyValueError::new_err)
  }

  /// Apply the same declaration and measurement checks as lox-schema fill.
  #[pyfunction]
  fn fill_for_compiler(schema: &str, said: &str, settings: &str) -> PyResult<String> {
    let layout = loxodrome_schema::open(schema).map_err(PyValueError::new_err)?;
    loxodrome_schema::fill_for_compiler(&layout, said, settings).map_err(PyValueError::new_err)
  }

  /// What single rules may take more than others: by their id, how many times
  /// as much and why. None if there is no such file.
  #[pyfunction]
  fn budgets(file: &str) -> PyResult<std::collections::BTreeMap<String, (u32, String)>> {
    let all = loxodrome_schema::budgets(file).map_err(PyValueError::new_err)?;
    let both = |(id, budget): (String, loxodrome_schema::Budget)| (id, (budget.times, budget.why));
    Ok(all.into_iter().map(both).collect())
  }

  /// What to write there for a rule that may take so many times as much now.
  #[pyfunction]
  fn how_to_ask(id: &str, times: u32) -> String {
    loxodrome_schema::how_to_ask(id, times)
  }

  /// Select a new map only after accepting its initial rows.
  #[pyfunction]
  #[pyo3(signature = (schema, rows=None))]
  fn open_map(schema: &str, rows: Option<&str>) -> PyResult<i32> {
    let mut map = Schema::read(schema).and_then(Map::new).map_err(PyValueError::new_err)?;
    if let Some(data) = rows {
      rows::edit(&mut map, data).map_err(PyValueError::new_err)?;
    }
    Ok(with(|session| session.hold_map(map)))
  }

  /// Shared defaults change the schema digest but never the interpretation of
  /// rows.
  #[pyfunction]
  fn refresh_schema(previous: &str, layout: &str) -> PyResult<bool> {
    let shape = |text: &str| -> PyResult<_> {
      let mut data: serde_json::Map<String, serde_json::Value> = serde_json::from_str(text).map_err(invalid)?;
      data.retain(|key, _| !matches!(key.as_str(), "digest" | "shared" | "words" | "measures" | "version"));
      Ok(data)
    };
    if shape(previous)? != shape(layout)? {
      return Ok(false);
    }
    on_map(|map| {
      if map.schema.digest != Schema::read(previous)?.digest {
        return Ok(false);
      }
      map.schema = Schema::read(layout)?.into();
      Ok(true)
    })
  }

  /// Check all columns and source ids before publishing any rows.
  #[pyfunction]
  fn load_tables(py: Python<'_>, tables: &Bound<'_, PyAny>) -> PyResult<()> {
    // Python iterators can call back into the session. Release the borrow
    // before extraction and check the destination again when publishing.
    let schema = with(|s| s.for_load().map(|map| map.schema.clone())).map_err(PyValueError::new_err)?;
    let mut tables = super::columns::extract(tables, &schema)?;
    with(|session| {
      session.try_load(|map| super::columns::load(py, map, &mut tables, &BTreeMap::new(), |_, _| Ok(None)))
    })
    .map_err(PyValueError::new_err)
  }

  /// Check a new table map in isolation. A strict row refusal returns the
  /// first finding for the adapter to name its original column and row.
  /// For a table in `blocks`, `draw` gets at most so many rows at a time.
  #[pyfunction]
  #[pyo3(signature = (schema, tables, edit, recover, draw, blocks=None))]
  fn open_tables(
    py: Python<'_>,
    schema: &str,
    mut tables: Vec<super::columns::Columns>,
    edit: &str,
    recover: bool,
    draw: &Bound<'_, PyAny>,
    blocks: Option<BTreeMap<usize, usize>>,
  ) -> PyResult<(i32, Option<String>)> {
    super::columns::check_sources(&tables)?;
    let mut map = Schema::read(schema).and_then(Map::new).map_err(PyValueError::new_err)?;
    if !recover {
      // Ask the adapter for one drawing at a time, outside any borrow of
      // the session. Preserve the adapter's original exception on refusal.
      let mut failure = None;
      let read = |index: usize, rows: Option<std::ops::Range<usize>>| {
        let points = match rows {
          Some(rows) => draw.call1((index, rows.start, rows.len())),
          None => draw.call1((index,)),
        };
        points.and_then(|p| p.extract()).map_err(|error| {
          failure = Some(error);
          String::new()
        })
      };
      map = super::columns::load(py, map, &mut tables, &blocks.unwrap_or_default(), read)
        .map_err(|why| failure.unwrap_or_else(|| PyValueError::new_err(why)))?;
    }
    if !edit.is_empty() {
      rows::edit(&mut map, edit).map_err(|why| PyValueError::new_err(format!("the data does not fit: {why}")))?;
    }
    if recover {
      super::columns::check_source_ids(&map.schema, &tables).map_err(PyValueError::new_err)?;
      for table in &tables {
        table.remember(&mut map);
      }
    } else if let Some(problem) = map.validation("").map_err(PyValueError::new_err)?.findings.first() {
      return Ok((-1, Some(problem.to_string())));
    }
    Ok((with(|session| session.hold_map(map)), None))
  }

  /// Keep the source ids also when the row reader recovered the tables.
  #[pyfunction]
  fn table_sources(tables: Vec<super::columns::Columns>) -> PyResult<()> {
    super::columns::check_sources(&tables)?;
    // Borrowing for a write retires readings, so refuse before it.
    with(|session| match session.map() {
      Some(map) => super::columns::check_source_ids(&map.schema, &tables),
      None => Ok(()),
    })
    .map_err(PyValueError::new_err)?;
    on_map(|map| {
      for table in &tables {
        table.remember(map);
      }
      Ok(())
    })
  }

  /// Add, replace and take away things. Gives those that changed, and those
  /// that came.
  #[pyfunction]
  fn edit(rows: &str) -> PyResult<rows::Changed> {
    with(|session| session.edit(rows)).map_err(PyValueError::new_err)
  }

  #[pyfunction]
  #[pyo3(signature = (message, layout=None, data=None))]
  fn fatal(message: &str, layout: Option<&str>, data: Option<&str>) -> String {
    match (layout, data) {
      (Some(layout), Some(data)) => rows::refused(layout, data, message),
      _ => rows::fatal(message),
    }
    .to_string()
  }

  /// What is wrong with individual rows of the open map.
  #[pyfunction]
  fn validation(profile: &str) -> PyResult<String> {
    let result = loxodrome_engine::session::validation(profile).map_err(PyValueError::new_err)?;
    Ok(with_sources(serde_json::json!(result)))
  }

  #[pyfunction]
  fn missing_tables(rules: Vec<(String, Vec<u8>)>) -> std::collections::BTreeMap<String, Vec<String>> {
    loxodrome_engine::session::missing_tables(rules)
  }

  #[pyfunction]
  fn subjects(kinds: Vec<u8>) -> PyResult<Vec<Thing>> {
    with(|session| Some(session.map()?.subjects(&kinds))).ok_or_else(|| PyValueError::new_err("no map is open"))
  }

  #[pyfunction]
  fn things(kind: u8) -> PyResult<Vec<Thing>> {
    with(|session| Some(session.map()?.things(kind).collect())).ok_or_else(|| PyValueError::new_err("no map is open"))
  }

  #[pyfunction]
  fn id_of(thing: Thing) -> String {
    with(|session| session.map().map_or("", |map| map.id(thing)).to_owned())
  }

  #[pyfunction]
  fn text(number: u32) -> String {
    with(|session| session.map().map_or("", |map| map.texts.name(number)).to_owned())
  }

  /// A rule by what it says about itself, for maps on this schema, with a newer
  /// file beside it and a profile on top, or empty texts. Gives its number.
  #[pyfunction]
  fn open_rule(schema: &str, rule: &str, file: &str, profile: &str) -> PyResult<i32> {
    judge::open_rule(schema, rule, file, profile).map_err(PyValueError::new_err)
  }

  /// Check a fresh source declaration and apply its adjacent settings.
  #[pyfunction]
  fn source_rule(schema: &str, rule: &str, file: &str) -> PyResult<String> {
    loxodrome_engine::settings::from_source(schema, rule, file).map_err(PyValueError::new_err)
  }

  /// What a rule says about itself, with what the file beside it says.
  #[pyfunction]
  fn fill_settings(schema: &str, rule: &str, file: &str) -> PyResult<String> {
    loxodrome_engine::settings::fill(schema, rule, file).map_err(PyValueError::new_err)
  }

  /// Rules that a profile names and that are not among these, each with a text.
  #[pyfunction]
  #[allow(clippy::needless_pass_by_value)]
  fn strangers(profile: &str, ids: Vec<String>) -> PyResult<Vec<(String, String)>> {
    loxodrome_engine::settings::strangers(profile, &ids).map_err(PyValueError::new_err)
  }

  /// What somebody should know who laid a profile on a rule.
  #[pyfunction]
  fn rule_notes(rule: i32) -> PyResult<Vec<String>> {
    judge::rule_notes(rule).map_err(PyValueError::new_err)
  }

  /// JSON with what a host needs to know of a rule.
  #[pyfunction]
  fn rule_facts(rule: i32) -> PyResult<String> {
    let facts = judge::rule_facts(rule).map_err(PyValueError::new_err)?;
    Ok(facts.to_string())
  }

  /// Require the starting tables unless the caller reports missing tables
  /// separately.
  #[pyfunction]
  #[pyo3(signature = (rule, *, allow_missing_tables=false))]
  fn rule_texts(rule: i32, allow_missing_tables: bool) -> PyResult<Vec<i32>> {
    if allow_missing_tables {
      judge::report_texts(rule)
    } else {
      judge::rule_texts(rule)
    }
    .map_err(PyValueError::new_err)
  }

  /// The reason an interpreted callback could not measure its target.
  #[pyfunction]
  fn emit_gap_said(reason: String, about: String) -> i32 {
    loxodrome_engine::session::emit_gap_said(reason, about)
  }

  /// A named place in a measurement from Python.
  #[pyfunction]
  fn emit_show_said(label: String, place: i32) -> i32 {
    loxodrome_engine::session::emit_show_said(label, place)
  }

  /// A finding shows this place as well, under this name.
  #[pyfunction]
  fn judge_shows_said(rule: i32, label: &str, place: i32) -> PyResult<()> {
    judge::judge_shows_said(rule, label, place).map_err(PyValueError::new_err)
  }

  /// The rule has no verdict: why, and what is missing.
  #[pyfunction]
  fn judge_gap_said(rule: i32, reason: &str, about: &str) -> PyResult<()> {
    judge::judge_gap_said(rule, reason, about).map_err(PyValueError::new_err)
  }

  /// What can have looked as far as this thing, for whoever judges again.
  #[pyfunction]
  fn judge_near(rule: i32, thing: i32) -> PyResult<Vec<i32>> {
    judge::judge_near(rule, thing).map_err(PyValueError::new_err)
  }

  #[pyfunction]
  #[pyo3(signature = (rule, selection=None))]
  fn judge_enter(rule: i32, selection: Option<Vec<u32>>) -> PyResult<()> {
    with(|s| s.enter(rule, selection)).map_err(PyValueError::new_err)
  }

  /// Return a replacement list only if the caller selected ineligible subjects.
  #[pyfunction]
  fn judge_select(rule: i32, kinds: &[u8], mut selection: Vec<Thing>) -> PyResult<Option<Vec<Thing>>> {
    // Reject overflow before entering. judge_begin takes a signed index.
    if selection.iter().any(|&t| t > i32::MAX as u32) {
      return Err(pyo3::exceptions::PyOverflowError::new_err("thing number exceeds i32"));
    }
    with(|s| {
      let map = s.map().ok_or_else(|| PyValueError::new_err("no map is open"))?;
      let count = selection.len();
      // A rejected row has no live kind. judge_begin already checks its schema
      // evidence.
      selection.retain(|&t| match map.kind(t) {
        loxodrome_engine::map::NOT_HERE => true,
        kind => kinds.contains(&kind),
      });
      let replacement = (selection.len() != count).then(|| selection.clone());
      s.enter(rule, Some(selection)).map_err(PyValueError::new_err)?;
      Ok(replacement)
    })
  }

  #[pyfunction]
  fn rule_error() -> Option<String> {
    loxodrome_engine::session::rule_error(".py")
  }

  #[pyfunction]
  fn near_error() -> Option<String> {
    loxodrome_engine::session::near_error()
  }

  #[pyfunction]
  fn judge_leave(rule: i32) {
    judge::judge_leave(rule);
  }

  /// JSON with everything that a rule said since the last time.
  #[pyfunction]
  fn judge_said(rule: i32) -> PyResult<String> {
    Ok(with_sources(judge::judge_said(rule).map_err(PyValueError::new_err)?))
  }

  fn with_sources(mut said: serde_json::Value) -> String {
    with(|session| {
      if let Some(map) = session.map() {
        map.sources(&mut said);
      }
    });
    said.to_string()
  }

  thread_local! {
    static HOST: Result<Host, String> = Host::new();
  }

  /// The edition of a module, from its bytes, and names of the measurements in
  /// it.
  #[pyfunction]
  fn measures_in(module: &[u8]) -> (String, Vec<String>) {
    loxodrome_host::Measures::said_in(module)
  }

  /// The measurements in the bytes of a module, for maps on a schema.
  #[pyclass(unsendable, frozen)]
  struct Measures(loxodrome_host::Measures);

  /// Keep the same guest and its readings until a source or budget changes.
  #[pyclass(unsendable)]
  struct WatchRule(loxodrome_host::Rule);

  #[pymethods]
  impl WatchRule {
    #[new]
    fn new(layout: &str, module: &[u8], measures: Vec<PyRef<'_, Measures>>, times: u32) -> PyResult<Self> {
      let measures: Vec<_> = measures.iter().map(|m| m.0.clone()).collect();
      let mut rule = HOST
        .with(|host| loxodrome_host::Rule::new(host.as_ref()?, layout, module, &measures))
        .map_err(PyValueError::new_err)?;
      rule.allow(times);
      rule.remember(true);
      Ok(Self(rule))
    }

    fn check(&self, layout: &str, section: &str) -> PyResult<Vec<(String, Vec<String>)>> {
      // Examples always use the author's current limits, even under a profile.
      self
        .0
        .again(layout, section)
        .and_then(|mut rule| rule.check_examples())
        .map_err(PyValueError::new_err)
    }

    fn lay(&mut self, layout: &str, file: &str, profile: &str) -> PyResult<bool> {
      self.0.lay(layout, file, profile).map_err(PyValueError::new_err)?;
      Ok(self.0.is_on_trial())
    }

    fn judge(&mut self, profile: &str, aside: bool) -> PyResult<(String, usize)> {
      let rules = if aside {
        &mut []
      } else {
        std::slice::from_mut(&mut self.0)
      };
      let report = loxodrome_host::report_open(rules, profile).map_err(PyValueError::new_err)?;
      if !report["stopped"][0].is_null() || !report["tried"]["stopped"][0].is_null() {
        self.0.remember(true);
      }
      Ok((report.to_string(), if aside { 0 } else { self.0.asked().judged }))
    }
  }

  /// Such a module, started for the map that was open then.
  #[pyclass(unsendable)]
  struct Started(loxodrome_host::Started);
  /// Compiled rules shared by the source, workers and merger.
  #[pyclass(unsendable)]
  struct Pieces(loxodrome_host::pieces::Pieces);

  /// Native rule and generator. Keep both guest instances on their opening
  /// thread.
  #[pyclass(unsendable)]
  struct Fuzzer(loxodrome_host::fuzz::Fuzzer);

  #[pymethods]
  impl Fuzzer {
    #[new]
    fn new(
      layout: &str,
      rules: Vec<Vec<u8>>,
      measures: Vec<Vec<u8>>,
      times: std::collections::BTreeMap<String, u32>,
    ) -> PyResult<Self> {
      loxodrome_host::fuzz::Fuzzer::new(layout, &rules, &measures, &times)
        .map(Self)
        .map_err(PyValueError::new_err)
    }

    fn examples_pass(&mut self) -> PyResult<bool> {
      self.0.examples_pass().map_err(PyValueError::new_err)
    }

    fn sections(&self) -> String {
      self.0.sections().to_string()
    }

    fn map(&self, seed: u64, index: u32, faulty: bool) -> String {
      self.0.map(seed, index, faulty).to_string()
    }

    fn run(&mut self, data: &str, mode: &str, edit: &str, cuts: [Vec<i64>; 2]) -> PyResult<String> {
      self
        .0
        .run(data, mode, edit, &cuts)
        .map(|v| v.to_string())
        .map_err(PyValueError::new_err)
    }
  }

  #[pyfunction]
  fn shifted(module: &[u8], sites: Vec<[usize; 2]>, old: f64, new: f64) -> PyResult<Vec<u8>> {
    loxodrome_profile::literals::shifted(module, &sites, old, new).map_err(PyValueError::new_err)
  }

  #[pyfunction]
  #[pyo3(signature = (lon, lat, origin, simplify=false))]
  fn fuzz_xy(lon: i64, lat: i64, origin: i64, simplify: bool) -> (f64, f64) {
    use loxodrome_engine::grid::GridPosition;
    use loxodrome_engine::space::Space;
    // Without a map. The fuzzer draws its maps on this one.
    let space = Space::WGS84;
    let frame = space.plane(GridPosition {
      lon_ndeg: origin,
      lat_ndeg: 0,
    });
    let [x, y] = frame.project(space.place(GridPosition {
      lon_ndeg: lon,
      lat_ndeg: lat,
    }));
    let (x, y) = (x as f64 / 1e6, y as f64 / 1e6);
    if simplify {
      // Prefer round author distances if they reproduce the exact grid point.
      for scale in [1.0, 10.0, 100.0, 1000.0, 2000.0, 10000.0] {
        let xy = [x, y].map(|v| (v * scale).round() / scale);
        if let Some(at) = space.offset(0.0, origin as f64 / 1e9, 0.0, xy)
          && at.lon_ndeg == lon
          && at.lat_ndeg == lat
        {
          return (xy[0], xy[1]);
        }
      }
    }
    (x, y)
  }

  #[pyclass(unsendable)]
  struct Branches(loxodrome_profile::branches::Branches);

  #[pymethods]
  impl Branches {
    #[new]
    fn new(layout: &str, module: &[u8], measures: Vec<Vec<u8>>, file: &str, times: u32) -> PyResult<Self> {
      loxodrome_profile::branches::Branches::new(layout, module, &measures, file, times)
        .map(Self)
        .map_err(PyValueError::new_err)
    }

    fn asks_known(&self) -> bool {
      self.0.asks_known
    }

    fn observe(&mut self, data: &str) {
      self.0.observe(data);
    }

    fn report(&self) -> String {
      self.0.report().to_string()
    }
  }

  fn invalid(e: serde_json::Error) -> PyErr {
    PyValueError::new_err(e.to_string())
  }

  #[pymethods]
  impl Pieces {
    #[new]
    fn new(schema: &str, modules: Vec<Vec<u8>>, profile: &str, settings: &str) -> PyResult<Self> {
      let mut settings = json::read(settings).map_err(invalid)?;
      if let Some(fields) = settings.as_array_mut()
        && fields.len() == 3
      {
        fields.push(false.into());
      }
      let (files, times, record_passes, record_skips) = serde_json::from_value(settings).map_err(invalid)?;
      let bytes: Vec<_> = modules.iter().map(Vec::as_slice).collect();
      loxodrome_host::pieces::Pieces::new(schema, &bytes, profile, &files, &times)
        .map(|mut pieces| {
          pieces.record_passes(record_passes);
          pieces.record_skips(record_skips);
          Self(pieces)
        })
        .map_err(PyValueError::new_err)
    }

    fn inputs(&self) -> PyResult<String> {
      serde_json::to_string(self.0.inputs()).map_err(invalid)
    }

    fn cut(&self, data: &str, cuts: [Vec<i64>; 2], budget: usize, owners: &str) -> PyResult<String> {
      let owners = serde_json::from_value(json::read(owners).map_err(invalid)?).map_err(invalid)?;
      let cut = self
        .0
        .cut_with_owners(data, &cuts, budget, &owners)
        .map_err(PyValueError::new_err)?;
      serde_json::to_string(&cut).map_err(invalid)
    }

    fn work(&mut self, manifest: &str, rows: Vec<String>) -> PyResult<String> {
      let piece = serde_json::from_str(manifest).map_err(invalid)?;
      let reply = self.0.work(&piece, &rows).map_err(PyValueError::new_err)?;
      serde_json::to_string(&reply).map_err(invalid)
    }

    fn join(&self, plan: &str, replies: &str) -> PyResult<String> {
      let plan = serde_json::from_str(plan).map_err(invalid)?;
      let replies = serde_json::from_str(replies).map_err(invalid)?;
      let all = self.0.join(&plan, replies).map_err(PyValueError::new_err)?;
      serde_json::to_string(&(all.jobs, all.report)).map_err(invalid)
    }
  }

  #[pymethods]
  impl Measures {
    #[new]
    fn new(schema: &str, module: &[u8]) -> PyResult<Self> {
      let opened = HOST.with(|host| loxodrome_host::Measures::new(host.as_ref()?, schema, module));
      opened.map(Self).map_err(PyValueError::new_err)
    }

    /// For the rule with this id, which may take so many times the budget.
    fn start(&self, rule: &str, times: u32) -> PyResult<Started> {
      self.0.start(rule, times).map(Started).map_err(PyValueError::new_err)
    }
  }

  #[pymethods]
  impl Started {
    /// Ask one of them. The numbers are those of the contract, also a thing or
    /// yes and no.
    #[allow(clippy::needless_pass_by_value)]
    fn call(&mut self, name: &str, given: Vec<f64>) -> PyResult<f64> {
      self.0.call(name, &given).map_err(PyValueError::new_err)
    }
  }

  /// How many maps there are to judge for the examples of a rule.
  #[pyfunction]
  fn example_count(rule: i32) -> PyResult<usize> {
    example::example_count(rule).map_err(PyValueError::new_err)
  }

  /// Draw one of them. Gives the number of the map and selects it.
  #[pyfunction]
  fn example_open(rule: i32, number: usize) -> PyResult<i32> {
    example::example_open(rule, number).map_err(PyValueError::new_err)
  }

  /// What the example expects and the rule did not say. Empty if all is well.
  #[pyfunction]
  fn example_differs(rule: i32, number: usize) -> PyResult<String> {
    example::example_differs(rule, number).map_err(PyValueError::new_err)
  }
}

/// The words with nothing but numbers.
mod numbers {
  use loxodrome_engine::{each_call, each_step, each_word};
  use pyo3::prelude::*;

  macro_rules! link {
    ($($name:ident($($value:ident: $kind:ty),*) -> $gives:ty;)*) => {
      $(
        #[pyfunction]
        pub fn $name($($value: $kind),*) -> PyResult<$gives> {
          let word = loxodrome_engine::session::WORDS.contains(&stringify!($name));
          let result=loxodrome_engine::session::$name($($value),*);
          if word {
            match loxodrome_engine::session::read_status() {
              1=>return Err(pyo3::exceptions::PyValueError::new_err("blocked map read")),
              2=>return Err(pyo3::exceptions::PyValueError::new_err("invalid or expired geometry view")),
              _=>{}
            }
          }
          Ok(result)
        }
      )*
    };
  }
  each_word!(link);
  each_call!(link);

  macro_rules! link_step {
    ($($name:ident($($value:ident: $kind:ty),*) -> $gives:ty;)*) => {
      $(
        #[pyfunction]
        pub fn $name($($value: $kind),*) -> $gives {
          loxodrome_engine::judge::$name($($value),*)
        }
      )*
    };
  }
  each_step!(link_step);
}

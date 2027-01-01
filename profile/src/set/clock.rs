//! What it takes on this computer to go from the engine to a rule and back,
//! and from a rule to the engine and back. Two modules that do nothing else
//! are timed on an invented map.

use std::hint::black_box;
use std::time::Instant;

use loxodrome_engine::session;
use loxodrome_host::{Host, Rule, open_map};
use serde_json::json;
use wasm_encoder::{
  CodeSection, CustomSection, EntityType, ExportKind, ExportSection, Function, FunctionSection, ImportSection,
  MemorySection, MemoryType, Module, TypeSection, ValType,
};

use super::bounds::Time;
use super::count;
use crate::report::ms;

const SCHEMA: &str = r#"
crs = "OGC:CRS84"
name = "clock"
version = 1

[kind.Tick]
about = "Nothing but an id."

[kind.Tick.number]
holds = "whole number"
may_be_none = true
about = "No rule reads it."
"#;

/// Judged in each round.
const THINGS: usize = 2000;
/// Asked for each of them.
const WORDS: usize = 100;

/// One of each, in milliseconds.
#[derive(Debug, Clone, Copy)]
pub struct Costs {
  /// A clock that is read twice.
  pub clock: Time,
  /// A word that a rule asks, without what the engine does then. It takes two
  /// numbers and gives one, as many do.
  pub word: Time,
  /// A judgement that does nothing.
  pub entry: Time,
}

/// The two modules on a map of their own.
pub struct Idle {
  map: i32,
  idle: Rule,
  asks: Rule,
  watched: Rule,
  clocks: Vec<f64>,
  words: Vec<f64>,
  entries: Vec<f64>,
}

impl Idle {
  /// Selects another map.
  ///
  /// # Errors
  /// This computer cannot run modules.
  pub fn new(plain: &Host, watched: &Host) -> Result<Self, String> {
    let layout = loxodrome_schema::read("clock.toml", SCHEMA)?;
    let (digest, layout) = (layout.digest(), layout.json());
    let ticks: Vec<_> = (0..THINGS).map(|at| json!({"id": at.to_string()})).collect();
    let rows = json!({"crs": "OGC:CRS84", "tick": ticks});
    let (idle, asks) = (module(&digest, 0), module(&digest, WORDS));
    Ok(Self {
      idle: Rule::new(plain, &layout, &idle, &[])?,
      asks: Rule::new(plain, &layout, &asks, &[])?,
      watched: Rule::new(watched, &layout, &idle, &[])?,
      map: open_map(&layout, &rows.to_string())?,
      clocks: Vec::new(),
      words: Vec::new(),
      entries: Vec::new(),
    })
  }

  /// Time each of them once more, and select the map from before again.
  ///
  /// # Errors
  /// A module stopped.
  pub fn round(&mut self) -> Result<(), String> {
    let before = session::selected();
    session::select(self.map);
    let time = |rule: &mut Rule| {
      let begun = Instant::now();
      rule.all().map(|_| ms(begun.elapsed()))
    };
    let without = time(&mut self.idle)?;
    let with = time(&mut self.asks)?;
    let begun = Instant::now();
    for _ in 0..THINGS * WORDS {
      black_box(session::turn_deg(black_box(1.0), black_box(2.0)));
    }
    let own = ms(begun.elapsed());
    let (said, times) = count::times(0, || self.watched.all());
    said?;
    self.record(without, with, own, times.inside, count::clock());
    session::select(before);
    Ok(())
  }

  fn record(&mut self, without_ms: f64, with_ms: f64, own_ms: f64, inside_ns: u64, clock_ns: f64) {
    self.clocks.push(clock_ns / 1e6);
    self
      .words
      .push((with_ms - without_ms - own_ms) / (THINGS * WORDS) as f64);
    self.entries.push(inside_ns as f64 / 1e6 / THINGS as f64);
  }

  /// Leave out what was timed until now.
  pub fn forget(&mut self) {
    for all in [&mut self.clocks, &mut self.words, &mut self.entries] {
      all.clear();
    }
  }

  pub fn costs(&self) -> Costs {
    let [clock, word, entry] = [&self.clocks, &self.words, &self.entries].map(|all| Time::of(all.clone()));
    Costs {
      clock,
      word,
      entry: entry.minus(clock),
    }
  }
}

impl Drop for Idle {
  fn drop(&mut self) {
    session::drop_map(self.map);
  }
}

/// A rule that asks one word so many times and never measures anything.
fn module(digest: &str, words: usize) -> Vec<u8> {
  let said = json!({
    "format": 3, "words_of_core": 3, "schema": digest, "words": {}, "properties": [], "kinds": [], "texts": [],
    "labels": [], "files": [], "examples": [],
    "rule": {
      "id": "tick.idle", "version": 1, "text": "Nothing.", "kind": "tick", "link": null, "numbers": [], "exceptions": [],
      "limit": {"name": "min_mm", "value": {"count": 1, "unit": "mm", "of": "Length"}, "stricter": -1, "why": "None"},
    },
  });
  let mut types = TypeSection::new();
  types.ty().function([ValType::F64, ValType::F64], [ValType::F64]);
  types.ty().function([ValType::I32, ValType::I32], [ValType::I32]);
  let mut imports = ImportSection::new();
  imports.import("core", "turn_deg", EntityType::Function(0));
  let mut functions = FunctionSection::new();
  functions.function(1);
  let mut memories = MemorySection::new();
  memories.memory(MemoryType {
    minimum: 1,
    maximum: None,
    memory64: false,
    shared: false,
    page_size_log2: None,
  });
  let mut exports = ExportSection::new();
  exports.export("memory", ExportKind::Memory, 0);
  exports.export("judge", ExportKind::Func, 1);
  let mut judge = Function::new([]);
  for _ in 0..words {
    judge
      .instructions()
      .f64_const(1.0.into())
      .f64_const(2.0.into())
      .call(0)
      .drop();
  }
  // Nothing measured.
  judge.instructions().i32_const(1).end();
  let mut code = CodeSection::new();
  code.function(&judge);
  let mut module = Module::new();
  module
    .section(&types)
    .section(&imports)
    .section(&functions)
    .section(&memories)
    .section(&exports)
    .section(&code);
  module.section(&CustomSection {
    name: "rule".into(),
    data: said.to_string().into_bytes().into(),
  });
  module.finish()
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn subtract_the_clock_and_the_work_on_both_sides_of_a_call() {
    let (plain, watched) = (Host::new().expect("a host"), count::host().expect("a host"));
    let mut idle = Idle::new(&plain, &watched).expect("two modules");
    for _ in 0..3 {
      idle.round().expect("a round");
    }
    for (rule, words) in [(&idle.idle, 0), (&idle.asks, THINGS * WORDS), (&idle.watched, 0)] {
      let asked = rule.asked();
      assert_eq!(asked.judged, THINGS);
      // Asked leaves out the first judgement.
      assert_eq!(asked.words, (words - words / THINGS) as u64);
    }
    assert_eq!(idle.clocks.len(), 3);
    assert!(idle.clocks.iter().chain(&idle.entries).all(|&ms| ms > 0.0));
    // A busy computer can stop the module that asks nothing for longer than
    // all words take, but hardly in each round.
    assert!(idle.words.iter().any(|&ms| ms > 0.0), "{:?}", idle.words);

    // Same scale as the real calibration, with a preemption in one round.
    idle.forget();
    for extra in [0, 1_000_000_000, 0] {
      idle.record(2.0, 14.0 + extra as f64 / 1e6, 4.0, 200_000 + extra, 20.0);
    }
    let costs = idle.costs();
    assert_eq!(costs.clock, Time::new(0.000_02, 0.0));
    assert_eq!(costs.word, Time::new(0.000_04, 0.0));
    assert_eq!(costs.entry, Time::new(0.000_08, 0.0));
  }
}

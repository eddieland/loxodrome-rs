//! Where a rule is at one moment: the functions that called each other.

use std::collections::HashMap;

use loxodrome_host::State;
use wasmtime::{AsContext, Instance, Module, Store, WasmBacktrace};

/// What runs at that moment.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Leaf {
  /// Code of the module itself, also that of a measurement.
  Own,
  /// This word of the engine.
  Word(usize),
}

/// One function that runs.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Raw {
  /// Of the rule: a place in the bytes of its module.
  Code(usize),
  /// Of a module of measurements: a number in [`Stacks::named`].
  Measure(usize),
}

/// What a function is called, and where it is.
#[derive(Debug, Clone, Default, PartialEq, Eq, Hash)]
pub struct Named {
  pub name: String,
  /// Nothing if nobody wrote it in a file of the rule.
  pub file: String,
  pub line: u32,
}

/// Functions that called each other, the innermost first, and how many ticks of
/// the clock found them.
#[derive(Debug, Clone)]
pub struct Stack {
  pub raw: Vec<Raw>,
  pub leaf: Leaf,
  /// In the first judgement, which also starts what the module needs.
  pub is_first: bool,
  pub ticks: f64,
}

#[derive(Default)]
pub struct Stacks {
  pub all: Vec<Stack>,
  pub repeats_lower_bound: bool,
  pub word_time: HashMap<usize, std::time::Duration>,
  pub across: HashMap<(usize, usize), crate::look::across::Count>,
  pub named: Vec<Named>,
  /// Between judgements: finding limits, and writing findings.
  pub around: f64,
  /// Before the first one.
  pub start: f64,
  /// What one tick counts for, where the same is done several times.
  pub weight: f64,
  rule: Option<Module>,
  known: HashMap<(Vec<Raw>, Leaf, bool), usize>,
}

impl Stacks {
  /// The rule has started anew.
  pub fn started(&mut self, store: &Store<State>, instance: Instance) {
    self.rule = Some(instance.module(store).clone());
    self.known.clear();
  }

  /// So many ticks fell between two judgements.
  pub fn outside(&mut self, ticks: u64, is_first: bool) {
    *(if is_first { &mut self.start } else { &mut self.around }) += ticks as f64 * self.weight;
  }

  /// So many fell into the last steps of a judgement. Nobody saw where.
  pub fn at_the_end(&mut self, ticks: u64, is_first: bool) {
    if ticks > 0 {
      let at = self.at(Vec::new(), Leaf::Own, is_first);
      self.all[at].ticks += ticks as f64 * self.weight;
    }
  }

  pub fn take(&mut self, store: impl AsContext<Data = State>, leaf: Leaf, ticks: u64, is_first: bool) {
    let raw = self.raw(store);
    let at = self.at(raw, leaf, is_first);
    self.all[at].ticks += ticks as f64 * self.weight;
  }

  /// The number of the stack that asks this word now.
  pub fn here(&mut self, store: impl AsContext<Data = State>, word: usize) -> usize {
    let raw = self.raw(store);
    self.at(raw, Leaf::Word(word), false)
  }

  fn at(&mut self, raw: Vec<Raw>, leaf: Leaf, is_first: bool) -> usize {
    let all = &mut self.all;
    *self.known.entry((raw, leaf, is_first)).or_insert_with_key(|key| {
      all.push(Stack {
        raw: key.0.clone(),
        leaf,
        is_first,
        ticks: 0.0,
      });
      all.len() - 1
    })
  }

  fn raw(&mut self, store: impl AsContext<Data = State>) -> Vec<Raw> {
    let store = store.as_context();
    let trace = WasmBacktrace::force_capture(&store);
    let mut raw = Vec::new();
    for frame in trace.frames() {
      let is_rule = self
        .rule
        .as_ref()
        .is_some_and(|rule| Module::same(rule, frame.module()));
      if !is_rule {
        let named = Named {
          name: store.data().measurement().unwrap_or("a measurement").to_owned(),
          ..Named::default()
        };
        raw.push(Raw::Measure(number(&mut self.named, named)));
      } else {
        raw.extend(frame.module_offset().map(Raw::Code));
      }
    }
    raw
  }
}

fn number(all: &mut Vec<Named>, named: Named) -> usize {
  all.iter().position(|one| *one == named).unwrap_or_else(|| {
    all.push(named);
    all.len() - 1
  })
}

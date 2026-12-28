//! What a rule costs, as a count that is the same on every computer and each
//! time, so that it can be written down beside the rule and compared. How long
//! that takes is for people, and another number every time.

use loxodrome_host::{Asked, Budgets, Rule};
use serde_json::{Value, json};

use crate::growth::steep;
use crate::look;
use crate::measure::{Hosts, Measured};
use crate::report::round;
use crate::stack::Stacks;

/// What stands for one step of the module, for one question to the engine and
/// for one position that it goes through, in nanoseconds. They were set so that
/// the sum is near to the time that rules take on one computer.
const STEP_NS: f64 = 0.2;
const WORD_NS: f64 = 40.0;
const POSITION_NS: f64 = 40.0;

/// Counted over some maps.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct Counted {
  /// Things that the module was asked about, but for the first of each map.
  pub judged: u64,
  /// Of the module itself.
  pub steps: u64,
  /// Questions to the engine.
  pub words: u64,
  /// Positions that the engine went through for them, each time.
  pub positions: u64,
  /// Steps of the first thing of each map, which also starts what the module
  /// needs.
  pub first: u64,
  pub maps: u64,
}

impl Counted {
  /// Of one map more.
  pub fn add(&mut self, asked: Asked, positions: u64) {
    if asked.judged == 0 {
      return;
    }
    self.judged += asked.judged as u64 - 1;
    self.steps += asked.own_steps();
    self.words += asked.words;
    self.positions += positions;
    self.first += asked.first;
    self.maps += 1;
  }

  /// Average against at least one call, even if every map was empty.
  pub fn each(&self) -> Value {
    let judged = self.judged.max(1) as f64;
    let (steps, words) = (self.steps as f64 / judged, self.words as f64 / judged);
    let positions = self.positions as f64 / judged;
    let ns = steps * STEP_NS + words * WORD_NS + positions * POSITION_NS;
    json!({
      "ns": round(ns), "steps": round(steps), "words": round(words), "positions": round(positions),
      "judged": self.judged, "start_steps": round((self.first as f64 / self.maps.max(1) as f64 - steps).max(0.0)),
    })
  }
}

/// Count guest steps, core calls and positions across selected maps.
/// Use [`crate::Profile`] for elapsed time or source locations.
pub struct Counter {
  rule: Rule,
  counted: Counted,
  /// For each thing how many positions it read, and what it asked for that.
  points: Vec<(f64, f64)>,
}

impl Counter {
  /// Compile one rule with counters. Supply the layout JSON and bytes
  /// of the measurement modules it calls. Reuse the counter across maps.
  ///
  /// # Errors
  /// Host setup, measurement loading or rule validation failed. See
  /// [`Rule::new`](../loxodrome_host/struct.Rule.html#method.new).
  pub fn new(schema: &str, module: &[u8], measures: &[Vec<u8>]) -> Result<Self, String> {
    let hosts = Hosts::new()?;
    let measures = Measured::new(&hosts, schema, measures)?;
    Ok(Self {
      rule: Rule::new(&hosts.watched, schema, module, &measures.watched)?,
      counted: Counted::default(),
      points: Vec::new(),
    })
  }

  /// Apply this rule's multiplier, reverting to one when the entry is absent.
  pub fn allow(&mut self, budgets: &Budgets) {
    self
      .rule
      .allow(budgets.get(self.rule.id()).map_or(1, |budget| budget.times));
  }

  /// Run on the current thread's open map. Add counts only after a
  /// successful call. Keep the first judgement separate because it
  /// includes module startup. An empty map contributes no judgements.
  ///
  /// # Errors
  /// Reports a stopped rule. Earlier maps still count.
  pub fn look_at(&mut self) -> Result<(), String> {
    let (said, asked, ..) = look::counts(Vec::new(), Stacks::default(), || self.rule.all());
    said?;
    let positions = asked.iter().skip(1).map(|one| one.gone_through).sum();
    self.counted.add(self.rule.asked(), positions);
    self.points.extend(asked.iter().map(|one| {
      let words = one.words.iter().copied().map(f64::from).sum::<f64>();
      let cost = words * WORD_NS + one.gone_through as f64 * POSITION_NS;
      (one.positions as f64, cost)
    }));
    Ok(())
  }

  /// Return cumulative per-call costs and estimated start steps per map.
  /// Exclude the first judgement of each map from `judged`. With zero
  /// remaining calls the per-call costs cannot establish a baseline.
  ///
  /// `ns` is an estimate calibrated on one computer. It charges 0.2 ns
  /// per guest step and 40 ns per core word or position, rounded to four
  /// significant digits. See [the weights](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/cost.rs).
  /// If present, `twice` estimates the change in work for twice as many
  /// positions, rounded to tenths. The [growth test](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/growth.rs)
  /// requires a factor of at least 3 and a fit of at least 0.8. It copies
  /// and sorts the recorded points.
  pub fn each(&self) -> Value {
    let mut each = self.counted.each();
    if let Some(twice) = steep(self.points.clone()) {
      each["twice"] = json!((twice * 10.0).round() / 10.0);
    }
    each
  }
}

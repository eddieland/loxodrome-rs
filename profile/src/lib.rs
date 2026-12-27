//! Where rules spend their time on a map: the same for a rule in every
//! language, by the names and lines that its author wrote.
//!
//! It joins what is there: the host counts, wasmtime says which functions run,
//! the build leaves the lines in a module, and a viewer draws the flame graph.
//! Nothing of this is in a host that nobody looks at.

pub mod branches;
pub mod command;
mod compare;
mod cost;
pub mod expectations;
pub mod explain;
mod flame;
mod growth;
mod hints;
mod lines;
pub mod literals;
mod look;
mod measure;
mod report;
mod stack;
mod table;
mod words;

use std::path::Path;
use std::time::{Duration, Instant};

use loxodrome_engine::map::Map;
use loxodrome_engine::session::{self, with};
use loxodrome_host::{Budgets, open_map};
use serde_json::{Value, json};

pub use crate::cost::Counter;
pub use crate::flame::VIEWER;
use crate::measure::{Hosts, Measured, Rules};
use crate::report::{ms, round};
pub use crate::table::table;

/// Form of the JSON. Another one whenever a name in it changes its meaning.
pub const FORMAT: u32 = 1;

/// Rules that are looked at, one map after the other.
pub struct Profile {
  schema: String,
  rules: Vec<(Rules, Option<String>)>,
  maps: Vec<String>,
  things: usize,
  open: Duration,
  runs: usize,
}

/// A rule: the bytes of its module, best with lines, and those of an older one.
pub type Module<'a> = (&'a [u8], Option<&'a [u8]>);

impl Profile {
  /// `schema` is what `lox-schema layout` prints, and `measures` are modules
  /// with its measurements. Each rule judges each map at least `runs` times,
  /// and more often if it is quick.
  ///
  /// # Errors
  /// Says which module is no rule of this schema.
  pub fn new(schema: &str, modules: &[Module<'_>], measures: &[Vec<u8>], runs: usize) -> Result<Self, String> {
    let hosts = Hosts::new()?;
    let measures = Measured::new(&hosts, schema, measures)?;
    let open = |&(module, before): &Module<'_>| Ok((Rules::new(&hosts, schema, module, before, &measures)?, None));
    Ok(Self {
      schema: schema.to_owned(),
      rules: modules.iter().map(open).collect::<Result<_, String>>()?,
      maps: Vec::new(),
      things: 0,
      open: Duration::ZERO,
      runs: runs.max(1),
    })
  }

  /// Let single rules take more than others: `budgets.toml`.
  pub fn allow(&mut self, budgets: &Budgets) {
    for (rules, _) in &mut self.rules {
      rules.allow(budgets);
    }
  }

  /// Judge a map, or a piece of one, of which there are `maps`. `read` is how
  /// long it took to get the rows.
  ///
  /// # Errors
  /// Says what is wrong with the rows. A rule that stops judges no other map,
  /// and what it did until then is in the report.
  pub fn look_at(&mut self, name: &str, rows: &str, maps: usize, read: Duration) -> Result<(), String> {
    let begin = Instant::now();
    let map = open_map(&self.schema, rows)?;
    self.open += begin.elapsed() + read;
    let things = |map: &Map| {
      (0..map.schema.kinds.len())
        .map(|kind| map.things(kind as u8).count())
        .sum()
    };
    self.things += with(|session| session.map().map_or(0, things));
    let at = self.maps.len();
    self.maps.push(name.to_owned());
    for (rule, stopped) in &mut self.rules {
      if stopped.is_none() {
        *stopped = rule.look_at(at, maps, self.runs).err();
      }
    }
    session::drop_map(map);
    Ok(())
  }

  /// What was seen: a report as JSON, which [`table`] prints, and a file for a
  /// viewer. The files of the rules lie in `source`. `before` are older
  /// reports, each with its name.
  pub fn finish(&self, source: &Path, before: &[(String, Value)]) -> (Value, Value) {
    let mut out = json!({
      "format": FORMAT,
      "map": { "maps": self.maps.len(), "things": self.things, "open_ms": round(ms(self.open)) },
      "rules": [],
    });
    let ways: Vec<_> = self
      .rules
      .iter()
      .map(|(rule, _)| report::ways(&rule.stacks, &rule.lines))
      .collect();
    let mut flames = Vec::new();
    let mut told = Vec::new();
    for ((rule, stopped), ways) in self.rules.iter().zip(&ways) {
      let id = rule.facts["rule"]["id"].as_str().unwrap_or_default().to_owned();
      let mut one = report::report(rule, ways, source, &self.maps);
      one["stopped"] = json!(stopped);
      if stopped.is_some() {
        one["cost"] = json!(null);
      }
      one["try"] = hints::hints(&one).into();
      let mut compared = Vec::new();
      if let Some(why) = &rule.no_before {
        compared.push(json!({ "with": "the module before", "why_not": why }));
      }
      // One that stopped did only a part of the work.
      let before = if stopped.is_some() { &[] } else { before };
      if let Some(older) = &rule.before {
        let mut with = compare::with_module(&one, &rule.runs, older);
        with["with"] = json!("the module before");
        compared.push(with);
      }
      for (name, before) in before {
        let Some(mut with) = compare::with_report(&out, &one, before) else {
          continue;
        };
        // Times of two modules in turns say more than those of another run,
        // which has only the counts.
        if let (Some(_), Some(turns)) = (&rule.before, compared.first_mut()) {
          turns["calls"] = with["calls"].take();
        } else {
          with["with"] = json!(name);
          compared.push(with);
        }
      }
      one["compared"] = compared.into();
      flames.push((id, one["ms"].as_f64().unwrap_or(0.0), &rule.stacks, ways.as_slice()));
      told.push(one);
    }
    // The slowest first: that is what somebody came for.
    told.sort_by(|one, other| {
      other["ms"]
        .as_f64()
        .unwrap_or(0.0)
        .total_cmp(&one["ms"].as_f64().unwrap_or(0.0))
    });
    out["rules"] = told.into();
    (out, flame::flame(&flames))
  }
}

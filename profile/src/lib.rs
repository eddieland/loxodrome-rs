//! Find where compiled rules spend time on an invented map or a kept run.
//!
//! Use [`Profile`] for timing, [`Counter`] for repeatable counts and
//! [`branches::Branches`] for untested choices. Use the ordinary host for
//! verdicts. A profiling copy can stop even after the original finishes.
//!
//! Start with an empty park to measure the cost of opening it separately.
//!
//! ```
//! use std::path::Path;
//! use std::time::Duration;
//!
//! use loxodrome_profile::Profile;
//! # fn main() -> Result<(), String> {
//! # let mut layout = serde_json::json!({"format":3,"crs":"OGC:CRS84","name":"park",
//! #     "version":1,"limits_by":[],"quantities":{},"kinds":[]});
//! # layout["digest"] = serde_json::json!(loxodrome_digest::of_layout(&layout));
//! # let layout = layout.to_string();
//! let mut profile = Profile::new(&layout, &[], &[], 1)?;
//! profile.look_at("garden", r#"{"crs":"OGC:CRS84"}"#, 1, Duration::ZERO)?;
//! let (report, _) = profile.finish(Path::new("."), &[]);
//! assert_eq!(report["map"]["maps"], 1);
//! assert_eq!(report["map"]["things"], 0);
//! # Ok(())
//! # }
//! ```
//!
//! See [profiling](https://github.com/eddieland/loxodrome-rs/blob/main/docs/wiki/Profiling.md),
//! [explaining a key](https://github.com/eddieland/loxodrome-rs/blob/main/docs/explain.md) and
//! [testing generated maps](https://github.com/eddieland/loxodrome-rs/blob/main/docs/fuzz.md).

#![deny(
  missing_docs,
  rustdoc::broken_intra_doc_links,
  rustdoc::private_intra_doc_links,
  rustdoc::invalid_codeblock_attributes
)]

pub mod branches;
pub mod command;
mod compare;
#[cfg(test)]
mod compare_tests;
mod cost;
pub mod expectations;
pub mod explain;
mod flame;
mod growth;
mod hints;
#[cfg(test)]
mod hints_tests;
mod lines;
pub mod literals;
mod look;
mod measure;
mod report;
pub mod set;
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

/// Report format revision. Check this before comparing fields
/// across runs. A field may keep its name but change meaning.
pub const FORMAT: u32 = 1;

/// Measurements accumulate across maps on this thread. Create a new
/// instance to start a separate comparison.
pub struct Profile {
  schema: String,
  rules: Vec<(Rules, Option<String>)>,
  maps: Vec<String>,
  things: usize,
  open: Duration,
  runs: usize,
}

/// Current rule bytes followed by an optional previous build for
/// alternating timed runs. Retain line information for source attribution.
pub type Module<'a> = (&'a [u8], Option<&'a [u8]>);

impl Profile {
  /// Compile rule pairs and measurement modules against layout JSON.
  /// Use an empty slice for no rules. A zero run count becomes one. A
  /// successful fast rule can run up to 500 times per timing sample, in
  /// addition to separate passes for counts and source attribution.
  ///
  /// # Errors
  /// Host initialisation or compilation failed, or the modules do not
  /// match the layout and available measurements.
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

  /// Apply reviewed multipliers by rule id before collecting samples.
  /// An absent entry uses the ordinary allowance.
  pub fn allow(&mut self, budgets: &Budgets) {
    for (rules, _) in &mut self.rules {
      rules.allow(budgets);
    }
  }

  /// Open one JSON map or piece. `maps` is the total planned number of
  /// maps or pieces. `read` adds the caller's input time to the opening
  /// time. The profiler releases the new map after use. Select any prior
  /// map again before resuming other work.
  ///
  /// # Errors
  /// Fatal layout or row error. A stopped rule is recorded in the report
  /// and skipped on subsequent maps. Other rules continue.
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

  /// Return the report for [`table`] and the flame graph data. Use
  /// `source` as the rule source directory and `before` for named
  /// older reports. No files are written. Rules appear slowest first.
  /// Read `stopped` before comparing costs. An interrupted rule gets a
  /// null cost.
  ///
  /// Durations in milliseconds round to four significant digits in
  /// [`round`](https://github.com/eddieland/loxodrome-rs/blob/main/profile/src/report.rs).
  pub fn finish(&self, source: &Path, before: &[(String, Value)]) -> (Value, Value) {
    let mut out = json!({
      "format": FORMAT,
      "map": { "maps": self.maps.len(), "things": self.things, "open_ms": round(ms(self.open)) },
      "rules": [],
    });
    let ways: Vec<_> = self.rules.iter().map(|(rule, _)| report::ways(&rule.stacks)).collect();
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

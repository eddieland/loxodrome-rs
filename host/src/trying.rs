//! `lox-try [--json] [--budgets FILE] SCHEMA.json MAP.json RULE.wasm
//! [MEASURES.wasm…]`: everything that a machine can say about a new rule,
//! whatever its language, before a person reads it.
//!
//! - `wrong` is what has to change: an example that does not hold, a limit that
//!   lets through what is over it, a rule that stops or remembers.
//! - `look` may be right: a rule that finds nothing here, or examples that
//!   would not notice another limit.
//!
//! It changes what the rule says about itself, never its code, and looks
//! whether its examples notice. So it is the same for each language.

use std::collections::{BTreeMap, HashSet};
use std::fs;

use loxodrome_schema::how_to_ask;
use serde_json::{Value, json};

#[cfg(test)]
mod takings_tests;

use crate::running::STEP_HINT;
use crate::{Asked, Budgets, Host, Measures, Rule, STEPS_EACH, budgets_given, open_map, rule_section};

/// How many findings the text lists. As JSON, all are there.
const LISTED: usize = 20;
/// Of so many things in an example the same value is taken away, one after the
/// other: each needs the whole example again, and it can have 600 seats. From
/// the others it goes at once.
const EACH_UNKNOWN: usize = 8;
/// So much of the limit may be lost by counting in whole units.
const COARSE: f64 = 0.05;
/// More steps for one thing deserve a look: some milliseconds. Each word that
/// a module asks counts as 5,000, so along a line of hundreds of positions a
/// sound rule gets there too. Steps and not time, because a machine can have
/// more to do.
const SLOW: u64 = 20_000_000;
/// What the host says of a rule that did not get to an answer.
const STOPPED: &str = "it stopped at ";
/// A value this near to the one that was meant is off by where it was drawn.
const ALMOST: f64 = 0.01;
/// A limit that no measured value reaches, in the smallest unit.
const FAR: f64 = -(1_i64 << 50) as f64;

/// Run the command with the arguments after its name and return its exit
/// status.
pub fn command(given: Vec<String>) -> u8 {
  with_coverage(given, None)
}

/// The source CLI also has the profiler, which can instrument a second copy.
pub type Coverage = fn(&Host, &str, &[u8], &[Measures], u32) -> Result<Value, String>;

/// As [command], optionally including the branch sides reached by the examples.
pub fn with_coverage(mut given: Vec<String>, coverage: Option<Coverage>) -> u8 {
  let before = given.len();
  given.retain(|one| one != "--json");
  let as_json = given.len() < before;
  let Some(told) = check(given, coverage, !as_json) else {
    eprintln!("usage: lox-try [--json] [--budgets FILE] SCHEMA.json MAP.json RULE.wasm [MEASURES.wasm…]");
    return 2;
  };
  if as_json {
    println!("{:#}", told.0);
  } else {
    told.print();
  }
  u8::from(told.0["wrong"].is_array())
}

/// Check one compiled rule without printing. Returns None for missing
/// arguments.
pub fn inspect(given: Vec<String>, coverage: Option<Coverage>) -> Option<Value> {
  check(given, coverage, false).map(|told| told.0)
}

struct MapFile<'a> {
  name: &'a str,
  as_text: bool,
}

fn check(mut given: Vec<String>, coverage: Option<Coverage>, as_text: bool) -> Option<Told> {
  let budgets = budgets_given(&mut given);
  let [schema, rows, module, measures @ ..] = given.as_slice() else {
    return None;
  };
  let mut told = Told::default();
  let rows = MapFile { name: rows, as_text };
  if let Err(error) = budgets.and_then(|budgets| told.look_at(schema, rows, module, measures, &budgets, coverage)) {
    told.wrong(error);
  }
  Some(told)
}

/// What there is to say: `rule`, `map`, and the lists `wrong` and `look`.
struct Told(Value);

impl Default for Told {
  fn default() -> Self {
    Self(json!({}))
  }
}

impl Told {
  fn say(&mut self, list: &str, text: String) {
    match &mut self.0[list] {
      Value::Array(all) => all.push(text.into()),
      none => *none = json!([text]),
    }
  }

  fn wrong(&mut self, text: impl Into<String>) {
    let text = text.into();
    if self.0["wrong"]
      .as_array()
      .is_none_or(|all| !all.iter().any(|one| *one == text))
    {
      self.say("wrong", text);
    }
  }

  fn look(&mut self, text: impl Into<String>) {
    self.say("look", text.into());
  }

  fn look_at(
    &mut self,
    schema: &str,
    file: MapFile<'_>,
    module: &String,
    measures: &[String],
    budgets: &Budgets,
    coverage: Option<Coverage>,
  ) -> Result<(), String> {
    let text = |name: &str| fs::read_to_string(name).map_err(|error| format!("{name}: {error}"));
    let schema = text(schema)?;
    let rows = (!file.name.is_empty()).then(|| text(file.name)).transpose()?;
    let bytes = |name: &String| fs::read(name).map_err(|error| format!("{name}: {error}"));
    let host = Host::new()?;
    let open = |name| Measures::new(&host, &schema, &bytes(name)?).map_err(|error| format!("{name}: {error}"));
    let measures = measures.iter().map(open).collect::<Result<Vec<_>, _>>()?;
    let bytes = bytes(module)?;
    let mut rule = Rule::new(&host, &schema, &bytes, &measures)?;
    let budget = budgets.get(rule.id());
    let times = budget.map_or(1, |budget| budget.times);
    rule.allow(times);
    let declaration = rule_section(&bytes)?;
    let section: Value = serde_json::from_str(declaration).map_err(|error| error.to_string())?;
    let layout: Value = serde_json::from_str(&schema).map_err(|error| error.to_string())?;
    let tried = Tried {
      rule: rule.again(&schema, declaration)?,
      schema: &schema,
      unit: Unit::of(&layout, &section["rule"]["limit"]),
      layout,
      section,
      times,
    };
    self.0["rule"] = json!({
      "id": tried.section["rule"]["id"], "version": tried.section["rule"]["version"],
      "examples": tried.section["examples"].as_array().map_or(0, Vec::len),
    });
    if let Some(budget) = budget {
      self.0["budget"] = json!({ "times": budget.times, "why": budget.why });
    }

    // A rule that stops at an example can still be tried on the map.
    match rule.check() {
      Ok(differs) if differs.is_empty() => self.look_at_examples(&tried),
      Ok(differs) => {
        for text in tried.once_each(&differs) {
          self.wrong(format!("example {text}"));
        }
        if tried.section["rule"]["limit"].is_object() && differs.iter().any(|text| tried.almost(text)) {
          self.look(
            "a value is off by very little. If it comes from a size or a ratio, that is why: a position lies on \
             0.1 mm, and an example is drawn at four places. Count in a unit that is large enough, and round to the \
             nearest one, because rounding down makes 9.99 of exactly 10",
          );
        }
      }
      Err(error) => self.wrong(error),
    }
    if let Some(coverage) = coverage {
      match coverage(&host, &schema, &bytes, &measures, times) {
        Ok(report) => self.0["branches"] = report,
        Err(error) => self.look(format!("could not measure branch coverage: {error}")),
      }
    }
    let Some(rows) = rows else {
      // The installed command supplies the coverage callback and accepts --map.
      let hint = if coverage.is_some() {
        "Add --map FILE"
      } else {
        "Use lox-try SCHEMA.json MAP.json RULE.wasm"
      };
      self.look(format!("no map was given, so only the examples were tried. {hint}"));
      return Ok(());
    };
    let map = open_map(&schema, &rows).map_err(|error| {
      let report = loxodrome_engine::rows::refused(&schema, &rows, &error);
      crate::diagnostics::refusal(file.name, &report["problems"][0], false)
    })?;
    let result = self.look_at_map(&tried, &mut rule, file.as_text.then_some(file.name));
    loxodrome_engine::session::drop_map(map);
    result
  }

  /// Small changes that the examples have to notice.
  fn look_at_examples(&mut self, tried: &Tried<'_>) {
    if tried.section["rule"]["limit"].is_object() {
      self.look_at_limits(tried);
    }
    self.look_at_unknown(tried);
    self.look_at_unknown_found(tried);
  }

  fn look_at_limits(&mut self, tried: &Tried<'_>) {
    let (limit, unit) = (tried.limit(), &tried.unit);
    // Mutate a whole setting by the numerator of the reduced step.
    let size = unit.factor
      * tried.section["rule"]["limit"]["round_to"]["count"]
        .as_f64()
        .unwrap_or(1.);
    let step = |limit: f64| (limit.abs() * 0.1 / size).round().max(1.0) * size;
    let over = if tried.is_largest() { step(limit) } else { -step(limit) };
    for (by, what) in [
      (over, "fails just beyond it"),
      (-over, "passes with that much, or almost"),
    ] {
      // Nothing can be less than nothing, so no example could show it.
      if limit == 0.0 && tried.is_largest() && by < 0.0 {
        continue;
      }
      let mut other = tried.section.clone();
      tried.set(&mut other["rule"]["limit"]["value"], limit + by);
      if tried.holds(&other) {
        self.look(format!(
          "with a limit of {} in place of {}, every example still holds. Add one that {what}",
          unit.says(limit + by),
          unit.says(limit)
        ));
      }
    }
    let exceptions = tried.section["rule"]["exceptions"].as_array().into_iter().flatten();
    for (at, one) in exceptions.enumerate() {
      if one["limit"].is_null() && one["off"].is_null() {
        // Only a severity, and no example says one.
        continue;
      }
      let with = |change: &dyn Fn(&mut Value)| {
        let mut other = tried.section.clone();
        change(&mut other["rule"]["exceptions"][at]);
        tried.holds(&other)
      };
      let general = &tried.section["rule"]["limit"]["value"];
      // Its place stays in the rule, so that an example with a place that
      // nobody knows still has no verdict.
      if (one["limit"] != *general || one["off"] == true)
        && with(&|one| {
          one["limit"] = general.clone();
          one["off"] = json!(false);
        })
      {
        self.look(format!(
          "with the general limit in place of the exception for {}, every example still holds. Add one that needs it",
          one["where"]
        ));
      } else if !one["limit"].is_null() {
        let limit = tried.count(&one["limit"]);
        let moved = |by: f64| with(&|one| tried.set(&mut one["limit"], limit + by));
        if moved(step(limit)) && moved(-step(limit)) {
          self.look(format!(
            "for {}, every example still holds with a limit of {} or of {} in place of {}. Add one that is near it",
            one["where"],
            unit.says(limit - step(limit)),
            unit.says(limit + step(limit)),
            unit.says(limit)
          ));
        }
      }
    }
  }

  /// What nobody knows may not turn a finding into a pass.
  fn look_at_unknown(&mut self, tried: &Tried<'_>) {
    let mut seen = Vec::new();
    let examples = tried.section["examples"].as_array().into_iter().flatten();
    for example in examples {
      let expect = list(example, "expect");
      let is_finding = |one: &Value| !one["value"].is_null() || one.get("at").is_some();
      if !expect.iter().any(is_finding) {
        continue;
      }
      for (column, name, from) in takings(example) {
        if seen.contains(&column) || tried.is_link(&name) {
          continue;
        }
        let mut less = less(example, &name, &from);
        if self.stops_at_unknown(tried, &column, &less, example) {
          seen.push(column);
          continue;
        }
        // One finding that is gone, its own or one of the first, or all of
        // them.
        let without = |at: usize| {
          let kept = expect.iter().enumerate().filter(|(other, _)| *other != at);
          kept.map(|(_, one)| one).collect::<Vec<_>>()
        };
        let findings: Vec<_> = (0..expect.len()).filter(|&at| is_finding(&expect[at])).collect();
        let mut left: Vec<_> = left_out(example, &findings, &from).into_iter().map(without).collect();
        if findings.len() > 1 {
          left.push(expect.iter().filter(|one| !is_finding(one)).collect());
        }
        let is_gone = left.into_iter().any(|left| {
          less["expect"] = json!(left);
          let mut other = tried.section.clone();
          other["examples"] = json!([less, example]);
          tried.holds(&other)
        });
        if is_gone && tried.selects_drawings(&column) {
          // Examples do not distinguish an empty return from a pass.
          // Removing a drawing can take a row out of the rule's scope.
          self.look(format!(
            "example {}: without {column} a finding goes away. Check that the rule only needs drawn things",
            text(&example["name"])
          ));
          seen.push(column);
        } else if is_gone {
          self.wrong(format!(
            "example {}: if nobody knows {column}, it passes, and it has to give no verdict. Read the value and let the rule end there: do not catch that, and put no other value in its place",
            example["name"].as_str().unwrap_or_default()
          ));
          seen.push(column);
        }
      }
    }
  }

  /// What nobody knows is no reason to stop: then the rule has no answer on the
  /// whole map.
  fn stops_at_unknown(&mut self, tried: &Tried<'_>, column: &str, less: &Value, other: &Value) -> bool {
    let mut section = tried.section.clone();
    section["examples"] = json!([less, other]);
    let stopped = tried.differs(&section).err().filter(|why| why.contains(STOPPED));
    let begin = format!("if nobody knows {column}, it stops");
    let is_said = list(&self.0, "wrong").iter().any(|one| text(one).starts_with(&begin));
    if let (Some(why), false) = (&stopped, is_said) {
      self.wrong(format!(
        "{begin}, and it has to give no verdict. Read the value and let the rule end there: {why}"
      ));
    }
    stopped.is_some()
  }

  /// Nor may it turn a pass into a finding. Here a link counts too, but only
  /// one of the thing that is judged: no other thing can say what it misses.
  fn look_at_unknown_found(&mut self, tried: &Tried<'_>) {
    let examples = list(&tried.section, "examples");
    let id = text(&tried.section["rule"]["id"]);
    let is_finding = |one: &Value| !one["value"].is_null() || one.get("at").is_some();
    let Some(fails) = examples.iter().find(|one| list(one, "expect").iter().any(is_finding)) else {
      return;
    };
    let mut seen = Vec::new();
    for example in examples.iter().filter(|one| list(one, "expect").is_empty()) {
      for (column, name, from) in takings(example) {
        if seen.contains(&column) {
          continue;
        }
        let less = less(example, &name, &from);
        if self.stops_at_unknown(tried, &column, &less, fails) {
          seen.push(column);
          continue;
        }
        let mut other = tried.section.clone();
        other["examples"] = json!([less, fails]);
        let is_link = tried.is_link(&name);
        let on = |&at: &usize| [' ', '/'].map(|end| format!(" {id}/{}{end}", text(&example["things"][at]["id"])));
        let on: Vec<_> = from.iter().flat_map(on).collect();
        let is_found = |said: &String| {
          said.contains("a finding that is not expected")
            && (!is_link || on.iter().any(|on| said.contains(on.as_str())))
        };
        if tried.differs(&other).is_ok_and(|all| all.iter().any(is_found)) {
          let null = if tried.may_be_none(text(&example["things"][from[0]]["kind"]), &name) {
            ", and only null says that there is none"
          } else {
            ". Read the value and let the rule end there"
          };
          self.look(format!(
            "example {}: if nobody knows {column}, it is a finding. What is not known is no verdict{null}. A finding is right only for a rule that looks for what is missing on the map",
            text(&example["name"])
          ));
          seen.push(column);
        }
      }
    }
  }

  fn look_at_map(&mut self, tried: &Tried<'_>, rule: &mut Rule, source: Option<&str>) -> Result<(), String> {
    let left_out = loxodrome_engine::session::validation("")?.findings;
    if let Some(first) = left_out.first() {
      let example = text(&first["detail"]);
      if left_out.len() == 1 {
        self.look(example);
      } else {
        self.look(format!("{} schema findings. {example}", left_out.len()));
      }
    }
    let declared = &tried.section["rule"];
    let decision = declared.get("limit").is_none();
    let use_readings = std::iter::once(&declared["limit"])
      .chain(declared["numbers"].as_array().into_iter().flatten())
      .any(|n| {
        (n["of"].is_string() || n["value"]["of"].is_string())
          && (n["exact"] == true
            || declared["comparison"][text(&n["name"])] == "exact"
            || n["round_to"]["count"].as_u64().is_some_and(|v| v > 1)
            || n["round_to"]["denominator"].as_u64().is_some_and(|v| v > 1))
      });
    let missing = loxodrome_engine::session::missing_tables(vec![(rule.id().to_owned(), rule.first_kinds())]);
    for table in missing.keys() {
      self.look(crate::judging::absent_table(table));
    }
    let said = rule.all_recording(use_readings || decision)?;
    if let Some(file) = source {
      crate::diagnostics::advise(file, &left_out, &said);
    }
    let asked = rule.asked();
    let each = asked.steps / asked.judged.saturating_sub(1).max(1) as u64;
    let cost = format!("it takes about {each} steps for one thing");
    if each > STEPS_EACH * u64::from(tried.times) {
      self.wrong(format!(
        "{cost}, which is hours for 1,000,000 of them. {STEP_HINT}. Nothing else was checked on this map. {}",
        how_to_ask(rule.id(), tried.times)
      ));
      return Ok(());
    }
    // Whoever asked for more knows that it is slow.
    if each > SLOW && tried.times == 1 {
      self.look(format!(
        "{cost}. Along lines with hundreds of positions that is as it has to be. {STEP_HINT}"
      ));
    }
    if sorted(&said) != sorted(&rule.all_backwards()?) {
      self.wrong("it says something else when the things of the map come in another order, so it keeps something from one thing to the next. Work out everything anew for each");
    }
    let unit = &tried.unit;
    let (findings, gaps) = (list(&said, "findings"), list(&said, "gaps"));
    let absent = said["not_in_data"].as_object().cloned().unwrap_or_default();
    let unknown = gaps.len() as u64 + absent.values().filter_map(Value::as_u64).sum::<u64>();

    // With those that the engine settled before the rule was asked.
    let judged = asked.judged + (unknown as usize).saturating_sub(asked.no_verdict);

    // The probe below changes the unit. For exact limits and custom steps use
    // the real verdicts, including bands, additional limits and both ends of a
    // link.
    let measured = if use_readings || decision {
      Vec::new()
    } else {
      tried.measured()?
    };
    let passes = list(&said, "pass_readings");
    let mut fails: Vec<String> = findings.iter().map(subject).collect();
    fails.sort_unstable();
    // What a finding names beside the thing that was judged.
    let named: BTreeMap<String, String> = findings
      .iter()
      .filter_map(|one| {
        let (on, names) = (subject(one), list(one, "subjects"));
        let mut others: Vec<&str> = names.iter().map(text).collect();
        // First come what was judged, or the two ends of its link.
        let ends = (1..=2).find(|&ends| others.get(..ends).is_some_and(|all| all.join("/") == on));
        others.drain(..ends.unwrap_or(0));
        (!others.is_empty()).then(|| (on, others.join(", ")))
      })
      .collect();
    // Forcing the primary limit can produce a reading for a subject
    // whose real verdict still depends on an unknown flag.
    let undecided: HashSet<_> = gaps.iter().map(subject).collect();
    let values = |failed: bool, most: usize| -> Vec<Value> {
      // A forced failure against the first limit can never tell us
      // which of several readings actually broke its own limit.
      if failed {
        return findings
          .iter()
          .map(|finding| {
            let on = subject(finding);
            if decision {
              return json!([on, finding["reason"]]);
            }
            let unit = text(&finding["unit"]);
            let in_unit = |value: &Value| format!("{value} {unit}").trim_end().to_owned();
            let limit = &finding["limit"];
            let mut line = vec![
              json!(on),
              json!(format!(
                "{}{}",
                crate::judging::bound(finding),
                in_unit(&finding["measured"])
              )),
              json!(crate::judging::describe_limit(limit, &in_unit(&limit["value"]))),
            ];
            if let Some(names) = named.get(&on) {
              line.push(json!(names));
            }
            Value::Array(line)
          })
          .collect();
      }
      if decision {
        return Vec::new();
      }
      if use_readings {
        return near_passes(&passes, most);
      }
      let some = measured
        .iter()
        .rev()
        .filter(|one| fails.binary_search(&one.on).is_err())
        .filter(|one| !undecided.contains(&one.on));
      some
        .take(most)
        .map(|one| {
          json!([
            one.on,
            format!("{}{}", one.bound, unit.says(one.value)),
            unit.says(one.limit)
          ])
        })
        .collect()
    };
    // A bound or a pass at the diagnostic cap can hide a reading even
    // when we try to force a failure. Do not claim a range or a total.
    let incomplete = (!tried.is_largest() && tried.section["rule"].get("horizon").is_some())
      || list(&tried.section, "reads")
        .iter()
        .any(|word| word == "rule_bound" || word == "search_bound");
    let ends = |all: fn(f64, f64) -> f64| {
      if incomplete || decision {
        return None;
      }
      if use_readings {
        // A finding on a different limit omits the primary reading.
        if findings.iter().any(|f| f["limit"]["name"] != declared["limit"]["name"]) {
          return None;
        }
        return passes
          .iter()
          .map(|p| &p["readings"][0]["measured"])
          .chain(findings.iter().map(|f| &f["measured"]))
          .filter_map(Value::as_f64)
          .reduce(all)
          .map(|v| format!("{v} {}", unit.name).trim_end().to_owned());
      }
      measured
        .iter()
        .map(|one| one.value)
        .reduce(all)
        .map(|value| unit.says(value))
    };
    let mut reasons = BTreeMap::new();
    for one in &gaps {
      let why = format!("{} ({})", text(&one["reason"]), text(&one["about"]));
      *reasons.entry(why).or_insert(0_u64) += 1;
    }
    self.0["map"] = json!({
      "judged": judged, "findings": findings.len(), "no_verdict": unknown, "nothing_to_measure": asked.nothing,
      "lowest": ends(f64::min), "highest": ends(f64::max),
      "fail": values(true, usize::MAX), "nearly_fail": values(false, 3),
      "why_no_verdict": reasons, "not_in_data": absent,
      "steps_each": each,
    });
    if decision {
      let map = self.0["map"].as_object_mut().unwrap();
      map.remove("lowest");
      map.remove("highest");
      map.remove("nearly_fail");
    }
    if !missing.is_empty() {
      self.0["map"]["missing_tables"] = json!(missing);
    }
    // The first one can do what is needed once, and is left out.
    if let Some(others) = asked.judged.checked_sub(1).filter(|&others| others > 0) {
      let each = |count: u64| (count as f64 / others as f64 * 10.0).round() / 10.0;
      self.0["cost"] = json!({ "steps": each(asked.own_steps()), "questions": each(asked.words) });
    }

    if !decision && !use_readings && tried.section["rule"]["limit"]["upper"].is_null() {
      self.look_at_unit(tried, &measured, &fails);
    }
    let count = if decision {
      list(&said, "passed").len() + findings.len()
    } else if use_readings {
      passes.len() + findings.len()
    } else {
      measured.len()
    };
    if judged == 0 {
      self.look(tried.judges_nothing(asked));
    } else if count == 0 && unknown == 0 && findings.is_empty() && asked.nothing == asked.judged {
      self.look("it measures nothing on the whole map. Is the condition the right way round?");
    } else if findings.is_empty() && count > 0 {
      self.look("it finds nothing on this map. If you know of something there that is wrong, look for its value above");
    }
    if !incomplete && count >= 5 && findings.len() * 2 > count {
      self.look(format!(
        "it finds {} of {count} that it measures. Is the limit in the right unit, and is that what somebody wants to read?",
        findings.len()
      ));
    }
    if judged >= 5 && unknown as usize * 2 > judged {
      self.look(format!(
        "it has no verdict on {unknown} of {judged}. Does the map have what it reads?"
      ));
    }
    Ok(())
  }

  /// A limit that is counted in units almost as large as itself. Things that
  /// are over it then pass, because they are rounded first.
  fn look_at_unit(&mut self, tried: &Tried<'_>, measured: &[Measured], fails: &[String]) {
    let (unit, Some(name)) = (&tried.unit, tried.finer()) else {
      return;
    };
    let way = if tried.is_largest() { 1.0 } else { -1.0 };
    let limits = tried.limits().into_iter().filter(|limit| *limit != 0.0);
    let nearest = limits.min_by(|one, other| one.abs().total_cmp(&other.abs()));
    let called = &tried.section["rule"]["limit"]["name"];
    // Of a limit of zero, no part is small enough: so a part of the unit.
    let most = |limit: f64| {
      if limit == 0.0 {
        unit.factor * 0.1
      } else {
        limit.abs() * COARSE
      }
    };
    let over = |one: &&Measured| (one.value - one.limit) * way > most(one.limit);
    let lost: Vec<_> = measured
      .iter()
      .filter(over)
      .filter(|one| one.bound.is_empty() && !fails.contains(&one.on))
      .collect();
    if let Some(worst) = lost.last() {
      let list = if worst.limit == 0.0 { "look" } else { "wrong" };
      self.say(list, format!(
        "{} on this map are over the limit of {} and pass, such as {} with {}: values are rounded to whole {} first, because the limit is called {called}. Call it {name}",
        lost.len(),
        unit.says(worst.limit),
        worst.on,
        unit.says(worst.value),
        unit.name
      ));
    } else if let Some(limit) = nearest {
      self.look(format!(
        "values are rounded to whole {} before they are compared, because the limit is called {called}: {} passes as {}. Call it {name}",
        unit.name,
        unit.says(limit + 0.4 * unit.factor * way),
        unit.says(limit)
      ));
    }
  }

  fn print(&self) {
    let Value::Object(all) = &self.0 else { return };
    if let Some(rule) = all.get("rule") {
      println!(
        "{} {}: {} examples",
        text(&rule["id"]),
        rule["version"],
        rule["examples"]
      );
    }
    if let Some(branches) = all.get("branches") {
      let total = branches["total"].as_u64().unwrap_or_default();
      let missed = list(branches, "missing");
      let reached = total.saturating_sub(missed.len() as u64);
      println!("  examples reached {reached}/{total} branch sides");
      if branches["incomplete"] != 0 {
        println!("  incomplete branch coverage, the instrumented copy stopped");
      }
      for one in missed.iter().take(5) {
        println!("    missed {}", text(one));
      }
      if missed.len() > 5 {
        println!(
          "    {} more missed branch sides, use --json for the full list",
          missed.len() - 5
        );
      }
    }
    if let Some(budget) = all.get("budget") {
      println!(
        "it may take {} times as much as others: {}",
        budget["times"],
        text(&budget["why"])
      );
    }
    if let Some(map) = all.get("map") {
      println!(
        "map: {} judged, {} findings, {} no verdict, {} with nothing to measure",
        map["judged"], map["findings"], map["no_verdict"], map["nothing_to_measure"]
      );
      if let Some(lowest) = map["lowest"].as_str() {
        println!("  measured {lowest} to {}", text(&map["highest"]));
      }
      for (name, says) in [("fail", "fails"), ("nearly_fail", "passes, the next to fail")] {
        let all = map[name].as_array().into_iter().flatten();
        let more = all.clone().count().saturating_sub(LISTED);
        for one in all.take(LISTED) {
          if one.get(2).is_none() {
            println!("  {says}: {}: {}", text(&one[0]), text(&one[1]));
            continue;
          }
          let names = one.get(3).map(|names| format!(". It also names {}", text(names)));
          println!(
            "  {says}: {} with {}, the limit is {}{}",
            text(&one[0]),
            text(&one[1]),
            text(&one[2]),
            names.unwrap_or_default()
          );
        }
        if more > 0 {
          println!("  {says}: {more} more, which --json lists");
        }
      }
      for name in ["why_no_verdict", "not_in_data"] {
        for (why, count) in map[name].as_object().into_iter().flatten() {
          println!("  no verdict: {count} times {why}");
        }
      }
    }
    if let Some(cost) = all.get("cost") {
      println!(
        "cost: {} steps of its own and {} questions to the engine for each thing. Where they go, and how long that \
         takes on a large map: lox profile FILE --map FILE",
        cost["steps"], cost["questions"]
      );
    }
    for list in ["wrong", "look"] {
      for one in all.get(list).and_then(Value::as_array).into_iter().flatten() {
        println!("{list}: {}", text(one));
      }
    }
    if !all.contains_key("wrong") {
      let more = if all.contains_key("look") {
        ". Think about what stands behind `look`"
      } else {
        ""
      };
      println!("nothing is wrong that a machine can see{more}");
    }
  }
}

/// Which of these findings are left out one by one: the first ones, and those
/// of a thing whose value is taken away alone.
fn left_out(example: &Value, findings: &[usize], from: &[usize]) -> Vec<usize> {
  let id = text(&example["things"][from[0]]["id"]);
  let is_own = |at: usize| text(&example["expect"][at]["on"]).split('/').any(|on| on == id);
  let some = findings.iter().enumerate();
  some
    .filter(|&(count, &at)| count < EACH_UNKNOWN || (from.len() == 1 && is_own(at)))
    .map(|(_, &at)| at)
    .collect()
}

/// Which values to take away from an example, one try after the other: the
/// column, the property, and from which things. Some of the things that the
/// example expects something of are a try each, and so are some of the others.
/// If there are more, the rest of the others is one try, and so are all that it
/// expects something of: only then can every finding be gone.
fn takings(example: &Value) -> Vec<(String, String, Vec<usize>)> {
  // `A`, or `A/B` for a link.
  let expect = list(example, "expect");
  let expected: HashSet<_> = expect.iter().flat_map(|one| text(&one["on"]).split('/')).collect();
  let mut all = Vec::new();
  let mut groups: BTreeMap<(String, bool), (String, Vec<usize>)> = BTreeMap::new();
  for (at, thing) in list(example, "things").iter().enumerate() {
    for name in thing["values"].as_object().into_iter().flat_map(|values| values.keys()) {
      let column = format!("{}.{name}", text(&thing["kind"]));
      let is_expected = expected.contains(text(&thing["id"]));
      let group = groups.entry((column.clone(), is_expected));
      let (_, from) = group.or_insert_with(|| (name.clone(), Vec::new()));
      from.push(at);
      if from.len() <= EACH_UNKNOWN {
        all.push((column, name.clone(), vec![at]));
      }
    }
  }
  for ((column, is_expected), (name, mut from)) in groups {
    if from.len() > EACH_UNKNOWN {
      from.drain(..if is_expected { 0 } else { EACH_UNKNOWN });
      all.push((column, name, from));
    }
  }
  all
}

/// The example without what these things say of a property.
fn less(example: &Value, name: &str, from: &[usize]) -> Value {
  let mut less = example.clone();
  for &at in from {
    if let Some(values) = less["things"][at]["values"].as_object_mut() {
      values.remove(name);
    }
  }
  less
}

/// The rule as it is, to try it with something else said about it.
struct Tried<'a> {
  rule: Rule,
  schema: &'a str,
  layout: Value,
  section: Value,
  unit: Unit,
  /// Of the usual budget.
  times: u32,
}

impl Tried<'_> {
  fn again(&self, section: &Value) -> Result<Rule, String> {
    self.rule.again(self.schema, &section.to_string())
  }

  /// Whether every example holds with that section.
  fn holds(&self, section: &Value) -> bool {
    self.differs(section).is_ok_and(|differs| differs.is_empty())
  }

  /// What its examples do not say with that section, or why it cannot be
  /// judged.
  fn differs(&self, section: &Value) -> Result<Vec<String>, String> {
    self.again(section).and_then(|mut rule| rule.check())
  }

  /// Everything that it measures on the map, the worst last.
  fn measured(&self) -> Result<Vec<Measured>, String> {
    // Force failures to recover readings. A declared horizon caps even
    // this diagnostic run. A value at the cap can still pass a minimum.
    let way = if self.is_largest() { 1.0 } else { -1.0 };
    let mut section = self.section.clone();
    let rule = &mut section["rule"];
    let old_name = text(&rule["limit"]["name"]).to_owned();
    if let Some(choices) = rule.get_mut("comparison").and_then(Value::as_object_mut) {
      choices.remove(&old_name);
    }
    // A limit on the distance of a pair must lie within the search. The one
    // of this probe lies beyond every reading on purpose, so it is none.
    if let Some(near) = rule.get_mut("distance_limits").and_then(Value::as_array_mut) {
      near.retain(|name| *name != old_name);
    }
    // Probe in the smallest unit, independently of the declared step.
    rule["limit"].as_object_mut().unwrap().remove("round_to");
    // The rule can have another number of that name.
    let taken = |name: &str| {
      let others = ["numbers", "ends"].map(|key| rule[key].as_array().into_iter().flatten());
      others.into_iter().flatten().any(|one| one["name"] == name)
    };
    let mut probe = self.smallest();
    while taken(&probe) {
      probe.insert(0, '_');
    }
    rule["limit"]["name"] = json!(probe);
    rule["limit"]["shared"] = Value::Null;
    // This probe forces a failure on every reading. A real upper end
    // would hide the readings that pass above the band.
    if let Some(upper) = rule["limit"]["upper"].take().as_str() {
      rule["ends"].as_array_mut().expect("a band has ends").remove(0);
      for one in rule["exceptions"].as_array_mut().into_iter().flatten() {
        if let Some(numbers) = one["numbers"].as_object_mut() {
          numbers.remove(upper);
        }
      }
    }
    let exceptions = rule["exceptions"]
      .as_array_mut()
      .map(std::mem::take)
      .unwrap_or_default();
    // In the order of the real ones: of both ends of a link, the stricter
    // limit has to be the same as before.
    let limits = self.limits();
    let mut base = FAR * way;
    if let Some(horizon) = rule.get("horizon") {
      base = base.min(self.count(horizon).floor() - (limits.len() - 1) as f64);
    }
    let instead = |limit: f64| {
      let at = limits.iter().position(|one| *one == limit).unwrap_or_default();
      base + at as f64
    };
    self.set(&mut rule["limit"]["value"], instead(self.limit()));
    rule["exceptions"] = exceptions
      .into_iter()
      .map(|mut one| {
        if !one["limit"].is_null() {
          let limit = instead(self.count(&one["limit"]));
          self.set(&mut one["limit"], limit);
        }
        one
      })
      .collect();
    let said = self.again(&section)?.all()?;
    let mut all: Vec<Measured> = list(&said, "findings")
      .iter()
      .filter_map(|one| {
        let which = one["limit"]["value"].as_f64()? - base;
        let limit = *limits.get(which as usize)?;
        Some(Measured {
          value: one["measured"].as_f64()?,
          bound: crate::judging::bound(one),
          limit,
          on: subject(one),
        })
      })
      .collect();
    all.sort_by(|one, other| ((one.value - one.limit) * way).total_cmp(&((other.value - other.limit) * way)));
    Ok(all)
  }

  /// Why there is nothing on the map that the rule judges.
  fn judges_nothing(&self, asked: Asked) -> String {
    let rule = &self.section["rule"];
    let kind = text(&rule["kind"]);
    let link = rule["link"]
      .as_str()
      .map(|link| format!(" with {link}"))
      .unwrap_or_default();
    if asked.things > 0 && link.is_empty() {
      return format!("an exception switches the rule off for each {kind} on this map");
    }
    let off = if asked.things > 0 && list(rule, "exceptions").iter().any(|one| one["off"] == true) {
      ", or an exception switches the rule off"
    } else {
      ""
    };
    format!("the map has nothing that this rule judges: no {kind}{link}{off}")
  }

  /// Of what the engine says about examples, one text for each: it draws each
  /// at four places.
  fn once_each<'a>(&self, all: &'a [String]) -> Vec<&'a String> {
    let names: Vec<_> = list(&self.section, "examples")
      .iter()
      .map(|one| text(&one["name"]).to_owned())
      .collect();
    let of = |said: &str| {
      let begins = |name: &&String| {
        let rest = said.strip_prefix(name.as_str());
        rest.is_some_and(|rest| rest.starts_with(": ") || rest.starts_with(", drawn at "))
      };
      names.iter().filter(begins).max_by_key(|name| name.len()).cloned()
    };
    let mut seen = Vec::new();
    let is_first = |text: &&String| {
      let name = of(text).unwrap_or_else(|| text.to_string());
      let new = !seen.contains(&name);
      seen.push(name);
      new
    };
    all.iter().filter(is_first).collect()
  }

  fn is_largest(&self) -> bool {
    self.section["rule"]["limit"]["stricter"] == 1
  }

  /// In the smallest unit, or a whole number.
  fn limit(&self) -> f64 {
    self.count(&self.section["rule"]["limit"]["value"])
  }

  /// It and those of the exceptions, the smallest first.
  fn limits(&self) -> Vec<f64> {
    let exceptions = list(&self.section["rule"], "exceptions");
    let exceptions = exceptions.iter().filter(|one| !one["limit"].is_null());
    let mut all: Vec<f64> = exceptions.map(|one| self.count(&one["limit"])).collect();
    all.push(self.limit());
    all.sort_by(f64::total_cmp);
    all.dedup();
    all
  }

  fn count(&self, value: &Value) -> f64 {
    let of = text(&value["of"]);
    let units = &self.layout["quantities"][of];
    let symbol = text(&value["unit"]);
    let factor = if units.is_null() {
      loxodrome_digest::units::scales(of)
        .and_then(|all| all.iter().find(|u| u.0 == symbol))
        .map(|u| u.1)
    } else {
      units[symbol].as_f64()
    };
    let count = value["count"].as_f64().or_else(|| value.as_f64());
    count.unwrap_or(0.0) * factor.unwrap_or(1.0)
  }

  /// Whether what the engine says of an example is off by very little: what
  /// it measured from what was expected, or from a limit.
  fn almost(&self, text: &str) -> bool {
    let words = text.rsplit(": ").next().unwrap_or_default().split([' ', ',']);
    let numbers: Vec<f64> = words.filter_map(|word| word.parse().ok()).collect();
    let near = |one: f64, other: f64| one != other && (one - other).abs() <= other.abs() * ALMOST;
    match numbers[..] {
      [measured, expected] if text.ends_with(" expected") => near(measured, expected),
      [measured] if text.contains("a finding that is not expected") => {
        let rule = &self.section["rule"];
        let exceptions = rule["exceptions"].as_array().into_iter().flatten();
        let limits = exceptions
          .map(|one| &one["limit"])
          .chain([&rule["limit"]["value"]])
          .filter(|limit| !limit.is_null());
        limits
          .map(|limit| self.count(limit) / self.unit.factor)
          .any(|limit| near(measured, limit))
      }
      _ => false,
    }
  }

  /// A name for the limit in the smallest unit.
  fn smallest(&self) -> String {
    match self.unit.all.first() {
      Some((unit, _)) => format!("limit{}", end(unit)),
      None => "limit".to_owned(),
    }
  }

  /// The name of the limit with a unit that is fine enough, if it needs one
  /// and there is one.
  fn finer(&self) -> Option<String> {
    let limits: Vec<f64> = self.limits().iter().map(|one| one.abs()).collect();
    let is_fine = |factor: f64| {
      limits.iter().all(|limit| match limit {
        // A hundredth of the unit that it has.
        0.0 => factor * 100.0 <= self.unit.factor,
        _ => factor / 2.0 <= limit * COARSE,
      })
    };
    if is_fine(self.unit.factor) {
      return None;
    }
    let fine = self
      .unit
      .all
      .iter()
      .rev()
      .find(|(_, factor)| is_fine(*factor) && limits.iter().all(|limit| limit % factor == 0.0));
    let name = text(&self.section["rule"]["limit"]["name"]);
    let begin = name.strip_suffix(&end(&self.unit.name))?;
    fine.map(|(unit, _)| format!("{begin}{}", end(unit)))
  }

  /// Put this many of the smallest unit in the place of a limit.
  fn set(&self, limit: &mut Value, count: f64) {
    if let Some((unit, _)) = self.unit.all.first() {
      limit["count"] = json!(count);
      limit["unit"] = json!(unit);
    } else {
      *limit = json!(count as i64);
    }
  }

  /// A probe can deliberately choose independent evidence. A drawn-only
  /// search can deliberately change its population. Neither choice
  /// excuses a missing height, scalar or link.
  fn selects_drawings(&self, column: &str) -> bool {
    let chosen = self.rule.part.module.imports().any(|op| {
      op.module() == "core" && matches!(op.name(), "drawing_state" | "near_thing_drawn" | "near_place_drawn")
    });
    if !chosen {
      return false;
    }
    let (Some((table, field)), Ok(layout)) = (column.split_once('.'), crate::Schema::read(self.schema)) else {
      return false;
    };
    layout
      .kind(table)
      .is_ok_and(|kind| layout.of(kind).any(|p| p.name == field && p.geometry() && !p.required))
  }

  /// Whether the schema lets a property say that there is none. In any other,
  /// null is what nobody knows.
  fn may_be_none(&self, kind: &str, name: &str) -> bool {
    let kinds = self.layout["kinds"].as_array().into_iter().flatten();
    kinds
      .filter(|one| one["name"] == kind)
      .flat_map(|one| one["properties"].as_array().into_iter().flatten())
      .any(|one| one["name"] == name && one["optional"] == true)
  }

  /// Whether a property leads to other things. One that nobody knows can be a
  /// pass: a thing that does not say what it belongs to counts nowhere.
  fn is_link(&self, name: &str) -> bool {
    let kinds = self.layout["kinds"].as_array().into_iter().flatten();
    kinds
      .flat_map(|kind| kind["properties"].as_array().into_iter().flatten())
      .filter(|one| one["name"] == name)
      .any(|one| one["link"].as_str().is_some_and(|link| !link.is_empty()))
  }
}

/// What was measured on a thing or a link, in the smallest unit.
struct Measured {
  value: f64,
  bound: &'static str,
  limit: f64,
  on: String,
}

/// The unit in which the limit is counted.
struct Unit {
  /// Empty for a whole number.
  name: String,
  factor: f64,
  /// All of the quantity, the smallest first.
  all: Vec<(String, f64)>,
}

impl Unit {
  fn of(layout: &Value, limit: &Value) -> Self {
    let of = text(&limit["value"]["of"]);
    let units = layout["quantities"][of].as_object();
    let mut all: Vec<(String, f64)> = units
      .into_iter()
      .flatten()
      .map(|(name, factor)| (name.clone(), factor.as_f64().unwrap_or(1.0)))
      .collect();
    if units.is_none()
      && let Some(scales) = loxodrome_digest::units::scales(of)
    {
      all.extend(scales.iter().map(|&(s, f)| (s.to_owned(), f)));
    }
    all.sort_by(|one, other| one.1.total_cmp(&other.1));
    let named = all.iter().find(|(name, _)| text(&limit["name"]).ends_with(&end(name)));
    let (name, factor) = named.cloned().unwrap_or((String::new(), 1.0));
    Self { name, factor, all }
  }

  /// A value for people, with as many digits as say something.
  fn says(&self, value: f64) -> String {
    let count = value / self.factor;
    let digits = if count.abs() >= 1_000.0 { 0 } else { 2 };
    let said = format!("{count:.digits$}");
    let said = if said.contains('.') {
      said.trim_end_matches('0').trim_end_matches('.')
    } else {
      &said
    };
    format!("{said} {}", self.name).trim_end().to_owned()
  }
}

/// How the name of a limit ends in a unit: `contract.md`.
fn end(unit: &str) -> String {
  format!("_{}", unit.replace('/', "_per_").to_lowercase())
}

fn list(said: &Value, name: &str) -> Vec<Value> {
  said[name].as_array().cloned().unwrap_or_default()
}

// Rank by the primary reading, without mixing quantities.
fn near_passes(passes: &[Value], most: usize) -> Vec<Value> {
  let mut ordered: Vec<_> = passes.iter().collect();
  let distance = |pass: &Value| {
    let first = &pass["readings"][0];
    let value = first["measured"].as_f64().unwrap_or_default();
    first["limits"]
      .as_array()
      .into_iter()
      .flatten()
      .flat_map(|limit| [&limit["value"], &limit["upper"]])
      .filter_map(Value::as_f64)
      .map(|v| (v - value).abs())
      .fold(f64::INFINITY, f64::min)
  };
  ordered.sort_by(|a, b| distance(a).total_cmp(&distance(b)));
  ordered
    .into_iter()
    .take(most)
    .flat_map(|pass| {
      list(pass, "readings").into_iter().map(|r| {
        let (value, limit) = crate::judging::describe_pass(&r);
        json!([subject(pass), value, limit])
      })
    })
    .collect()
}

fn sorted(said: &Value) -> Vec<String> {
  let mut all: Vec<String> = ["findings", "gaps"]
    .iter()
    .flat_map(|name| list(said, name))
    .map(|one| one.to_string())
    .collect();
  all.sort_unstable();
  all
}

/// On what a finding is, such as `A/B` for a link.
fn subject(finding: &Value) -> String {
  let key = text(&finding["key"]);
  key.split_once('/').map_or(key, |(_, subject)| subject).to_owned()
}

fn text(value: &Value) -> &str {
  value.as_str().unwrap_or_default()
}

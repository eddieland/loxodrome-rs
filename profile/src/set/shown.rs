//! The report as JSON, with all names, and either form of it as text. Names
//! leave the JSON in [`anonymous`](super::anonymous), and text says only what
//! the JSON holds.

use std::fmt::Write;

use loxodrome_engine::session::WORDS;
use serde_json::{Value, json};

use super::bounds::{Split, Time};
use super::repeats::Spread;
use super::trace::From;
use super::{CHANGES, One, Report, work_of};
use crate::report::round;

/// Goes up when a field goes or means something else.
const FORMAT: u32 = 2;
/// Groups of rules that ask the same are listed up to so many.
const GROUPS: usize = 12;

impl Report {
  /// Everything, with the names of rules, files, kinds and fields. A new field
  /// stays out of the anonymous form until somebody allows it there.
  pub fn json(&self) -> Value {
    let whole = self.whole.ms;
    let share = |ms: f64| if whole > 0.0 { round(ms / whole) } else { 0.0 };
    let words = self.words.iter().zip(WORDS).filter(|((calls, _), _)| *calls > 0);
    let mut words: Vec<_> = words
      .map(|(&(calls, ms), &word)| {
        json!({"word": word, "work": work_of(word).map(super::Work::name), "calls": calls, "ms": round(ms)})
      })
      .collect();
    words.sort_by(|one, other| other["calls"].as_u64().cmp(&one["calls"].as_u64()));
    let options = CHANGES.iter().zip(self.ceilings).map(|(change, ceiling)| {
      json!({
        "option": change.name,
        "ceiling_ms": ceiling.ok().map(round),
        "ceiling_share": ceiling.ok().map(share),
        "cannot_tell": ceiling.err().map(super::Unsure::why),
        "reasoning": change.why,
        "overlaps": change.overlaps,
      })
    });
    let groups = self.shared.iter().take(GROUPS).map(|group| {
      let rules: Vec<_> = group.rules.iter().map(|rule| rule + 1).collect();
      json!({"rules": rules, "served": group.served, "time": time(group.time)})
    });
    let in_code = self.in_code.iter().map(|group| -> Value {
      group
        .iter()
        .map(|(rule, search)| json!({"rule": rule + 1, "search": search + 1}))
        .collect()
    });
    json!({
      "experimental": true,
      "format": FORMAT,
      "has_names": true,
      "map": self.options.map,
      "set_aside": self.options.set_aside,
      "set": {
        "rules": self.rules.len(),
        "stopped": self.rules.iter().filter(|one| one.has_stopped).count(),
        "set_aside": self.options.set_aside.len(),
        "things": self.things,
      },
      "clock": {
        "clean_runs": self.options.runs,
        "clocked_runs": self.options.runs,
        "uneven": round(self.noise),
        "clock_ns": round(self.costs.clock.ms * 1e6),
        "word_ns": nanoseconds(self.costs.word),
        "judgement_ns": nanoseconds(self.costs.entry),
      },
      "time": {
        "compile_once_ms": round(self.ready_ms),
        "whole": time(self.whole),
        "schema_checks": time(self.checks),
        "assembling": time(self.joining),
        "split": split(&self.split),
      },
      "options": options.collect::<Value>(),
      "searches": {
        "calls": self.repeats.calls,
        "again_in_one_rule": self.repeats.within_rule,
        "again_in_another_rule": self.repeats.between_rules,
        "for_the_same_thing": self.repeats.same_thing,
        "groups": groups.collect::<Value>(),
        "more_groups": self.shared.len().saturating_sub(GROUPS),
        "one_could_serve_by_code": in_code.collect::<Value>(),
      },
      "words": words,
      "rules": self.rules.iter().enumerate().map(|(at, one)| rule(at, one)).collect::<Value>(),
    })
  }
}

/// Without a number that the noise could have made up.
fn time(time: Time) -> Value {
  json!({"ms": round(time.ms), "noise_ms": round(time.noise), "is_clear": time.is_clear()})
}

fn nanoseconds(time: Time) -> Value {
  json!({"ns": round(time.ms * 1e6), "noise_ns": round(time.noise * 1e6)})
}

fn split(split: &Split) -> Value {
  split
    .parts()
    .into_iter()
    .map(|(name, part)| (name.to_owned(), time(part)))
    .collect::<serde_json::Map<_, _>>()
    .into()
}

fn rule(at: usize, one: &One) -> Value {
  let searches = one.code.searches.iter().enumerate().map(|(at, search)| {
    json!({
      "search": at + 1,
      "word": search.word,
      "from": match search.from {
        Some(From::Thing(0)) => "all of it",
        Some(From::Place(0, _)) => "a position of it",
        Some(From::Thing(_)) => "all of the other end",
        Some(From::Place(..)) => "a position of the other end",
        None => "unknown",
      },
      "position": match search.from {
        Some(From::Place(_, position)) => Some(position),
        _ => None,
      },
      "kinds_known": search.kinds.is_some(),
      "kinds": search.kinds,
      "reach_known": search.within.is_some(),
      "reach_m": search.within.map(|within| within / 1e6),
      "when": search.when.name(),
    })
  });
  let measures = one
    .code
    .measures
    .iter()
    .map(|(word, sites, when)| json!({"word": word, "sites": sites, "when": when.name()}));
  let own_measures = one
    .code
    .own_measures
    .iter()
    .map(|(name, sites, when)| json!({"name": name, "sites": sites, "when": when.name()}));
  let mut out = json!({
    "rule": at + 1,
    "id": one.id,
    "file": one.code.file,
    "kind": one.code.kind,
    "link": one.code.link,
    "fields": one.code.fields,
    "has_all_fields": one.code.has_all_fields,
    "judges": one.code.judges,
    "searches": searches.collect::<Value>(),
    "measures": measures.collect::<Value>(),
    "own_measures": own_measures.collect::<Value>(),
    "stopped": one.has_stopped,
  });
  if !one.has_stopped {
    out["judged"] = json!(one.counts.judged);
    out["starts"] = json!(one.counts.starts);
    out["words"] = json!(one.counts.words.iter().sum::<u64>());
    out["own_measure_calls"] = json!(one.own_calls);
    out["found"] = json!(one.found.as_ref().map(spread));
    out["time"] = time(one.clean);
    out["split"] = split(&one.split);
    out["batchable"] = time(one.split.batched());
  }
  out
}

fn spread(found: &Spread) -> Value {
  let steps: Vec<_> = found
    .steps
    .iter()
    .map(|(most, searches)| json!({"up_to": most, "searches": searches}))
    .collect();
  json!({
    "median": found.half, "one_in_ten_at_least": found.tenth, "most": found.most, "mean": round(found.mean), "steps": steps,
  })
}

/// A Value takes no notice of the width.
fn count(value: &Value) -> String {
  value.to_string()
}

fn number(value: &Value) -> f64 {
  value.as_f64().unwrap_or(0.0)
}

fn array(value: &Value) -> impl Iterator<Item = &Value> {
  value.as_array().into_iter().flatten()
}

/// Milliseconds, or that nobody can tell.
fn milliseconds(time: &Value) -> String {
  let ms = number(&time["ms"]);
  if time["is_clear"] == true {
    short(ms)
  } else if ms == 0.0 {
    "0".to_owned()
  } else {
    "?".to_owned()
  }
}

fn short(ms: f64) -> String {
  match ms.abs() {
    0.0 => "0".to_owned(),
    0.0..0.1 => format!("{ms:.3}"),
    0.1..10.0 => format!("{ms:.2}"),
    10.0..100.0 => format!("{ms:.1}"),
    _ => format!("{ms:.0}"),
  }
}

fn percent(share: f64) -> String {
  format!("{:.0}%", share * 100.0)
}

/// Write the JSON for people, with the names that are in it.
pub fn text(report: &Value) -> String {
  let mut out = String::new();
  // Writing to a String cannot fail.
  let _ = write_text(&mut out, report);
  out
}

fn write_text(out: &mut String, report: &Value) -> std::fmt::Result {
  let (set, clock, times) = (&report["set"], &report["clock"], &report["time"]);
  let whole = number(&times["whole"]["ms"]);
  writeln!(
    out,
    "EXPERIMENTAL: this report can change or go. It holds ceilings, and no promises."
  )?;
  let has_names = report["has_names"] == true;
  let about = if has_names {
    "It has the names of your rules. To hand it on, write a file without them with --share FILE."
  } else {
    "Rules have numbers here. Names of rules, files, kinds and fields are left out."
  };
  writeln!(out, "{about}")?;
  writeln!(
    out,
    "\n{} rules on {} things{}: {} ms ± {}",
    set["rules"],
    set["things"],
    report["map"]
      .as_str()
      .map_or_else(String::new, |map| format!(" of {map}")),
    short(whole),
    short(number(&times["whole"]["noise_ms"]))
  )?;
  for (count, what) in [
    (&set["stopped"], "Stopped, and in no time or count below"),
    (&set["set_aside"], "Did not build, and not among these rules"),
  ] {
    if number(count) > 0.0 {
      writeln!(out, "{what}: {count}")?;
    }
  }
  for file in array(&report["set_aside"]).filter_map(Value::as_str) {
    writeln!(out, "  {file}")?;
  }
  writeln!(
    out,
    "Totals are medians of {} runs without counters. Three in four runs and the sum of the parts lie within {} of it.\n\
     The split comes from {} more runs with a clock around each word. The clock took {} ns, and that is taken off.\n\
     A ? is within the noise.",
    clock["clean_runs"],
    percent(number(&clock["uneven"])),
    clock["clocked_runs"],
    clock["clock_ns"]
  )?;

  writeln!(out, "\nWHERE THE TIME GOES")?;
  let names = [
    ("search", "searching"),
    ("measure", "measuring"),
    ("read", "reading rows"),
    ("own", "the rules' own code"),
    ("crossing", "crossing between rule and engine"),
    ("hand", "lists and answers that change hands"),
    ("around", "from one thing to the next"),
    ("start", "starting modules"),
    ("report", "the report of each rule"),
  ];
  let parts = names.iter().map(|(name, what)| (*what, &times["split"][name]));
  let more = [
    ("joining the reports", &times["assembling"]),
    ("checks of the schema", &times["schema_checks"]),
  ];
  for (what, part) in parts.chain(more) {
    let share = if part["is_clear"] == true {
      percent(number(&part["ms"]) / whole.max(1e-9))
    } else {
      String::new()
    };
    writeln!(out, "  {what:<36}{:>9} ms {share:>5}", milliseconds(part))?;
  }
  writeln!(
    out,
    "  Crossing is {} calls at {} ns and {} judgements at {} ns, both timed with modules that do nothing else.",
    array(&report["words"]).map(|one| number(&one["calls"])).sum::<f64>(),
    clock["word_ns"]["ns"],
    array(&report["rules"]).map(|one| number(&one["judged"])).sum::<f64>(),
    clock["judgement_ns"]["ns"]
  )?;
  writeln!(
    out,
    "  Own code is what the other parts leave of the clean time, so it holds the errors of all."
  )?;
  let over = -number(&times["split"]["own"]["ms"]);
  if over > 0.0 {
    writeln!(
      out,
      "  Here they add up to {} ms more than the clean time, so each of them is a little too high.",
      short(over)
    )?;
  }
  writeln!(
    out,
    "  Compiling every module once took {} ms before that and is in no number here.",
    times["compile_once_ms"]
  )?;

  writeln!(out, "\nWHAT EACH OPTION COULD SAVE AT MOST")?;
  for one in array(&report["options"]) {
    let name = one["option"].as_str().unwrap_or_default();
    let what = match one["cannot_tell"].as_str() {
      Some(why) => format!("cannot tell: {why}"),
      None => format!(
        "{:>9} ms {:>5}",
        short(number(&one["ceiling_ms"])),
        percent(number(&one["ceiling_share"]))
      ),
    };
    writeln!(out, "  {name:<36}{what}")?;
    for line in wrapped(one["reasoning"].as_str().unwrap_or_default(), 100) {
      writeln!(out, "      {line}")?;
    }
    let overlaps: Vec<_> = array(&one["overlaps"]).filter_map(Value::as_str).collect();
    if !overlaps.is_empty() {
      writeln!(out, "      Do not add it to: {}.", overlaps.join(", "))?;
    }
  }

  write_searches(out, report)?;
  writeln!(out, "\nCALLS BY WORD OF THE ENGINE")?;
  for one in array(&report["words"]) {
    let (word, work) = (
      one["word"].as_str().unwrap_or_default(),
      one["work"].as_str().unwrap_or("new"),
    );
    writeln!(
      out,
      "  {word:<26}{work:<9}{:>12} {:>10} ms",
      count(&one["calls"]),
      short(number(&one["ms"]).max(0.0))
    )?;
  }
  write_rules(out, report)
}

fn write_searches(out: &mut String, report: &Value) -> std::fmt::Result {
  let searches = &report["searches"];
  writeln!(out, "\nSEARCHES THAT REPEAT ON THIS MAP")?;
  let (calls, inside, between) = (
    &searches["calls"],
    &searches["again_in_one_rule"],
    &searches["again_in_another_rule"],
  );
  writeln!(
    out,
    "  {calls} searches. {inside} repeat one of the same rule, {between} more one of another rule."
  )?;
  writeln!(
    out,
    "  {} of these repeat while the same thing is judged.",
    searches["for_the_same_thing"]
  )?;
  for group in array(&searches["groups"]) {
    let served = &group["served"];
    writeln!(
      out,
      "  {}: {served} need not have been, {} ms",
      rules(report, array(&group["rules"])),
      milliseconds(&group["time"])
    )?;
  }
  if number(&searches["more_groups"]) > 0.0 {
    writeln!(out, "  and {} more sets of rules", searches["more_groups"])?;
  }
  writeln!(out, "\nSEARCHES THAT ONE COULD SERVE, FROM THE CODE ALONE")?;
  let mut has_any = false;
  for group in array(&searches["one_could_serve_by_code"]) {
    has_any = true;
    let all: Vec<_> = array(group)
      .map(|one| format!("rule {} search {}", named(report, &one["rule"]), one["search"]))
      .collect();
    writeln!(out, "  {}", all.join(", "))?;
  }
  if !has_any {
    writeln!(out, "  none that the code makes clear")?;
  }
  Ok(())
}

/// The number of a rule, and its id if the report has names.
fn named(report: &Value, number: &Value) -> String {
  let one = array(&report["rules"]).find(|one| one["rule"] == *number);
  match one.and_then(|one| one["id"].as_str()) {
    Some(id) => format!("{number} {id}"),
    None => number.to_string(),
  }
}

fn rules<'a>(report: &Value, all: impl Iterator<Item = &'a Value>) -> String {
  let all: Vec<_> = all.map(|number| named(report, number)).collect();
  format!("{} {}", if all.len() == 1 { "rule" } else { "rules" }, all.join(", "))
}

fn write_rules(out: &mut String, report: &Value) -> std::fmt::Result {
  writeln!(out, "\nEACH RULE")?;
  writeln!(
    out,
    "  {:>4} {:<7}{:>9}{:>8}{:>10}{:>9} {:>9}{:>9}{:>9}{:>9}{:>9}  found",
    "rule", "judges", "judged", "starts", "words", "ms", "search", "measure", "read", "crossing", "own"
  )?;
  for one in array(&report["rules"]) {
    let judges = one["judges"].as_str().unwrap_or_default();
    let id = one["id"].as_str().unwrap_or_default();
    if one["stopped"] == true {
      let line = format!("  {:>4} {judges:<7}  {:<100}{id}", count(&one["rule"]), "stopped");
      writeln!(out, "{}", line.trim_end())?;
      continue;
    }
    let part = |name: &str| milliseconds(&one["split"][name]);
    let found = if one["found"].is_null() {
      "no search".to_owned()
    } else {
      format!("{} (most {})", one["found"]["median"], one["found"]["most"])
    };
    let line = format!(
      "  {:>4} {judges:<7}{:>9}{:>8}{:>10}{:>9} {:>9}{:>9}{:>9}{:>9}{:>9}  {found:<18}{id}",
      count(&one["rule"]),
      count(&one["judged"]),
      count(&one["starts"]),
      count(&one["words"]),
      milliseconds(&one["time"]),
      part("search"),
      part("measure"),
      part("read"),
      part("crossing"),
      part("own")
    );
    writeln!(out, "{}", line.trim_end())?;
  }
  writeln!(out, "\nWHAT THE CODE OF EACH RULE SAYS")?;
  for one in array(&report["rules"]) {
    write_code(out, report, one)?;
  }
  Ok(())
}

fn write_code(out: &mut String, report: &Value, one: &Value) -> std::fmt::Result {
  let judges = one["judges"].as_str().unwrap_or_default();
  let rule = named(report, &one["rule"]);
  write!(out, "  rule {rule} judges {judges}")?;
  if let (Some(kind), Some(file)) = (one["kind"].as_str(), one["file"].as_str()) {
    let link = one["link"].as_str().map_or_else(String::new, |link| format!(".{link}"));
    write!(out, " of {kind}{link}, in {file}")?;
  }
  writeln!(out)?;
  let mut fields: Vec<_> = array(&one["fields"]).filter_map(Value::as_str).collect();
  if one["has_all_fields"] == false {
    fields.push("others that it works out");
  }
  for line in wrapped(&fields.join(", "), 100) {
    writeln!(out, "    fields {line}")?;
  }
  for search in array(&one["searches"]) {
    let text = |name: &str| search[name].as_str().unwrap_or_default();
    // The name if there is one, or else whether the code tells it.
    let or_known = |name: Option<String>, is_known: &str| {
      name.unwrap_or_else(|| if search[is_known] == true { "known" } else { "unknown" }.to_owned())
    };
    writeln!(
      out,
      "    search {} {} from {}{}, kinds {}, reach {}, {}",
      search["search"],
      text("word"),
      text("from"),
      search["position"]
        .as_i64()
        .map_or_else(String::new, |at| format!(" ({at})")),
      or_known(search["kinds"].as_str().map(str::to_owned), "kinds_known"),
      or_known(
        search["reach_m"].as_f64().map(|reach| format!("{reach} m")),
        "reach_known"
      ),
      text("when")
    )?;
  }
  let measures: Vec<_> = array(&one["measures"])
    .map(|one| {
      let text = |name: &str| one[name].as_str().unwrap_or_default();
      format!("{} ({})", text("word"), text("when"))
    })
    .collect();
  for line in wrapped(&measures.join(", "), 100) {
    writeln!(out, "    measures {line}")?;
  }
  let own = array(&one["own_measures"]).count();
  if own > 0 {
    let names: Vec<_> = array(&one["own_measures"])
      .filter_map(|one| one["name"].as_str())
      .collect();
    let line = format!("    and {own} of the schema {}", names.join(", "));
    writeln!(out, "{}", line.trim_end())?;
  }
  Ok(())
}

fn wrapped(text: &str, width: usize) -> Vec<String> {
  let mut lines: Vec<String> = Vec::new();
  for word in text.split_whitespace() {
    match lines.last_mut() {
      Some(line) if line.len() + word.len() < width => {
        line.push(' ');
        line.push_str(word);
      }
      _ => lines.push(word.to_owned()),
    }
  }
  lines
}

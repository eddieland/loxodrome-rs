//! The report as JSON and as text. The shared form is made of numbers and of
//! words that stand in this file or name what the engine offers to every rule.
//! Names of the author come only from [`Report::local`].

use std::fmt::Write;

use loxodrome_engine::session::WORDS;
use serde_json::{Value, json};

use super::bounds::{Split, Time};
use super::repeats::Spread;
use super::trace::From;
use super::{One, Report, work_of};
use crate::report::round;

/// Goes up when a field goes or means something else.
const FORMAT: u32 = 1;
/// Groups of rules that ask the same are listed up to so many.
const GROUPS: usize = 12;

impl Report {
  /// Counts, times, ratios and numbers of rules. Nothing in it tells what the
  /// rules or the map are about.
  pub fn shared(&self) -> Value {
    let whole = self.whole.ms;
    let share = |ms: f64| if whole > 0.0 { round(ms / whole) } else { 0.0 };
    let words = self.words.iter().zip(WORDS).filter(|((calls, _), _)| *calls > 0);
    let mut words: Vec<_> = words
      .map(|(&(calls, ms), &word)| {
        json!({"word": word, "work": work_of(word).map(super::Work::name), "calls": calls, "ms": round(ms)})
      })
      .collect();
    words.sort_by(|one, other| other["calls"].as_u64().cmp(&one["calls"].as_u64()));
    let options: Vec<_> = self
      .choices
      .iter()
      .map(|choice| {
        json!({
          "option": choice.name,
          "ceiling_ms": choice.ceiling.ok().map(round),
          "ceiling_share": choice.ceiling.ok().map(share),
          "cannot_tell": choice.ceiling.err().map(super::Unsure::why),
          "reasoning": choice.why,
          "overlaps": choice.overlaps,
        })
      })
      .collect();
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
    let (runs, set_aside) = self.options;
    json!({
      "experimental": true,
      "format": FORMAT,
      "set": {
        "rules": self.rules.len(),
        "stopped": self.rules.iter().filter(|one| one.has_stopped).count(),
        "set_aside": set_aside,
        "things": self.things,
      },
      "clock": {
        "clean_runs": runs,
        "clocked_runs": runs,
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
      "options": options,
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

  /// Names for the numbers in [`shared`](Self::shared). Keep it to yourself.
  pub fn local(&self) -> Value {
    let one = |(at, one): (usize, &One)| {
      let searches = one.code.searches.iter().enumerate().map(|(at, search)| {
        let from = search.from.map(|from| match from {
          From::Place(end, position) => json!({"of": of(end), "position": position}),
          From::Thing(end) => json!({"of": of(end)}),
        });
        json!({
          "search": at + 1, "word": search.word, "from": from, "kinds": search.kinds,
          "within_m": search.within.map(|within| within / 1e6),
        })
      });
      let measures = one
        .code
        .own_measures
        .iter()
        .map(|(name, sites, when)| json!({"name": name, "sites": sites, "when": when.name()}));
      json!({
        "rule": at + 1, "id": one.id, "searches": searches.collect::<Value>(), "measures": measures.collect::<Value>(),
      })
    };
    self.rules.iter().enumerate().map(one).collect()
  }
}

const fn of(end: u8) -> &'static str {
  if end == 0 { "it" } else { "the other end" }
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
  let known = |is_known| if is_known { "known" } else { "unknown" };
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
      "kinds": known(search.kinds.is_some()),
      "reach": known(search.within.is_some()),
      "when": search.when.name(),
    })
  });
  let measures = one
    .code
    .measures
    .iter()
    .map(|(word, sites, when)| json!({"word": word, "sites": sites, "when": when.name()}));
  let mut out = json!({
    "rule": at + 1,
    "judges": one.code.judges,
    "searches": searches.collect::<Value>(),
    "measures": measures.collect::<Value>(),
    "own_measures": one.code.own_measures.len(),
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

/// Write the shared form for people. Pass the local one to add the names.
pub fn text(shared: &Value, local: Option<&Value>) -> String {
  let mut out = String::new();
  // Writing to a String cannot fail.
  let _ = write_text(&mut out, shared, local);
  out
}

fn write_text(out: &mut String, shared: &Value, local: Option<&Value>) -> std::fmt::Result {
  let (set, clock, times) = (&shared["set"], &shared["clock"], &shared["time"]);
  let whole = number(&times["whole"]["ms"]);
  writeln!(
    out,
    "EXPERIMENTAL: this report can change or go. It holds ceilings, and no promises."
  )?;
  writeln!(
    out,
    "\n{} rules on {} things: {} ms ± {}",
    set["rules"],
    set["things"],
    short(whole),
    short(number(&times["whole"]["noise_ms"]))
  )?;
  for (count, what) in [
    (&set["stopped"], "stopped and are"),
    (&set["set_aside"], "did not build and are"),
  ] {
    if number(count) > 0.0 {
      writeln!(out, "{count} of them {what} in no time or count below")?;
    }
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
    array(&shared["words"]).map(|one| number(&one["calls"])).sum::<f64>(),
    clock["word_ns"]["ns"],
    array(&shared["rules"]).map(|one| number(&one["judged"])).sum::<f64>(),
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
  for one in array(&shared["options"]) {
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

  write_searches(out, &shared["searches"])?;
  writeln!(out, "\nCALLS BY WORD OF THE ENGINE")?;
  for one in array(&shared["words"]) {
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
  write_rules(out, shared, local)
}

fn write_searches(out: &mut String, searches: &Value) -> std::fmt::Result {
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
      rules(array(&group["rules"])),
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
      .map(|one| format!("rule {} search {}", one["rule"], one["search"]))
      .collect();
    writeln!(out, "  {}", all.join(", "))?;
  }
  if !has_any {
    writeln!(out, "  none that the code makes clear")?;
  }
  Ok(())
}

fn rules<'a>(all: impl Iterator<Item = &'a Value>) -> String {
  let all: Vec<_> = all.map(ToString::to_string).collect();
  format!("{} {}", if all.len() == 1 { "rule" } else { "rules" }, all.join(", "))
}

fn write_rules(out: &mut String, shared: &Value, local: Option<&Value>) -> std::fmt::Result {
  writeln!(out, "\nEACH RULE")?;
  writeln!(
    out,
    "  {:>4} {:<7}{:>9}{:>8}{:>10}{:>9} {:>9}{:>9}{:>9}{:>9}{:>9}  found",
    "rule", "judges", "judged", "starts", "words", "ms", "search", "measure", "read", "crossing", "own"
  )?;
  for one in array(&shared["rules"]) {
    let judges = one["judges"].as_str().unwrap_or_default();
    if one["stopped"] == true {
      writeln!(out, "  {:>4} {judges:<7}  stopped", count(&one["rule"]))?;
      continue;
    }
    let part = |name: &str| milliseconds(&one["split"][name]);
    let found = if one["found"].is_null() {
      "no search".to_owned()
    } else {
      format!("{} (most {})", one["found"]["median"], one["found"]["most"])
    };
    writeln!(
      out,
      "  {:>4} {judges:<7}{:>9}{:>8}{:>10}{:>9} {:>9}{:>9}{:>9}{:>9}{:>9}  {found}",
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
    )?;
  }
  writeln!(out, "\nWHAT THE CODE OF EACH RULE SAYS")?;
  for (at, one) in array(&shared["rules"]).enumerate() {
    let names = local.map(|local| &local[at]);
    let id = names
      .and_then(|names| names["id"].as_str())
      .map_or_else(String::new, |id| format!(" {id}"));
    writeln!(
      out,
      "  rule {}{id} judges {}",
      one["rule"],
      one["judges"].as_str().unwrap_or_default()
    )?;
    for (at, search) in array(&one["searches"]).enumerate() {
      let text = |name: &str| search[name].as_str().unwrap_or_default();
      write!(
        out,
        "    search {} {} from {}, kinds {}, reach {}, {}",
        search["search"],
        text("word"),
        text("from"),
        text("kinds"),
        text("reach"),
        text("when")
      )?;
      if let Some(names) = names {
        let one = &names["searches"][at];
        let reach = one["within_m"]
          .as_f64()
          .map_or_else(|| "?".to_owned(), |within| format!("{within} m"));
        write!(out, ": {} within {reach}", one["kinds"].as_str().unwrap_or("?"))?;
      }
      writeln!(out)?;
    }
    let measures: Vec<_> = array(&one["measures"])
      .map(|one| {
        format!(
          "{} ({})",
          one["word"].as_str().unwrap_or_default(),
          one["when"].as_str().unwrap_or_default()
        )
      })
      .collect();
    for line in wrapped(&measures.join(", "), 100) {
      writeln!(out, "    measures {line}")?;
    }
    if number(&one["own_measures"]) > 0.0 {
      let named: Vec<_> = names
        .into_iter()
        .flat_map(|names| array(&names["measures"]))
        .filter_map(|one| one["name"].as_str())
        .collect();
      writeln!(
        out,
        "    and {} of the schema {}",
        one["own_measures"],
        named.join(", ")
      )?;
    }
  }
  if local.is_some() {
    writeln!(
      out,
      "\nThis form has names in it. Leave out --names for one to hand on."
    )?;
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

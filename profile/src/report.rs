//! One rule as JSON: everything that a table, a comparison and an agent need.

use std::collections::{BTreeMap, HashMap, HashSet};
use std::path::Path;
use std::time::Duration;

use serde_json::{Value, json};

use crate::growth;
use crate::lines::Lines;
use crate::measure::{Rules, Thing};
use crate::stack::{Leaf, Named, Raw, Stack, Stacks};
use crate::words::word_at;

/// So many of a list are in the report.
const LISTED: usize = 10;
/// Shares below this are the clock's as much as the rule's.
const SMALL: f64 = 0.005;

/// The functions of the author that called each other, the outermost first, and
/// what ran inside of the last one.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct Way {
  pub own: Vec<Named>,
  /// A function that the author did not write: of the language, or of the
  /// library for rules.
  pub inside: Option<String>,
  pub measure: Option<String>,
  pub word: Option<&'static str>,
}

/// Every stack in the names of the author.
pub fn ways(stacks: &Stacks, lines: &Lines) -> Vec<Way> {
  let mut known: HashMap<usize, Vec<Named>> = HashMap::new();
  let mut way = |stack: &Stack| {
    let mut found = Way {
      word: match stack.leaf {
        Leaf::Own => None,
        Leaf::Word(word) => Some(word_at(word).name),
      },
      ..Way::default()
    };
    let mut all = Vec::new();
    for raw in &stack.raw {
      match *raw {
        Raw::Code(place) => all.extend(known.entry(place).or_insert_with(|| lines.at(place)).iter().cloned()),
        // The outermost is the one that the rule calls.
        Raw::Measure(at) => found.measure = Some(stacks.named[at].name.clone()),
      }
    }
    let first = all.iter().position(|one| !one.file.is_empty()).unwrap_or(all.len());
    // The last of them that the author's function called itself.
    let inside = all[..first].iter().rev().find(|one| !one.name.is_empty());
    found.inside = inside.map(|one| one.name.clone());
    all.retain(|one| !one.file.is_empty());
    all.reverse();
    found.own = all;
    found
  };
  stacks.all.iter().map(&mut way).collect()
}

/// Everything about one rule. `source` is the folder in which its files lie,
/// and `maps` are the names of the maps.
pub fn report(rule: &Rules, ways: &[Way], source: &Path, maps: &[String]) -> Value {
  let (time, noise) = middle(&rule.runs);
  let stacks = &rule.stacks;
  let ticks = stacks.start + stacks.around + stacks.all.iter().map(|one| one.ticks).sum::<f64>();
  let to_ms = if ticks > 0.0 { time / ticks } else { 0.0 };
  let mut split = BTreeMap::from([("around", stacks.around)]);
  let mut first = split.clone();
  let mut nowhere = 0.0;
  let mut lines: HashMap<(&str, u32), Line> = HashMap::new();
  let mut functions: HashMap<(&str, &str), [f64; 2]> = HashMap::new();
  let mut inside: HashMap<&str, f64> = HashMap::new();
  let mut words: HashMap<&str, f64> = HashMap::new();
  let mut measures: HashMap<&str, f64> = HashMap::new();
  for (stack, way) in stacks.all.iter().zip(ways) {
    let part = match (&way.measure, way.word) {
      (Some(_), _) => "measurements",
      (None, Some(_)) => "words",
      (None, None) => "own",
    };
    let to = if stack.is_first { &mut first } else { &mut split };
    *to.entry(part).or_default() += stack.ticks;
    if let Some(name) = &way.measure {
      *measures.entry(name).or_default() += stack.ticks;
    } else if let Some(word) = way.word {
      *words.entry(word).or_default() += stack.ticks;
    }
    if way.own.is_empty() {
      nowhere += stack.ticks;
    }
    let mut seen = HashSet::new();
    for one in &way.own {
      if seen.insert((one.file.as_str(), one.line)) {
        lines.entry((&one.file, one.line)).or_default().add(stack, way);
      }
    }
    let mut seen = HashSet::new();
    for one in &way.own {
      if seen.insert((&one.file, &one.name)) {
        functions.entry((&one.file, &one.name)).or_default()[0] += stack.ticks;
      }
    }
    if way.measure.is_none() && way.word.is_none() {
      if let Some(one) = way.own.last() {
        functions.entry((&one.file, &one.name)).or_default()[1] += stack.ticks;
      }
      if let Some(name) = &way.inside {
        *inside.entry(name).or_default() += stack.ticks;
      }
    }
  }
  // The clock hits a start too rarely to say how long it takes, and the times
  // of the things do. The rest is as in the judgements after the first one, if
  // there are any.
  let start = ms(rule.start).min(time);
  let later: f64 = split.values().sum();
  let (parts, all) = if later > 0.05 * ticks {
    (split, later)
  } else {
    (first, ticks - stacks.start)
  };
  let mut split: BTreeMap<_, _> = parts
    .iter()
    .map(|(name, part)| (*name, part / all.max(1e-9) * (time - start)))
    .collect();
  split.insert("start", start);

  let mut texts = Texts::new(source);
  let mut lines: Vec<_> = lines.into_iter().collect();
  lines.sort_by(|one, other| other.1.ticks.total_cmp(&one.1.ticks).then(one.0.cmp(&other.0)));
  let lines = lines.iter().filter(|one| one.1.ticks >= SMALL * ticks).take(3 * LISTED);
  let lines: Vec<_> = lines
    .map(|((file, line), one)| {
      json!({
        "file": file, "line": line, "text": texts.line(file, *line), "ms": round(one.ticks * to_ms),
        "share": share(one.ticks, ticks), "in_first": share(one.first, one.ticks), "asks": one.asks.iter().map(|(name, count)| (name.clone(), json!(share(*count, ticks))))
          .collect::<serde_json::Map<_, _>>(),
      })
    })
    .collect();
  let mut functions: Vec<_> = functions.into_iter().collect();
  functions.sort_by(|one, other| other.1[0].total_cmp(&one.1[0]).then(one.0.cmp(&other.0)));
  let functions = functions.iter().take(3 * LISTED).map(|((file, name), [with, own])| {
    json!({
      "name": name, "file": file, "share": share(*with, ticks), "own_share": share(*own, ticks),
      "ms": round(with * to_ms), "own_ms": round(own * to_ms),
    })
  });

  let count = |of: fn(&Thing) -> &[u32], word: usize| -> u64 {
    let all = rule.each.iter();
    all.map(|one| u64::from(of(one).get(word).copied().unwrap_or(0))).sum()
  };
  let judged = rule.judged.max(1) as f64;
  let asked = (0..crate::words::COUNT).filter_map(|at| {
    let about = word_at(at);
    let calls = count(|one| &one.asked.words, at);
    (calls > 0).then(|| {
      let part = words.get(about.name).copied().unwrap_or(0.0);
      json!({
        "word": about.name, "about": about.about, "reads_all": about.reads_all, "calls": calls, "each": round(calls as f64 / judged),
        "again": count(|one| &one.asked.again, at), "ms": round(part * to_ms), "share": share(part, ticks),
      })
    })
  });
  let mut asked: Vec<_> = asked.collect();
  asked.sort_by_key(|one| std::cmp::Reverse((one["share"].as_f64().unwrap_or(0.0) * 1e4) as u64));
  let costs = rule.costs.iter().filter(|one| one.calls > 0).map(|one| {
    let part = measures.get(one.name.as_str()).copied().unwrap_or(0.0);
    json!({
      "name": one.name, "calls": one.calls, "each": round(one.calls as f64 / judged), "words": one.words,
      "share": share(part, ticks), "ms": round(part * to_ms),
    })
  });
  let mut inside: Vec<_> = inside.into_iter().filter(|one| one.1 >= 0.02 * ticks).collect();
  inside.sort_by(|one, other| other.1.total_cmp(&one.1));

  let mut again: Vec<_> = rule.again.iter().collect();
  again.sort_by_key(|one| std::cmp::Reverse(one.0.times));
  let again = again.iter().take(LISTED).map(|(one, ids, of)| {
    let from = ways.get(one.stack).and_then(|way| way.own.last());
    let from =
      from.map(|from| json!({ "file": from.file, "line": from.line, "text": texts.line(&from.file, from.line) }));
    json!({ "ids": ids, "word": word_at(one.word).name, "of": of, "times": one.times, "from": from })
  });
  let again: Vec<_> = again.collect();

  let facts = &rule.facts;
  json!({
    "id": facts["rule"]["id"], "version": facts["rule"]["version"], "kind": facts["rule"]["kind"],
    "files": facts["files"], "has_lines": rule.lines.are_there() || stacks.named.iter().any(|one| one.line > 0),
    "ms": round(time), "noise": round(noise), "runs_ms": rule.runs.iter().map(|one| round(ms(*one))).collect::<Vec<_>>(),
    "ready_ms": round(ms(rule.ready)), "steps": rule.steps, "cost": rule.counted.each(),
    "things": rule.things, "judged": rule.judged, "nothing": rule.nothing, "no_verdict": rule.no_verdict,
    "findings": rule.findings,
    "split_ms": split.iter().map(|(name, ms)| ((*name).to_owned(), json!(round(*ms)))).collect::<serde_json::Map<_, _>>(),
    "in_no_line": share(nowhere, ticks), "lines": lines, "functions": functions.collect::<Vec<_>>(),
    "language": inside.iter().take(5).map(|(name, part)| json!({ "name": name, "share": share(*part, ticks) })).collect::<Vec<_>>(),
    "words": asked, "measurements": costs.collect::<Vec<_>>(), "again": again, "across": across(stacks, ways, ticks, to_ms),
    "repeats_lower_bound": stacks.repeats_lower_bound, "repeat_limit": crate::look::QUESTION_LIMIT,
    "each": each(&rule.each, maps),
  })
}

#[derive(Default)]
struct Line {
  ticks: f64,
  /// Of these, in the first judgement of a map.
  first: f64,
  /// What of it words and measurements take.
  asks: BTreeMap<String, f64>,
}

impl Line {
  fn add(&mut self, stack: &Stack, way: &Way) {
    let ticks = stack.ticks;
    self.ticks += ticks;
    self.first += if stack.is_first { ticks } else { 0.0 };
    if let Some(name) = way.measure.as_deref().or(way.word) {
      *self.asks.entry(name.to_owned()).or_default() += ticks;
    }
  }
}

/// How the cost is spread over the things, and which ones are the worst.
fn each(all: &[Thing], maps: &[String]) -> Value {
  let mut sorted: Vec<_> = all.iter().collect();
  sorted.sort_by_key(|one| std::cmp::Reverse(one.time));
  let total: f64 = sorted.iter().map(|one| one.time.as_secs_f64()).sum();
  let us = |time: Duration| round(time.as_secs_f64() * 1e6);
  let at = |part: f64| sorted.get(((sorted.len() as f64 * part) as usize).min(sorted.len().saturating_sub(1)));
  let time_at = |part: f64| at(part).map_or(0.0, |one| us(one.time));
  let part_of = |some: &[&Thing]| share(some.iter().map(|one| one.time.as_secs_f64()).sum(), total);
  let nothing: Vec<_> = sorted.iter().filter(|one| one.is_nothing).copied().collect();
  let asks: u64 = nothing
    .iter()
    .flat_map(|one| &one.asked.words)
    .map(|&count| u64::from(count))
    .sum();
  let mut sizes: Vec<_> = all.iter().map(|one| one.size).collect();
  let mut read: Vec<_> = all.iter().map(|one| one.asked.positions).collect();
  sizes.sort_unstable();
  read.sort_unstable();
  let half = |all: &[u64]| all.get(all.len() / 2).copied().unwrap_or(0);
  let worst = sorted.iter().take(LISTED).map(|one| {
    json!({
      "ids": one.ids, "at": one.at, "map": maps.get(one.map), "us": us(one.time), "share": part_of(&[one]),
      "positions": one.size, "things_read": one.asked.things, "positions_read": one.asked.positions,
      "gone_through": one.asked.gone_through, "calls": one.asked.words.iter().sum::<u32>(),
    })
  });
  json!({
    "count": all.len(),
    "us": { "half": time_at(0.5), "tenth": time_at(0.1), "hundredth": time_at(0.01), "worst": time_at(0.0) },
    "share_of_worst_hundredth": part_of(&sorted[..sorted.len().div_ceil(100)]),
    "share_of_nothing": part_of(&nothing), "nothing_asks": round(asks as f64 / nothing.len().max(1) as f64),
    "half_has": { "positions": half(&sizes), "positions_read": half(&read) },
    "growth": growth::growth(all), "worst": worst.collect::<Vec<_>>(),
  })
}

/// Lines of the files of a rule.
struct Texts<'a> {
  source: &'a Path,
  files: HashMap<String, Vec<String>>,
}

impl<'a> Texts<'a> {
  fn new(source: &'a Path) -> Self {
    let files = HashMap::new();
    Self { source, files }
  }

  /// Empty if it is not there.
  fn line(&mut self, file: &str, line: u32) -> String {
    let lines = self.files.entry(file.to_owned()).or_insert_with(|| {
      // The names begin in that folder, or where the module was built.
      let text = std::fs::read_to_string(self.source.join(file)).or_else(|_| std::fs::read_to_string(file));
      let text = text.unwrap_or_default();
      text.lines().map(|line| line.trim().to_owned()).collect()
    });
    (line as usize)
      .checked_sub(1)
      .and_then(|at| lines.get(at))
      .cloned()
      .unwrap_or_default()
  }
}

pub fn ms(time: Duration) -> f64 {
  time.as_secs_f64() * 1e3
}

/// The middle one of the runs in milliseconds, and how far apart they lie, as a
/// part of it. The one that is furthest off does not count.
pub fn middle(runs: &[Duration]) -> (f64, f64) {
  let mut all: Vec<_> = runs.iter().map(|one| ms(*one)).collect();
  all.sort_by(f64::total_cmp);
  let Some(&half) = all.get(all.len() / 2) else {
    return (0.0, 0.0);
  };
  if all.len() > 2 {
    let (first, last) = (all[0], all[all.len() - 1]);
    all.remove(if last - half > half - first { all.len() - 1 } else { 0 });
  }
  (half, (all[all.len() - 1] - all[0]) / half.max(1e-9))
}

/// To four digits: more would be the clock's.
pub fn round(value: f64) -> f64 {
  if value == 0.0 || !value.is_finite() {
    return 0.0;
  }
  let scale = 10_f64.powi(3 - value.abs().log10().floor() as i32);
  (value * scale).round() / scale
}

fn share(part: f64, of: f64) -> f64 {
  if of > 0.0 { (part / of * 1e4).round() / 1e4 } else { 0.0 }
}

// Split each word's sampled cost by the relative time inside actual
// calls. A hit can be far cheaper than a miss. Stack capture, interning
// and the clock of the count pass never enter the baseline.
fn across(stacks: &Stacks, ways: &[Way], ticks: f64, to_ms: f64) -> Vec<Value> {
  use crate::look::across::Count;
  let mut all = Vec::new();
  for word in 0..crate::words::COUNT {
    let mut lines = BTreeMap::new();
    for (&(which, site), count) in &stacks.across {
      if which == word {
        let line = ways[site].own.last().map(|at| (&at.file, at.line));
        let one = lines.entry(line).or_insert_with(Count::default);
        one.calls += count.calls;
        one.untracked += count.untracked;
        one.repeats += count.repeats;
        one.repeated += count.repeated;
      }
    }
    let repeats = lines.values().map(|one| one.repeats).sum::<u64>();
    let untracked = lines.values().map(|one| one.untracked).sum::<u64>();
    if repeats == 0 && untracked == 0 {
      continue;
    }
    let calls = lines.values().map(|one| one.calls).sum::<u64>();
    let elapsed = stacks.word_time[&word];
    let sampled = stacks
      .all
      .iter()
      .filter(|stack| stack.leaf == Leaf::Word(word))
      .map(|s| s.ticks)
      .sum::<f64>();
    let scale = sampled / elapsed.as_secs_f64().max(1e-9);
    let cost = lines.values().map(|one| one.repeated).sum::<Duration>().as_secs_f64() * scale;
    let lines = lines
      .into_iter()
      .map(|(site, one)| {
        let (file, line) = site.unzip();
        json!({
          "file": file, "line": line, "calls": one.calls, "repeats": one.repeats, "untracked": one.untracked,
          "ms": round(one.repeated.as_secs_f64() * scale * to_ms),
        })
      })
      .collect::<Vec<_>>();
    all.push(json!({
      "word": word_at(word).name, "calls": calls, "repeats": repeats, "untracked": untracked,
      "ms": round(cost * to_ms), "share": share(cost, ticks), "lines": lines,
    }));
  }
  all.sort_by(|a, b| {
    b["share"]
      .as_f64()
      .partial_cmp(&a["share"].as_f64())
      .unwrap_or(std::cmp::Ordering::Equal)
  });
  all
}

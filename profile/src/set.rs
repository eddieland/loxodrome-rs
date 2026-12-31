//! Measures a whole set of rules on one map: what they ask, what they ask
//! twice, where the time goes, and what each way to run them together could
//! save at most. An experiment. The report can change or go.
//!
//! Three kinds of runs keep each other honest. Clean ones have no counters and
//! give every total. One run counts. A few more have a clock around each word
//! and only split the totals. See [the study](https://github.com/eddieland/loxodrome-rs/blob/main/docs/study-set-statistics.md).

mod anonymous;
mod bounds;
mod clock;
mod count;
mod groups;
mod repeats;
mod shown;
mod trace;

use std::hint::black_box;
use std::time::Instant;

use loxodrome_engine::map::Map;
use loxodrome_engine::session::{self, WORDS, with};
use loxodrome_host::{Budgets, Host, Measures, Rule, open_map, report_open};
use serde_json::Value;

pub use self::anonymous::anonymous;
use self::bounds::{Split, Time, Unsure};
use self::clock::{Costs, Idle};
use self::count::{Counts, Times};
use self::groups::{Search, When};
use self::repeats::{MOST, Repeats, Spread};
pub use self::shown::text;
use crate::report::ms;

/// A rule as a file and, for one that has it, the TOML that lies beside.
pub struct Given {
  /// The module.
  pub bytes: Vec<u8>,
  /// Settings that hold in place of those in the module, or nothing.
  pub settings: String,
}

/// What to do besides the usual.
pub struct Options {
  /// Clean runs of each rule and of the set.
  pub runs: usize,
  /// The file of the map, for the report.
  pub map: String,
  /// Files of rules that did not build and are missing here.
  pub set_aside: Vec<String>,
}

impl Default for Options {
  fn default() -> Self {
    Self {
      runs: 9,
      map: String::new(),
      set_aside: Vec::new(),
    }
  }
}

/// A clean run repeats a quick rule until it took so many milliseconds.
const LEAST_MS: f64 = 4.0;
const MOST_REPEATS: f64 = 500.0;

/// What a word of the engine is for.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Work {
  Search,
  Measure,
  /// Rows, links, texts and drawn positions of the map.
  Read,
  /// Lists, names, reasons and answers that are handed over.
  Hand,
}

impl Work {
  const fn name(self) -> &'static str {
    match self {
      Self::Search => "search",
      Self::Measure => "measure",
      Self::Read => "read",
      Self::Hand => "hand",
    }
  }
}

/// None for a word that is newer than this list. A test finds it.
fn work_of(word: &str) -> Option<Work> {
  Some(match word {
    _ if trace::is_search(word) => Work::Search,
    "list_new" | "list_add" | "list_count" | "list_at" | "unknown" | "why" | "name" | "search_bound" | "rule_bound"
    | "rule_also" | "emit_begin" | "emit_gap" | "emit" | "emit_show" => Work::Hand,
    "knows_height" | "written" | "precedes" | "kind" | "rule_input" | "number_of" | "drawing_state" | "geometry_of"
    | "geometry_vertex" | "vertex_height" | "text_of" | "text_ends_with" | "text_starts_with" | "text_contains"
    | "links_to" | "incoming" | "link_count" | "link_at" | "position_count" | "place_on" | "place_thing" => Work::Read,
    "natural_log" | "geometry_length" | "geometry_size" | "geometry_holds" | "geometry_height"
    | "distance_to_thing" | "thing_distance" | "border_distance" | "place_distance" | "area_holds" | "area_size"
    | "line_length" | "nearest_pin" | "line_nearest" | "place_along" | "length_before" | "direction_deg"
    | "line_direction_deg" | "vertex_turn_deg" | "turn_deg" | "left_of" | "border_nearest" | "crossings"
    | "own_crossings" | "along_open" | "along_slice" | "along_read" | "along_stat" | "along_walk" | "along_budget"
    | "along_steps" | "reading_length" | "reading_place" | "line_new" | "line_extend" | "line_add"
    | "line_has_extent" => Work::Measure,
    _ => return None,
  })
}

/// What the code of one rule says without running.
struct Code {
  /// The source, as its author's build names it.
  file: String,
  /// The kind that it judges, and the link if it judges links.
  kind: String,
  link: Option<String>,
  /// Fields that it can read, as kind and name.
  fields: Vec<String>,
  /// False if the code works out which field it reads.
  has_all_fields: bool,
  /// Things, links or pairs.
  judges: &'static str,
  searches: Vec<Search>,
  /// Words that measure, with the number of places in the code and how sure
  /// it is that a judgement comes to one.
  measures: Vec<(&'static str, usize, When)>,
  /// Of the schema: the name, and the same two.
  own_measures: Vec<(String, usize, When)>,
}

/// One rule of the set, by its place in it.
struct One {
  id: String,
  code: Code,
  /// Did not come to an end. Then nothing else here is of use.
  has_stopped: bool,
  counts: Counts,
  /// Calls of the measurements of the schema.
  own_calls: u64,
  found: Option<Spread>,
  clean: Time,
  split: Split,
}

/// Rules that ask the same, and what all but one search of each kind took.
struct Shared {
  rules: Vec<u16>,
  served: u64,
  time: Time,
}

/// Something that somebody could change about how a set runs.
struct Change {
  name: &'static str,
  /// How its ceiling is reached.
  why: &'static str,
  /// Others with a part of the same time in them.
  overlaps: &'static [&'static str],
}

/// In the order of the ceilings in [`Report`].
const CHANGES: [Change; 4] = [
  Change {
    name: "remove crossings",
    why: "All calls between rules and engine, times what one empty call takes here. One module for many rules saves only a part of them: it still asks the engine.",
    overlaps: &["batch work"],
  },
  Change {
    name: "share searches",
    why: "Time inside the engine for each search that another one on this map could have served, from the same origin for the same kinds and at least as far. One search of each kind stays. Keeping, cutting and finding an answer are free here, and the call for it stays.",
    overlaps: &[],
  },
  Change {
    name: "batch work",
    why: "For each rule all time that is neither search, measurement, reading, start nor report: its own code, crossings, lists that change hands and the step from one thing to the next. It cannot all go. The rule still has to decide, and that step also compares with the limit.",
    overlaps: &["remove crossings"],
  },
  Change {
    name: "start fewer modules",
    why: "What all starts take on an empty map, less the quickest one. One more start after each gap that broke off a judgement counts too.",
    overlaps: &[],
  },
];

/// The measured set, with all names. [`anonymous`] takes them out of its JSON.
pub struct Report {
  rules: Vec<One>,
  things: usize,
  options: Options,
  /// Compiling all modules once.
  ready_ms: f64,
  costs: Costs,
  whole: Time,
  /// How far three in four runs of the set lie from the usual one at most, or
  /// by how much the parts exceed it if that is more. As a share.
  noise: f64,
  /// The checks that the schema makes on every row.
  checks: Time,
  joining: Time,
  split: Split,
  words: Vec<(u64, f64)>,
  /// Groups of searches in the code, by their place in all of them.
  in_code: Vec<Vec<(usize, usize)>>,
  repeats: Repeats,
  shared: Vec<Shared>,
  /// What each of [`CHANGES`] could make unnecessary at most.
  ceilings: [Result<f64, Unsure>; 4],
}

/// Measure the rules on a map that is given as text.
///
/// # Errors
/// A module or the map does not fit the schema, or a rule answered otherwise
/// while it was watched.
pub fn look(
  schema: &str,
  rules: &[Given],
  measures: &[Vec<u8>],
  rows: &str,
  budgets: &Budgets,
  mut options: Options,
) -> Result<Report, String> {
  let codes = rules
    .iter()
    .enumerate()
    .map(|(at, rule)| code(at, schema, &rule.bytes, measures))
    .collect::<Result<Vec<_>, _>>()?;
  let hosts = [Host::new()?, count::host()?];
  let begun = Instant::now();
  let mut plain = open(&hosts[0], schema, rules, measures, budgets)?;
  let ready_ms = ms(begun.elapsed());
  let mut watched = open(&hosts[1], schema, rules, measures, budgets)?;
  let idle = Idle::new(&hosts[0], &hosts[1])?;

  // Every rule starts there as it does on any map, and has nothing to judge.
  options.runs = options.runs.max(3);
  let nothing = open_map(schema, r#"{"crs":"OGC:CRS84"}"#)?;
  let map = open_map(schema, rows)?;
  let made = Runs {
    nothing,
    map,
    idle,
    runs: options.runs,
  }
  .all(&mut plain, &mut watched, codes);
  session::drop_map(map);
  session::drop_map(nothing);
  let mut report = made?;
  report.ready_ms = ready_ms;
  report.options = options;
  Ok(report)
}

fn open(
  host: &Host,
  schema: &str,
  rules: &[Given],
  measures: &[Vec<u8>],
  budgets: &Budgets,
) -> Result<Vec<Rule>, String> {
  let measures = measures
    .iter()
    .map(|bytes| Measures::new(host, schema, bytes))
    .collect::<Result<Vec<_>, _>>()?;
  let one = |given: &Given| {
    let mut rule = Rule::new(host, schema, &given.bytes, &measures)?;
    rule.allow(budgets.get(rule.id()).map_or(1, |budget| budget.times));
    if !given.settings.is_empty() {
      rule.lay(schema, &given.settings, "")?;
    }
    Ok(rule)
  };
  rules.iter().map(one).collect()
}

/// Join what `lox find` reads from a module with the operands of its searches.
fn code(rule: usize, schema: &str, bytes: &[u8], measures: &[Vec<u8>]) -> Result<Code, String> {
  let facts: Value =
    serde_json::from_str(&crate::expectations::read(schema, bytes, measures)?).map_err(|error| error.to_string())?;
  let looks = trace::trace(bytes).map_err(|error| error.to_string())?;
  let said = &facts["rule"];
  let (mut searches, mut has_pairs) = (Vec::new(), false);
  let mut counted: Vec<(String, bool, usize, When)> = Vec::new();
  let mut seen = std::collections::BTreeMap::new();
  for site in facts["sites"].as_array().into_iter().flatten() {
    let when = When::read(site["when"].as_str().unwrap_or_default());
    let word = site["word"]
      .as_str()
      .and_then(|name| WORDS.iter().find(|word| **word == name));
    let own = site["measure"].as_str();
    if let Some(&word) = word.filter(|word| trace::is_search(word)) {
      has_pairs |= word == "near_pair";
      // An offset of another module says nothing about this one.
      let offset = site["offset"].as_u64().filter(|_| site["via"] == "judge");
      let operands = offset
        .and_then(|offset| looks.get(&offset))
        .copied()
        .unwrap_or_default();
      let kinds = site["target"]
        .as_u64()
        .and_then(|at| facts["kinds"][at as usize].as_str());
      let search = Search {
        rule,
        word,
        subject: said["kind"].as_str().unwrap_or_default().to_owned(),
        link: said["link"].as_str().map(str::to_owned),
        from: operands.from,
        kinds: kinds.map(str::to_owned),
        within: operands.within,
        when,
      };
      // Code that is called from two places comes up twice.
      match offset.and_then(|offset| seen.insert(offset, searches.len())) {
        Some(before) => {
          let one: &mut Search = &mut searches[before];
          one.when = one.when.min(when);
          seen.insert(offset.unwrap_or_default(), before);
        }
        None => searches.push(search),
      }
    } else if let Some(name) = own.or_else(|| word.copied().filter(|word| work_of(word) == Some(Work::Measure))) {
      match counted.iter_mut().find(|one| one.0 == name && one.1 == own.is_some()) {
        Some(one) => (one.2, one.3) = (one.2 + 1, one.3.min(when)),
        None => counted.push((name.to_owned(), own.is_some(), 1, when)),
      }
    }
  }
  counted.sort_by(|one, other| one.0.cmp(&other.0));
  let judges = match &said["link"] {
    _ if has_pairs => "pairs",
    Value::Null => "things",
    _ => "links",
  };
  let word = |name: &str| WORDS.iter().find(|word| **word == name).copied().unwrap_or_default();
  let (fields, has_all_fields) = fields(&facts, schema)?;
  Ok(Code {
    file: facts["files"][0].as_str().unwrap_or_default().to_owned(),
    kind: said["kind"].as_str().unwrap_or_default().to_owned(),
    link: said["link"].as_str().map(str::to_owned),
    fields,
    has_all_fields,
    judges,
    searches,
    measures: counted
      .iter()
      .filter(|one| !one.1)
      .map(|one| (word(&one.0), one.2, one.3))
      .collect(),
    own_measures: counted
      .into_iter()
      .filter(|one| one.1)
      .map(|one| (one.0, one.2, one.3))
      .collect(),
  })
}

/// The fields that a module names, or by their number in the layout. False if
/// it works out others.
fn fields(facts: &Value, schema: &str) -> Result<(Vec<String>, bool), String> {
  let layout: Value = serde_json::from_str(schema).map_err(|error| error.to_string())?;
  let all = |value: &Value| value.as_array().cloned().unwrap_or_default();
  let name = |kind: &Value, field: &Value| Some(format!("{}.{}", kind.as_str()?, field.as_str()?));
  let slots = all(&facts["slots"]);
  let mut out: Vec<_> = all(&facts["properties"])
    .iter()
    .filter_map(|one| name(&one[0], &one[1]))
    .collect();
  for kind in all(&layout["kinds"]) {
    let read = all(&kind["properties"])
      .into_iter()
      .filter(|field| slots.contains(&field["number"]));
    out.extend(read.filter_map(|field| name(&kind["name"], &field["name"])));
  }
  out.sort();
  out.dedup();
  Ok((out, all(&facts["uncertain"]).is_empty()))
}

/// All the runs on two open maps.
struct Runs {
  nothing: i32,
  map: i32,
  idle: Idle,
  runs: usize,
}

/// What a rule says when nobody looks on.
struct Answer {
  /// With the keys of what passed.
  passes: Value,
  said: Value,
  /// How often a clean run judges.
  repeats: usize,
}

fn same(rule: &Rule, said: &Value, expected: &Value) -> Result<(), String> {
  if said == expected {
    return Ok(());
  }
  Err(format!(
    "{} gave another answer while it was watched. Please report this",
    rule.id()
  ))
}

/// Clean times of one rule, in milliseconds.
#[derive(Default)]
struct Clean {
  whole: Vec<f64>,
  start: Vec<f64>,
}

impl Runs {
  fn all(mut self, plain: &mut Vec<Rule>, watched: &mut [Rule], codes: Vec<Code>) -> Result<Report, String> {
    session::select(self.map);
    let things = with(|session| {
      session.map().map_or(0, |map: &Map| {
        (0..map.schema.kinds.len())
          .map(|kind| map.things(kind as u8).count())
          .sum()
      })
    });

    // The first run finds the code cold, says how often to repeat, and which
    // rules do not come to an end.
    let mut answers = Vec::new();
    for rule in plain.iter_mut() {
      let passes = rule.all_recording(true);
      let begun = Instant::now();
      let said = passes.is_ok().then(|| rule.all());
      let took = ms(begun.elapsed());
      answers.push(match (passes, said) {
        (Ok(passes), Some(Ok(said))) => Some(Answer {
          passes,
          said,
          repeats: repeats_for(took),
        }),
        _ => None,
      });
    }

    // Count, and see that looking on changes no answer.
    let (mut ones, mut searches) = (Vec::new(), Vec::new());
    let mut left_out = 0;
    for ((rule, code), expected) in watched.iter_mut().zip(codes).zip(&answers) {
      let (mut counts, mut asked) = (Counts::default(), Vec::new());
      // One that stopped would only do so again, and that can take a minute.
      if let Some(expected) = expected {
        rule.count();
        let room = MOST - searches.iter().map(Vec::len).sum::<usize>();
        let (said, seen) = count::counts(room, || rule.all_recording(true));
        same(rule, &said?, &expected.passes)?;
        counts = seen;
        asked = std::mem::take(&mut counts.searches);
        left_out += counts.left_out;
      }
      ones.push(One {
        id: rule.id().to_owned(),
        code,
        has_stopped: expected.is_none(),
        own_calls: rule.costs().iter().map(|one| one.calls).sum(),
        found: repeats::spread(asked.iter().filter(|one| one.key.is_some()).map(|one| one.found)),
        counts,
        clean: Time::default(),
        split: Split::default(),
      });
      searches.push(asked);
    }
    let compared = Repeats::new(&searches);
    drop(searches);

    // One that stops takes as long as it may, and would hide all others.
    let mut order = Vec::new();
    for at in (0..answers.len()).rev() {
      match &answers[at] {
        Some(answer) => order.insert(0, (at, answer.repeats)),
        None => drop(plain.remove(at)),
      }
    }
    // They take turns, so that a slow minute of this computer hits all alike.
    let new = || (Whole::new(ones.len()), Clocked::new(ones.len()));
    let (mut clean, mut clocked) = new();
    for round in 0..=self.runs {
      self.idle.round()?;
      self.clean(plain, &order, round, &mut clean)?;
      Self::clocked(watched, &answers, &ones, &compared, &mut clocked)?;
      if round == 0 {
        // That was to warm up.
        (clean, clocked) = new();
        self.idle.forget();
      }
    }
    Ok(self.report(things, ones, clean, clocked, compared, left_out))
  }

  /// Judge everything without anybody looking on. Each round goes the other
  /// way through the rules, so that none always follows the same one.
  fn clean(&self, plain: &mut [Rule], order: &[(usize, usize)], round: usize, whole: &mut Whole) -> Result<(), String> {
    let mut sum = 0.0;
    let mut places: Vec<_> = (0..order.len()).collect();
    if round % 2 == 1 {
      places.reverse();
    }
    for place in places {
      let ((at, repeats), rule) = (order[place], &mut plain[place]);
      session::select(self.nothing);
      whole.rules[at].start.push(timed(20, || rule.all())?);
      session::select(self.map);
      let took = timed(repeats, || rule.all())?;
      whole.rules[at].whole.push(took);
      sum += took;
    }
    let of_all = repeats_for(sum);
    let took = timed(of_all, || report_open(plain, ""))?;
    let checks = timed(of_all, || session::validation(""))?;
    whole.set.push(took);
    whole.checks.push(checks);
    whole.joining.push(took - sum - checks);
    Ok(())
  }

  /// Judge once with a clock around each word.
  fn clocked(
    watched: &mut [Rule],
    answers: &[Option<Answer>],
    ones: &[One],
    repeats: &Repeats,
    out: &mut Clocked,
  ) -> Result<(), String> {
    let mut took = Vec::new();
    for (at, (rule, one)) in watched.iter_mut().zip(ones).enumerate() {
      let mut searches = Vec::new();
      if let Some(expected) = &answers[at] {
        let words = one.counts.words.iter().zip(WORDS);
        let asked: u64 = words
          .filter(|(_, word)| trace::is_search(word))
          .map(|(count, _)| count)
          .sum();
        let (said, mut times) = count::times(asked.min(MOST as u64) as usize, || rule.all());
        same(rule, &said?, &expected.said)?;
        searches = std::mem::take(&mut times.searches);
        out.passes[at].push(times);
      }
      took.push(searches);
    }
    let (all, groups) = repeats.saved(&took);
    out.served.push(all as f64 / 1e6);
    for (rules, (served, ns)) in groups {
      let group = out.groups.entry(rules).or_insert((served, Vec::new()));
      group.1.push(ns as f64 / 1e6);
    }
    Ok(())
  }

  fn report(
    &self,
    things: usize,
    mut ones: Vec<One>,
    clean: Whole,
    clocked: Clocked,
    repeats: Repeats,
    left_out: u64,
  ) -> Report {
    let costs = self.idle.costs();
    let mut words = vec![(0, 0.0); WORDS.len()];
    let mut starts = Vec::new();
    for ((one, clean), passes) in ones.iter_mut().zip(clean.rules).zip(&clocked.passes) {
      if one.has_stopped {
        continue;
      }
      one.clean = Time::of(clean.whole);
      let start = Time::of(clean.start);
      starts.push((start, one.counts.starts));
      one.split = split(costs, one, start, passes, &mut words).with_own(one.clean);
    }
    let sum = |of: fn(&One) -> Time| Time::sum(ones.iter().map(of));
    let split = ones.iter().fold(Split::default(), |all, one| all.plus(&one.split));
    let whole = Time::of(clean.set.clone());
    let noise = uneven(clean.set, whole.ms, split.own.ms);
    let words_asked: u64 = ones
      .iter()
      .filter(|one| !one.has_stopped)
      .map(|one| one.counts.words.iter().sum::<u64>())
      .sum();
    let judged: u64 = ones
      .iter()
      .filter(|one| !one.has_stopped)
      .map(|one| one.counts.judged)
      .sum();

    let searches: Vec<_> = ones.iter().flat_map(|one| one.code.searches.iter().cloned()).collect();
    let places: Vec<_> = ones
      .iter()
      .enumerate()
      .flat_map(|(rule, one)| (0..one.code.searches.len()).map(move |at| (rule, at)))
      .collect();
    let in_code = groups::groups(&searches)
      .into_iter()
      .map(|group| group.into_iter().map(|at| places[at]).collect())
      .collect();

    let mut shared: Vec<_> = clocked
      .groups
      .into_iter()
      .map(|(rules, (served, runs))| Shared {
        rules,
        served,
        time: Time::of(runs).minus(costs.clock.times(served as f64)),
      })
      .collect();
    shared.sort_by(|one, other| other.time.ms.total_cmp(&one.time.ms));

    let (start, start_count) = bounds::fewer_starts(&starts);
    let share = if left_out > 0 {
      Err(Unsure::Full)
    } else {
      let time = Time::of(clocked.served).minus(costs.clock.times(repeats.served() as f64));
      bounds::ceiling(time, repeats.served(), noise)
    };
    // Each rule has its own part that it could save, or none.
    let batch = sum(|one| one.split.batched());
    let ceilings = [
      bounds::ceiling(split.crossing, words_asked + judged, noise),
      share,
      bounds::ceiling(batch, judged, noise),
      bounds::ceiling(start, start_count, noise),
    ];
    Report {
      things,
      options: Options::default(),
      ready_ms: 0.0,
      costs,
      whole,
      noise,
      checks: Time::of(clean.checks),
      joining: Time::of(clean.joining),
      split,
      words,
      in_code,
      repeats,
      shared,
      ceilings,
      rules: ones,
    }
  }
}

/// All but the rule's own part, which is what they leave of the clean time.
fn split(costs: Costs, one: &One, start: Time, passes: &[Times], words: &mut [(u64, f64)]) -> Split {
  let clock = costs.clock;
  let mut split = Split {
    start: start.times(one.counts.starts as f64),
    ..Split::default()
  };
  let work = |wanted: Work| {
    let is_wanted = |at: &usize| work_of(WORDS[*at]) == Some(wanted);
    let calls: u64 = (0..WORDS.len()).filter(is_wanted).map(|at| one.counts.words[at]).sum();
    let runs = passes.iter().map(|pass| {
      (0..WORDS.len())
        .filter(is_wanted)
        .map(|at| pass.words[at] as f64 / 1e6)
        .sum()
    });
    Time::of(runs.collect()).minus(clock.times(calls as f64))
  };
  split.search = work(Work::Search);
  split.measure = work(Work::Measure);
  split.read = work(Work::Read);
  split.hand = work(Work::Hand);
  for (at, (calls, took)) in words.iter_mut().enumerate() {
    *calls += one.counts.words[at];
    let time = Time::of(passes.iter().map(|pass| pass.words[at] as f64 / 1e6).collect());
    *took += time.minus(clock.times(one.counts.words[at] as f64)).ms;
  }
  let asked: u64 = one.counts.words.iter().sum();
  // A measurement of the schema is another module, so calling it crosses too.
  let entered = one.counts.judged + one.own_calls;
  split.crossing = costs.word.times(asked as f64).plus(costs.entry.times(entered as f64));
  let arounds = passes.first().map_or(0, |pass| pass.arounds);
  split.around =
    Time::of(passes.iter().map(|pass| pass.around as f64 / 1e6).collect()).minus(clock.times(arounds as f64));
  split.report = Time::of(
    passes
      .iter()
      .map(|pass| (pass.before + pass.after) as f64 / 1e6)
      .collect(),
  );
  split
}

struct Whole {
  rules: Vec<Clean>,
  set: Vec<f64>,
  checks: Vec<f64>,
  joining: Vec<f64>,
}

struct Clocked {
  /// For each rule each pass.
  passes: Vec<Vec<Times>>,
  /// Of all searches that need not have been, in each pass.
  served: Vec<f64>,
  groups: std::collections::BTreeMap<Vec<u16>, (u64, Vec<f64>)>,
}

impl Whole {
  fn new(rules: usize) -> Self {
    Self {
      rules: (0..rules).map(|_| Clean::default()).collect(),
      set: Vec::new(),
      checks: Vec::new(),
      joining: Vec::new(),
    }
  }
}

impl Clocked {
  fn new(rules: usize) -> Self {
    Self {
      passes: (0..rules).map(|_| Vec::new()).collect(),
      served: Vec::new(),
      groups: std::collections::BTreeMap::new(),
    }
  }
}

fn repeats_for(ms: f64) -> usize {
  (LEAST_MS / ms.max(1e-3)).clamp(1.0, MOST_REPEATS).ceil() as usize
}

/// Milliseconds of one run.
fn timed<T>(repeats: usize, mut run: impl FnMut() -> Result<T, String>) -> Result<f64, String> {
  let mut all = 0.0;
  for _ in 0..repeats {
    let begun = Instant::now();
    let given = black_box(run()?);
    all += ms(begun.elapsed());
    drop(given);
  }
  Ok(all / repeats as f64)
}

/// How far three in four runs lie from the usual one at most, as a share of it.
/// If the rules' own part is far below zero, the runs with a clock had to share
/// the computer with something else, and that counts the same.
fn uneven(runs: Vec<f64>, usual: f64, own: f64) -> f64 {
  let mut off: Vec<_> = runs.iter().map(|one| (one - usual).abs()).collect();
  off.sort_unstable_by(f64::total_cmp);
  let at = (off.len() * 3).div_ceil(4).saturating_sub(1);
  off.get(at).map_or(0.0, |off| off.max(-own) / usual.max(1e-9))
}

#[cfg(test)]
mod tests {
  use loxodrome_host::report_open_recording;
  use serde_json::json;

  use super::*;

  #[test]
  fn each_word_of_the_engine_has_its_work() {
    let new: Vec<_> = WORDS.iter().filter(|word| work_of(word).is_none()).collect();
    assert!(new.is_empty(), "add them to work_of: {new:?}");
  }

  #[test]
  fn one_slow_run_in_nine_does_not_make_a_set_restless() {
    let mut runs = vec![100.0; 8];
    runs.push(300.0);
    assert_eq!(uneven(runs, 100.0, 5.0), 0.0);
    assert!((uneven(vec![100.0, 130.0, 70.0, 100.0], 100.0, 5.0) - 0.3).abs() < 1e-9);
    // The runs with a clock were the slow ones.
    assert!((uneven(vec![100.0; 9], 100.0, -26.0) - 0.26).abs() < 1e-9);
  }

  #[test]
  fn a_quick_rule_runs_more_often() {
    assert_eq!((repeats_for(0.0), repeats_for(1.0), repeats_for(100.0)), (500, 4, 1));
  }

  /// Every name that an author or a surveyor chose has this in it.
  const MARK: &str = "quokka";

  const SCHEMA: &str = r#"
crs = "OGC:CRS84"
name = "quokka_park"
version = 1

[kind.QuokkaDen]
about = "The quokka sleeps there."

[kind.QuokkaDen.geometry]
holds = "point"
required = true
about = "Where the quokka is."

[kind.QuokkaDen.quokka_depth]
holds = "Length"
unit = "mm"
may_be_none = true
about = "How deep the quokka digs."

[kind.QuokkaTree]
about = "The quokka eats its leaves."

[kind.QuokkaTree.geometry]
holds = "point"
required = true
about = "Where the leaves are."
"#;

  /// Looks so many meters around a den for others of a kind, and measures how
  /// deep it is.
  fn module(schema: &str, id: &str, kind: &str, meters: u32) -> Vec<u8> {
    let layout: Value = serde_json::from_str(schema).expect("a layout");
    let limit = json!({"count": 7919, "unit": "mm", "of": "Length"});
    let said = json!({
      "format": 3, "words_of_core": 3, "schema": layout["digest"], "words": {},
      "properties": [["quokka_den", "quokka_depth"]], "kinds": [kind], "texts": [], "labels": [],
      "files": ["rules/quokka.py"], "examples": [],
      "rule": {
        "id": id, "version": 1, "text": "Deep enough for a quokka.", "kind": "quokka_den", "link": null, "numbers": [],
        "reach": {"count": meters, "unit": "m", "of": "Length"}, "exceptions": [],
        "limit": {"name": "min_quokka_mm", "value": limit, "stricter": -1, "why": "Quokkas like it"},
      },
    });
    let said = said.to_string().replace('"', "\\\"");
    let reach = meters * 1_000_000;
    wat::parse_str(format!(
      r#"(module
        (import "core" "list_new" (func $new (result i32)))
        (import "core" "list_add" (func $add (param i32 f64) (result i32)))
        (import "core" "near_thing" (func $near (param i32 i32 f64) (result i32)))
        (import "core" "number_of" (func $number_of (param i32 i32) (result f64)))
        (import "property" "0" (global $depth i32))
        (import "kind" "0" (global $kind i64))
        (memory (export "memory") 1)
        (func (export "judge") (param $one i32) (param $other i32) (result i32) (local $kinds i32)
          (local.set $kinds (call $new))
          (drop (call $add (local.get $kinds) (f64.convert_i64_u (i64.ctz (global.get $kind)))))
          (drop (call $near (local.get $one) (local.get $kinds) (f64.const {reach})))
          (f64.store (i32.const 16) (call $number_of (local.get $one) (global.get $depth)))
          (i32.store (i32.const 24) (i32.const -1))
          (if (f64.ne (f64.load (i32.const 16)) (f64.load (i32.const 16))) (then
            (i32.store (i32.const 32) (i32.const 0)) (i32.store (i32.const 36) (i32.const 2))
            (i32.store (i32.const 40) (local.get $one)) (i32.store (i32.const 44) (i32.const 0))
            (return (i32.const 2))))
          (i32.const 0))
        (@custom "rule" "{said}"))"#
    ))
    .expect("the module is sound")
  }

  /// Three rules look 2, 5 and 5 m far. The last one looks for trees, but the
  /// map has no table of them, so each of its judgements breaks off. One den is
  /// too shallow, two are good, and of one nobody knows the depth.
  fn dens() -> (String, Vec<Given>, String) {
    let schema = loxodrome_schema::read("quokka.toml", SCHEMA)
      .expect("the schema is sound")
      .json();
    let given = |id, kind, meters| Given {
      bytes: module(&schema, id, kind, meters),
      settings: String::new(),
    };
    let rules = vec![
      given("quokka.near", "quokka_den", 2),
      given("quokka.wide", "quokka_den", 5),
      given("quokka.again", "quokka_den", 5),
      given("quokka.leaves", "quokka_tree", 5),
    ];
    let den = |at: i64, depth: Option<i64>| {
      let mut row = json!({"id": format!("quokka-{at}"), "geometry": [at * 10_000, 0]});
      if let Some(depth) = depth {
        row["quokka_depth"] = json!(depth);
      }
      row
    };
    let rows = [den(0, Some(100)), den(1, Some(9000)), den(2, None), den(3, Some(8000))];
    let map = json!({"crs": "OGC:CRS84", "units": {"quokka_den": {"quokka_depth": "mm"}}, "quokka_den": rows});
    (schema, rules, map.to_string())
  }

  #[test]
  fn looking_on_changes_no_finding_no_gap_and_no_pass() {
    let (schema, rules, rows) = dens();
    let hosts = [Host::new(), count::host()].map(|host| host.expect("a host"));
    let [mut plain, mut watched] = hosts
      .each_ref()
      .map(|host| open(host, &schema, &rules, &[], &Budgets::new()).expect("the rules are sound"));
    let map = open_map(&schema, &rows).expect("the map is sound");
    let expected = report_open_recording(&mut plain, "", true).expect("a report");
    for (name, count) in [("findings", 3), ("gaps", 7), ("passed", 6)] {
      assert_eq!(expected[name].as_array().map(Vec::len), Some(count), "{name}");
    }
    let (counted, counts) = count::counts(MOST, || report_open_recording(&mut watched, "", true));
    assert_eq!(counted.expect("a report"), expected);
    assert_eq!((counts.judged, counts.searches.len(), counts.starts), (16, 16, 8));
    let (timed, times) = count::times(MOST, || report_open_recording(&mut watched, "", true));
    assert_eq!(timed.expect("a report"), expected);
    assert_eq!(times.searches.len(), 16);
    session::drop_map(map);
  }

  fn report() -> Value {
    let (schema, rules, rows) = dens();
    look(
      &schema,
      &rules,
      &[],
      &rows,
      &Budgets::new(),
      Options {
        runs: 3,
        map: "quokkas.json".to_owned(),
        set_aside: vec!["rules/quokka_broken.py".to_owned()],
      },
    )
    .expect("a report")
    .json()
  }

  #[test]
  fn the_report_has_names_and_the_anonymous_one_has_none() {
    let report = report();
    let rule = &report["rules"][1];
    assert_eq!(
      (&rule["rule"], &rule["id"], &rule["kind"]),
      (&json!(2), &json!("quokka.wide"), &json!("quokka_den"))
    );
    assert_eq!(
      (&rule["file"], &rule["fields"]),
      (&json!("rules/quokka.py"), &json!(["quokka_den.quokka_depth"]))
    );
    assert_eq!(
      (&rule["searches"][0]["kinds"], &rule["searches"][0]["reach_m"]),
      (&json!("quokka_den"), &json!(5.0))
    );
    assert_eq!(
      (&report["map"], &report["set_aside"]),
      (&json!("quokkas.json"), &json!(["rules/quokka_broken.py"]))
    );
    let named = text(&report);
    for name in [
      "rule 2 quokka.wide judges things of quokka_den, in rules/quokka.py",
      "fields quokka_den.quokka_depth",
      "kinds quokka_den, reach 5 m",
      "of quokkas.json",
      "Did not build, and not among these rules: 1\n  rules/quokka_broken.py",
      "rules 1 quokka.near, 2 quokka.wide, 3 quokka.again: ",
    ] {
      assert!(named.contains(name), "{name} is not in {named}");
    }

    let anonymous = anonymous(&report);
    for form in [anonymous.to_string(), text(&anonymous)] {
      let form = form.to_lowercase();
      for secret in [MARK, "den", "depth", "7919", "rules/", ".py", "deep"] {
        assert!(
          !form
            .split(|one: char| !one.is_alphanumeric() && !"/.".contains(one))
            .any(|word| word.contains(secret)),
          "{secret} in {form}"
        );
      }
    }
    assert!(text(&anonymous).contains("rules 1, 2, 3: "));
    assert!(text(&anonymous).contains("kinds known, reach known"));
  }

  /// Put something new into each object, at every depth.
  fn add_to_all(value: &mut Value) {
    match value {
      Value::Array(items) => items.iter_mut().for_each(add_to_all),
      Value::Object(fields) => {
        fields.values_mut().for_each(add_to_all);
        fields.insert("added_later".to_owned(), json!({"quokka": 7919}));
      }
      _ => {}
    }
  }

  #[test]
  fn a_field_that_is_added_later_is_left_out() {
    let report = report();
    let mut later = report.clone();
    add_to_all(&mut later);
    assert_ne!(later, report);
    assert_eq!(anonymous(&later), anonymous(&report));
  }

  /// Every number, and each text that is ours, is still there without names.
  #[test]
  fn only_names_go() {
    let report = report();
    let gone = [
      "map",
      "set_aside",
      "id",
      "file",
      "kind",
      "link",
      "fields",
      "has_all_fields",
      "position",
      "kinds",
      "reach_m",
      "name",
      "has_names",
    ];
    fn without(value: &Value, gone: &[&str], is_top: bool) -> Value {
      match value {
        Value::Array(items) => items.iter().map(|item| without(item, gone, false)).collect(),
        Value::Object(fields) => {
          let left = fields
            .iter()
            // The count of what was set aside has the same name in the set.
            .filter(|(name, item)| {
              !gone.contains(&name.as_str()) || (!is_top && *name == "set_aside" && item.is_number())
            });
          Value::Object(
            left
              .map(|(name, item)| (name.clone(), without(item, gone, false)))
              .collect(),
          )
        }
        _ => value.clone(),
      }
    }
    let mut expected = without(&report, &gone, true);
    expected["has_names"] = json!(false);
    assert_eq!(anonymous(&report), expected);
  }

  #[test]
  fn the_json_has_the_shape_that_others_read() {
    let shared = anonymous(&report());
    assert_eq!((&shared["experimental"], &shared["format"]), (&json!(true), &json!(2)));
    assert_eq!(
      shared["set"],
      json!({"rules": 4, "stopped": 0, "set_aside": 1, "things": 4})
    );
    // Each den asks three times for the same, and one search has to stay.
    let searches = &shared["searches"];
    assert_eq!(
      (&searches["calls"], &searches["again_in_another_rule"]),
      (&json!(16), &json!(8))
    );
    assert_eq!(
      (&searches["again_in_one_rule"], &searches["for_the_same_thing"]),
      (&json!(0), &json!(8))
    );
    assert_eq!(searches["groups"][0]["rules"], json!([1, 2, 3]));
    let one = |rule: u32| json!({"rule": rule, "search": 1});
    assert_eq!(searches["one_could_serve_by_code"], json!([[one(1), one(2), one(3)]]));
    let rule = &shared["rules"][0];
    assert_eq!(
      (&rule["judged"], &rule["starts"], &rule["judges"]),
      (&json!(4), &json!(1), &json!("things"))
    );
    assert_eq!(rule["found"]["most"], 2);
    // It starts again after each gap that broke off a judgement.
    assert_eq!(shared["rules"][3]["starts"], 5);
    assert!(shared["rules"][3]["found"].is_null());
    let parts = [
      "search", "measure", "read", "own", "crossing", "hand", "around", "start", "report",
    ];
    for split in [&rule["split"], &shared["time"]["split"]] {
      let names: Vec<_> = split.as_object().expect("the parts").keys().collect();
      assert!(
        names.len() == parts.len() && parts.iter().all(|part| split[part]["ms"].is_number()),
        "{names:?}"
      );
    }
    for option in shared["options"].as_array().expect("options") {
      // Either a number or a reason why there is none.
      assert_ne!(
        option["ceiling_ms"].is_null(),
        option["cannot_tell"].is_null(),
        "{option}"
      );
      assert!(
        option["reasoning"].is_string() && option["overlaps"].is_array(),
        "{option}"
      );
    }
  }
}

//! Measures a whole set of rules on one map: what they ask, what they ask
//! twice, where the time goes, and how much of it some changes could take away.
//! An experiment. The report can change or go.
//!
//! Three kinds of runs keep each other honest. Clean ones have no counters and
//! give every total. One run counts. A few more have a clock around each word
//! and only split the totals. See [the study](https://github.com/eddieland/loxodrome-rs/blob/main/docs/study-set-statistics.md).

mod anonymous;
mod bounds;
mod clock;
mod count;
mod repeats;
mod shown;

use std::collections::BTreeMap;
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
use self::repeats::{MOST, Repeats, Spread};
pub use self::shown::{key, text};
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
  /// So many searches of the set are compared with each other.
  pub most: usize,
}

impl Default for Options {
  fn default() -> Self {
    Self {
      runs: 9,
      map: String::new(),
      set_aside: Vec::new(),
      most: MOST,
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

/// Whether a word of the engine is a search.
fn is_search(word: &str) -> bool {
  word.starts_with("near_")
}

/// None for a word that is newer than this list. A test finds it.
fn work_of(word: &str) -> Option<Work> {
  Some(match word {
    _ if is_search(word) => Work::Search,
    "list_new" | "list_add" | "list_count" | "list_at" | "unknown" | "why" | "name" | "search_bound" | "rule_bound"
    | "rule_also" | "emit_begin" | "emit_gap" | "emit" | "emit_decided" | "emit_show" => Work::Hand,
    "knows_height" | "written" | "precedes" | "kind" | "rule_input" | "number_of" | "drawing_state" | "geometry_of"
    | "geometry_vertex" | "vertex_height" | "text_of" | "text_ends_with" | "text_starts_with" | "text_contains"
    | "links_to" | "incoming" | "link_count" | "link_at" | "position_count" | "place_on" | "place_thing" => Work::Read,
    "natural_log" | "geometry_length" | "geometry_size" | "geometry_holds" | "geometry_height"
    | "distance_to_thing" | "thing_distance" | "border_distance" | "place_distance" | "area_holds" | "area_size"
    | "line_length" | "nearest_pin" | "line_nearest" | "place_along" | "length_before" | "direction_deg"
    | "line_direction_deg" | "vertex_turn_deg" | "turn_deg" | "left_of" | "border_nearest" | "crossings"
    | "own_crossings" | "along_open" | "along_change" | "along_slice" | "along_read" | "along_stat" | "along_walk"
    | "along_budget" | "along_steps" | "reading_length" | "reading_place" | "line_new" | "line_extend" | "line_add"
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
  /// Words that measure, and whether every judgement comes to one.
  measures: Vec<(&'static str, bool)>,
  /// Of the schema: the name, and the same.
  own_measures: Vec<(String, bool)>,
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

/// Rules that ask the same, by their place in the report, and what all but one
/// search of each kind took.
struct Shared {
  rules: Vec<usize>,
  served: u64,
  time: Time,
}

/// Time that one change to how a set runs could take away.
struct Change {
  /// What is counted.
  counted: &'static str,
  /// The only change that it limits.
  bounds: &'static str,
  /// How it is reached, and what it leaves out.
  why: &'static str,
  /// Others with a part of the same time in them.
  overlaps: &'static [&'static str],
}

const SEARCHES: &str = "all searches";
const SHARED: &str = "searches from one thing that one search could answer";
const CROSSINGS: &str = "crossings between rules and engine";
const REST: &str = "all but searches, measurements, reads, starts and reports";

/// In the order of the ceilings in [`Report`].
const CHANGES: [Change; 5] = [
  Change {
    counted: SEARCHES,
    bounds: "any change to searching",
    why: "The time inside every search. However clever a rewrite is, it cannot take more than this out of searching. The calls for it, and what a rule does with the answers, are not in it.",
    overlaps: &[SHARED],
  },
  Change {
    counted: SHARED,
    bounds: "one search around each thing, wide enough for all that any rule asks from it",
    why: "All searches from one thing or from any place on it, less the dearest of them, since the wide one takes at least as long. It is no limit for another rewrite, such as one search for several things. Only the time inside searches counts. A rule that asks once also calls and lists less.",
    overlaps: &[SEARCHES],
  },
  Change {
    counted: CROSSINGS,
    bounds: "calls between rules and engine that cost nothing, with as many of them",
    why: "All calls, times what one empty call takes here. One module for many rules still asks the engine, so it saves only a part of this.",
    overlaps: &[REST],
  },
  Change {
    counted: REST,
    bounds: "a rule that decides on all its things in one go and in no time, while it searches, measures and reads as before",
    why: "The code of each rule, its crossings, the lists that change hands and the step from one thing to the next. It cannot all go, since the rule still has to decide. A batch that also searches or measures less can save more.",
    overlaps: &[CROSSINGS],
  },
  Change {
    counted: "all module starts but the quickest",
    bounds: "one start for the whole set",
    why: "What the starts take on an empty map. One more start after each gap that broke off a judgement counts too.",
    overlaps: &[],
  },
];

/// The measured set, with all names. [`anonymous`] takes them out of its JSON.
/// The rules stand in the order of what they cost, since that of their files
/// says something about their names.
pub struct Report {
  rules: Vec<One>,
  things: usize,
  options: Options,
  /// Compiling all modules once.
  ready_ms: f64,
  costs: Costs,
  whole: Time,
  /// How far three in four runs of the set lie from the usual one at most, and
  /// how far the parts of the split exceed it. As shares.
  uneven: f64,
  over: f64,
  /// The checks that the schema makes on every row.
  checks: Time,
  joining: Time,
  split: Split,
  words: Vec<(u64, f64)>,
  repeats: Repeats,
  /// Searches that came after those.
  left_out: u64,
  /// What the searches took that ask what another one asked.
  again: Time,
  shared: Vec<Shared>,
  /// What each of [`CHANGES`] could make unnecessary at most.
  ceilings: [Result<f64, Unsure>; 5],
}

/// Why there is no report.
#[derive(Debug)]
pub struct Failed {
  /// Our own words, without any name.
  pub step: &'static str,
  /// Names rules, kinds, files or lines.
  pub why: String,
}

impl<T: Into<String>> From<T> for Failed {
  fn from(why: T) -> Self {
    Self {
      step: "The rules could not be measured",
      why: why.into(),
    }
  }
}

/// Somebody else has to look at the map, and not at the rules.
pub fn map_refused(why: String) -> Failed {
  Failed {
    step: "The map was refused",
    why,
  }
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
) -> Result<Report, Failed> {
  let codes = rules
    .iter()
    .map(|rule| code(schema, &rule.bytes, measures))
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
  let map = open_map(schema, rows).map_err(map_refused)?;
  let made = Runs {
    nothing,
    map,
    idle,
    runs: options.runs,
    most: options.most,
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

/// What `lox find` reads from a module too.
fn code(schema: &str, bytes: &[u8], measures: &[Vec<u8>]) -> Result<Code, String> {
  let facts: Value =
    serde_json::from_str(&crate::expectations::read(schema, bytes, measures)?).map_err(|error| error.to_string())?;
  let said = &facts["rule"];
  let mut has_pairs = false;
  let mut words: BTreeMap<&'static str, bool> = BTreeMap::new();
  let mut own: BTreeMap<&str, bool> = BTreeMap::new();
  for site in facts["sites"].as_array().into_iter().flatten() {
    let is_always = site["when"] == "always";
    if let Some(name) = site["measure"].as_str() {
      *own.entry(name).or_default() |= is_always;
    } else if let Some(&word) = WORDS.iter().find(|word| site["word"] == **word) {
      has_pairs |= word == "near_pair";
      if work_of(word) == Some(Work::Measure) {
        *words.entry(word).or_default() |= is_always;
      }
    }
  }
  let judges = match &said["link"] {
    _ if has_pairs => "pairs",
    Value::Null => "things",
    _ => "links",
  };
  // In the order of what stays without names.
  let mut own_measures: Vec<_> = own
    .into_iter()
    .map(|(name, always)| (name.to_owned(), always))
    .collect();
  own_measures.sort_by_key(|one| !one.1);
  let (fields, has_all_fields) = fields(&facts, schema)?;
  Ok(Code {
    file: facts["files"][0].as_str().unwrap_or_default().to_owned(),
    kind: said["kind"].as_str().unwrap_or_default().to_owned(),
    link: said["link"].as_str().map(str::to_owned),
    fields,
    has_all_fields,
    judges,
    measures: words.into_iter().collect(),
    own_measures,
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
  most: usize,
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
        let room = self.most - searches.iter().map(Vec::len).sum::<usize>();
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
      self.clocked(watched, &answers, &ones, &compared, &mut clocked)?;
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
    &self,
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
        let asked: u64 = words.filter(|(_, word)| is_search(word)).map(|(count, _)| count).sum();
        let (said, mut times) = count::times(asked.min(self.most as u64) as usize, || rule.all());
        same(rule, &said?, &expected.said)?;
        searches = std::mem::take(&mut times.searches);
        out.passes[at].push(times);
      }
      took.push(searches);
    }
    out.together.push(repeats.by_origin(&took).0 as f64 / 1e6);
    if out.least.is_empty() {
      out.least.clone_from(&took);
    }
    for (least, took) in out.least.iter_mut().flatten().zip(took.iter().flatten()) {
      *least = (*least).min(*took);
    }
    let (all, groups) = repeats.saved(&took);
    out.again.push(all as f64 / 1e6);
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
    let uneven = uneven(clean.set, whole.ms);
    let over = (-split.own.ms).max(0.0) / whole.ms.max(1e-9);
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

    // Nobody can time a rule that stopped, so what it does decides instead.
    let mut order: Vec<_> = (0..ones.len()).collect();
    let does = |one: &One| {
      let own: Vec<_> = one.code.own_measures.iter().map(|one| one.1).collect();
      (one.code.judges, one.code.measures.clone(), own)
    };
    order.sort_by(|&one, &other| {
      let (one, other) = (&ones[one], &ones[other]);
      let by_cost = other.clean.ms.total_cmp(&one.clean.ms);
      by_cost.then_with(|| does(one).cmp(&does(other)))
    });
    let mut place = vec![0; order.len()];
    for (at, &rule) in order.iter().enumerate() {
      place[rule] = at;
    }
    let mut shared: Vec<_> = clocked
      .groups
      .into_iter()
      .map(|(rules, (served, runs))| Shared {
        rules: sorted(rules.iter().map(|&rule| place[usize::from(rule)])),
        served,
        time: Time::of(runs).minus(costs.clock.times(served as f64)),
      })
      .collect();
    shared.sort_by(|one, other| other.time.ms.total_cmp(&one.time.ms));

    let (start, start_count) = bounds::fewer_starts(&starts);
    let again = Time::of(clocked.again).minus(costs.clock.times(repeats.again() as f64));
    let share = if left_out > 0 {
      Err(Unsure::Full)
    } else {
      // The quickest run of the dearest, so that no slow one counts as work
      // that has to stay.
      let stays = Time::new(repeats.by_origin(&clocked.least).1 as f64 / 1e6, 0.0);
      let spare = repeats.together - repeats.origins;
      let time = Time::of(clocked.together).minus(stays);
      bounds::ceiling(time.minus(costs.clock.times(spare as f64)), spare, uneven)
    };
    // Each rule has its own part that it could save, or none.
    let batch = sum(|one| one.split.batched());
    let ceilings = [
      bounds::ceiling(split.search, repeats.calls + left_out, uneven),
      share,
      bounds::ceiling(split.crossing, words_asked + judged, uneven),
      bounds::ceiling_of_rest(batch, judged, uneven, over),
      bounds::ceiling(start, start_count, uneven),
    ];
    let mut ones: Vec<_> = ones.into_iter().zip(place).collect();
    ones.sort_by_key(|one| one.1);
    Report {
      things,
      options: Options::default(),
      ready_ms: 0.0,
      costs,
      whole,
      uneven,
      over,
      checks: Time::of(clean.checks),
      joining: Time::of(clean.joining),
      split,
      words,
      repeats,
      left_out,
      again,
      shared,
      ceilings,
      rules: ones.into_iter().map(|one| one.0).collect(),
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
  /// Of all searches that do not start alone, in each pass.
  together: Vec<f64>,
  /// The quickest that each search of each rule was.
  least: Vec<Vec<u32>>,
  /// Of all that ask what another one asked, in each pass.
  again: Vec<f64>,
  groups: BTreeMap<Vec<u16>, (u64, Vec<f64>)>,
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
      together: Vec::new(),
      least: Vec::new(),
      again: Vec::new(),
      groups: BTreeMap::new(),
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
fn uneven(runs: Vec<f64>, usual: f64) -> f64 {
  let mut off: Vec<_> = runs.iter().map(|one| (one - usual).abs()).collect();
  off.sort_unstable_by(f64::total_cmp);
  let at = (off.len() * 3).div_ceil(4).saturating_sub(1);
  off.get(at).map_or(0.0, |off| off / usual.max(1e-9))
}

fn sorted(all: impl Iterator<Item = usize>) -> Vec<usize> {
  let mut all: Vec<_> = all.collect();
  all.sort_unstable();
  all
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
    assert_eq!(uneven(runs, 100.0), 0.0);
    assert!((uneven(vec![100.0, 130.0, 70.0, 100.0], 100.0) - 0.3).abs() < 1e-9);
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
  /// deep it is. The limit has more digits than any time in a report, so none
  /// of these can look like it by chance.
  fn module(schema: &str, id: &str, kind: &str, meters: u32) -> Vec<u8> {
    let layout: Value = serde_json::from_str(schema).expect("a layout");
    let limit = json!({"count": 7_919_317, "unit": "mm", "of": "Length"});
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
    let rows = [
      den(0, Some(100)),
      den(1, Some(9_000_000)),
      den(2, None),
      den(3, Some(8_000_000)),
    ];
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

  /// It searches around each den and then passes, fails or skips in turn.
  fn deciding(schema: &str) -> Vec<u8> {
    let layout: Value = serde_json::from_str(schema).expect("a layout");
    let said = json!({
      "format": 4, "words_of_core": 3, "schema": layout["digest"], "words": {}, "properties": [],
      "kinds": ["quokka_den"], "texts": ["a quokka said so"], "labels": [], "files": ["rules/quokka.py"],
      "examples": [],
      "rule": {
        "id": "quokka.says", "version": 1, "text": "As the quokka says.", "kind": "quokka_den", "link": null,
        "numbers": [], "reach": {"count": 2, "unit": "m", "of": "Length"}, "exceptions": [],
      },
    });
    let said = said.to_string().replace('"', "\\\"");
    wat::parse_str(format!(
      r#"(module
        (import "core" "list_new" (func $new (result i32)))
        (import "core" "near_thing" (func $near (param i32 i32 f64) (result i32)))
        (memory (export "memory") 1)
        (func (export "judge") (param $one i32) (param $other i32) (result i32) (local $turn i32)
          (drop (call $near (local.get $one) (call $new) (f64.const 2000000)))
          (local.set $turn (i32.rem_u (local.get $one) (i32.const 3)))
          (i32.store (i32.const 24) (i32.const -1))
          (i32.store (i32.const 32) (select (i32.const 0) (i32.const -1) (local.get $turn)))
          (i32.add (i32.const 3) (local.get $turn)))
        (@custom "rule" "{said}"))"#
    ))
    .expect("the module is sound")
  }

  #[test]
  fn looking_on_changes_no_rule_that_decides() {
    let (schema, _, rows) = dens();
    let rules = [Given {
      bytes: deciding(&schema),
      settings: String::new(),
    }];
    let map = open_map(&schema, &rows).expect("the map is sound");
    let [plain, watched] = [Host::new(), count::host()].map(|host| {
      let host = host.expect("a host");
      let mut open = open(&host, &schema, &rules, &[], &Budgets::new()).expect("the rule is sound");
      count::counts(MOST, || report_open_recording(&mut open, "", true))
    });
    let expected = plain.0.expect("a report");
    for (name, count) in [("findings", 1), ("gaps", 0), ("passed", 2)] {
      assert_eq!(expected[name].as_array().map(Vec::len), Some(count), "{name}");
    }
    assert_eq!(watched.0.expect("a report"), expected);
    assert_eq!((watched.1.judged, watched.1.searches.len()), (4, 4));
    session::drop_map(map);
  }

  fn report() -> Value {
    report_of(MOST)
  }

  fn report_of(most: usize) -> Value {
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
        most,
      },
    )
    .expect("a report")
    .json()
  }

  #[test]
  fn the_report_has_names_and_the_anonymous_one_has_none() {
    let report = report();
    let rule = rule(&report, "quokka.wide");
    let number = &rule["rule"];
    assert_eq!(
      (&rule["file"], &rule["kind"], &rule["fields"]),
      (
        &json!("rules/quokka.py"),
        &json!("quokka_den"),
        &json!(["quokka_den.quokka_depth"])
      )
    );
    assert_eq!(
      (&report["map"], &report["set_aside"]),
      (&json!("quokkas.json"), &json!(["rules/quokka_broken.py"]))
    );
    let named = text(&report);
    for name in [
      &format!("rule {number} quokka.wide judges things of quokka_den, in rules/quokka.py"),
      "fields quokka_den.quokka_depth",
      "of quokkas.json",
      "Did not build, and not among these rules: 1\n  rules/quokka_broken.py",
    ] {
      assert!(named.contains(name), "{name} is not in {named}");
    }
    assert!(key(&report).contains(&format!("{number} quokka.wide rules/quokka.py\n")));

    let anonymous = anonymous(&report);
    for form in [anonymous.to_string(), text(&anonymous)] {
      let form = form.to_lowercase();
      for secret in [MARK, "den", "depth", "7919317", "rules/", ".py", "deep"] {
        assert!(
          !form
            .split(|one: char| !one.is_alphanumeric() && !"/.".contains(one))
            .any(|word| word.contains(secret)),
          "{secret} in {form}"
        );
      }
    }
  }

  fn rule<'a>(report: &'a Value, id: &str) -> &'a Value {
    let mut rules = report["rules"].as_array().expect("the rules").iter();
    rules.find(|one| one["id"] == id).expect("the rule")
  }

  /// The order of the files would say something about their names.
  #[test]
  fn the_dearest_rule_is_number_one() {
    let report = report();
    let rules = report["rules"].as_array().expect("the rules");
    let numbers: Vec<_> = rules.iter().map(|one| one["rule"].as_u64()).collect();
    assert_eq!(numbers, [Some(1), Some(2), Some(3), Some(4)]);
    assert!(rules.is_sorted_by(|one, other| one["time"]["ms"].as_f64() >= other["time"]["ms"].as_f64()));
    // Those that ask the same go by the same numbers.
    let mut same: Vec<_> = ["quokka.near", "quokka.wide", "quokka.again"]
      .map(|id| rule(&report, id)["rule"].as_u64())
      .to_vec();
    same.sort_unstable();
    assert_eq!(report["searches"]["groups"][0]["rules"], json!(same));
  }

  /// Put something new into each object, at every depth.
  fn add_to_all(value: &mut Value) {
    match value {
      Value::Array(items) => items.iter_mut().for_each(add_to_all),
      Value::Object(fields) => {
        fields.values_mut().for_each(add_to_all);
        fields.insert("added_later".to_owned(), json!({"quokka": 7_919_317}));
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
  fn searches_that_nobody_compared_are_in_the_total_and_said() {
    let sentence = "The rest here, and what each rule found, covers only the first 5 searches.";
    // As many as there is room for are all of them.
    let whole = report_of(16);
    assert_eq!(
      (&whole["searches"]["calls"], &whole["searches"]["covers_only_first"]),
      (&json!(16), &Value::Null)
    );
    assert!(!text(&whole).contains("covers only"));
    let named = report_of(5);
    for report in [&named, &anonymous(&named)] {
      let searches = &report["searches"];
      assert_eq!(
        (&searches["calls"], &searches["covers_only_first"]),
        (&json!(16), &json!(5))
      );
      let words = report["words"].as_array().expect("the words");
      let asked = words.iter().filter(|one| one["work"] == "search");
      assert_eq!(asked.filter_map(|one| one["calls"].as_u64()).sum::<u64>(), 16);
      assert!(searches["covers"].is_string(), "{searches}");
      let text = text(report);
      assert!(text.contains("  16 in all. ") && text.contains(sentence), "{text}");
    }
  }

  #[test]
  fn the_json_has_the_shape_that_others_read() {
    let report = report();
    let shared = anonymous(&report);
    assert_eq!((&shared["experimental"], &shared["format"]), (&json!(true), &json!(5)));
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
    // The fourth asks from there too, though not for the same and in vain.
    assert_eq!(
      (&searches["from_shared_things"], &searches["shared_things"]),
      (&json!(16), &json!(4))
    );
    let near = rule(&report, "quokka.near");
    assert_eq!(
      (&near["judged"], &near["starts"], &near["judges"]),
      (&json!(4), &json!(1), &json!("things"))
    );
    assert_eq!(near["found"]["most"], 2);
    // It starts again after each gap that broke off a judgement.
    assert_eq!(rule(&report, "quokka.leaves")["starts"], 5);
    assert!(rule(&report, "quokka.leaves")["found"].is_null());
    let parts = [
      "search", "measure", "read", "own", "crossing", "hand", "around", "start", "report",
    ];
    for split in [&near["split"], &shared["time"]["split"]] {
      let names: Vec<_> = split.as_object().expect("the parts").keys().collect();
      assert!(
        names.len() == parts.len() && parts.iter().all(|part| split[part]["ms"].is_number()),
        "{names:?}"
      );
    }
    for option in shared["options"].as_array().expect("options") {
      // Either a number or a reason why there is none.
      assert_ne!(option["ms"].is_null(), option["cannot_tell"].is_null(), "{option}");
      assert!(
        ["counted", "bounds", "reasoning"]
          .iter()
          .all(|name| option[name].is_string())
          && option["overlaps"].is_array(),
        "{option}"
      );
    }
  }
}

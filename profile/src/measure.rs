//! Judges maps with a rule again and again, and notes what that takes. Each
//! look slows the others down, so each has its own run, and what is said in
//! milliseconds comes from runs that nobody looked at.

use std::collections::HashMap;
use std::time::{Duration, Instant};

use loxodrome_engine::map::Map;
use loxodrome_engine::session::with;
use loxodrome_host::{Budgets, Cost, Host, Measures, Rule, says};
use serde_json::Value;
use wasmtime::{Config, Engine};

use crate::cost::Counted;
use crate::lines::Lines;
use crate::look::{self, Again, Asked, Judged};
use crate::stack::Stacks;
use crate::words::COUNT;

/// A run shorter than this is repeated, or the clock would say little about it.
const SHORT: Duration = Duration::from_millis(4);
/// So long the clock looks at functions, over all maps together, if the rule
/// is quick.
const LOOKED: Duration = Duration::from_millis(400);
/// So many of the slowest things of each map are looked at closely.
const CLOSELY: usize = 10;

/// What `judge` gives where there is nothing to measure.
const NOTHING: i32 = 1;

/// What compiles the modules: once as every host does, and once to look on.
pub struct Hosts {
  plain: Host,
  pub watched: Host,
}

impl Hosts {
  /// # Errors
  /// Says why this computer cannot run modules.
  pub fn new() -> Result<Self, String> {
    let mut config = Config::new();
    // It would read all the lines of a module again for each function of each
    // stack.
    config
      .epoch_interruption(true)
      .wasm_backtrace_details(wasmtime::WasmBacktraceDetails::Disable);
    Ok(Self {
      plain: Host::new()?,
      watched: Host::watched(config, look::WATCH)?,
    })
  }
}

/// The modules with the measurements of a schema, for both hosts.
pub struct Measured {
  plain: Vec<Measures>,
  pub watched: Vec<Measures>,
}

impl Measured {
  /// # Errors
  /// As [`Measures::new`].
  pub fn new(hosts: &Hosts, schema: &str, modules: &[Vec<u8>]) -> Result<Self, String> {
    let open = |host| {
      modules
        .iter()
        .map(|bytes| Measures::new(host, schema, bytes))
        .collect::<Result<_, String>>()
    };
    Ok(Self {
      plain: open(&hosts.plain)?,
      watched: open(&hosts.watched)?,
    })
  }
}

/// One thing, or a link with both ends, and what it took.
#[derive(Debug, Clone)]
pub struct Thing {
  /// Of what is judged.
  pub ids: Vec<String>,
  /// Of its first position.
  pub at: Option<[f64; 2]>,
  /// Which of the maps it lies on.
  pub map: usize,
  pub time: Duration,
  /// Whether the rule found nothing to measure on it.
  pub is_nothing: bool,
  /// How many positions it has itself.
  pub size: u64,
  pub asked: Asked,
}

/// A rule, and everything that was seen of it.
pub struct Rules {
  pub facts: Value,
  /// Making machine code of its module.
  pub ready: Duration,
  plain: Rule,
  watched: Rule,
  /// Of the second one. The clock runs there.
  engine: Engine,
  /// How long each run took, over all maps.
  pub runs: Vec<Duration>,
  pub things: usize,
  pub judged: usize,
  pub nothing: usize,
  pub no_verdict: usize,
  pub findings: usize,
  /// Of the module, without the first judgement of each map.
  pub steps: u64,
  /// What is the same on every computer.
  pub counted: Counted,
  /// What starting took, for all maps, also inside of the first judgement.
  pub start: Duration,
  pub each: Vec<Thing>,
  pub stacks: Stacks,
  /// Questions asked again and again, with the map where that was, its things
  /// already as names.
  pub again: Vec<(Again, Vec<String>, String)>,
  /// Measurements that it calls.
  pub costs: Vec<Cost>,
  /// An older module of the same rule, if there is one.
  pub before: Option<Before>,
  /// Why there is none any more: it does not fit, or it stopped.
  pub no_before: Option<String>,
}

/// Another edition of a rule, on the same maps and in turns with it.
pub struct Before {
  rule: Rule,
  pub facts: Value,
  pub runs: Vec<Duration>,
  pub steps: u64,
  pub differs: Differs,
}

impl Rules {
  /// Open a rule from the bytes of its module, and an older one if there is
  /// one.
  ///
  /// # Errors
  /// As [`Rule::new`], and if its lines cannot be read.
  pub fn new(
    hosts: &Hosts,
    schema: &str,
    module: &[u8],
    before: Option<&[u8]>,
    measures: &Measured,
  ) -> Result<Self, String> {
    let begin = Instant::now();
    let plain = Rule::new(&hosts.plain, schema, module, &measures.plain)?;
    let ready = begin.elapsed();
    let mut watched = Rule::new(&hosts.watched, schema, module, &measures.watched)?;
    watched.count();
    let facts = read(module)?;
    let files = facts["files"].as_array().into_iter().flatten();
    let files = files.filter_map(|file| file.as_str().map(str::to_owned));
    let open = |bytes: &[u8]| {
      Ok::<_, String>(Before {
        rule: Rule::new(&hosts.plain, schema, bytes, &measures.plain)?,
        facts: read(bytes)?,
        runs: Vec::new(),
        steps: 0,
        differs: Differs::default(),
      })
    };
    // Built for a schema that has changed since then, it is of no use, but that
    // is not the fault of the new one.
    let (before, no_before) = match before.map(open).transpose() {
      Ok(before) => (before, None),
      Err(why) => (None, Some(why)),
    };
    Ok(Self {
      stacks: Stacks::new(Lines::new(module, files.collect())?),
      facts,
      ready,
      plain,
      watched,
      engine: hosts.watched.engine().clone(),
      runs: Vec::new(),
      things: 0,
      judged: 0,
      nothing: 0,
      no_verdict: 0,
      findings: 0,
      steps: 0,
      counted: Counted::default(),
      start: Duration::ZERO,
      each: Vec::new(),
      again: Vec::new(),
      costs: Vec::new(),
      before,
      no_before,
    })
  }

  /// Take as much as the budgets give this rule, and the one before.
  pub fn allow(&mut self, budgets: &Budgets) {
    let before = self.before.as_mut().map(|before| &mut before.rule);
    for rule in [&mut self.plain, &mut self.watched].into_iter().chain(before) {
      let times = budgets.get(rule.id()).map_or(1, |budget| budget.times);
      rule.allow(times);
    }
  }

  /// Judge the open map in every way. It is number `map` of `maps`, and each
  /// run is done `runs` times.
  ///
  /// # Errors
  /// Says where the rule stopped. What it did until then is there all the same:
  /// it may have taken too many steps, and then that is what somebody looks
  /// for.
  pub fn look_at(&mut self, map: usize, maps: usize, runs: usize) -> Result<(), String> {
    self.runs.resize(runs, Duration::ZERO);
    // The first run finds the code cold, and says how often to repeat.
    let begin = Instant::now();
    let said = self.plain.all();
    let took = begin.elapsed();
    let Ok(said) = said else {
      self.before = None;
      for run in &mut self.runs {
        *run += took;
      }
      self.things += self.plain.asked().things;
      self.judged += self.plain.asked().judged;
      let mut each = self.times(map, &[false], took)?;
      let _ = self.look_at_functions(1);
      let _ = self.count(&mut each);
      self.each.extend(each.into_values());
      return said.map(|_| ());
    };
    let asked = self.plain.asked();
    self.things += asked.things;
    self.judged += asked.judged;
    self.nothing += asked.nothing;
    self.no_verdict += asked.no_verdict;
    self.findings += said["findings"].as_array().map_or(0, Vec::len);
    self.steps += asked.steps;
    self.counted.add(asked, 0);
    let repeat = (SHORT.as_secs_f64() / took.as_secs_f64()).ceil().clamp(1.0, 500.0) as u32;
    let time = |rule: &mut Rule| {
      let begin = Instant::now();
      for _ in 0..repeat {
        rule.all()?;
      }
      Ok::<_, String>(begin.elapsed() / repeat)
    };
    if let Some(before) = &mut self.before {
      before.runs.resize(runs, Duration::ZERO);
      match before.rule.all() {
        Ok(old) => {
          before.differs.add(&old, &said);
          before.steps += before.rule.asked().steps;
        }
        Err(why) => {
          self.no_before = Some(why);
          self.before = None;
        }
      }
    }
    // In turns, so that whatever else this computer does meets both.
    let mut here = Vec::with_capacity(runs);
    for run in 0..runs {
      here.push(time(&mut self.plain)?);
      self.runs[run] += here[run];
      if let Some(before) = &mut self.before {
        before.runs[run] += time(&mut before.rule)?;
      }
    }

    here.sort_unstable();
    let mut each = self.times(map, &[false, true, false], here[here.len() / 2])?;
    let repeat = (LOOKED.as_secs_f64() / maps as f64 / took.as_secs_f64()).ceil();
    self.look_at_functions(repeat.clamp(1.0, 200.0) as u32)?;
    self.count(&mut each)?;
    self.each.extend(each.into_values());
    Ok(())
  }

  /// How long each thing takes: the shortest of three times, in both orders,
  /// because whatever comes first pays for a start. `plain` is how long all of
  /// it takes without a look.
  fn times(&mut self, map: usize, orders: &[bool], plain: Duration) -> Result<HashMap<Judged, Thing>, String> {
    let mut each: HashMap<Judged, Thing> = HashMap::new();
    let mut starts = Vec::new();
    for &backwards in orders {
      let rule = &mut self.watched;
      let begin = Instant::now();
      let (said, times) = look::times(|| if backwards { rule.all_backwards() } else { rule.all() });
      // Up to there, if it stops.
      if orders.len() > 1 {
        said?;
      }
      let slower = plain.as_secs_f64() / begin.elapsed().as_secs_f64();
      starts.push((
        slower.max(1.0),
        times.start,
        times.all.first().map(|one| (one.judged, one.time)),
      ));
      for one in times.all {
        let known = each.entry(one.judged).or_insert_with(|| thing(one.judged, map));
        known.time = known.time.min(one.time);
        known.is_nothing = one.code == Some(NOTHING) && !one.emitted;
      }
    }
    // A computer is not always as fast as it was a moment ago.
    let start = |(slower, before, first): &(f64, Duration, Option<(Judged, Duration)>)| {
      let more = first.map_or(Duration::ZERO, |(judged, time)| {
        time.saturating_sub(each.get(&judged).map_or(time, |one| one.time))
      });
      (*before + more).mul_f64(*slower)
    };
    self.start += starts.iter().map(start).min().unwrap_or_default();
    Ok(each)
  }

  fn look_at_functions(&mut self, repeat: u32) -> Result<(), String> {
    let mut stacks = std::mem::take(&mut self.stacks);
    // Every map counts for as long as it takes, however often it is judged.
    stacks.weight = 1.0 / f64::from(repeat);
    let rule = &mut self.watched;
    let (said, stacks) = look::stacks(&self.engine, stacks, || {
      (0..repeat).try_for_each(|_| rule.all().map(|_| ()))
    });
    self.stacks = stacks;
    said
  }

  fn count(&mut self, each: &mut HashMap<Judged, Thing>) -> Result<(), String> {
    let mut slowest: Vec<_> = each.iter().map(|(judged, one)| (one.time, *judged)).collect();
    slowest.sort_unstable_by_key(|one| std::cmp::Reverse(*one));
    let closely = slowest.iter().take(CLOSELY).map(|one| one.1).collect();
    let stacks = std::mem::take(&mut self.stacks);
    let before = self.watched.costs();
    let rule = &mut self.watched;
    let (said, asked, again, stacks) = look::counts(closely, stacks, || rule.all());
    self.stacks = stacks;
    self.counted.positions += asked.iter().skip(1).map(|one| one.gone_through).sum::<u64>();
    for one in asked {
      if let Some(known) = each.get_mut(&one.judged) {
        known.asked = one;
      }
    }
    let again = again.into_iter().map(|one| {
      let ids = one.judged.ids.iter().filter_map(|&thing| name(thing));
      let ids = ids.collect();
      let of = name(one.of).unwrap_or_default();
      (one, ids, of)
    });
    self.again.extend(again);
    // Only this run of all of them counts.
    for mut one in self.watched.costs() {
      if let Some(before) = before.iter().find(|other| other.name == one.name) {
        one.calls -= before.calls;
        one.words -= before.words;
        one.steps -= before.steps;
        one.time -= before.time;
      }
      match self.costs.iter_mut().find(|other| other.name == one.name) {
        Some(known) => {
          known.calls += one.calls;
          known.words += one.words;
          known.steps += one.steps;
          known.time += one.time;
        }
        None => self.costs.push(one),
      }
    }
    said.map(|_| ())
  }
}

fn read(module: &[u8]) -> Result<Value, String> {
  serde_json::from_str(&says(module)?).map_err(|error| error.to_string())
}

/// What only the older edition says and what only this one does: findings,
/// things without a verdict, and values that are not in the data.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct Differs {
  pub findings: [usize; 2],
  pub no_verdict: [usize; 2],
  pub not_in_data: [usize; 2],
}

impl Differs {
  /// Of one map more, whatever the order.
  fn add(&mut self, old: &Value, new: &Value) {
    // How much more often each stands in the older one: the same can be there
    // twice.
    let list = |name: &str| {
      let mut more: HashMap<String, i64> = HashMap::new();
      for (said, by) in [(old, 1), (new, -1)] {
        for one in said[name].as_array().into_iter().flatten() {
          let mut one = one.clone();
          // Another edition of a rule says so in each finding.
          if let Some(one) = one.as_object_mut() {
            one.retain(|name, _| name != "version");
          }
          *more.entry(one.to_string()).or_default() += by;
        }
      }
      more
    };
    let mut absent: HashMap<String, i64> = HashMap::new();
    for (said, by) in [(old, 1), (new, -1)] {
      for (column, count) in said["not_in_data"].as_object().into_iter().flatten() {
        *absent.entry(column.clone()).or_default() += by * count.as_i64().unwrap_or(0);
      }
    }
    for (more, sum) in [
      (list("findings"), &mut self.findings),
      (list("gaps"), &mut self.no_verdict),
      (absent, &mut self.not_in_data),
    ] {
      for by in more.into_values() {
        sum[usize::from(by < 0)] += by.unsigned_abs() as usize;
      }
    }
  }
}

fn thing(judged: Judged, map: usize) -> Thing {
  with(|session| {
    let open = session.map();
    let first = judged.ids[0].cast_unsigned();
    Thing {
      ids: judged.ids.iter().filter_map(|&one| named(open, one)).collect(),
      at: open.and_then(|open| Some(open.space().degrees(open.position(first, 0).ok()?))),
      map,
      time: Duration::MAX,
      is_nothing: false,
      size: open.map_or(0, |open| open.ecef(first).len() as u64),
      asked: Asked {
        judged,
        words: vec![0; COUNT],
        again: vec![0; COUNT],
        ..Asked::default()
      },
    }
  })
}

fn name(thing: i32) -> Option<String> {
  with(|session| named(session.map(), thing))
}

fn named(map: Option<&Map>, thing: i32) -> Option<String> {
  let thing = u32::try_from(thing).ok()?;
  Some(map?.ids.name(thing).to_owned())
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::*;

  // tests/profile.mjs also runs the CLI with its ordinary clock. The same
  // modules with one tick before each word and one in it give the same shares
  // on any machine.
  #[test]
  #[ignore = "make test-profile builds the fixtures and runs this test"]
  fn sample_park_rules() {
    use std::fs;
    use std::path::Path;

    use loxodrome_engine::session;
    use loxodrome_host::open_map;

    use crate::stack::{Leaf, Stack};

    let root = Path::new(env!("CARGO_MANIFEST_DIR")).parent().unwrap();
    let park = root.join("tests/park");
    let out = root.join("target/profile");
    let schema = loxodrome_schema::open(park.join("schema.toml").to_str().unwrap())
      .unwrap()
      .json();
    let measures = fs::read(park.join("measures/park-measures.wasm")).unwrap();
    for (name, map) in [
      ("post_near.py", "park"),
      ("post_near.rs", "park"),
      ("post_near.ts", "park"),
      ("chute_drops.py", "chutes"),
    ] {
      let path = out.join("tests/park").join(name);
      let bytes = fs::read(path.with_added_extension("wasm")).unwrap();
      let mut profile = crate::Profile::new(&schema, &[(&bytes, None)], std::slice::from_ref(&measures), 1).unwrap();
      let rows = fs::read_to_string(out.join(format!("{map}.json"))).unwrap();
      let map = open_map(&schema, &rows).unwrap();
      let rule = &mut profile.rules[0].0;
      rule.stacks.weight = 1.0;
      let (result, stacks) = look::steady(std::mem::take(&mut rule.stacks), || rule.watched.all());
      result.unwrap();
      rule.stacks = stacks;
      let asked = rule.watched.asked();
      // The rule's own code and the words have as many ticks each.
      for is_own in [true, false] {
        let of = |one: &&Stack| !one.is_first && (one.leaf == Leaf::Own) == is_own;
        let ticks: f64 = rule.stacks.all.iter().filter(of).map(|one| one.ticks).sum();
        assert_eq!(ticks, asked.words as f64, "{name}, is_own: {is_own}");
      }
      rule.steps = asked.steps;
      rule.judged = asked.judged;
      rule.counted.add(asked, 0);
      rule.runs.push(Duration::from_secs(1));
      let mut each = rule.times(0, &[false, true, false], Duration::ZERO).unwrap();
      rule.count(&mut each).unwrap();
      // The report ranks by time. Let each link take as long as its slide.
      for one in each.values_mut() {
        one.time = Duration::from_nanos(one.asked.gone_through);
      }
      rule.each.extend(each.into_values());
      // One call to nearest_pin costs the same guest fuel on every
      // slide. Check the engine's work for every link, not only the worst.
      if name.starts_with("post_near.") {
        assert_eq!(rule.each.len(), 184);
        let (long, short): (Vec<_>, _) = rule.each.iter().partition(|one| one.ids[0] == "LONG");
        assert_eq!(long.len(), 3);
        for one in long {
          assert_eq!(one.asked.gone_through, 9000);
        }
        for one in short {
          assert_eq!(one.asked.gone_through, 40);
        }
      }
      session::drop_map(map);
      // Python records paths from the checkout, Rust and TypeScript from the
      // schema.
      let source = if name.ends_with(".py") { root } else { &park };
      let (report, flame) = profile.finish(source, &[]);
      let samples = json!({"rule": report["rules"][0], "flame": flame});
      fs::write(path.with_added_extension("samples.json"), samples.to_string()).unwrap();
    }
  }

  #[test]
  fn what_differs_counts_the_same_as_often_as_it_is_there() {
    let one = json!({"thing": "A", "version": 1});
    let old = json!({"findings": [one], "gaps": [{"thing": "B"}], "not_in_data": {"a.b": 3}});
    let mut differs = Differs::default();
    let next = json!({"findings": [{"thing": "A", "version": 2}], "gaps": [{"thing": "B"}], "not_in_data": {"a.b": 3}});
    differs.add(&old, &next);
    assert_eq!(differs, Differs::default());
    differs.add(
      &old,
      &json!({"findings": [one, one], "gaps": [], "not_in_data": {"a.b": 1, "a.c": 4}}),
    );
    let expected = Differs {
      findings: [0, 1],
      no_verdict: [1, 0],
      not_in_data: [2, 4],
    };
    assert_eq!(differs, expected);
  }
}

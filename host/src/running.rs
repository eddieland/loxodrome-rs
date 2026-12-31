//! One start of the module of a rule, with the measurements that it calls.

#[cfg(test)]
mod contract_tests;

use std::collections::HashSet;
use std::time::{Duration, Instant};

use loxodrome_engine::{each_word, session};
use loxodrome_schema::how_to_ask;
use wasmtime::{
  AsContext, AsContextMut, Caller, Engine, Extern, Func, Global, GlobalType, Instance, Linker, Memory, Mutability,
  ResourceLimiter, Store, StoreLimits, StoreLimitsBuilder, Trap, TypedFunc, Val, ValType,
};

use crate::watch::Watch;
use crate::{Code, Diagnostic, Part, STEPS, STEPS_EACH, WithTexts, address, names, said, whole_numbers};

/// Applies to a single expensive judgement and to many repeated searches.
/// A module can use any language, so the hint is conditional.
pub(super) const STEP_HINT: &str = "Check for repeated work. With reachable, each start searches afresh. \
  Use fewer starts if the rule allows, or compute component sizes once for a complete two-way network";

/// Most memory of a module, in bytes.
const MEMORY: usize = 32 << 20;
/// Steps that a word of the core counts for. It works outside of the module,
/// and some leave something there until the next thing.
pub const WORD: u64 = 5_000;
/// Most entries of the tables of a module: functions that it calls by number.
const ENTRIES: usize = 100_000;
/// Where the memory of a module says why it stopped.
const STOPPED: usize = 48;
const WHY: usize = 52;
/// Of that text, in bytes.
const LONGEST_WHY: usize = 300;

/// Totals for one measured export while counting is enabled. Read via
/// [`crate::Rule::costs`]. Durations vary even for equal step counts.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Cost {
  /// Measurement export name, used to combine costs across starts.
  pub name: String,
  /// Invocations accumulated since counting began.
  pub calls: u64,
  /// Core calls inside this measurement. Each uses 5,000 fuel units.
  pub words: u64,
  /// Fuel after subtracting the fixed core charges. Includes metered profile
  /// work.
  pub steps: u64,
  /// Elapsed wall time including the engine calls.
  pub time: Duration,
}

impl Cost {
  pub(crate) fn add(&mut self, other: &Self) {
    self.calls += other.calls;
    self.words += other.words;
    self.steps += other.steps;
    self.time += other.time;
  }
}

/// For one map: it may not know anything of another.
pub struct Running {
  instance: Instance,
  store: Store<State>,
  /// How many times the usual budget it may take.
  times: u32,
  /// Things of the map, and how many calls there were.
  things: usize,
  calls: usize,
  /// Steps that are left, for all that comes.
  left: u64,
  pub(crate) out_of_fuel: bool,
  judge: TypedFunc<(i32, i32), i32>,
  /// Steps of the last call, with so many for each word.
  pub steps: u64,
  /// Words that the last call asked, also from a measurement.
  pub words: u64,
  /// Of the rule, and then of each module that it calls.
  memories: Vec<Memory>,
  watch: Option<Watch>,
}

/// The same for a module of measurements alone, for a rule that is no module.
pub struct Alone {
  store: Store<State>,
  instance: Instance,
  memory: Memory,
  optional_drawings: i32,
  /// The rule that asks, and how many times the usual budget it may take.
  id: String,
  times: u32,
  /// One that stopped may have left anything in its memory.
  stopped: bool,
}

/// What a module left when it stopped: a text, and file and line.
pub type Stopped = (Option<String>, i32);

/// Store data for one running WebAssembly instance. A watch borrows
/// this through a Wasmtime caller. Never carry it across starts.
pub struct State {
  limits: StoreLimits,
  /// Bytes that a module wanted and may not have, for the last thing.
  refused: Option<usize>,
  /// Words that were asked, by the rule or a measurement.
  words: u64,
  costs: Vec<Cost>,
  /// Which of these is running.
  measuring: Option<usize>,
}

impl State {
  /// The measurement that runs now, if they are counted.
  pub fn measurement(&self) -> Option<&str> {
    self.measuring.map(|at| self.costs[at].name.as_str())
  }
}

impl ResourceLimiter for State {
  fn memory_growing(&mut self, now: usize, wanted: usize, most: Option<usize>) -> wasmtime::Result<bool> {
    let may = self.limits.memory_growing(now, wanted, most)?;
    if !may || most.is_some_and(|most| wanted > most) {
      self.refused = Some(wanted);
    }
    Ok(may)
  }

  fn table_growing(&mut self, now: usize, wanted: usize, most: Option<usize>) -> wasmtime::Result<bool> {
    self.limits.table_growing(now, wanted, most)
  }

  fn instances(&self) -> usize {
    self.limits.instances()
  }

  fn tables(&self) -> usize {
    self.limits.tables()
  }

  fn memories(&self) -> usize {
    self.limits.memories()
  }
}

impl Running {
  pub(crate) fn probe(&mut self, name: &str) -> Option<i32> {
    self
      .instance
      .get_global(&mut self.store, name)?
      .get(&mut self.store)
      .i32()
  }

  /// `texts` are their numbers on the open map. `count`: put the host between
  /// the rule and what it calls, to see what that costs.
  pub fn start(
    rule: &Part,
    texts: Vec<i32>,
    measures: &[WithTexts<'_>],
    count: bool,
    times: u32,
    watch: Option<Watch>,
  ) -> Result<Self, String> {
    let engine = rule.module.engine();
    let id = rule.facts["id"].as_str().unwrap_or_default();
    let mut store = store(engine, measures.len() + 1, times)?;
    let mut linker = link(engine, &mut store, rule, texts)?;
    if let Some(watch) = watch {
      (watch.link)(&mut store, &mut linker).map_err(said)?;
    }
    let mut memories = Vec::new();
    for (part, texts) in measures {
      let mut own = link(engine, &mut store, part, texts.clone())?;
      if let Some(watch) = watch {
        (watch.link)(&mut store, &mut own).map_err(said)?;
      }
      let instance = own.instantiate(&mut store, &part.module);
      let instance = instance.map_err(|error| not_started(&store, error, id, times))?;
      // What the rule calls. Another module can have the same name in another
      // edition.
      let called = |name: &&String| part.facts["measures"][*name] == rule.facts["measures"][*name];
      for name in names(&part.facts).filter(called) {
        let made = instance.get_func(&mut store, name);
        let made = made.ok_or_else(|| format!("the module does not export {name}"))?;
        // Leave matching editions linked directly, including all 0.1.0 pairs.
        let made = if part.facts["optional_drawings"] == rule.facts["optional_drawings"] {
          made
        } else {
          let enabled = i32::from(part.facts["optional_drawings"] == true);
          let ty = made.ty(&store);
          Func::new(&mut store, ty, move |mut caller, given, gives| {
            let previous = session::set_optional_drawings(enabled);
            let result = made.call(&mut caller, given, gives);
            session::set_optional_drawings(previous);
            result
          })
        };
        let made = if count { counted(&mut store, name, made) } else { made };
        linker.define(&store, "measure", name, made).map_err(said)?;
      }
      memories.push(memory(&mut store, instance)?);
    }
    let instance = linker.instantiate(&mut store, &rule.module);
    let instance = instance.map_err(|error| not_started(&store, error, id, times))?;
    let judge = instance.get_typed_func(&mut store, "judge").map_err(said)?;
    memories.insert(0, memory(&mut store, instance)?);
    if let Some(watch) = watch {
      (watch.started)(&mut store, instance).map_err(said)?;
    }
    Ok(Self {
      instance,
      store,
      times,
      things: 0,
      calls: 0,
      left: STEPS * u64::from(times),
      out_of_fuel: false,
      judge,
      steps: 0,
      words: 0,
      memories,
      watch,
    })
  }

  /// For a map with so many things. All at the start, so that it does not
  /// matter which of them come first.
  pub fn expect(&mut self, things: usize) {
    self.left = self.allowance(things);
    (self.things, self.calls) = (things, 0);
  }

  fn allowance(&self, things: usize) -> u64 {
    let all = STEPS.saturating_add(STEPS_EACH.saturating_mul(things as u64));
    all.saturating_mul(self.times.into())
  }

  pub(crate) fn charged(&self, cap: Option<u64>) -> u64 {
    self
      .allowance(self.things)
      .min(cap.unwrap_or(u64::MAX))
      .saturating_sub(self.left)
  }

  pub(crate) fn cap(&mut self, steps: u64) {
    self.left = self.left.min(steps);
  }

  pub fn judge(&mut self, first: i32, second: i32) -> Result<i32, String> {
    let one = STEPS * u64::from(self.times);
    let most = self.left.min(one);
    self.calls += 1;
    self.store.data_mut().refused = None;
    self.store.set_fuel(most).map_err(said)?;
    if let Some(watch) = self.watch {
      (watch.begin)([first, second]);
    }
    let before = self.store.data().words;
    let answer = self.judge.call(&mut self.store, (first, second));
    self.words = self.store.data().words - before;
    self.steps = most - self.store.get_fuel().map_err(said)?;
    self.left -= self.steps;
    if let Some(watch) = self.watch {
      let code = answer.as_ref().ok().copied();
      (watch.end)([first, second], code, self.memories[0].data(&self.store));
    }
    answer.map_err(|error| {
      // It could have gone on, had those before it not taken so much.
      self.out_of_fuel = matches!(error.downcast_ref(), Some(Trap::OutOfFuel));
      let slow = most < one && self.out_of_fuel;
      if slow {
        self.slowly()
      } else {
        trapped(error, self.times)
      }
    })
  }

  pub(crate) fn replay(&mut self, pair: [i32; 2], fuel: u64, replay: crate::watch::Replay) {
    if self.store.set_fuel(fuel.min(STEPS * u64::from(self.times))).is_ok() {
      replay(pair, &mut self.store, self.instance);
    }
  }

  /// Reinstantiation after unwinding a blocked import must not refill fuel.
  pub(crate) fn budget(&self) -> (usize, usize, u64) {
    (self.things, self.calls, self.left)
  }
  pub(crate) fn restore_budget(&mut self, budget: (usize, usize, u64)) {
    (self.things, self.calls, self.left) = budget;
  }

  /// Whether the module stopped because its budget was used up: then it can ask
  /// for more.
  pub fn is_used_up(&self) -> bool {
    is_used_up(&self.store)
  }

  /// What it used for the last thing, and how it can have more.
  pub fn how_to_ask(&self, id: &str) -> String {
    let memory: usize = self.memories.iter().map(|one| one.data_size(&self.store)).sum();
    asking(&self.store, id, self.times, self.steps, memory)
  }

  fn slowly(&self) -> String {
    let times = u64::from(self.times);
    let used = (STEPS + STEPS_EACH * self.things as u64) * times - self.left;
    format!(
      "it takes more than {} steps for each thing, on average: {} steps in {} calls, on a map with {} things. \
       {STEP_HINT}",
      STEPS_EACH * times,
      used,
      self.calls,
      self.things
    )
  }

  /// What was asked since the last time that somebody wanted to know.
  pub fn take_costs(&mut self) -> Vec<Cost> {
    let costs = &mut self.store.data_mut().costs;
    let empty = costs.iter().map(|one| Cost {
      name: one.name.clone(),
      ..Cost::default()
    });
    let empty = empty.collect();
    std::mem::replace(costs, empty)
  }

  pub fn bytes<const N: usize>(&self, at: usize) -> Result<[u8; N], Diagnostic> {
    let found = self.memories[0].data(&self.store).get(at..at.saturating_add(N));
    found
      .and_then(|bytes| bytes.try_into().ok())
      .ok_or_else(|| Code::Answer.error(format!("the answer lies at {at}, outside of the memory of the module")))
  }

  pub fn int(&self, at: usize) -> Result<i32, Diagnostic> {
    self.bytes(at).map(i32::from_le_bytes)
  }

  /// Which module stopped by itself, or nothing for the rule, and what it left
  /// about that: a text, and file and line.
  pub fn stopped(&self) -> (Option<usize>, Stopped) {
    let mut all = self.memories.iter().enumerate();
    let found = all.find_map(|(at, memory)| Some((at.checked_sub(1), left(memory.data(&self.store))?)));
    found.unwrap_or_default()
  }
}

/// Why a module stopped that does not say it itself, and what to look for.
fn trapped(error: wasmtime::Error, times: u32) -> String {
  match error.downcast_ref() {
    Some(Trap::OutOfFuel) => format!(
      "it takes more than {} steps for one thing. {STEP_HINT}",
      STEPS * u64::from(times)
    ),
    Some(Trap::UnreachableCodeReached) => format!(
      "it gave up without a reason. Look for something that takes more than {} MB of memory",
      (MEMORY >> 20) * times as usize
    ),
    _ => said(error),
  }
}

impl Alone {
  /// For a rule with this id, which may take so many times the usual budget.
  pub fn start(part: &Part, texts: Vec<i32>, id: &str, times: u32) -> Result<Self, String> {
    let engine = part.module.engine();
    let mut store = store(engine, 1, times)?;
    let linker = link(engine, &mut store, part, texts)?;
    let instance = linker.instantiate(&mut store, &part.module);
    let instance = instance.map_err(|error| not_started(&store, error, id, times))?;
    let memory = memory(&mut store, instance)?;
    Ok(Self {
      store,
      instance,
      memory,
      optional_drawings: i32::from(part.facts["optional_drawings"] == true),
      id: id.to_owned(),
      times,
      stopped: false,
    })
  }

  /// Gives what the function gives, or what it says about why it stopped.
  pub fn call(&mut self, name: &str, given: &[f64]) -> Result<f64, Stopped> {
    let wrong = |text: String| (Some(text), 0);
    if self.stopped {
      return Err(wrong("it stopped before, and does not go on on this map".to_owned()));
    }
    let made = self.instance.get_func(&mut self.store, name);
    let made = made.ok_or_else(|| wrong(format!("there is no {name} in this module")))?;
    let takes: Vec<_> = made.ty(&self.store).params().collect();
    if takes.len() != given.len() {
      return Err(wrong(format!(
        "it takes {} numbers, and got {}",
        takes.len(),
        given.len()
      )));
    }
    let given = takes.iter().zip(given).map(|(kind, &number)| match kind {
      ValType::I32 if f64::from(number as i32) == number => Ok(Val::I32(number as i32)),
      ValType::F64 => Ok(Val::F64(number.to_bits())),
      _ => Err(wrong(format!("it got {number}, which means nothing"))),
    });
    let given = given.collect::<Result<Vec<_>, _>>()?;
    let mut gives = [Val::I32(0)];
    let most = STEPS * u64::from(self.times);
    self.store.set_fuel(most).map_err(|error| wrong(said(error)))?;
    self.store.data_mut().refused = None;
    let previous = session::set_optional_drawings(self.optional_drawings);
    let result = made.call(&mut self.store, &given, &mut gives);
    session::set_optional_drawings(previous);
    if let Err(error) = result {
      self.stopped = session::read_status() != 1;
      let (text, line) = left(self.memory.data(&self.store)).unwrap_or_default();
      let mut why = text.unwrap_or_else(|| trapped(error, self.times));
      if is_used_up(&self.store) {
        let steps = most - self.store.get_fuel().unwrap_or_default();
        let memory = self.memory.data_size(&self.store);
        let asking = asking(&self.store, &self.id, self.times, steps, memory);
        why = format!("{why}. {asking}");
      }
      return Err((Some(why), line));
    }
    Ok(match gives[0] {
      Val::I32(number) => f64::from(number),
      Val::F64(bits) => f64::from_bits(bits),
      _ => return Err(wrong("it gave no number".to_owned())),
    })
  }
}

/// Whether a module stopped because its budget was used up.
fn is_used_up(store: &Store<State>) -> bool {
  store.get_fuel().unwrap_or_default() < WORD || store.data().refused.is_some()
}

/// What was used, and how the rule can have more.
fn asking(store: &Store<State>, id: &str, times: u32, steps: u64, memory: usize) -> String {
  let mega = |bytes: usize| bytes.div_ceil(1 << 20);
  let wanted = store.data().refused;
  let wanted = wanted.map_or(String::new(), |bytes| format!(", and wanted {} MB", mega(bytes)));
  let memory = mega(memory);
  format!(
    "It used {steps} steps for this thing and {memory} MB of memory{wanted}. {}",
    how_to_ask(id, times)
  )
}

/// Why a module does not start. It can want too much memory from the beginning.
fn not_started(store: &Store<State>, error: wasmtime::Error, id: &str, times: u32) -> String {
  match store.data().refused {
    Some(_) => format!("{}. {}", said(error), asking(store, id, times, 0, 0)),
    None => said(error),
  }
}

/// What a module that stopped left in its memory about that, if it did.
fn left(memory: &[u8]) -> Option<Stopped> {
  let int = |at: usize| {
    let bytes = memory.get(at..at + 4).and_then(|bytes| bytes.try_into().ok());
    bytes.map_or(0, i32::from_le_bytes)
  };
  let (line, why) = (int(STOPPED), address(int(WHY)));
  if line == 0 && why == 0 {
    return None;
  }
  let text = memory.get(why..).filter(|_| why > 0).map(|text| {
    let text = &text[..text.len().min(LONGEST_WHY)];
    let end = text.iter().position(|&byte| byte == 0).unwrap_or(text.len());
    String::from_utf8_lossy(&text[..end]).into_owned()
  });
  Some((text, line))
}

/// For so many modules. Each has its own limit on memory.
fn store(engine: &Engine, modules: usize, times: u32) -> Result<Store<State>, String> {
  let limits = StoreLimitsBuilder::new()
    .memories(modules)
    .instances(modules)
    .memory_size(MEMORY * times as usize)
    .tables(modules)
    .table_elements(ENTRIES)
    .build();
  let state = State {
    limits,
    refused: None,
    words: 0,
    costs: Vec::new(),
    measuring: None,
  };
  let mut store = Store::new(engine, state);
  store.limiter(|state| state);
  store.set_fuel(STEPS * u64::from(times)).map_err(said)?;
  Ok(store)
}

fn memory(store: &mut Store<State>, instance: Instance) -> Result<Memory, String> {
  let memory = instance.get_memory(store, "memory");
  memory.ok_or_else(|| "the module exports no memory".to_owned())
}

/// The same function, with the host in between.
fn counted(store: &mut Store<State>, name: &str, made: Func) -> Func {
  let at = store.data().costs.len();
  store.data_mut().costs.push(Cost {
    name: name.to_owned(),
    ..Cost::default()
  });
  let kind = made.ty(&*store);
  Func::new(store, kind, move |mut caller, given, gives| {
    let (steps, words, begin) = (caller.get_fuel()?, caller.data().words, Instant::now());
    caller.data_mut().measuring = Some(at);
    let done = made.call(&mut caller, given, gives);
    let time = begin.elapsed();
    caller.data_mut().measuring = None;
    let words = caller.data().words - words;
    let steps = steps - caller.as_context().get_fuel()? - words * WORD;
    caller.as_context_mut().data_mut().costs[at].add(&Cost {
      name: String::new(),
      calls: 1,
      words,
      steps,
      time,
    });
    done
  })
}

/// Charge 5,000 fuel units before dispatching a core call and add one
/// to the word count. At exactly 5,000 the caller has no fuel left.
///
/// # Errors
/// Fuel is unavailable or the caller cannot pay for this call.
#[inline]
pub fn asked(caller: &mut Caller<'_, State>) -> wasmtime::Result<()> {
  let left = caller.get_fuel()?.checked_sub(WORD);
  caller.set_fuel(left.ok_or(Trap::OutOfFuel)?)?;
  caller.data_mut().words += 1;
  Ok(())
}

fn profile_work(name: &str) -> bool {
  matches!(name, "along_open" | "along_read" | "along_stat" | "along_walk")
}

/// Give the engine the remaining fuel before `along_open`, `along_read`,
/// `along_stat` or `along_walk`. Other calls do nothing. Pair this with
/// [`charge_profile`] after the operation.
///
/// # Errors
/// The caller's fuel could not be read.
#[inline]
pub fn limit_profile(caller: &mut Caller<'_, State>, name: &str) -> wasmtime::Result<()> {
  if profile_work(name) {
    session::along_host_budget(caller.get_fuel()?);
  }
  Ok(())
}

/// Subtract the metered profile work after [`limit_profile`]. Ordinary
/// calls carry only the fixed charge from [`asked`]. Exhaustion sets the
/// remaining fuel to zero before returning the trap.
///
/// # Errors
/// Fuel is unavailable or the operation used more than remained.
#[inline]
pub fn charge_profile(caller: &mut Caller<'_, State>, name: &str) -> wasmtime::Result<()> {
  if profile_work(name) {
    let steps = session::along_steps() as u64;
    let fuel = caller.get_fuel()?;
    caller.set_fuel(fuel.saturating_sub(steps))?;
    if steps > fuel {
      return Err(Trap::OutOfFuel.into());
    }
  }
  Ok(())
}

/// Return a successful import result unchanged. Call immediately after
/// a map read, before any other import can change the status.
///
/// # Errors
/// A blocked judgement or an invalid or expired geometry ticket.
pub fn checked_read<T>(result: T) -> wasmtime::Result<T> {
  match session::read_status() {
    0 => Ok(result),
    1 => Err(wasmtime::Error::msg("blocked map read")),
    _ => Err(wasmtime::Error::msg("invalid or expired geometry view")),
  }
}

/// What a module may ask, and the numbers that it takes: the rest of the core
/// is not for it.
fn link(engine: &Engine, store: &mut Store<State>, part: &Part, texts: Vec<i32>) -> Result<Linker<State>, String> {
  let mut linker: Linker<State> = Linker::new(engine);
  // Adding a measurement should not make every rule pay to link it on
  // every map. A module may import the same word more than once.
  let imports: HashSet<_> = part
    .module
    .imports()
    .filter(|one| one.module() == "core")
    .map(|one| one.name())
    .collect();
  macro_rules! words {
    ($($name:ident($($value:ident: $kind:ty),*) -> $gives:ty;)*) => {
      $(
        if imports.contains(stringify!($name)) {
          linker
            .func_wrap(
              "core",
              stringify!($name),
              |mut caller: Caller<'_, State>, $($value: $kind),*| -> wasmtime::Result<$gives> {
                asked(&mut caller)?;
                limit_profile(&mut caller, stringify!($name))?;
                let result = session::$name($($value),*);
                charge_profile(&mut caller, stringify!($name))?;
                checked_read(result)
              },
            )
            .map_err(said)?;
        }
      )*
    };
  }
  each_word!(words);

  let mut define = |from: &str, at: usize, kind, value| {
    let global = Global::new(&mut *store, GlobalType::new(kind, Mutability::Const), value).map_err(said)?;
    linker
      .define(&*store, from, &at.to_string(), Extern::Global(global))
      .map_err(said)
      .map(|_| ())
  };
  let facts = &part.facts;
  for (at, number) in whole_numbers(&facts["properties"]).into_iter().enumerate() {
    define("property", at, ValType::I32, Val::I32(number))?;
  }
  for (at, covers) in facts["covers"].as_array().into_iter().flatten().enumerate() {
    // A bit for each kind, as a text, because JSON in a page has no such
    // numbers.
    let covers: u64 = covers
      .as_str()
      .and_then(|text| text.parse().ok())
      .ok_or("the core gives no kinds")?;
    define("kind", at, ValType::I64, Val::I64(covers.cast_signed()))?;
  }
  for (at, number) in texts.iter().enumerate() {
    define("text", at, ValType::I32, Val::I32(*number))?;
  }
  linker
    .func_wrap("text", "number", move |at: i32| {
      let known = usize::try_from(at).ok().and_then(|at| texts.get(at));
      known
        .copied()
        .ok_or_else(|| wasmtime::Error::msg(format!("there is no text {at}")))
    })
    .map_err(said)?;
  Ok(linker)
}

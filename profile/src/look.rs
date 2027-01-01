//! What happens while a rule runs. The host calls in here, on the thread of the
//! rule, at the start and end of each judgement and for each word.
//!
//! One look at a time, because each of them makes the others slower: how long
//! each thing takes, which functions are running, and what is asked how often.

pub(crate) mod across;

use std::cell::RefCell;
use std::collections::HashMap;
use std::hash::{BuildHasherDefault, DefaultHasher, Hash};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant};

use loxodrome_engine::each_word;
use loxodrome_engine::map::Map;
use loxodrome_engine::session::{self, with};
use loxodrome_host::{State, Watch, asked};
use wasmtime::{AsContext, AsContextMut, Caller, Instance, Linker, Store, UpdateDeadline};

use crate::lines::Site;
use crate::stack::{Leaf, Stacks};
use crate::words::{COUNT, Takes, number_of, word_at};

/// Goes on with each tick of the clock. All rules that are looked at share it.
static TICK: AtomicU64 = AtomicU64::new(0);

/// What a rule does is looked at so often while it runs.
const EACH: Duration = Duration::from_micros(200);

pub const WATCH: Watch = Watch {
  replay: None,
  failed_example: |_| {},
  link,
  started,
  begin,
  end,
};

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
enum Mode {
  #[default]
  Nothing,
  Times,
  Stacks,
  Counts,
}

/// A link may be written twice. The host reverses the order of subjects
/// in a timing pass, but visits each subject's links in their written order.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct Judged {
  pub ids: [i32; 2],
  index: usize,
}

impl Judged {
  fn next(ids: [i32; 2], previous: Option<Self>) -> Self {
    let index = previous
      .filter(|one| one.ids[0] == ids[0])
      .map_or(0, |one| one.index + 1);
    Self { ids, index }
  }
}

#[derive(Debug, Clone, Copy)]
pub struct Took {
  pub judged: Judged,
  pub time: Duration,
  /// What `judge` gave, or nothing if it stopped.
  pub code: Option<i32>,
  pub emitted: bool,
}

/// How long a rule took for each thing of a map.
#[derive(Debug, Default)]
pub struct Times {
  /// Until the first judgement began.
  pub start: Duration,
  pub all: Vec<Took>,
}

/// What a rule asked for one thing.
#[derive(Debug, Clone, Default)]
pub struct Asked {
  pub judged: Judged,
  /// By the number of the word.
  pub words: Vec<u32>,
  /// Of these, how many were asked before for the same thing with the same
  /// values.
  pub again: Vec<u32>,
  /// Things that it read, each once, and positions that these have.
  pub things: u32,
  pub positions: u64,
  /// Positions that words went through, each time.
  pub gone_through: u64,
}

/// A question that a rule asked for one thing more than once, and from where.
#[derive(Debug, Clone, Copy)]
pub struct Again {
  pub judged: Judged,
  pub word: usize,
  /// The thing that it was about.
  pub of: i32,
  pub times: u32,
  /// Where the second call came from, when known.
  pub site: Option<Site>,
}

type Quick<K, V> = HashMap<K, V, BuildHasherDefault<DefaultHasher>>;

// The history lives for a map. Handles and local loop counts live for
// one judgement. Bound each table, even for one very large judgement.
pub(crate) const QUESTION_LIMIT: usize = 32_768;

fn bounded<'a, K: Hash + Eq, V>(
  table: &'a mut Quick<K, V>,
  key: K,
  initial: V,
  limited: &mut bool,
) -> Option<&'a mut V> {
  if table.len() < QUESTION_LIMIT {
    return Some(table.entry(key).or_insert(initial));
  }
  // Keep recognising old questions. Never recycle a number that another
  // key may still use, e.g. a slice referring to a whole profile.
  let known = table.get_mut(&key);
  *limited |= known.is_none();
  known
}

#[derive(Hash, PartialEq, Eq)]
enum Key {
  Profile(usize),
  Local(usize, Vec<u64>),
}

#[derive(Default)]
struct Look {
  mode: Mode,
  /// Each word takes one tick and the rule one before it, whatever the clock
  /// says.
  #[cfg(test)]
  is_steady: bool,
  begun: Option<Instant>,
  times: Times,
  /// The tick up to which everything is counted.
  seen: u64,
  stacks: Stacks,
  /// Whether the first judgement is over.
  is_warm: bool,
  asked: Vec<Asked>,
  now: Asked,
  across: across::Across,
  /// Each question of this judgement: how often, its word, the thing, and from
  /// where it was asked the second time.
  questions: Quick<Key, (u64, Again)>,
  /// What stands for a place, by its number.
  places: Quick<i32, u64>,
  /// Things for which it is noted from where each question comes.
  closely: Vec<Judged>,
  is_close: bool,
  again: Vec<Again>,
}

thread_local! {
  static LOOK: RefCell<Look> = RefCell::default();
}

fn look<T>(call: impl FnOnce(&mut Look) -> T) -> T {
  LOOK.with_borrow_mut(call)
}

/// Judge with a rule and measure each judgement.
pub fn times<T>(judge: impl FnOnce() -> T) -> (T, Times) {
  look(|look| {
    look.mode = Mode::Times;
    look.times = Times::default();
    look.begun = Some(Instant::now());
  });
  let given = judge();
  (
    given,
    look(|look| {
      look.mode = Mode::Nothing;
      std::mem::take(&mut look.times)
    }),
  )
}

/// Judge with a rule, and look at what it does at each tick. The engine is the
/// one that compiled the rule. What was seen before goes on in `stacks`.
pub fn stacks<T>(engine: &wasmtime::Engine, stacks: Stacks, judge: impl FnOnce() -> T) -> (T, Stacks) {
  look(|look| {
    look.mode = Mode::Stacks;
    look.stacks = stacks;
    look.seen = TICK.load(Ordering::Relaxed);
  });
  let is_done = std::sync::atomic::AtomicBool::new(false);
  let given = std::thread::scope(|scope| {
    scope.spawn(|| {
      // Uneven steps, so that they do not fall in with a loop of the rule.
      let mut dice = 1_u64;
      while !is_done.load(Ordering::Relaxed) {
        dice = dice.wrapping_mul(6_364_136_223_846_793_005).wrapping_add(1);
        std::thread::sleep(EACH / 2 + EACH * (dice >> 56) as u32 / 256);
        TICK.fetch_add(1, Ordering::Relaxed);
        engine.increment_epoch();
      }
    });
    // Also if the rule panics: the clock has to stop.
    let given = std::panic::catch_unwind(std::panic::AssertUnwindSafe(judge));
    is_done.store(true, Ordering::Relaxed);
    given
  });
  let given = given.unwrap_or_else(|panic| std::panic::resume_unwind(panic));
  (
    given,
    look(|look| {
      look.mode = Mode::Nothing;
      std::mem::take(&mut look.stacks)
    }),
  )
}

/// Judge with a rule and count what it asks. For `closely` it is also noted
/// from where, in `stacks`.
pub fn counts<T>(
  closely: Vec<Judged>,
  stacks: Stacks,
  judge: impl FnOnce() -> T,
) -> (T, Vec<Asked>, Vec<Again>, Stacks) {
  look(|look| {
    look.mode = Mode::Counts;
    look.stacks = stacks;
    look.closely = closely;
    look.now = Asked::default();
    look.asked.clear();
    look.again.clear();
  });
  let given = judge();
  let (asked, again, stacks) = look(|look| {
    look.mode = Mode::Nothing;
    look.stacks.repeats_lower_bound |= look.across.limited;
    look.across = across::Across::default();
    (
      std::mem::take(&mut look.asked),
      std::mem::take(&mut look.again),
      std::mem::take(&mut look.stacks),
    )
  });
  (given, asked, again, stacks)
}

fn begin(ids: [i32; 2]) {
  look(|look| match look.mode {
    Mode::Nothing => {}
    Mode::Times => {
      if look.times.all.is_empty() {
        look.times.start = look.begun.map_or(Duration::ZERO, |begun| begun.elapsed());
      }
      look.begun = Some(Instant::now());
    }
    Mode::Stacks => {
      let now = TICK.load(Ordering::Relaxed);
      look.stacks.outside(now - look.seen, !look.is_warm);
      look.seen = now;
    }
    Mode::Counts => {
      look.across.begin();
      look.questions.clear();
      look.places.clear();
      let judged = Judged::next(ids, look.asked.last().map(|one| one.judged));
      look.is_close = look.closely.contains(&judged);
      look.now = Asked {
        judged,
        words: vec![0; COUNT],
        again: vec![0; COUNT],
        ..Asked::default()
      };
    }
  });
}

fn end(ids: [i32; 2], code: Option<i32>, _: &[u8]) {
  look(|look| {
    match look.mode {
      Mode::Nothing => return,
      Mode::Times => {
        let time = look.begun.map_or(Duration::ZERO, |begun| begun.elapsed());
        let emitted = with(|s| s.has_emissions());
        let judged = Judged::next(ids, look.times.all.last().map(|one| one.judged));
        look.times.all.push(Took {
          judged,
          time,
          code,
          emitted,
        });
        return;
      }
      Mode::Stacks => {
        let now = TICK.load(Ordering::Relaxed);
        look.stacks.at_the_end(now - look.seen, !look.is_warm);
        look.is_warm = true;
      }
      Mode::Counts => {
        with(|session| {
          let things = session.touched().to_vec();
          look.now.things = things.len() as u32;
          let positions = |map: &Map| things.iter().map(|&thing| map.ecef(thing).len() as u64).sum();
          look.now.positions = session.map().map_or(0, positions);
        });
        if look.is_close {
          let mut again: Vec<_> = look
            .questions
            .values()
            .map(|&(_, one)| one)
            .filter(|one| one.times > 1)
            .collect();
          again.sort_unstable_by_key(|one| (std::cmp::Reverse(one.times), one.word, one.of));
          look.again.extend(again.into_iter().take(20));
        }
        let now = std::mem::take(&mut look.now);
        look.asked.push(now);
      }
    }
    look.seen = TICK.load(Ordering::Relaxed);
  });
}

fn started(store: &mut Store<State>, instance: Instance) -> wasmtime::Result<()> {
  look(|look| {
    look.is_warm = false;
    look.stacks.started(store, instance);
    Ok(())
  })
}

fn link(store: &mut Store<State>, linker: &mut Linker<State>) -> wasmtime::Result<()> {
  store.set_epoch_deadline(1);
  store.epoch_deadline_callback(|store| {
    LOOK.with(|look| {
      if let Ok(mut look) = look.try_borrow_mut() {
        look.tick(&store, None);
      }
    });
    Ok(UpdateDeadline::Continue(1))
  });
  linker.allow_shadowing(true);
  macro_rules! words {
    ($($name:ident($($value:ident: $kind:ty),*) -> $gives:ty;)*) => {
      $(
        linker.func_wrap(
          "core",
          stringify!($name),
          |mut caller: Caller<'_, State>, $($value: $kind),*| -> wasmtime::Result<$gives> {
            const WORD: usize = number_of(stringify!($name));
            asked(&mut caller)?;
            look(|look| look.before(&mut caller));
            loxodrome_host::limit_profile(&mut caller, stringify!($name))?;
            let start = look(|l| (l.mode == Mode::Counts && !l.closely.is_empty()).then(Instant::now));
            let given = session::$name($($value),*);
            let elapsed = start.map(|t| t.elapsed());
            loxodrome_host::charge_profile(&mut caller, stringify!($name))?;
            look(|look| look.after(&mut caller, WORD, &[$(Number::from($value)),*], Number::from(given), elapsed));
            loxodrome_host::checked_read(given)
          },
        )?;
      )*
    };
  }
  each_word!(words);
  Ok(())
}

/// What a word takes or gives.
#[derive(Clone, Copy)]
enum Number {
  Whole(i32),
  Float(f64),
}
impl From<i32> for Number {
  fn from(value: i32) -> Self {
    Self::Whole(value)
  }
}
impl From<f64> for Number {
  fn from(value: f64) -> Self {
    Self::Float(value)
  }
}

impl Look {
  /// Note what runs now, if the clock went on.
  fn tick(&mut self, store: impl AsContext<Data = State>, word: Option<usize>) {
    if self.mode != Mode::Stacks {
      return;
    }
    let ticks = TICK.load(Ordering::Relaxed) - self.seen;
    if ticks > 0 {
      self
        .stacks
        .take(store, word.map_or(Leaf::Own, Leaf::Word), ticks, !self.is_warm);
      // What the look itself takes is not the rule's.
      self.seen = TICK.load(Ordering::Relaxed);
    }
  }

  /// What went by before this word is the rule's own.
  #[inline]
  fn before(&mut self, caller: &mut Caller<'_, State>) {
    #[cfg(test)]
    if self.is_steady {
      TICK.fetch_add(1, Ordering::Relaxed);
    }
    self.tick(caller.as_context_mut(), None);
  }

  #[inline]
  fn after(
    &mut self,
    caller: &mut Caller<'_, State>,
    word: usize,
    given: &[Number],
    answer: Number,
    elapsed: Option<Duration>,
  ) {
    #[cfg(test)]
    if self.is_steady {
      TICK.fetch_add(1, Ordering::Relaxed);
    }
    match self.mode {
      Mode::Stacks => self.tick(caller.as_context_mut(), Some(word)),
      Mode::Counts => self.count(caller, word, given, answer, elapsed),
      Mode::Nothing | Mode::Times => {}
    }
  }

  fn count(
    &mut self,
    caller: &mut Caller<'_, State>,
    word: usize,
    given: &[Number],
    answer: Number,
    elapsed: Option<Duration>,
  ) {
    // A module can also ask something as it starts, which is for no thing.
    if self.now.words.is_empty() {
      return;
    }
    let about = word_at(word);
    self.now.words[word] += 1;
    let first = match given.first() {
      Some(Number::Whole(first)) => *first,
      _ => -1,
    };
    if let (true, Ok(thing)) = (about.reads_all, u32::try_from(first)) {
      let count = |map: &Map| map.ecef(thing).len() as u64;
      self.now.gone_through += with(|session| session.map().map_or(0, count));
    }
    // A cost-only counter uses just the totals above.
    let Some(time) = elapsed else { return };
    *self.stacks.word_time.entry(word).or_default() += time;
    let question = self.across.observe(self.asked.len(), word, given, answer);
    if let Some(question) = &question {
      let site = self.stacks.here(caller.as_context_mut());
      let count = self.stacks.tally(word, site);
      count.calls += 1;
      if question.repeat {
        count.repeats += 1;
        count.repeated += time;
      }
      if question.id.is_none() {
        count.untracked += 1;
      }
    }

    // Never use a bare handle for a mutable line, or for an input whose
    // origin we could not follow. This also applies to its last vertex,
    // to distances from it and to profiles built from lists of lines.
    let key = if about.name.starts_with("along_") {
      let Some(id) = question.and_then(|q| q.id) else { return };
      Key::Profile(id)
    } else {
      if !about.is_question || about.name == "reading_place" {
        return;
      }
      let mut args = Vec::with_capacity(given.len());
      for (arg, kind) in given.iter().zip(about.takes) {
        args.push(match (arg, kind) {
          (Number::Whole(id), Takes::Thing) if !across::valid(*id) => return,
          (Number::Whole(place), Takes::Place) => {
            let Some(&id) = self.places.get(place) else { return };
            id
          }
          _ => across::bits(arg),
        });
      }
      Key::Local(word, args)
    };
    let of = if about.takes.first() == Some(&Takes::Thing) {
      first
    } else {
      -1
    };
    let initial = Again {
      judged: self.now.judged,
      word,
      of,
      times: 0,
      site: None,
    };
    let next = self.questions.len() as u64;
    let Some((id, entry)) = bounded(&mut self.questions, key, (next, initial), &mut self.across.limited) else {
      return;
    };
    if let (true, Number::Whole(place)) = (about.gives_place, answer)
      && place >= 0
    {
      bounded(&mut self.places, place, *id, &mut self.across.limited);
    }
    entry.times += 1;
    if entry.times > 1 {
      self.now.again[word] += 1;
    }
    if self.is_close && entry.times == 2 {
      entry.site = self.stacks.here(caller.as_context_mut());
    }
  }
}

/// As [`stacks`], with one tick before each word and one in it instead of a
/// clock. Nothing else in the process may look at a rule meanwhile.
#[cfg(test)]
pub fn steady<T>(stacks: Stacks, judge: impl FnOnce() -> T) -> (T, Stacks) {
  look(|look| {
    look.mode = Mode::Stacks;
    look.is_steady = true;
    look.stacks = stacks;
    look.seen = TICK.load(Ordering::Relaxed);
  });
  let given = judge();
  let stacks = look(|look| {
    look.mode = Mode::Nothing;
    look.is_steady = false;
    std::mem::take(&mut look.stacks)
  });
  (given, stacks)
}

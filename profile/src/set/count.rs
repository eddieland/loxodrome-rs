//! Looks on while the rules of a set run: once to count, and some more times
//! with a clock around each word. Both only read, and neither is there when
//! anybody else judges.

use std::cell::RefCell;
use std::hint::black_box;
use std::time::Instant;

use loxodrome_engine::each_word;
use loxodrome_engine::session::{self, with};
use loxodrome_host::{Host, State, Watch, asked};
use wasmtime::{Caller, Config, Instance, Linker, Store};

use super::is_search;
use super::repeats::{Asked, Key, Spot};
use crate::words::{COUNT, number_of};

const WATCH: Watch = Watch {
  link,
  started,
  begin,
  end,
  replay: None,
  failed_example: |_| {},
};

/// A host that compiles as the ordinary one does and calls in here.
///
/// # Errors
/// This computer cannot run modules.
pub fn host() -> Result<Host, String> {
  Host::watched(Config::new(), WATCH)
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
enum Mode {
  #[default]
  Off,
  Counts,
  Clock,
}

/// What a rule asked.
#[derive(Debug, Default)]
pub struct Counts {
  /// By the number of the word.
  pub words: Vec<u64>,
  pub judged: u64,
  /// The first one, and one more after each gap that broke off a judgement.
  pub starts: u64,
  /// Each search, in order, as long as there was room.
  pub searches: Vec<Asked>,
  /// More searches than there was room for.
  pub left_out: u64,
}

/// How long that took, in nanoseconds, each with the clock in it.
#[derive(Debug, Default)]
pub struct Times {
  /// By the number of the word.
  pub words: Vec<u64>,
  /// Each search, in the order of [`Counts::searches`].
  pub searches: Vec<u32>,
  /// Between the end of a judgement and the beginning of the next.
  pub around: u64,
  pub arounds: u64,
  /// In judgements, with everything that they ask.
  pub inside: u64,
  /// From the start to the first judgement.
  pub before: u64,
  /// After the last one.
  pub after: u64,
}

#[derive(Default)]
struct Seen {
  mode: Mode,
  counts: Counts,
  times: Times,
  /// How many searches to remember.
  room: usize,
  judged: i32,
  /// The last start, begin or end.
  last: Option<Instant>,
  has_judged: bool,
  has_restarted: bool,
}

thread_local! {
  static SEEN: RefCell<Seen> = RefCell::default();
}

fn seen<T>(call: impl FnOnce(&mut Seen) -> T) -> T {
  SEEN.with_borrow_mut(call)
}

/// Judge once and count. `room` is for how many searches.
pub fn counts<T>(room: usize, judge: impl FnOnce() -> T) -> (T, Counts) {
  seen(|seen| {
    *seen = Seen {
      mode: Mode::Counts,
      room,
      ..Seen::default()
    };
    seen.counts.words = vec![0; COUNT];
  });
  let given = judge();
  (given, seen(|seen| std::mem::take(seen).counts))
}

/// Judge once with the clock. `searches` is how many of them were remembered.
pub fn times<T>(searches: usize, judge: impl FnOnce() -> T) -> (T, Times) {
  seen(|seen| {
    *seen = Seen {
      mode: Mode::Clock,
      room: searches,
      ..Seen::default()
    };
    seen.times.words = vec![0; COUNT];
    seen.times.searches.reserve(searches);
  });
  let given = judge();
  let times = seen(|seen| {
    let after = seen.last.map_or(0, |last| last.elapsed().as_nanos() as u64);
    let mut times = std::mem::take(seen).times;
    times.after = after;
    times
  });
  (given, times)
}

/// What the clock shows for no work at all, in nanoseconds.
pub fn clock() -> f64 {
  let mut rounds: Vec<_> = (0..64)
    .map(|_| {
      let all: u128 = (0..256).map(|_| black_box(Instant::now()).elapsed().as_nanos()).sum();
      all as f64 / 256.0
    })
    .collect();
  super::bounds::median(&mut rounds)
}

fn started(_: &mut Store<State>, _: Instance) -> wasmtime::Result<()> {
  seen(|seen| {
    seen.counts.starts += 1;
    seen.has_restarted = seen.has_judged;
    if seen.mode == Mode::Clock {
      seen.last = Some(Instant::now());
    }
  });
  Ok(())
}

fn begin(ids: [i32; 2]) {
  seen(|seen| match seen.mode {
    Mode::Off => {}
    Mode::Counts => {
      seen.counts.judged += 1;
      seen.judged = ids[0];
    }
    Mode::Clock => {
      let since = seen.last.map_or(0, |last| last.elapsed().as_nanos() as u64);
      if !seen.has_judged {
        seen.times.before = since;
      } else if !seen.has_restarted {
        seen.times.around += since;
        seen.times.arounds += 1;
      }
      seen.has_judged = true;
      seen.has_restarted = false;
      seen.last = Some(Instant::now());
    }
  });
}

fn end(_: [i32; 2], _: Option<i32>, _: &[u8]) {
  seen(|seen| {
    if seen.mode == Mode::Clock {
      seen.times.inside += seen.last.map_or(0, |last| last.elapsed().as_nanos() as u64);
      seen.last = Some(Instant::now());
    }
  });
}

fn link(_: &mut Store<State>, linker: &mut Linker<State>) -> wasmtime::Result<()> {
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
            loxodrome_host::limit_profile(&mut caller, stringify!($name))?;
            let begun = Instant::now();
            let given = session::$name($($value),*);
            let took = begun.elapsed().as_nanos() as u64;
            loxodrome_host::charge_profile(&mut caller, stringify!($name))?;
            seen(|seen| seen.after(WORD, took, &[$(f64::from($value)),*], f64::from(given)));
            loxodrome_host::checked_read(given)
          },
        )?;
      )*
    };
  }
  each_word!(words);
  Ok(())
}

impl Seen {
  fn after(&mut self, word: usize, took: u64, given: &[f64], answer: f64) {
    let is_search = is_search(session::WORDS[word]);
    match self.mode {
      Mode::Off => {}
      Mode::Clock => {
        self.times.words[word] += took;
        if is_search && self.times.searches.len() < self.room {
          self.times.searches.push(u32::try_from(took).unwrap_or(u32::MAX));
        }
      }
      Mode::Counts => {
        self.counts.words[word] += 1;
        if !is_search {
        } else if self.counts.searches.len() == self.room {
          self.counts.left_out += 1;
        } else if let &[from, kinds, within] = given {
          self.counts.searches.push(asked_for(
            word,
            self.judged,
            [from as i32, kinds as i32],
            within,
            answer as i32,
          ));
        }
      }
    }
  }
}

/// What a search looked for, and from where. One that failed has no key, since
/// it found nothing that could serve another.
fn asked_for(word: usize, judged: i32, [from, kinds]: [i32; 2], within: f64, answer: i32) -> Asked {
  let is_place = session::WORDS[word].starts_with("near_place");
  let (spot, kinds, found) = with(|session| {
    // A point and the place where it is are the same spot.
    let spot = if is_place {
      session.position(from)
    } else {
      let point = session.map().filter(|map| map.ecef(from as u32).len() == 1);
      point.and_then(|map| map.position(from as u32, 0).ok())
    };
    let spot = spot.map(|spot| Spot::Place(spot.lon_ndeg, spot.lat_ndeg));
    let kinds = session.list(kinds).filter(|_| answer >= 0);
    (
      spot.or_else(|| (!is_place).then_some(Spot::Thing(from))),
      kinds.map(|kinds| kinds.iter().fold(0_u64, |all, &kind| all | 1 << (kind as u64 % 64))),
      session.list(answer).map_or(0, <[f64]>::len),
    )
  });
  let key = spot.zip(kinds).map(|(spot, kinds)| Key {
    word,
    // The search has read this place already, so asking again changes nothing.
    thing: if is_place { session::place_thing(from) } else { from },
    spot,
    kinds,
  });
  Asked {
    key,
    spot,
    judged,
    within,
    found: found as u32,
  }
}

//! What a rule says about one thing, and how a module leaves it for its host:
//! see `contract.md`.

use std::cell::RefCell;

use crate::map::{Known, NoVerdict, Place, Reason, Thing};
use crate::quantity::Value;
use crate::rule::Rule;

#[cfg(all(feature = "explain", target_arch = "wasm32"))]
#[used]
#[unsafe(link_section = ".debug_lox")]
static MARKED: [u8; 1] = *b"1";

#[cfg(feature = "explain")]
thread_local! {
  static FILE: std::cell::Cell<&'static str> = const {std::cell::Cell::new("")};
}

#[derive(Debug, Clone, Copy)]
enum Bound {
  Search,
  On(i32, Reason, i32),
}

/// What a rule measured. The engine compares it with the limit.
#[derive(Debug, Clone)]
pub struct Measured<T> {
  #[cfg(feature = "explain")]
  location: &'static std::panic::Location<'static>,
  value: Option<T>,
  bound: Option<Bound>,
  place: Option<Place>,
  shown: Vec<(&'static str, Place)>,
}

/// What `judge` gives back.
pub type Judged<T> = Known<Measured<T>>;

/// So much. A finding points at the first position of what is judged.
#[cfg_attr(feature = "explain", track_caller)]
pub const fn measured<T: Value>(value: T) -> Measured<T> {
  Measured {
    #[cfg(feature = "explain")]
    location: std::panic::Location::caller(),
    value: Some(value),
    place: None,
    shown: Vec::new(),
    bound: None,
  }
}

/// There is nothing to measure here, so it passes, whatever the limit is.
///
/// # Errors
/// Never. It stands where a rule ends.
pub const fn nothing<T>() -> Judged<T> {
  Ok(Measured {
    #[cfg(feature = "explain")]
    location: std::panic::Location::caller(),
    value: None,
    place: None,
    shown: Vec::new(),
    bound: None,
  })
}

#[cfg(feature = "explain")]
fn mark(at: &std::panic::Location<'_>) {
  let source = [FILE.get(), "words.rs"]
    .iter()
    .position(|own| !own.is_empty() && at.file().ends_with(own));
  let location = source
    .filter(|_| at.line() <= 0xffff)
    .map_or(0, |i| (i as i32) << 16 | at.line() as i32);
  put(56, location);
}

impl<T> Measured<T> {
  /// The true value could be greater.
  ///
  /// # Panics
  /// If empty or already bounded.
  pub fn lower_bound(self, reason: Reason, about: impl Thing) -> Self {
    self.limit(Bound::On(1, reason, about.number()))
  }
  /// The true value could be smaller.
  ///
  /// # Panics
  /// If empty or already bounded.
  pub fn upper_bound(self, reason: Reason, about: impl Thing) -> Self {
    self.limit(Bound::On(-1, reason, about.number()))
  }

  /// A lower bound from completed searches after [crate::near_if_covered] gave
  /// `None`.
  ///
  /// # Panics
  /// If empty or already bounded.
  pub fn so_far(self) -> Self {
    self.limit(Bound::Search)
  }

  fn limit(mut self, bound: Bound) -> Self {
    assert!(
      self.bound.is_none() && self.value.is_some(),
      "give one bound on a measurement"
    );
    self.bound = Some(bound);
    self
  }
  #[track_caller]
  fn send_bound(&self) {
    let result = match self.bound {
      Some(Bound::Search) => crate::core::search_bound(),
      Some(Bound::On(direction, reason, subject)) => crate::core::rule_bound(direction, reason as i32, subject),
      None => return,
    };
    assert_eq!(result, 0, "invalid bound");
  }

  /// Where a finding points.
  pub fn at(mut self, place: impl Into<crate::Ground>) -> Self {
    self.place = Some(place.into().0);
    self
  }
  /// Another place that a finding shows. Its name stands in `shows` of the
  /// rule.
  pub fn show(mut self, name: &'static str, place: impl Into<crate::Ground>) -> Self {
    self.shown.push((name, place.into().0));
    self
  }
}

impl<T: Value> Rule<T> {
  /// Give one measurement per other thing. Finish with [`nothing`].
  ///
  /// # Panics
  /// If a measurement is empty, repeats a thing, or shows an undeclared label.
  #[track_caller]
  pub fn emit(&self, other: impl Thing, one: Measured<T>) {
    self.stage(other.number(), one);
  }

  /// Keep a missing read on this partner alone.
  ///
  /// # Panics
  /// As for [Self::emit], or if callbacks are nested.
  #[track_caller]
  pub fn emit_with(&self, other: impl Thing, measure: impl FnOnce() -> Judged<T>) {
    self.scoped(other, -1, measure);
  }

  /// Distinguish several measurements along the judged thing.
  ///
  /// # Panics
  /// As for [Self::emit_with], or if the station belongs to another thing.
  #[track_caller]
  pub fn emit_at(&self, other: impl Thing, along: impl Into<crate::Ground>, measure: impl FnOnce() -> Judged<T>) {
    self.scoped(other, along.into().0.number(), measure);
  }

  #[track_caller]
  fn scoped(&self, other: impl Thing, along: i32, measure: impl FnOnce() -> Judged<T>) {
    assert_eq!(crate::core::emit_begin(other.number(), along), 0, "invalid emission");
    match measure() {
      Ok(one) => self.stage(-1, one),
      Err(gap) => {
        #[cfg(all(feature = "explain", target_arch = "wasm32"))]
        mark(gap.location);
        let [reason, about, subject, property] = gap.said;
        assert_eq!(
          crate::core::emit_gap(reason, about, subject, property),
          0,
          "invalid emission gap"
        );
      }
    }
  }

  #[track_caller]
  fn stage(&self, other: i32, one: Measured<T>) {
    #[cfg(all(feature = "explain", target_arch = "wasm32"))]
    mark(one.location);
    one.send_bound();
    let value = one.value.expect("emit needs a measurement");
    let place = one.place.map_or(-1, Place::number);
    assert_eq!(
      crate::core::emit(other, value.base(), place),
      0,
      "invalid or repeated measurement in emit"
    );
    for (name, place) in one.shown {
      let label = self
        .shows
        .iter()
        .position(|&label| label == name)
        .expect("list the name in shows");
      assert_eq!(
        crate::core::emit_show(label as i32, place.number()),
        0,
        "invalid place in emit"
      );
    }
  }
}

/// Round a measurement to a whole count, with halves away from zero.
///
/// # Errors
/// NaN or infinity gives an arithmetic gap on `thing`.
///
/// # Panics
/// A finite count outside the signed 64-bit range overflows.
#[cfg_attr(feature = "explain", track_caller)]
pub fn checked_round(value: f64, thing: impl Thing) -> Known<i64> {
  if !value.is_finite() {
    return Err(NoVerdict::on(Reason::Arithmetic, thing));
  }
  let rounded = value.round();
  // i64::MAX rounds up to 2^63 as an f64. The upper bound is exclusive.
  let end = -(i64::MIN as f64);
  assert!((-end..end).contains(&rounded), "rounded count overflows i64");
  Ok(rounded as i64)
}

/// Divide two numbers for a judgement before rounding the result.
///
/// # Errors
/// A zero denominator gives an arithmetic gap on `thing`.
#[cfg_attr(feature = "explain", track_caller)]
pub fn divide(numerator: f64, denominator: f64, thing: impl Thing) -> Known<f64> {
  if denominator == 0.0 {
    return Err(NoVerdict::on(Reason::Arithmetic, thing));
  }
  Ok(numerator / denominator)
}

/// Take a square root for a judgement.
///
/// # Errors
/// A negative number gives an arithmetic gap on `thing`.
#[cfg_attr(feature = "explain", track_caller)]
pub fn square_root(value: f64, thing: impl Thing) -> Known<f64> {
  if value < 0.0 {
    return Err(NoVerdict::on(Reason::Arithmetic, thing));
  }
  Ok(value.sqrt())
}

/// Take the natural logarithm for a judgement.
///
/// # Errors
/// A nonpositive number gives an arithmetic gap on `thing`.
#[cfg_attr(feature = "explain", track_caller)]
pub fn logarithm(value: f64, thing: impl Thing) -> Known<f64> {
  if value <= 0.0 {
    return Err(NoVerdict::on(Reason::Arithmetic, thing));
  }
  Ok(value.ln())
}

/// A function that judges a thing, or both ends of a link.
pub trait Judge<T, Taken> {
  /// The kind that it takes first.
  const FIRST: &'static str;
  /// Numbers of the kinds that the other end can be, if it takes one.
  const SECOND: Option<&'static [i32]>;
  /// # Errors
  /// Nobody knows.
  fn judge(&self, first: i32, second: i32) -> Judged<T>;
}

impl<T, A: Thing, F: Fn(A) -> Judged<T>> Judge<T, (A,)> for F {
  const FIRST: &'static str = A::TABLE;
  const SECOND: Option<&'static [i32]> = None;
  fn judge(&self, first: i32, _second: i32) -> Judged<T> {
    self(A::at(first))
  }
}

impl<T, A: Thing, B: Thing, F: Fn(A, B) -> Judged<T>> Judge<T, (A, B)> for F {
  const FIRST: &'static str = A::TABLE;
  const SECOND: Option<&'static [i32]> = Some(B::KINDS);
  fn judge(&self, first: i32, second: i32) -> Judged<T> {
    self(A::at(first), B::at(second))
  }
}

// Where a module leaves its answer. The linker puts the stack below everything
// else, and it grows down, so nothing else lies here before the stack is full.
const VALUE: usize = 16;
const PLACE: usize = 24;
const SHOWN: usize = 28;
const REASON: usize = 32;
const STOPPED: usize = 48;
const WHY: usize = 52;

fn put<T>(at: usize, value: T) {
  // SAFETY: only a module gets here, whose words are there. The bytes 16 to 56
  // belong to the contract. A debug build also reserves 56..60.
  // One thread runs at a time.
  unsafe { std::ptr::with_exposed_provenance_mut::<T>(at).write_volatile(value) }
}

/// Judge one thing in a module, leave the answer, and give its code. `file`:
/// that of the rule, to say where it stopped.
pub fn run<T: Value, Taken>(
  file: &'static str,
  rule: &Rule<T>,
  judge: impl Judge<T, Taken>,
  first: i32,
  second: i32,
) -> i32 {
  watch(file);
  #[cfg(feature = "explain")]
  FILE.set(file);
  let said = match judge.judge(first, second) {
    Ok(said) => said,
    Err(why) => {
      #[cfg(feature = "explain")]
      mark(why.location);
      why
        .said
        .iter()
        .enumerate()
        .for_each(|(at, part)| put(REASON + 4 * at, *part));
      return 2;
    }
  };
  let Some(value) = said.value else { return 1 };
  #[cfg(feature = "explain")]
  mark(said.location);
  said.send_bound();
  if T::NAME.is_empty() {
    put(VALUE, value.base() as i64);
  } else {
    put(VALUE, value.base());
  }
  put(PLACE, said.place.map_or(-1, Place::number));
  let shown = said.shown.iter().map(|(name, place)| {
    let label = rule.shows.iter().position(|one| one == name);
    let label = label.expect("a rule lists in `shows` what it shows");
    Shown {
      label: label as i32,
      place: place.number(),
      ..Shown::default()
    }
  });
  put(SHOWN, list(shown.collect()));
  0
}

/// A place that a finding shows, as the contract has it.
#[repr(C)]
#[derive(Clone, Copy, Default)]
struct Shown {
  label: i32,
  empty: i32,
  place: i32,
  end: i32,
}

/// Where the list of them begins.
#[repr(C)]
struct List {
  count: i32,
  empty: i32,
  first: *const Shown,
}

/// The address of a list that stays until the next answer.
fn list(shown: Vec<Shown>) -> i32 {
  thread_local! {
    static KEPT: RefCell<(Vec<Shown>, Box<List>)> =
      RefCell::new((Vec::new(), Box::new(List { count: 0, empty: 0, first: std::ptr::null() })));
  }
  if shown.is_empty() {
    return 0;
  }
  KEPT.with_borrow_mut(|(all, list)| {
    *all = shown;
    (list.count, list.first) = (all.len() as i32, all.as_ptr());
    std::ptr::from_ref::<List>(list).expose_provenance() as i32
  })
}

/// If the rule panics, leave the number of the file and 16 bits for the line,
/// and what it said.
pub(crate) fn watch(file: &'static str) {
  static ONCE: std::sync::Once = std::sync::Once::new();
  ONCE.call_once(|| {
    std::panic::set_hook(Box::new(move |said| {
      if let Some(text) = said.payload_as_str() {
        let text = [text.as_bytes(), &[0]].concat().leak();
        put(WHY, text.as_ptr().addr() as i32);
      }
      let Some(at) = said.location() else { return };
      let number = [file, "words.rs"].iter().position(|own| at.file().ends_with(own));
      if let Some(number) = number {
        put(STOPPED, (number as i32) << 16 | at.line() as i32 & 0xffff);
      }
    }));
  });
}

#[cfg(test)]
mod tests {
  use super::*;
  use crate::AnyThing;

  #[test]
  fn a_nonfinite_measurement_cannot_round_to_a_pass() {
    let thing = AnyThing::at(7);
    for value in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
      assert_eq!(
        checked_round(value, thing),
        Err(NoVerdict::on(Reason::Arithmetic, thing))
      );
    }
    for (value, count) in [(0.0, 0), (2.5, 3), (-2.5, -3), (i64::MIN as f64, i64::MIN)] {
      assert_eq!(checked_round(value, thing), Ok(count));
    }
  }

  #[test]
  #[should_panic(expected = "rounded count overflows i64")]
  fn rounding_cannot_saturate_at_the_upper_bound() {
    let _ = checked_round(i64::MAX as f64, AnyThing::at(0));
  }
}

//! Measurements in modules of their own: how a value goes from one module to
//! another, for whoever calls one and for whoever makes one. `lox-schema`
//! prints what is called and what is made.

use crate::map::{Area, Known, Line, NoVerdict, Place, Point, Reason, Thing};
use crate::quantity::Length;
// `answer` and `core` stand at the end, where a test takes their place.

#[doc = "From here on a number is a line that a measurement made. It is gone at the\nnext judgement."]
const MADE: i32 = 1 << 30;

/// Wire values reserve distinct codes for a gap and explicit absence.
pub trait Raw: Copy {
  /// An unanswered read, −1 for handles or NaN for real values.
  const UNKNOWN: Self;
  /// Explicit absence, −2 for handles or positive infinity for real values.
  const NONE: Self;
  /// Compare sentinel bits. All NaN payloads denote an unanswered read.
  fn is(self, other: Self) -> bool;
}

impl Raw for i32 {
  const UNKNOWN: Self = -1;
  const NONE: Self = -2;
  fn is(self, other: Self) -> bool {
    self == other
  }
}

impl Raw for f64 {
  const UNKNOWN: Self = Self::NAN;
  const NONE: Self = Self::INFINITY;
  fn is(self, other: Self) -> bool {
    self.to_bits() == other.to_bits() || (self.is_nan() && other.is_nan())
  }
}
/// Encode a measurement argument or reply as a scalar or list handle.
pub trait Passed: Sized {
  /// `i32` for handles and flags. `f64` for quantities and counts.
  type Raw: Raw;
  #[doc = include_str!("docs/measure-out.md")]
  fn out(self) -> Self::Raw;
  #[doc = include_str!("docs/measure-back.md")]
  fn back(raw: Self::Raw) -> Self;
}
/// A number of the engine, which has none below 0.
fn sound(number: i32) -> i32 {
  assert!(number >= 0, "a measurement gave {number}, which means nothing");
  number
}

fn finite(count: f64) -> f64 {
  assert!(count.is_finite(), "a measurement gave {count}, which is no number");
  count
}

/// Below 2^53, from where on not each one is an `f64`.
fn whole(count: f64) -> f64 {
  let is_whole = count.fract() == 0.0 && count.abs() < 9_007_199_254_740_992.0;
  assert!(is_whole, "a measurement takes or gives a whole number, and not {count}");
  count
}

impl Passed for Place {
  type Raw = i32;
  fn out(self) -> i32 {
    self.number()
  }
  fn back(raw: i32) -> Self {
    Self::of(sound(raw))
  }
}

impl<T: Thing> Passed for T {
  type Raw = i32;
  fn out(self) -> i32 {
    self.number()
  }
  fn back(raw: i32) -> Self {
    let thing = Self::at(sound(raw));
    // The numbers of all kinds look the same.
    let is_one = T::KINDS.is_empty() || T::KINDS.contains(&core::kind(raw));
    assert!(is_one, "a measurement gave a thing that is no {}", T::TABLE);
    assert!(
      raw < MADE || core::position_count(raw) > 1,
      "a measurement gave a line that is gone"
    );
    thing
  }
}

impl Passed for bool {
  type Raw = i32;
  fn out(self) -> i32 {
    self.into()
  }
  fn back(raw: i32) -> Self {
    assert!([0, 1].contains(&raw), "a measurement gave {raw} for yes or no");
    raw == 1
  }
}

impl Passed for f64 {
  type Raw = Self;
  fn out(self) -> Self {
    finite(self)
  }
  fn back(raw: Self) -> Self {
    finite(raw)
  }
}

impl Passed for i64 {
  type Raw = f64;
  fn out(self) -> f64 {
    whole(self as f64)
  }
  fn back(raw: f64) -> Self {
    whole(raw) as Self
  }
}

impl<T: Passed> Passed for Option<T> {
  type Raw = T::Raw;
  fn out(self) -> T::Raw {
    self.map_or(T::Raw::NONE, T::out)
  }
  fn back(raw: T::Raw) -> Self {
    (!raw.is(T::Raw::NONE)).then(|| T::back(raw))
  }
}

/// How a value lies in a list, where everything is an `f64`.
trait Entry: Raw {
  fn wide(self) -> f64;
  fn narrow(wide: f64) -> Self;
}

impl Entry for i32 {
  fn wide(self) -> f64 {
    self.into()
  }
  fn narrow(wide: f64) -> Self {
    let number = wide as Self;
    assert!(
      f64::from(number) == wide,
      "a measurement gave {wide} in a list, which means nothing"
    );
    number
  }
}

impl Entry for f64 {
  fn wide(self) -> f64 {
    self
  }
  fn narrow(wide: f64) -> Self {
    wide
  }
}

fn list<T: Passed<Raw: Entry>>(all: impl IntoIterator<Item = T>) -> i32 {
  let list = core::list_new();
  for one in all {
    assert!(core::list_add(list, one.out().wide()) > 0, "a list takes no such entry");
  }
  list
}

#[allow(private_bounds)] // Only what this file passes is an entry.
impl<T: Passed<Raw: Entry>> Passed for Vec<T> {
  type Raw = i32;
  fn out(self) -> i32 {
    list(self)
  }
  fn back(raw: i32) -> Self {
    let count = core::list_count(sound(raw));
    assert!(count >= 0, "a measurement gave the number of no list");
    let entry = |at| T::back(Entry::narrow(core::list_at(raw, at)));
    (0..count).map(entry).collect()
  }
}

#[allow(private_bounds)]
impl<T: Passed<Raw: Entry> + Copy> Passed for &[T] {
  type Raw = i32;
  fn out(self) -> i32 {
    list(self.iter().copied())
  }
  fn back(_raw: i32) -> Self {
    panic!("whoever makes a measurement takes a `Vec`")
  }
}

/// Clear the last reason before decoding a reply. Null differs from a gap.
///
/// # Errors
/// An unknown sentinel forwards the reason supplied by the measurement.
///
/// # Panics
/// No host, malformed result or unknown sentinel without a reason.
pub fn measured<T: Passed>(ask: impl FnOnce() -> T::Raw) -> Known<T> {
  // Nobody should get the reason of something that went wrong before.
  core::why();
  let raw = ask();
  if raw.is(T::Raw::UNKNOWN) {
    let why = core::why();
    assert!(why >= 0, "a measurement gave no value, and did not say why");
    return Err(NoVerdict::as_said(why));
  }
  Ok(T::back(raw))
}

/// A row excludes itself from its search. A position has no exclusion.
pub trait Around {
  #[doc = "Radius in micrometres. −1 for failure, −2 if uncovered.\n\n# Panics\nA native call has no map."]
  fn near<const IF_COVERED: bool, const DRAWN: bool>(self, kinds: i32, within: f64) -> i32;
}

impl Around for Place {
  fn near<const IF_COVERED: bool, const DRAWN: bool>(self, kinds: i32, within: f64) -> i32 {
    if DRAWN {
      core::near_place_drawn(self.number(), kinds, within)
    } else if IF_COVERED {
      core::near_place_if_covered(self.number(), kinds, within)
    } else {
      core::near_place(self.number(), kinds, within)
    }
  }
}

impl<T: Thing> Around for T {
  fn near<const IF_COVERED: bool, const DRAWN: bool>(self, kinds: i32, within: f64) -> i32 {
    if DRAWN {
      core::near_thing_drawn(self.number(), kinds, within)
    } else if IF_COVERED {
      core::near_thing_if_covered(self.number(), kinds, within)
    } else {
      core::near_thing(self.number(), kinds, within)
    }
  }
}

/// Find the requested kind within an **inclusive** plan radius.
/// The nearest comes first, then the lower id in UTF-8 byte order.
/// A thing skips itself. A place can find its owner. Touching or
/// overlapping drawings have distance zero. Unlocated neighbours leave
/// the matches available but turn a pass into a gap. See [`near_drawn`].
#[doc = include_str!("docs/measure-near.md")]
/// # Errors
/// No drawing, missing data, inadequate coverage or insufficient reach
/// left after following a link.
///
/// # Panics
/// A native call, a kind without schema numbers, an invalid centre or
/// radius, or searching beyond the declared [`Rule::reach`](crate::Rule::reach).
pub fn near<T: Thing>(to: impl Around, within: Length) -> Known<impl ExactSizeIterator<Item = T>> {
  Ok(search::<T, false, false>(to, within)?.expect("ordinary search"))
}

/// Search only the drawn members of a kind. An undrawn neighbour
/// cannot prevent a pass. The centre still needs a drawing.
///
/// # Errors
/// As for [`near`], including missing tables and inadequate coverage.
///
/// # Panics
/// As for [`near`].
pub fn near_drawn<T: Thing>(to: impl Around, within: Length) -> Known<impl ExactSizeIterator<Item = T>> {
  Ok(search::<T, false, true>(to, within)?.expect("ordinary search"))
}

/// A survey edge gives `Ok(None)`. A covered but empty circle gives
/// `Ok(Some(iterator))` with zero hits. Stop before counting an uncovered
/// circle. Only use [`Measured::so_far`](crate::Measured::so_far) if
#[doc = "later searches could only increase the count. Otherwise keep the gap.\n\n# Errors"]
/// Other gaps as for [`near`], including an omitted table.
///
/// # Panics
/// As for [`near`].
pub fn near_if_covered<T: Thing>(to: impl Around, within: Length) -> Known<Option<impl ExactSizeIterator<Item = T>>> {
  search::<T, true, false>(to, within)
}

fn search<T: Thing, const IF_COVERED: bool, const DRAWN: bool>(
  to: impl Around,
  within: Length,
) -> Known<Option<Neighbours<T>>> {
  assert!(!T::KINDS.is_empty(), "`near` finds a kind of the schema");
  let kinds = list(T::KINDS.iter().map(|&kind| i64::from(kind)));
  core::why();
  let found = to.near::<IF_COVERED, DRAWN>(kinds, within.out());
  if found == -2 {
    return Ok(None);
  }
  if found < 0 {
    let why = core::why();
    assert!(why >= 0, "near needs a place from this judgement to search {within:?}");
    return Err(NoVerdict::as_said(why));
  }
  Ok(Some(Neighbours(found, 0, std::marker::PhantomData::<T>)))
}

// Asking for the size needs more evidence than taking the nearest item.
struct Neighbours<T>(i32, i32, std::marker::PhantomData<T>);

impl<T: Thing> Iterator for Neighbours<T> {
  type Item = T;
  fn next(&mut self) -> Option<T> {
    let raw = core::list_at(self.0, self.1);
    if raw.is_nan() {
      return None;
    }
    self.1 += 1;
    Some(T::back(raw as i32))
  }

  fn size_hint(&self) -> (usize, Option<usize>) {
    let left = (core::list_count(self.0) - self.1).max(0) as usize;
    (left, Some(left))
  }
}

impl<T: Thing> ExactSizeIterator for Neighbours<T> {}

/// Decode one module argument. Lists become owned vectors.
///
/// # Panics
/// As for [`Passed::back`].
pub fn taken<T: Passed>(raw: T::Raw) -> T {
  T::back(raw)
}

#[doc = include_str!("docs/measure-made.md")]
pub fn made<T: Passed>(make: impl FnOnce() -> Known<T>) -> T::Raw {
  answer::watch("lib.rs");
  match make() {
    Ok(value) => value.out(),
    Err(why) => {
      let [reason, about, subject, property] = why.said;
      assert!(
        core::unknown(reason, about, subject, property) >= 0,
        "there is no such reason"
      );
      T::Raw::UNKNOWN
    }
  }
}

impl AnyLine {
  /// Make a temporary line in iteration order. Heights round to whole
  /// micrometres. It expires at the next judgement. Building costs one
  #[doc = "engine call per place. It cannot centre a [`near`] search.\n"]
  /// This is the 0.1.0 constructor. It accepts coincident places, keeps
  /// pins without routes and reports missing heights on the judged thing.
  /// Use [`line_through`] for a checked path with source evidence.
  ///
  /// # Errors
  /// `too_short` if any place is over 20 km by chord from the first.
  /// The total path may be longer.
  ///
  /// # Panics
  /// A native call, fewer than two places or a stale place.
  pub fn through(places: impl IntoIterator<Item = Place>) -> Known<Self> {
    let line = core::line_new();
    core::why();
    for place in places {
      if core::line_add(line, place.number()) < 0 {
        let why = core::why();
        assert!(why >= 0, "a place of another judgement");
        return Err(NoVerdict::as_said(why));
      }
    }
    assert!(core::position_count(line) > 1, "a line has two positions or more");
    Ok(Self(line))
  }
}

/// Make a temporary line in iteration order. Heights round to whole
/// micrometres. It expires at the next judgement. Building costs one
/// engine call per place and one check of the whole line.
/// A [`near`] search cannot start on it or its places.
/// A pin retains the route. A missing height names the source drawing.
///
/// # Errors
/// `too_short` if all places coincide on the plan grid or any place
/// is over 20 km by chord from the first.
/// The total path may be longer.
///
/// # Panics
/// A native call, fewer than two places or a stale place.
pub fn line_through(places: impl IntoIterator<Item = Place>) -> Known<AnyLine> {
  let line = core::line_new();
  let mut first = None;
  let mut count = 0;
  for place in places {
    count = core::line_extend(line, place.number(), place.number());
    if count < 0 {
      let why = core::why();
      assert!(why >= 0, "a place of another judgement");
      return Err(NoVerdict::as_said(why));
    }
    first.get_or_insert(place.number());
  }
  assert!(count > 1, "a line needs at least two places");
  if core::line_has_extent(line) != 1 {
    return Err(NoVerdict::about(Reason::TooShort, core::place_thing(first.unwrap())));
  }
  Ok(AnyLine(line))
}

macro_rules! any {
  ($($(#[$about:meta])* $name:ident: $shape:ident;)*) => {
    $(
      $(#[$about])*
      #[derive(Debug, Clone, Copy, PartialEq, Eq)]
      pub struct $name(i32);

      impl $name {
        /// Erase the schema kind without copying the drawing. The handle
        /// still expires with its owner. It cannot select a kind in [`near`].
        pub fn of(thing: impl $shape) -> Self {
          Self(thing.number())
        }
      }

      impl Thing for $name {
        const TABLE: &'static str = "";
        const KINDS: &'static [i32] = &[];
        fn at(number: i32) -> Self {
          Self(number)
        }
        fn number(self) -> i32 {
          self.0
        }
      }
      any!($name $shape);
    )*
  };
  ($name:ident Thing) => {};
  ($name:ident $shape:ident) => {
    impl $shape for $name {}
  };
}

any! {
  /// Untyped row for measurements shared across schemas.
  AnyThing: Thing;
  /// Single-position argument with no schema-specific properties.
  AnyPoint: Point;
  /// Path argument or temporary result of [`Self::through`].
  AnyLine: Line;
  /// Closed drawing with the [`Area`] operations and no named properties.
  AnyArea: Area;
}

#[cfg(test)]
mod tests {
  use std::panic::catch_unwind;

  use super::*;
  use crate::{Length, mm};

  fn refused<T: Passed>(raw: T::Raw) -> bool {
    catch_unwind(std::panic::AssertUnwindSafe(|| T::back(raw))).is_err()
  }

  #[test]
  fn what_means_something_comes_back() {
    assert!(bool::back(1) && !bool::back(0) && Option::<bool>::back(-2).is_none());
    assert_eq!((i64::back(-3.0), f64::back(-0.5)), (-3, -0.5));
    assert_eq!(Length::back(mm(2.0).out()), mm(2.0));
    assert_eq!(Option::<Length>::back(f64::INFINITY), None);
    // A number of -2 is one, and no "none".
    assert_eq!(Option::<f64>::back(-2.0), Some(-2.0));
    assert_eq!(<i32 as Entry>::narrow(7.0), 7);
  }

  #[test]
  fn anything_else_stops() {
    assert!(refused::<bool>(2) && refused::<bool>(-2) && refused::<Option<bool>>(-3));
    assert!(refused::<Place>(-2) && refused::<Option<Place>>(-3) && refused::<AnyLine>(-1));
    for count in [f64::INFINITY, f64::NEG_INFINITY, f64::NAN] {
      assert!(refused::<f64>(count) && refused::<Length>(count) && refused::<i64>(count));
    }
    assert!(refused::<Option<Length>>(f64::NEG_INFINITY));
    assert!(refused::<i64>(0.5) && refused::<i64>(1e300));
    for wide in [0.5, -0.5, 1e10, f64::NAN, f64::INFINITY] {
      assert!(catch_unwind(|| <i32 as Entry>::narrow(wide)).is_err(), "{wide}");
    }
    assert!(catch_unwind(|| f64::NAN.out()).is_err() && catch_unwind(|| i64::MAX.out()).is_err());
  }
}

#[cfg(not(all(test, feature = "contract-tests")))]
use crate::{answer, core};
#[cfg(all(test, feature = "contract-tests"))]
mod contract_tests;
#[cfg(all(test, feature = "contract-tests"))]
use contract_tests::{answer, core};

//! Measurements in modules of their own: how a value goes from one module to
//! another, for whoever calls one and for whoever makes one. `lox-schema`
//! prints what is called and what is made.

use crate::map::{Area, Known, Line, NoVerdict, Place, Point, Thing};
use crate::quantity::Length;
use crate::{answer, core};

/// From here on a number is a line that a measurement made. It is gone at the
/// next judgement.
const MADE: i32 = 1 << 30;

/// What stands for "not known" and for "none" in an answer.
pub trait Raw: Copy {
  const UNKNOWN: Self;
  const NONE: Self;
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

/// What goes from one module to another.
pub trait Passed: Sized {
  type Raw: Raw;
  fn out(self) -> Self::Raw;
  /// # Panics
  /// If it means nothing: then the other module has a fault, and no number is
  /// better than a wrong one.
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

/// Ask a measurement.
///
/// # Errors
/// Nobody knows, for the reason that it said.
///
/// # Panics
/// If it gives something that means nothing, or no reason.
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

/// What one can look around: a place or a thing.
pub trait Around {
  /// Ask the engine for everything so near.
  fn near(self, kinds: i32, within: f64) -> i32;
}

impl Around for Place {
  fn near(self, kinds: i32, within: f64) -> i32 {
    core::near_place(self.number(), kinds, within)
  }
}

impl<T: Thing> Around for T {
  fn near(self, kinds: i32, within: f64) -> i32 {
    core::near_thing(self.number(), kinds, within)
  }
}

/// Everything of a kind that is so near to a place or a thing, seen from above,
/// the nearest first. Between two that are as near, the lower id decides. A
/// thing does not find itself, but a place finds the thing that it is on. What
/// lies in an area is not away from it at all.
///
/// # Errors
/// The thing has no positions, or it lies so far from what is judged that the
/// `reach` of the rule does not cover this.
///
/// # Panics
/// If the rule does not say with `reach` that it looks so far, or if this is no
/// kind of the schema.
pub fn near<T: Thing>(to: impl Around, within: Length) -> Known<impl ExactSizeIterator<Item = T>> {
  assert!(!T::KINDS.is_empty(), "`near` finds a kind of the schema");
  let kinds = list(T::KINDS.iter().map(|&kind| i64::from(kind)));
  core::why();
  let found = to.near(kinds, within.out());
  if found < 0 {
    let why = core::why();
    assert!(why >= 0, "near needs a place from this judgement to search {within:?}");
    return Err(NoVerdict::as_said(why));
  }
  Ok(Neighbours(found, 0, std::marker::PhantomData::<T>))
}

/// Minimum clearance from a point to lines that do not list it. Ties in
/// the unit of the limit share a pin on the point.
///
/// # Errors
/// A search cannot be completed. An uncertain minimum goes to the judge
/// as a lower bound so a passing distance can still settle the question.
///
/// # Panics
/// Requires a forward list on a line, a minimum length limit and enough reach.
pub fn nearest_unlinked<T: Point>(
  point: T,
  link: crate::declare::Property<crate::declare::Several<T>>,
  within: Length,
) -> answer::Judged<Length> {
  core::why();
  let found = core::nearest_unlinked(point.number(), within.out(), link.number);
  if found < 0 {
    let why = core::why();
    assert!(
      why >= 0,
      "nearest_unlinked needs a forward list, a minimum length and sufficient reach"
    );
    return Err(NoVerdict::as_said(why));
  }
  if core::list_count(found) == 0 {
    return answer::nothing();
  }
  Ok(answer::measured(Length::of_base(core::list_at(found, 0))).at(Place::of(core::list_at(found, 1) as i32)))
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

/// What a module of measurements gets, as its function takes it.
pub fn taken<T: Passed>(raw: T::Raw) -> T {
  T::back(raw)
}

/// Make a measurement in a module: what its function gives, for whoever called.
///
/// # Panics
/// If there is no such reason, or the number is not finite.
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
  /// A line that is not on the map, through these places. Each keeps its
  /// height. It is gone when the rule has judged.
  ///
  /// # Errors
  /// `too_short` if one lies more than 20 km from the first, as no line on a
  /// map is that long.
  ///
  /// # Panics
  /// If there are fewer than two.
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

macro_rules! any {
  ($($(#[$about:meta])* $name:ident: $shape:ident;)*) => {
    $(
      $(#[$about])*
      #[derive(Debug, Clone, Copy, PartialEq, Eq)]
      pub struct $name(i32);

      impl $name {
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
  /// A thing of a kind that a measurement does not say.
  AnyThing: Thing;
  /// The same at one position.
  AnyPoint: Point;
  /// The same for a line.
  AnyLine: Line;
  /// The same for an area.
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

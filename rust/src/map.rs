//! Things on a map, what can be measured on them, and what nobody knows.

use crate::core;
use crate::quantity::Length;

/// Why there is no verdict, in the order of `contract.md`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Reason {
  MissingValue,
  MissingLink,
  MissingThing,
  MissingHeight,
  TooShort,
  NotInData,
  /// A checked arithmetic operation has no result for this input.
  Arithmetic = 8,
  /// The author knows this particular case cannot be measured.
  CannotMeasure = 9,
  /// The walk reached its declared horizon.
  Horizon = 10,
}

/// What the subject of a [`NoVerdict`] is.
const A_THING: i32 = 1;
const A_PROPERTY: i32 = 2;
/// The reason that a measurement gave. Its number is the subject.
const SAID: i32 = 6;

/// Nobody knows. `?` hands it on, and the rule has no verdict.
#[derive(Debug, Clone, Copy, Eq)]
pub struct NoVerdict {
  #[cfg(feature = "explain")]
  pub(crate) location: &'static std::panic::Location<'static>,
  /// As the contract has them, in its order.
  pub(crate) said: [i32; 4],
}

// Enabling line information must never change a rule's equality tests.
impl PartialEq for NoVerdict {
  fn eq(&self, other: &Self) -> bool {
    self.said == other.said
  }
}

impl NoVerdict {
  /// This thing does not allow one.
  #[cfg_attr(feature = "explain", track_caller)]
  pub fn on(reason: Reason, thing: impl Thing) -> Self {
    Self::about(reason, thing.number())
  }
  #[cfg_attr(feature = "explain", track_caller)]
  pub(crate) fn about(reason: Reason, thing: i32) -> Self {
    #[cfg(all(feature = "explain", target_arch = "wasm32"))]
    core::fault(std::panic::Location::caller().line() as i32);
    Self {
      #[cfg(feature = "explain")]
      location: std::panic::Location::caller(),
      said: [reason as i32, A_THING, thing, 0],
    }
  }
  /// What a measurement said, by its number.
  pub(crate) const fn as_said(number: i32) -> Self {
    Self {
      #[cfg(feature = "explain")]
      location: std::panic::Location::caller(),
      said: [SAID, 0, number, 0],
    }
  }
}

/// What the data says, or why nobody knows.
pub type Known<T> = Result<T, NoVerdict>;

/// A place on a thing: a drawn position, or one between two of them.
#[derive(Debug, Clone, Copy)]
pub struct Place(i32);

impl Place {
  pub(crate) const fn of(number: i32) -> Self {
    Self(number)
  }
  pub(crate) fn number(self) -> i32 {
    self.0
  }
  /// Straight to another place, or the minimum distance to a whole drawing.
  pub fn distance_to<T: Destination>(self, other: T) -> T::Distance {
    other.distance_from_place(self)
  }
}

/// A place gives a length directly. A drawing may be missing or out of range.
pub trait Destination {
  type Distance;
  #[doc(hidden)]
  fn distance_from_place(self, place: Place) -> Self::Distance;
  #[doc(hidden)]
  fn distance_from_thing(self, thing: impl Thing) -> Known<Length>;
}

impl<T: Thing> Destination for T {
  type Distance = Known<Length>;
  fn distance_from_place(self, place: Place) -> Self::Distance {
    crate::measure::measured(|| core::distance_to_thing(place.0, self.number()))
  }
  fn distance_from_thing(self, thing: impl Thing) -> Known<Length> {
    crate::measure::measured(|| core::thing_distance(thing.number(), self.number()))
  }
}

macro_rules! positions {
  ($($position:ty),*) => {$(
    impl Destination for $position {
      type Distance = Length;
      fn distance_from_place(self, place: Place) -> Length {
        Length::of_base(core::place_distance(place.0, crate::Ground::from(self).0.number()))
      }
      fn distance_from_thing(self, thing: impl Thing) -> Known<Length> {
        thing.distance_from_place(crate::Ground::from(self).0)
      }
    }
  )*};
}
positions!(Place, crate::Ground, crate::Surveyed, crate::MaybeSurveyed);

// Keep the method on the shape traits, so a rule importing Line still has it.
macro_rules! distance {
  () => {
    /// Minimum plan distance. Areas include their interiors.
    ///
    /// # Errors
    /// A drawing is missing or too far away for a local plane.
    fn distance_to(self, other: impl Destination) -> Known<Length> {
      other.distance_from_thing(self)
    }
  };
}

/// A thing of one kind, or of the kinds below it.
pub trait Thing: Copy + 'static {
  /// Name of the kind in the data.
  const TABLE: &'static str;
  #[doc(hidden)]
  const DRAWING: Option<(&'static str, &'static str)> = None;
  /// Numbers of the kinds that it can be.
  const KINDS: &'static [i32];
  fn at(number: i32) -> Self;
  fn number(self) -> i32;
  /// Does this end own the pair in a symmetric search?
  fn precedes(self, other: impl Thing) -> bool {
    core::precedes(self.number(), other.number()) == 1
  }

  /// Was this forward list supplied, even if empty?
  fn knows<K: Thing>(self, link: crate::declare::Property<crate::declare::Several<K>>) -> bool {
    core::written(self.number(), link.number) >= 0
  }

  /// Count entries of a forward list without following the links.
  ///
  /// # Errors
  /// The list is unknown.
  fn written<K: Thing>(self, link: crate::declare::Property<crate::declare::Several<K>>) -> Known<i64> {
    match core::written(self.number(), link.number) {
      ..0 => Err(missing(Reason::MissingLink, self.number(), link.number)),
      n => Ok(n.into()),
    }
  }

  /// Whether this link names the given thing, without reading its other
  /// targets.
  ///
  /// # Errors
  /// The list of ids is unknown or too short.
  fn links_to<L: crate::declare::Leads>(self, link: crate::declare::Property<L>, other: impl Thing) -> Known<bool> {
    match core::links_to(self.number(), link.number, other.number()) {
      ..0 => Err(missing(Reason::MissingLink, self.number(), link.number)),
      answer => Ok(answer != 0),
    }
  }
  /// Let a finding name this too. What is judged is always named.
  fn name_in_finding(self) {
    core::name(self.number());
  }
}

/// A thing at one position.
pub trait Point: Thing {
  distance!();
  fn place(self) -> Place {
    Place(core::place_on(self.number(), 0))
  }
}

fn drawn(thing: impl Thing) -> impl Iterator<Item = Place> {
  (0..core::position_count(thing.number())).map(move |at| Place(core::place_on(thing.number(), at)))
}

/// A thing with two positions or more, in the order in which they were drawn.
pub trait Line: Thing {
  distance!();
  fn start(self) -> Place {
    Place(core::place_on(self.number(), 0))
  }
  fn end(self) -> Place {
    Place(core::place_on(self.number(), -1))
  }
  /// Every drawn position.
  fn places(self) -> impl Iterator<Item = Place> {
    drawn(self)
  }
  /// Along the line, seen from above.
  fn length(self) -> Length {
    Length::of_base(core::line_length(self.number()))
  }
  /// Its nearest place, seen from above, also between two drawn positions.
  ///
  /// # Errors
  /// It lies too far away to measure on a plane.
  fn nearest(self, place: Place) -> Known<Place> {
    let found = core::line_nearest(self.number(), place.0);
    if found < 0 {
      return Err(NoVerdict::on(Reason::TooShort, self));
    }
    Ok(Place(found))
  }
}

/// A thing with a border: three positions or more, the first of which closes
/// it.
pub trait Area: Thing {
  distance!();
  /// Its corners: every drawn position. The last one is joined to the first.
  fn places(self) -> impl Iterator<Item = Place> {
    drawn(self)
  }
  /// Whether a place lies in it. Its border belongs to it.
  fn holds(self, place: Place) -> bool {
    core::area_holds(self.number(), place.0) == 1
  }
  /// Its size, seen from above.
  fn square_meters(self) -> f64 {
    core::area_size(self.number())
  }
}

/// A value that the engine keeps as a number.
pub trait Held: Sized {
  fn held(count: f64) -> Self;
}

impl Held for f64 {
  fn held(count: f64) -> Self {
    count
  }
}

impl Held for i64 {
  fn held(count: f64) -> Self {
    count as Self
  }
}

impl Held for bool {
  fn held(count: f64) -> Self {
    count != 0.0
  }
}

fn missing(reason: Reason, thing: i32, property: i32) -> NoVerdict {
  NoVerdict {
    #[cfg(feature = "explain")]
    location: std::panic::Location::caller(),
    said: [reason as i32, A_PROPERTY, thing, property],
  }
}

/// A number that can be none.
///
/// # Errors
/// The data does not say.
pub fn maybe<T: Held>(thing: i32, property: i32) -> Known<Option<T>> {
  let count = core::number_of(thing, property);
  if count.is_nan() {
    return Err(missing(Reason::MissingValue, thing, property));
  }
  Ok(count.is_finite().then(|| T::held(count)))
}

/// A number.
///
/// # Errors
/// The data does not say.
pub fn known<T: Held>(thing: i32, property: i32) -> Known<T> {
  maybe(thing, property)?.ok_or_else(|| missing(Reason::MissingValue, thing, property))
}

/// Which of these texts it is, or none. They are counted from `first` in the
/// list of all texts of the schema.
///
/// # Errors
/// The data does not say.
pub fn maybe_one_of<T: Copy>(thing: i32, property: i32, first: i32, all: &[T]) -> Known<Option<T>> {
  match core::text_of(thing, property) {
    -1 => Err(missing(Reason::MissingValue, thing, property)),
    -2 => Ok(None),
    found => {
      let number = |at: usize| core::number(first + at as i32);
      let at = (0..all.len()).find(|&at| number(at) == found);
      Ok(Some(all[at.expect("the engine takes only these texts")]))
    }
  }
}

/// Which of these texts it is.
///
/// # Errors
/// The data does not say.
pub fn one_of<T: Copy>(thing: i32, property: i32, first: i32, all: &[T]) -> Known<T> {
  maybe_one_of(thing, property, first, all)?.ok_or_else(|| missing(Reason::MissingValue, thing, property))
}

fn target<T: Thing>(thing: i32, property: i32, at: i32) -> Known<T> {
  let other = core::link_at(thing, property, at);
  if T::KINDS.contains(&core::kind(other)) {
    return Ok(T::at(other));
  }
  Err(NoVerdict::about(Reason::MissingThing, other))
}

/// The one thing that a property leads to, or none.
///
/// # Errors
/// The data does not say, or the thing is not on the map.
pub fn maybe_linked<T: Thing>(thing: i32, property: i32) -> Known<Option<T>> {
  match core::link_count(thing, property) {
    ..0 => Err(missing(Reason::MissingLink, thing, property)),
    0 => Ok(None),
    1.. => target(thing, property, 0).map(Some),
  }
}

/// The one thing that a property leads to.
///
/// # Errors
/// As [`maybe_linked`], and there is none.
pub fn linked<T: Thing>(thing: i32, property: i32) -> Known<T> {
  maybe_linked(thing, property)?.ok_or_else(|| missing(Reason::MissingLink, thing, property))
}

/// All things that a property leads to.
///
/// # Errors
/// The data does not say, or has fewer than `at_least`, or one of them is not
/// on the map.
pub fn several<T: Thing>(thing: i32, property: i32, at_least: i32) -> Known<Vec<T>> {
  let count = core::link_count(thing, property);
  if count < at_least {
    return Err(missing(Reason::MissingLink, thing, property));
  }
  (0..count).map(|at| target(thing, property, at)).collect()
}

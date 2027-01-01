//! Things on a map, what can be measured on them, and what nobody knows.

use crate::core;
use crate::quantity::Length;

/// Why there is no verdict, in the order of `contract.md`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Reason {
  /// A scalar or choice was omitted. An explicit optional null is known.
  MissingValue,
  /// The link list is absent or shorter than the schema requires.
  MissingLink,
  /// A named target has no row of the requested kind.
  MissingThing,
  /// A required endpoint of the interpolation was never surveyed.
  MissingHeight,
  /// No usable stretch, including a query outside the local plane.
  TooShort,
  /// The requested observation falls outside the available data.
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

/// A gap with a reason and subject. Propagate it with `?`. The `explain`
#[doc = "feature records a location but equality compares only the four words\nsent to the host."]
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
  #[doc = include_str!("docs/map-on.md")]
  #[cfg_attr(feature = "explain", track_caller)]
  pub fn on(reason: Reason, thing: impl Thing) -> Self {
    Self::about(reason, thing.number())
  }
  // Inlined, the calls of several lines can become one, which then has no line.
  #[cfg_attr(feature = "explain", track_caller, inline(never))]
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

/// A successful read or the reason to stop this judgement.
/// For `Known<Option<T>>`, `Ok(None)` means a known absence.
/// `Err` means the answer is unknown. Avoid defaulting it to zero.
pub type Known<T> = Result<T, NoVerdict>;

#[doc = include_str!("docs/map-Place.md")]
#[derive(Debug, Clone, Copy)]
pub struct Place(i32);

impl Place {
  pub(crate) const fn of(number: i32) -> Self {
    Self(number)
  }
  pub(crate) fn number(self) -> i32 {
    self.0
  }
  #[doc = include_str!("docs/map-distance_to.md")]
  pub fn distance_to<T: Destination>(self, other: T) -> T::Distance {
    other.distance_from_place(self)
  }
}

/// A place gives a length directly. A drawing may be missing or out of range.
pub trait Destination {
  /// `Length` to a position, `Known<Length>` to a drawing.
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
    /// Minimum plan distance before rounding a pin. Contact, containment
    /// and self-distance give zero. For two outlines the search can visit
    /// every pair of edges. No search reach is needed.
    #[doc = "\n# Errors\nA drawing is missing or too far away for a local plane.\n\n# Panics"]
    /// The native build has no engine.
    fn distance_to(self, other: impl Destination) -> Known<Length> {
      other.distance_from_thing(self)
    }
  };
}

/// Whether there is a plan, regardless of the heights. Omissions and nulls
/// give false without a gap.
///
/// # Panics
/// A native call has no map.
pub fn is_drawn(thing: impl Thing) -> bool {
  core::drawing_state(thing.number(), -1) == 1
}

/// A generated row handle. Import this trait for link counts and
/// `precedes`. The handle is local to the map. Keep no handle across
/// judgements. Engine operations on all shape traits panic natively.
pub trait Thing: Copy + 'static {
  /// Schema table name. An erased handle uses the empty string.
  const TABLE: &'static str;
  #[doc(hidden)]
  const DRAWING: Option<(&'static str, &'static str)> = None;
  /// Accepted schema kind numbers. An erased handle has an empty list.
  const KINDS: &'static [i32];
  /// Wrap an engine row number. Generated kinds do no lookup here.
  /// A guessed number can invalidate the judgement on the next read.
  fn at(number: i32) -> Self;
  /// Transient row number for generated calls. Use [`Self::precedes`]
  /// for stable ordering, even after editing a map.
  fn number(self) -> i32;
  /// Strict UTF-8 byte order on ids. Equal ids return false. For a
  #[doc = "symmetric test emit only from the earlier end to avoid duplicates.\n\n# Panics\nA native call has no map."]
  fn precedes(self, other: impl Thing) -> bool {
    core::precedes(self.number(), other.number()) == 1
  }
  /// A supplied drawing (even null) or forward list (even empty) is known.
  ///
  /// # Panics
  /// A native call has no map.
  fn knows<T: crate::declare::Probe>(self, property: crate::declare::Property<T>) -> bool {
    T::known(self.number(), property.number)
  }
  /// Count ids, including repeats and absent targets. An empty list gives zero.
  #[doc = "\n# Errors\nThe forward list was omitted.\n\n# Panics\nA native call has no map."]
  fn written<K: Thing>(self, link: crate::declare::Property<crate::declare::Several<K>>) -> Known<i64> {
    match core::written(self.number(), link.number) {
      ..0 => Err(missing(Reason::MissingLink, self.number(), link.number)),
      n => Ok(n.into()),
    }
  }
  #[doc = "Whether this link names the given thing, without reading its other\ntargets.\n\n# Errors"]
  #[doc = "Unknown or short list, or wrong target kind.\n\n# Panics\nA native call has no map."]
  fn links_to<L: crate::declare::Leads>(self, link: crate::declare::Property<L>, other: impl Thing) -> Known<bool> {
    match core::links_to(self.number(), link.number, other.number()) {
      ..0 => Err(missing(Reason::MissingLink, self.number(), link.number)),
      answer => Ok(answer != 0),
    }
  }
  #[doc = "Name a related row once. Temporary lines are ignored.\n\n# Panics\nA native call has no map."]
  fn name_in_finding(self) {
    core::name(self.number());
  }
}
/// A row with one position. Use [`Self::place`] to include it in a search.
pub trait Point: Thing {
  distance!();
  /// The sole drawn position. Use the row as a search centre to skip
  #[doc = "itself and the position as a centre to include it.\n\n# Panics\nA native call has no map."]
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
  #[doc = "First drawn position, even when a profile reverses the line.\n\n# Panics\nA native call has no map."]
  fn start(self) -> Place {
    Place(core::place_on(self.number(), 0))
  }
  #[doc = "Last drawn position. It may coincide with the first on a loop.\n\n# Panics\nA native call has no map."]
  fn end(self) -> Place {
    Place(core::place_on(self.number(), -1))
  }
  #[doc = "Include repeated vertices in order. One read per vertex.\n\n# Panics\nA native call has no map."]
  fn places(self) -> impl Iterator<Item = Place> {
    drawn(self)
  }
  /// Sum consecutive Earth chords in metres and scale once to
  #[doc = "micrometres. Scans all vertices. An upright edge adds zero.\n\n# Panics\nA native call has no map."]
  fn length(self) -> Length {
    Length::of_base(core::line_length(self.number()))
  }
  #[doc = include_str!("docs/map-nearest.md")]
  fn nearest(self, place: Place) -> Known<Place> {
    let found = core::line_nearest(self.number(), place.0);
    if found < 0 {
      return Err(NoVerdict::on(Reason::TooShort, self));
    }
    Ok(Place(found))
  }
}
#[doc = "At least three vertices. The engine closes the last edge to the first."]
pub trait Area: Thing {
  distance!();
  #[doc = "Visit the drawn vertices once each, in order. Closure adds no vertex.\n\n# Panics\nA native call has no map."]
  fn places(self) -> impl Iterator<Item = Place> {
    drawn(self)
  }
  /// Include the border, even along retraced edges. Each crossing
  #[doc = "toggles the interior. Beyond 20 km from the first vertex return false.\n\n# Panics\nA native call has no map."]
  fn holds(self, place: Place) -> bool {
    core::area_holds(self.number(), place.0) == 1
  }
  /// Even-odd fill in square metres. A twice-traced loop has zero
  #[doc = "area. Crossing edges may require quadratic work.\n\n# Panics\nA native call has no map."]
  fn square_meters(self) -> f64 {
    core::area_size(self.number())
  }
}
/// Decode a numeric column using its generated Rust type.
pub trait Held: Sized {
  /// Decode a schema-checked base value. Integers use the Rust float
  /// cast and any nonzero value stands for true.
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
/// Decode a finite base value, or `None` for infinity.
#[doc = "\n# Errors\nNaN records an omitted field as `MissingValue`.\n\n# Panics\nRequires a WebAssembly host."]
pub fn maybe<T: Held>(thing: i32, property: i32) -> Known<Option<T>> {
  let count = core::number_of(thing, property);
  if count.is_nan() {
    return Err(missing(Reason::MissingValue, thing, property));
  }
  Ok(count.is_finite().then(|| T::held(count)))
}
/// Read a required numeric value with the column's base unit.
#[doc = "\n# Errors\nAn omitted or null field gives `MissingValue`.\n\n# Panics\nRequires a WebAssembly host."]
pub fn known<T: Held>(thing: i32, property: i32) -> Known<T> {
  maybe(thing, property)?.ok_or_else(|| missing(Reason::MissingValue, thing, property))
}
/// A free text on the current map. Compare its exact UTF-8 spelling.
/// Handles must not be saved across maps.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Text(i32);

/// The part sought in a [`Text`]. Pass a string slice or another map value.
pub enum TextPattern<'a> {
  /// A text read from this map.
  Field(Text),
  /// UTF-8 supplied by the rule.
  Literal(&'a str),
}

impl From<Text> for TextPattern<'_> {
  fn from(value: Text) -> Self {
    Self::Field(value)
  }
}

impl<'a> From<&'a str> for TextPattern<'a> {
  fn from(value: &'a str) -> Self {
    Self::Literal(value)
  }
}

impl Text {
  /// Test for a substring. Either operand over 4096 bytes leaves a gap.
  pub fn contains<'a>(self, part: impl Into<TextPattern<'a>>) -> bool {
    self.test(part.into(), core::text_contains)
  }

  /// Test for an exact prefix, with the same limit as [`Self::contains`].
  pub fn starts_with<'a>(self, part: impl Into<TextPattern<'a>>) -> bool {
    self.test(part.into(), core::text_starts_with)
  }

  /// Test for an exact suffix, with the same limit as [`Self::contains`].
  pub fn ends_with<'a>(self, part: impl Into<TextPattern<'a>>) -> bool {
    self.test(part.into(), core::text_ends_with)
  }

  fn test(self, part: TextPattern<'_>, test: impl FnOnce(i32, i32, i32) -> i32) -> bool {
    let (part, bytes) = match part {
      TextPattern::Field(text) => (text.0, -1),
      TextPattern::Literal(s) => {
        let list = core::list_new();
        for byte in s.bytes().take(4097) {
          core::list_add(list, f64::from(byte));
        }
        (0, list)
      }
    };
    test(self.0, part, bytes) == 1
  }
}

/// Look up a choice in the current rule's text table.
///
/// # Panics
/// Requires a WebAssembly host.
pub fn choice_text(first: i32, variant: i32) -> Text {
  Text(core::number(first + variant))
}

/// Read an optional free text. Explicit null gives `None`.
///
/// # Errors
/// An omitted value gives `MissingValue`.
///
/// # Panics
/// Requires a WebAssembly host.
pub fn maybe_text(thing: i32, property: i32) -> Known<Option<Text>> {
  match core::text_of(thing, property) {
    -1 => Err(missing(Reason::MissingValue, thing, property)),
    -2 => Ok(None),
    number => Ok(Some(Text(number))),
  }
}

/// Read a non-null free text.
///
/// # Errors
/// An omitted or null value gives `MissingValue`.
///
/// # Panics
/// Requires a WebAssembly host.
pub fn text(thing: i32, property: i32) -> Known<Text> {
  maybe_text(thing, property)?.ok_or_else(|| missing(Reason::MissingValue, thing, property))
}

#[doc = include_str!("docs/map-maybe_one_of.md")]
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

/// Decode a non-null choice by scanning `all` in schema order.
///
/// # Errors
/// The field is absent or null.
///
/// # Panics
/// As for [`maybe_one_of`].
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

/// Resolve the first target. A known empty list gives `Ok(None)`.
///
/// # Errors
/// An omitted list or a missing target.
///
/// # Panics
/// Requires a WebAssembly host.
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
/// # Panics
/// Requires a WebAssembly host.
pub fn linked<T: Thing>(thing: i32, property: i32) -> Known<T> {
  maybe_linked(thing, property)?.ok_or_else(|| missing(Reason::MissingLink, thing, property))
}

/// Follow a reverse list once per forward entry, including repeats.
/// For `incoming(post, Post::CARRIES)?` sources come in concrete kind
/// number order, then live table row order and forward list order.
///
/// # Errors
/// Incomplete coverage or an unavailable source leaves the same gap as
/// reading the ordinary reverse property.
///
/// # Panics
/// Requires a WebAssembly host and a reverse list of this kind.
pub fn incoming<T: Thing>(
  thing: impl Thing,
  link: crate::declare::Property<crate::declare::Several<T>>,
) -> Known<Vec<T>> {
  let list = core::incoming(thing.number(), link.number);
  if list < 0 {
    return Err(missing(Reason::MissingLink, thing.number(), link.number));
  }
  Ok(crate::measure::taken(list))
}

/// Allocate one handle per entry, preserving order and duplicates.
/// Use zero for `at_least` when an empty list is valid.
///
/// # Errors
/// The list is unknown, too short or has an unavailable target.
///
/// # Panics
/// Requires a WebAssembly host.
pub fn several<T: Thing>(thing: i32, property: i32, at_least: i32) -> Known<Vec<T>> {
  let count = core::link_count(thing, property);
  if count < at_least {
    return Err(missing(Reason::MissingLink, thing, property));
  }
  (0..count).map(|at| target(thing, property, at)).collect()
}

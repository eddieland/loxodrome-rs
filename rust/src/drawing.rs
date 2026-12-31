//! Typed views of drawing columns. Only a surveyed vertex has height_um.

use crate::map::{Destination, Held, Place};
use crate::quantity::Length;
use crate::{Known, NoVerdict, Reason, core};

macro_rules! views {
  ($($name:ident=$survey:literal),+) => {$(
    /// View of one drawing column for this judgement.
    /// Use the generated accessor. Plan operations ignore heights.
    /// Reading the view outside a WebAssembly rule panics.
    #[derive(Clone,Copy)]
    pub struct $name(i32);
    impl $name {
      #[doc(hidden)]
      pub fn read(owner:i32, property:i32) -> Option<Self> {
        let ticket=core::geometry_of(owner,property,$survey);
        (ticket != -1).then_some(Self(ticket))
      }
    }
  )+};
}
views!(
  GeoPoint = 3,
  GeoPolygon = 4,
  GeoLine = 0,
  GeoLineZ = 1,
  GeoLineMaybeZ = 2
);

/// A ground position with no height operation.
#[derive(Clone, Copy)]
pub struct Ground(pub(crate) Place);
/// A vertex on a survey that requires a height at every position.
#[derive(Clone, Copy)]
pub struct Surveyed(pub(crate) Place);
impl Surveyed {
  /// Signed whole micrometres in −2,147,483,648,000 through
  /// 2,147,483,647,000 for an accepted survey.
  ///
  /// # Panics
  /// A native call has no map.
  pub fn height_um(self) -> i64 {
    let h = core::vertex_height(self.0.number(), 1);
    h as i64
  }
}
impl From<Surveyed> for Ground {
  fn from(p: Surveyed) -> Self {
    Self(p.0)
  }
}
impl From<Place> for Ground {
  fn from(p: Place) -> Self {
    Self(p)
  }
}
impl Ground {
  /// Ignore height, including a missing sample. See [`Place::distance_to`]
  /// for the 20 km switch to a chord.
  ///
  /// # Errors
  /// Only a drawing can give a gap, for missing or distant geometry.
  ///
  /// # Panics
  /// Requires a WebAssembly host.
  pub fn distance_to<T: Destination>(self, other: T) -> T::Distance {
    self.0.distance_to(other)
  }
}
impl Surveyed {
  /// Ignore height, including a missing sample. See [`Place::distance_to`]
  /// for the 20 km switch to a chord.
  ///
  /// # Errors
  /// Only a drawing can give a gap, for missing or distant geometry.
  ///
  /// # Panics
  /// Requires a WebAssembly host.
  pub fn distance_to<T: Destination>(self, other: T) -> T::Distance {
    Ground::from(self).distance_to(other)
  }
}
impl GeoPoint {
  /// The column's single vertex, without a height operation.
  ///
  /// # Panics
  /// A native call has no map.
  pub fn place(self) -> Ground {
    Ground(Place::of(core::geometry_vertex(self.0, 0)))
  }
}
macro_rules! line {
  ($name:ident, $vertex:ident) => {
    impl $name {
      /// Read the cached sum of consecutive Earth chords in constant
      /// time. The sum keeps fractional micrometres. Heights add zero.
      ///
      /// # Panics
      /// A native call has no map.
      pub fn length(self) -> Length {
        Length::of_base(core::geometry_length(self.0))
      }
      /// First drawn vertex, with the survey type of the column.
      ///
      /// # Panics
      /// A native call has no map.
      pub fn start(self) -> $vertex {
        $vertex(Place::of(core::geometry_vertex(self.0, 0)))
      }
      /// Last drawn vertex. A closed walk may end where it started.
      ///
      /// # Panics
      /// A native call has no map.
      pub fn end(self) -> $vertex {
        $vertex(Place::of(core::geometry_vertex(self.0, -1)))
      }
    }
  };
}
line!(GeoLine, Ground);
line!(GeoLineZ, Surveyed);
line!(GeoLineMaybeZ, MaybeSurveyed);
macro_rules! interpolate {
  ($line:ident) => {
    impl $line {
      /// Probe a station on this same survey without creating a gap.
      /// False for missing or rejected samples. A foreign place is a rule error.
      ///
      /// # Panics
      /// A native call has no map.
      pub fn knows_height(self, at: impl Into<Ground>) -> bool {
        core::knows_height(self.0, at.into().0.number()) == 1
      }
      /// Read a signed height in micrometres on this same survey.
      /// A drawn vertex needs only its own observation. Between vertices
      /// linear interpolation needs both heights and can yield fractions.
      ///
      /// # Errors
      /// `MissingHeight` for an unavailable observation. A place on
      /// another drawing invalidates the call.
      ///
      /// # Panics
      /// Requires a WebAssembly host.
      #[cfg_attr(feature = "explain", track_caller)]
      pub fn height_at(self, at: impl Into<Ground>) -> Known<Length> {
        let point = at.into().0.number();
        let height = core::geometry_height(self.0, point);
        if height.is_nan() {
          return Err(NoVerdict::about(Reason::MissingHeight, core::place_thing(point)));
        }
        Ok(Length::of_base(height))
      }
    }
  };
}
interpolate!(GeoLineZ);
interpolate!(GeoLineMaybeZ);

/// The survey can omit the height here.
#[derive(Clone, Copy)]
pub struct MaybeSurveyed(Place);
impl MaybeSurveyed {
  /// Whole micrometres in −2,147,483,648,000 through 2,147,483,647,000.
  /// An unsurveyed vertex gives `None`. Sea level is `Some(0)`.
  ///
  /// # Panics
  /// A native call has no map.
  pub fn height_um(self) -> Option<i64> {
    let h = core::vertex_height(self.0.number(), 2);
    h.is_finite().then_some(h as i64)
  }
}
impl From<MaybeSurveyed> for Ground {
  fn from(p: MaybeSurveyed) -> Self {
    Self(p.0)
  }
}
impl From<GeoLineZ> for GeoLine {
  fn from(line: GeoLineZ) -> Self {
    Self(line.0)
  }
}
impl From<GeoLineMaybeZ> for GeoLine {
  fn from(line: GeoLineMaybeZ) -> Self {
    Self(line.0)
  }
}
impl MaybeSurveyed {
  /// Ignore height, including a missing sample. See [`Place::distance_to`]
  /// for the 20 km switch to a chord.
  ///
  /// # Errors
  /// Only a drawing can give a gap, for missing or distant geometry.
  ///
  /// # Panics
  /// Requires a WebAssembly host.
  pub fn distance_to<T: Destination>(self, other: T) -> T::Distance {
    Ground::from(self).distance_to(other)
  }
}
impl GeoPolygon {
  /// Even-odd fill in square metres. Retraced edges contribute no area.
  /// Finding crossings can take quadratic time.
  ///
  /// # Panics
  /// A native call has no map.
  pub fn square_meters(self) -> f64 {
    core::geometry_size(self.0)
  }
  /// Test in the plane of the first vertex. The border counts as inside.
  /// Reject positions over 20 km by chord from that vertex. Otherwise
  /// the test can visit every edge.
  ///
  /// # Panics
  /// A native call has no map.
  pub fn holds(self, point: impl Into<Ground>) -> bool {
    core::geometry_holds(self.0, point.into().0.number()) == 1
  }
}

/// Decode a required numeric column after schema validation.
///
/// # Panics
/// A non-finite count violates that promise. Native calls also panic.
pub fn required<T: Held>(thing: i32, property: i32) -> T {
  let count = core::number_of(thing, property);
  assert!(count.is_finite(), "invalid required column");
  T::held(count)
}

/// Unwrap a required drawing after schema validation. A panic in the printed
/// kinds would put Cargo's build folder into the module, so it stands here.
///
/// # Panics
/// A missing drawing violates that promise.
pub fn drawn<T>(shape: Option<T>) -> T {
  shape.expect("required geometry")
}

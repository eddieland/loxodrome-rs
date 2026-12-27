//! Typed views of required columns. Only a surveyed vertex has height_um.

use crate::map::{Destination, Held, Place};
use crate::quantity::Length;
use crate::{Known, NoVerdict, Reason, core};

macro_rules! views {
  ($($name:ident=$survey:literal),+) => {$(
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
/// A vertex with a measured height.
#[derive(Clone, Copy)]
pub struct Surveyed(pub(crate) Place);
impl Surveyed {
  /// The recorded whole micrometers.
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
  /// Seen from above.
  pub fn distance_to<T: Destination>(self, other: T) -> T::Distance {
    self.0.distance_to(other)
  }
}
impl Surveyed {
  /// Seen from above.
  pub fn distance_to<T: Destination>(self, other: T) -> T::Distance {
    Ground::from(self).distance_to(other)
  }
}
impl GeoPoint {
  pub fn place(self) -> Ground {
    Ground(Place::of(core::geometry_vertex(self.0, 0)))
  }
}
macro_rules! line {
  ($name:ident, $vertex:ident) => {
    impl $name {
      pub fn length(self) -> Length {
        Length::of_base(core::geometry_length(self.0))
      }
      pub fn start(self) -> $vertex {
        $vertex(Place::of(core::geometry_vertex(self.0, 0)))
      }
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
      /// Does this survey have a usable height at this place?
      pub fn knows_height(self, at: impl Into<Ground>) -> bool {
        core::knows_height(self.0, at.into().0.number()) == 1
      }
      /// Height on this survey, interpolated between drawn vertices.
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
  pub fn distance_to<T: Destination>(self, other: T) -> T::Distance {
    Ground::from(self).distance_to(other)
  }
}
impl GeoPolygon {
  pub fn square_meters(self) -> f64 {
    core::geometry_size(self.0)
  }
  pub fn holds(self, point: impl Into<Ground>) -> bool {
    core::geometry_holds(self.0, point.into().0.number()) == 1
  }
}

/// The reader has already established presence and type.
pub fn required<T: Held>(thing: i32, property: i32) -> T {
  let count = core::number_of(thing, property);
  assert!(count.is_finite(), "invalid required column");
  T::held(count)
}

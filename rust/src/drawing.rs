//! Typed views of required columns. Only a surveyed vertex has height_um.

use crate::core;
use crate::map::{Held, Place};
use crate::quantity::Length;

macro_rules! views {
  ($($name:ident),+) => {$(
    #[derive(Clone,Copy)]
    pub struct $name(i32);
    impl Held for $name {
      fn held(n:f64)->Self { Self(n as i32) }
    }
  )+};
}
views!(
  GeoPoint,
  GeoPointZ,
  GeoLine,
  GeoLineZ,
  GeoLineMaybeZ,
  GeoMultiLine,
  GeoPolygon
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
    let h = core::place_height(self.0.number());
    assert!(h.is_finite(), "undeclared height dependency");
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
  pub fn distance_to(self, other: impl Into<Ground>) -> Length {
    self.0.distance_to(other.into().0)
  }
}
impl Surveyed {
  /// Seen from above.
  pub fn distance_to(self, other: impl Into<Ground>) -> Length {
    Ground::from(self).distance_to(other)
  }
}
impl GeoPoint {
  pub fn place(self) -> Ground {
    Ground(Place::of(core::place_on(self.0, 0)))
  }
}
impl GeoPointZ {
  pub fn place(self) -> Surveyed {
    Surveyed(Place::of(core::place_on(self.0, 0)))
  }
}
macro_rules! line {
  ($name:ident, $vertex:ident) => {
    impl $name {
      pub fn length(self) -> Length {
        Length::of_base(core::line_length(self.0))
      }
      pub fn start(self) -> $vertex {
        $vertex(Place::of(core::place_on(self.0, 0)))
      }
      pub fn end(self) -> $vertex {
        $vertex(Place::of(core::place_on(self.0, -1)))
      }
    }
  };
}
line!(GeoLine, Ground);
line!(GeoLineZ, Surveyed);
line!(GeoLineMaybeZ, MaybeSurveyed);
/// The survey can omit the height here.
#[derive(Clone, Copy)]
pub struct MaybeSurveyed(Place);
impl MaybeSurveyed {
  pub fn height_um(self) -> Option<i64> {
    let h = core::place_height(self.0.number());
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
impl GeoMultiLine {
  pub fn length(self) -> Length {
    Length::of_base(core::line_length(self.0))
  }
}
impl GeoPolygon {
  pub fn square_meters(self) -> f64 {
    core::area_size(self.0)
  }
  pub fn holds(self, point: impl Into<Ground>) -> bool {
    core::area_holds(self.0, point.into().0.number()) == 1
  }
}

/// The reader has already established presence and type.
pub fn required<T: Held>(thing: i32, property: i32) -> T {
  let count = core::number_of(thing, property);
  assert!(count.is_finite(), "invalid required column");
  T::held(count)
}

//! Numbers with a unit. Each quantity is a type of its own, so they do not mix.
/// A count (`i64`) or a quantity with a fixed conversion table.
/// The module passes base units through `f64`. For exact whole counts stay
/// within ±(2⁵³ − 1). Above that adjacent integers can become equal.
pub trait Value: Copy + 'static {
  /// Its name in the schema. Empty for a whole number.
  const NAME: &'static str;
  /// Each unit, and what it counts in the smallest. Empty for a whole number.
  const UNITS: &'static [(&'static str, f64)];
  /// Unrounded base units. A count converts to `f64` here.
  fn base(self) -> f64;
}

impl Value for i64 {
  const NAME: &'static str = "";
  const UNITS: &'static [(&'static str, f64)] = &[];
  fn base(self) -> f64 {
    self as f64
  }
}
#[doc = include_str!("docs/quantity-quantity.md")]
#[macro_export]
macro_rules! quantity {
  ($(#[$about:meta])* $name:ident, $units:expr) => {
    $(#[$about])*
    #[derive(Debug, Clone, Copy, PartialEq, PartialOrd)]
    pub struct $name(f64);

    impl $name {
      #[doc = "Round the scaled count to base units, halves away from zero.\n\n# Panics\nUnknown unit."]
      pub const fn new(count: f64, unit: &str) -> Self {
        Self((count * $crate::printed::factor(<Self as $crate::Value>::UNITS, unit)).round())
      }
      /// Keep the supplied base units, including fractions and non-finite values.
      /// Use `new` to round a measurement when constructing it.
      pub const fn of_base(count: f64) -> Self {
        Self(count)
      }
    }
    $crate::quantity!(@methods $name, $units);
  };
  (@methods $name:ident, $units:expr) => {
    impl $name {
      #[doc = "Divide by the named factor without rounding to a whole count.\n\n# Panics"]
      /// The unit is absent from this quantity's table.
      pub fn count(self, unit: &str) -> f64 {
        self.0 / $crate::printed::factor(<Self as $crate::Value>::UNITS, unit)
      }
      /// Dimensionless ratio. Either sign of zero in the denominator gives
      /// zero. Use `loxodrome_rules::divide` to report a gap instead.
      pub fn part_of(self, whole: Self) -> f64 {
        if whole.0 == 0.0 { 0.0 } else { self.0 / whole.0 }
      }
      /// Discard the sign without rounding fractional base units.
      pub fn abs(self) -> Self {
        Self::of_base(self.0.abs())
      }
      /// Keep the receiver on equality or an unordered comparison (NaN).
      pub fn max(self, other: Self) -> Self {
        if other > self { other } else { self }
      }
      /// Keep the receiver on equality or an unordered comparison (NaN).
      pub fn min(self, other: Self) -> Self {
        if other < self { other } else { self }
      }
    }
    impl $crate::Value for $name {
      const NAME: &'static str = stringify!($name);
      const UNITS: &'static [(&'static str, f64)] = $units;
      fn base(self) -> f64 {
        self.0
      }
    }
    impl $crate::printed::Held for $name {
      fn held(count: f64) -> Self {
        Self::of_base(count)
      }
    }
    impl $crate::printed::Passed for $name {
      type Raw = f64;
      fn out(self) -> f64 {
        $crate::printed::Passed::out(self.0)
      }
      fn back(raw: f64) -> Self {
        Self::of_base($crate::printed::Passed::back(raw))
      }
    }
    impl $crate::printed::Said for $name {
      fn said(self) -> $crate::Json {
        $crate::printed::plain(self)
      }
    }
    impl ::std::ops::Add for $name {
      type Output = Self;
      fn add(self, other: Self) -> Self {
        Self::of_base(self.0 + other.0)
      }
    }
    impl ::std::ops::Sub for $name {
      type Output = Self;
      fn sub(self, other: Self) -> Self {
        Self::of_base(self.0 - other.0)
      }
    }
    impl ::std::ops::Mul<f64> for $name {
      type Output = Self;
      fn mul(self, times: f64) -> Self {
        Self::of_base(self.0 * times)
      }
    }
    impl ::std::ops::Div<f64> for $name {
      type Output = Self;
      #[track_caller]
      fn div(self, parts: f64) -> Self {
        assert!(parts != 0.0, "division by zero");
        Self::of_base(self.0 / parts)
      }
    }
    impl ::std::ops::Div<i64> for $name {
      type Output = Self;
      #[track_caller]
      fn div(self, parts: i64) -> Self {
        self / parts as f64
      }
    }
  };
}

#[doc = include_str!("docs/quantity-Length.md")]
#[derive(Debug, Clone, Copy)]
pub struct Length(
  f64,
  // Only native declarations draw examples. Keep the single f64 in a rule.
  #[cfg(not(target_arch = "wasm32"))] Option<(&'static str, f64)>,
);

impl Length {
  /// Round the scaled count to micrometres, halves away from zero.
  /// A drawn height must also be exact in its survey unit.
  ///
  /// # Panics
  /// Unknown unit.
  pub const fn new(count: f64, unit: &str) -> Self {
    let (_name, scale) = named_unit(Self::UNITS, unit);
    let base = (count * scale).round();
    Self(
      base,
      #[cfg(not(target_arch = "wasm32"))]
      if base / scale == count {
        None
      } else {
        Some((_name, count))
      },
    )
  }

  /// Keep the supplied micrometres without rounding.
  pub const fn of_base(count: f64) -> Self {
    Self(
      count,
      #[cfg(not(target_arch = "wasm32"))]
      None,
    )
  }

  pub(crate) fn drawn(self) -> crate::Json {
    #[cfg(not(target_arch = "wasm32"))]
    if let Some((unit, count)) = self.1 {
      return serde_json::json!({"of":"Length","unit":unit,"count":count});
    }
    crate::declare::plain(self)
  }
}

// Measurements compare in base units, regardless of how they were supplied.
impl PartialEq for Length {
  fn eq(&self, other: &Self) -> bool {
    self.0 == other.0
  }
}

impl PartialOrd for Length {
  fn partial_cmp(&self, other: &Self) -> Option<std::cmp::Ordering> {
    self.0.partial_cmp(&other.0)
  }
}

quantity!(@methods Length, &[
    ("um", 1.0),
    ("mm", 1e3),
    ("cm", 1e4),
    ("m", 1e6),
    ("km", 1e9),
    ("in", 25_400.0),
    ("ft", 304_800.0)
  ]
);
/// Scale millimetres by 1,000. Round the product as in [`Length::new`].
pub const fn mm(count: f64) -> Length {
  Length::new(count, "mm")
}
/// Scale metres by 1,000,000. Round the product as in [`Length::new`].
pub const fn meters(count: f64) -> Length {
  Length::new(count, "m")
}
#[doc = "First exact match, in table order. Case matters.\n\n# Panics"]
/// An absent unit panics or prevents constant evaluation.
pub const fn factor(units: &[(&str, f64)], unit: &str) -> f64 {
  named_unit(units, unit).1
}

const fn named_unit<'a>(units: &[(&'a str, f64)], unit: &str) -> (&'a str, f64) {
  let mut at = 0;
  while at < units.len() {
    if same(units[at].0, unit) {
      return units[at];
    }
    at += 1;
  }
  panic!("the quantity has no such unit")
}

pub(crate) const fn same(one: &str, other: &str) -> bool {
  let (one, other) = (one.as_bytes(), other.as_bytes());
  if one.len() != other.len() {
    return false;
  }
  let mut at = 0;
  while at < one.len() {
    if one[at] != other[at] {
      return false;
    }
    at += 1;
  }
  true
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn a_length_counts_in_micrometers() {
    assert_eq!(mm(1.5).base(), 1500.0);
    assert_eq!(meters(1.0), mm(1000.0));
    assert_eq!(Length::new(1.0, "ft").count("in"), 12.0);
    assert_eq!(Length::new(0.4, "um").base(), 0.0, "rounded");
  }

  #[test]
  fn a_survey_keeps_the_input_before_rounding() {
    let h = mm(2000.0000001);
    assert_eq!(h, mm(2000.0));
    assert_eq!(h.drawn()["count"], 2000.0000001);
    assert_eq!(h.drawn()["unit"], "mm");
    assert_eq!(meters(1.001).drawn()["count"], 1001000.0);
  }

  #[test]
  fn it_adds_and_compares() {
    let (one, two) = (mm(1.0), mm(2.0));
    assert_eq!(
      (one + one, two - one, one * 2.0, two / 2.0, two / 2_i64),
      (two, one, two, one, one)
    );
    assert_eq!(
      (one.max(two), two.max(one), one.min(two), two.min(one)),
      (two, two, one, one)
    );
    assert_eq!((one - two).abs(), one);
    assert_eq!(
      (one.part_of(two), two.part_of(one), one.part_of(mm(0.0))),
      (0.5, 2.0, 0.0)
    );
    assert!(one < two);
  }

  #[test]
  #[should_panic(expected = "division by zero")]
  fn nothing_is_divided_by_nothing() {
    let _ = mm(1.0) / 0.0;
  }

  #[test]
  #[should_panic(expected = "no such unit")]
  fn a_unit_has_to_be_there() {
    let _ = Length::new(1.0, "furlong");
  }
}

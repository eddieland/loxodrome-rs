//! Numbers with a unit. Each quantity is a type of its own, so they do not mix.

/// What a rule can measure.
pub trait Value: Copy + 'static {
  /// Its name in the schema. Empty for a whole number.
  const NAME: &'static str;
  /// Each unit, and what it counts in the smallest. Empty for a whole number.
  const UNITS: &'static [(&'static str, f64)];
  /// How many of the smallest unit.
  fn base(self) -> f64;
}

impl Value for i64 {
  const NAME: &'static str = "";
  const UNITS: &'static [(&'static str, f64)] = &[];
  fn base(self) -> f64 {
    self as f64
  }
}

/// Make a type for a quantity: its name, and what each unit counts in the
/// smallest.
#[macro_export]
macro_rules! quantity {
  ($(#[$about:meta])* $name:ident, $units:expr) => {
    $(#[$about])*
    // Only the native declaration of an example needs to remember a
    // lossy constructor. Comparisons and the compiled rule use the base.
    #[derive(Debug, Clone, Copy)]
    pub struct $name(f64, #[cfg(not(target_arch = "wasm32"))] bool);

    impl PartialEq for $name {
      fn eq(&self, other: &Self) -> bool { self.0 == other.0 }
    }
    impl PartialOrd for $name {
      fn partial_cmp(&self, other: &Self) -> Option<::std::cmp::Ordering> {
        self.0.partial_cmp(&other.0)
      }
    }

    impl $name {
      /// So many of a unit, rounded to the smallest one.
      pub const fn new(count: f64, unit: &str) -> Self {
        let factor = $crate::printed::factor(<Self as $crate::Value>::UNITS, unit);
        let base = (count * factor).round();
        Self::made(base, base / factor != count)
      }
      const fn made(base: f64, _rounded: bool) -> Self {
        Self(base, #[cfg(not(target_arch = "wasm32"))] _rounded)
      }
      pub(crate) const fn was_rounded(self) -> bool {
        #[cfg(not(target_arch = "wasm32"))]
        { self.1 }
        #[cfg(target_arch = "wasm32")]
        { false }
      }
      /// So many of the smallest unit.
      pub const fn of_base(count: f64) -> Self {
        Self::made(count, false)
      }
      /// How many of a unit.
      pub fn count(self, unit: &str) -> f64 {
        self.0 / $crate::printed::factor(<Self as $crate::Value>::UNITS, unit)
      }
      /// This as a part of another, such as 0.5. 0 of nothing.
      pub fn part_of(self, whole: Self) -> f64 {
        if whole.0 == 0.0 { 0.0 } else { self.0 / whole.0 }
      }
      pub fn abs(self) -> Self {
        Self::made(self.0.abs(), self.was_rounded())
      }
      /// The larger one.
      pub fn max(self, other: Self) -> Self {
        if other > self { other } else { self }
      }
      /// The smaller one.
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
        Self::made(count, false)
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
        Self::made(self.0 + other.0, self.was_rounded() || other.was_rounded())
      }
    }
    impl ::std::ops::Sub for $name {
      type Output = Self;
      fn sub(self, other: Self) -> Self {
        Self::made(self.0 - other.0, self.was_rounded() || other.was_rounded())
      }
    }
    impl ::std::ops::Mul<f64> for $name {
      type Output = Self;
      fn mul(self, times: f64) -> Self {
        Self::made(self.0 * times, self.was_rounded())
      }
    }
    impl ::std::ops::Div<f64> for $name {
      type Output = Self;
      #[track_caller]
      fn div(self, parts: f64) -> Self {
        assert!(parts != 0.0, "division by zero");
        Self::made(self.0 / parts, self.was_rounded())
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

quantity!(
  /// A length. [`mm`], [`meters`] or `Length::new(7.0, "ft")`.
  Length,
  &[
    ("um", 1.0),
    ("mm", 1e3),
    ("cm", 1e4),
    ("m", 1e6),
    ("km", 1e9),
    ("in", 25_400.0),
    ("ft", 304_800.0)
  ]
);

/// A length in millimeters.
pub const fn mm(count: f64) -> Length {
  Length::new(count, "mm")
}

/// A length in meters.
pub const fn meters(count: f64) -> Length {
  Length::new(count, "m")
}

/// What a unit counts in the smallest one. In a constant, a unit that there is
/// not is an error of the compiler.
pub const fn factor(units: &[(&str, f64)], unit: &str) -> f64 {
  let mut at = 0;
  while at < units.len() {
    if same(units[at].0, unit) {
      return units[at].1;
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

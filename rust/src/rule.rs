//! What a rule says about itself.

use std::marker::PhantomData;

use crate::declare::{Leads, Property};
use crate::quantity::{Length, Value};

/// How bad it is to break the rule.
#[derive(Debug, Clone, Copy)]
pub enum Severity {
  /// Record an observation.
  Info,
  /// Warn about the measurement.
  Warning,
  /// Report an error.
  Error,
}

#[doc = include_str!("docs/rule-Limit.md")]
#[derive(Debug, Clone, Copy)]
pub struct Limit<T> {
  pub(crate) defaults: Option<(i64, &'static str)>,
  pub(crate) name: &'static str,
  /// 1 if a smaller limit is stricter, -1 if a larger one is.
  pub(crate) stricter: i32,
  pub(crate) upper: Option<&'static str>,
  pub(crate) break_at: bool,
  pub(crate) exact: Option<bool>,
  of: PhantomData<T>,
}

/// Equality passes. Test that value and a failure one unit above it.
#[allow(non_snake_case)] // As in the other languages.
pub const fn AtMost<T: Value>(name: &'static str) -> Limit<T> {
  Limit {
    defaults: None,
    name,
    stricter: 1,
    upper: None,
    break_at: false,
    exact: None,
    of: PhantomData,
  }
}

/// Equality passes. Test that value and a failure one unit below it.
#[allow(non_snake_case)] // As in the other languages.
pub const fn AtLeast<T: Value>(name: &'static str) -> Limit<T> {
  Limit {
    defaults: None,
    name,
    stricter: -1,
    upper: None,
    break_at: false,
    exact: None,
    of: PhantomData,
  }
}

/// The measurement must be below this value. Equality fails.
#[allow(non_snake_case)]
pub const fn Below<T: Value>(name: &'static str) -> Limit<T> {
  Limit {
    break_at: true,
    ..AtMost(name)
  }
}

/// The measurement must be above this value. Equality fails.
#[allow(non_snake_case)]
pub const fn Above<T: Value>(name: &'static str) -> Limit<T> {
  Limit {
    break_at: true,
    ..AtLeast(name)
  }
}

#[doc = include_str!("docs/rule-Band.md")]
#[allow(non_snake_case)]
pub const fn Band<T: Value>(name: &'static str, upper: &'static str) -> Limit<T> {
  Limit {
    upper: Some(upper),
    ..AtMost(name)
  }
}

/// A setting slot. Inputs and extra limits share one ordered list.
#[derive(Debug, Clone, Copy)]
pub struct Number {
  pub(crate) name: &'static str,
  pub(crate) of: &'static str,
  pub(crate) stricter: i32,
  pub(crate) upper: Option<&'static str>,
  pub(crate) break_at: bool,
  pub(crate) exact: Option<bool>,
}

/// Declare a fixed input in the TOML `[numbers]` table. Read it with
/// [`Rule::setting`]. Changing it requires a new measurement.
pub const fn input<T: Value>(name: &'static str) -> Number {
  Number {
    name,
    of: T::NAME,
    stricter: 0,
    upper: None,
    break_at: false,
    exact: None,
  }
}

impl<T: Value> Limit<T> {
  /// Give the default in the named unit and explain it.
  pub const fn value(mut self, value: i64, why: &'static str) -> Self {
    self.defaults = Some((value, why));
    self
  }

  /// Compare the full reading. A settings file cannot override this choice.
  pub const fn exact(mut self) -> Self {
    self.exact = Some(true);
    self
  }

  /// Compare the reading rounded to the nearest unit in the limit name.
  pub const fn rounded(mut self) -> Self {
    self.exact = Some(false);
    self
  }

  /// Declare an additional deciding number.
  /// Call [`Rule::also`] for each returned or emitted reading.
  pub const fn number(self) -> Number {
    Number {
      name: self.name,
      of: T::NAME,
      stricter: self.stricter,
      upper: self.upper,
      break_at: self.break_at,
      exact: self.exact,
    }
  }
}
#[doc = include_str!("docs/rule-Rule.md")]
#[derive(Debug, Clone, Copy)]
pub struct Rule<T: 'static> {
  pub(crate) severity: Option<Severity>,
  pub(crate) id: &'static str,
  pub(crate) version: u32,
  pub(crate) limit: Limit<T>,
  pub(crate) numbers: &'static [Number],
  pub(crate) link: Option<&'static str>,
  /// Numbers of the kinds that the link leads to.
  pub(crate) ends: &'static [i32],
  pub(crate) shows: &'static [&'static str],
  pub(crate) reach: Option<Length>,
  pub(crate) horizon: Option<T>,
}

impl<T: Value> Rule<T> {
  /// Choose a stable id, a version to change when the meaning changes,
  /// and the primary comparison. The first parameter of `judge` selects the
  /// kind. The initial declaration has no search radius or extra readings.
  pub const fn new(id: &'static str, version: u32, limit: Limit<T>) -> Self {
    Self {
      id,
      version,
      severity: None,
      limit,
      numbers: &[],
      link: None,
      ends: &[],
      shows: &[],
      reach: None,
      horizon: None,
    }
  }
  /// Supply severity with a limit's default value.
  pub const fn severity(mut self, severity: Severity) -> Self {
    self.severity = Some(severity);
    self
  }

  #[doc = include_str!("docs/rule-numbers.md")]
  pub const fn numbers(mut self, numbers: &'static [Number]) -> Self {
    self.numbers = numbers;
    self
  }

  fn slot<U: Value>(&self, name: &str, reading: bool) -> i32 {
    let Some((slot, n)) = self.numbers.iter().enumerate().find(|(_, n)| n.name == name) else {
      panic!("no number named {name}. Declare it in numbers");
    };
    if n.of != U::NAME || (n.stricter != 0) != reading {
      let call = if n.stricter == 0 { "setting" } else { "also" };
      let value = if n.of.is_empty() { "a whole number" } else { n.of };
      panic!("Use {call} with {value} for {name}");
    }
    slot as i32
  }

  /// Read the fixed input in base units. Looks through the declarations
  /// in order. A limit can vary with an exception and cannot be read here.
  ///
  /// # Panics
  /// Called natively, or the name, type or role differs from the declaration.
  pub fn setting<U: Value + crate::printed::Held>(&self, name: &str) -> U {
    U::held(crate::core::rule_input(self.slot::<U>(name, false)))
  }

  /// Send an additional reading before returning or emitting the primary one.
  #[doc = "For a band give only the lower name. Call once per additional limit.\n\n# Panics"]
  /// Called natively, an undeclared name, a wrong type or role, a non-finite
  /// reading or a duplicate.
  pub fn also<U: Value>(&self, name: &str, value: U) {
    let slot = self.slot::<U>(name, true);
    let value = value.base();
    assert!(
      value.is_finite(),
      "Supply a finite number for the additional reading {name}"
    );
    assert_eq!(
      crate::core::rule_also(slot, value),
      0,
      "Supply exactly one additional reading for {name}"
    );
  }

  /// Judge each forward link with source and target as arguments.
  /// `.each(Frame::POSTS)` needs `judge(frame: Frame, post: Post)`.
  /// A missing target can leave other pairs available.
  pub const fn each<L: Leads>(mut self, link: Property<L>) -> Self {
    self.link = Some(link.name);
    self.ends = L::KINDS;
    self
  }
  /// Declare a positive search radius up to 20,000 m. It covers the whole
  /// search from the first judged end, including travel to a linked thing.
  /// It places no limit on a direct distance between known drawings.
  pub const fn reach(mut self, reach: Length) -> Self {
    self.reach = Some(reach);
    self
  }
  /// Cap the primary limit, including overrides, when a walk can stop
  /// early. Use a positive value. A length must fit the declared reach.
  /// This declaration alone does not end a search.
  pub const fn horizon(mut self, end: T) -> Self {
    self.horizon = Some(end);
    self
  }
  /// Replace the list of allowed labels for [`Measured::show`](crate::Measured::show).
  /// Names are checked when the answer is sent.
  pub const fn shows(mut self, names: &'static [&'static str]) -> Self {
    self.shows = names;
    self
  }
}

#[cfg(test)]
mod tests {
  use super::*;

  const RULE: Rule<i64> =
    Rule::new("height.clear", 1, AtMost("max_steps")).numbers(&[AtMost::<Length>("max_exit_mm").number()]);

  #[test]
  #[should_panic(expected = "Supply a finite number for the additional reading max_exit_mm")]
  fn a_nonfinite_reading_names_what_to_fix() {
    RULE.also("max_exit_mm", Length::of_base(f64::NAN));
  }

  #[test]
  #[should_panic(expected = "Use also with Length for max_exit_mm")]
  fn a_wrong_reading_type_names_what_to_fix() {
    RULE.also("max_exit_mm", 1_i64);
  }
}

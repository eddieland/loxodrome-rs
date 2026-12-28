//! What a rule says about itself.

use std::marker::PhantomData;

use crate::declare::{Leads, Property};
use crate::quantity::{Length, Value};

/// What a measured value is compared with: its name, which ends in its unit.
/// `T` says what it is, and is `i64` for a whole number. The number stands in
/// the file beside the rule, `swing_room.toml` for `swing_room.rs`, with how
/// bad it is to break it.
#[derive(Debug, Clone, Copy)]
pub struct Limit<T> {
  pub(crate) name: &'static str,
  /// 1 if a smaller limit is stricter, -1 if a larger one is.
  pub(crate) stricter: i32,
  pub(crate) upper: Option<&'static str>,
  pub(crate) break_at: bool,
  pub(crate) exact: Option<bool>,
  of: PhantomData<T>,
}

/// The largest allowed value. Exactly this much passes.
#[allow(non_snake_case)] // As in the other languages.
pub const fn AtMost<T: Value>(name: &'static str) -> Limit<T> {
  Limit {
    name,
    stricter: 1,
    upper: None,
    break_at: false,
    exact: None,
    of: PhantomData,
  }
}

/// The smallest allowed value. Exactly this much passes.
#[allow(non_snake_case)] // As in the other languages.
pub const fn AtLeast<T: Value>(name: &'static str) -> Limit<T> {
  Limit {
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

/// Fail strictly between the named ends, both in the same unit.
#[allow(non_snake_case)]
pub const fn Band<T: Value>(name: &'static str, upper: &'static str) -> Limit<T> {
  Limit {
    upper: Some(upper),
    ..AtMost(name)
  }
}

/// An additional typed number, in declaration order.
#[derive(Debug, Clone, Copy)]
pub struct Number {
  pub(crate) name: &'static str,
  pub(crate) of: &'static str,
  pub(crate) stricter: i32,
  pub(crate) upper: Option<&'static str>,
  pub(crate) break_at: bool,
  pub(crate) exact: Option<bool>,
}

/// A number the rule reads while measuring.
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

/// The rule itself. Its meaning is the text at the top of its file.
#[derive(Debug, Clone, Copy)]
pub struct Rule<T: 'static> {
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
  /// A rule on each thing of the kind that its `judge` takes.
  pub const fn new(id: &'static str, version: u32, limit: Limit<T>) -> Self {
    Self {
      id,
      version,
      limit,
      numbers: &[],
      link: None,
      ends: &[],
      shows: &[],
      reach: None,
      horizon: None,
    }
  }
  /// Inputs and further limits, in tie-breaking order.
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

  /// Read one measurement input.
  ///
  /// # Panics
  /// The name, type or role differs from the declaration.
  pub fn setting<U: Value + crate::printed::Held>(&self, name: &str) -> U {
    U::held(crate::core::rule_input(self.slot::<U>(name, false)))
  }

  /// Give one measurement for a second limit.
  ///
  /// # Panics
  /// The name, type or role differs from the declaration, the reading is
  /// nonfinite, or this is a duplicate.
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

  /// Judge each link of this property. `judge` takes both ends.
  pub const fn each<L: Leads>(mut self, link: Property<L>) -> Self {
    self.link = Some(link.name);
    self.ends = L::KINDS;
    self
  }
  /// How far it looks with [`near`](crate::near). Whoever judges only a part
  /// of a map needs that much around it.
  pub const fn reach(mut self, reach: Length) -> Self {
    self.reach = Some(reach);
    self
  }
  /// Largest allowed limit when the walk can stop early.
  pub const fn horizon(mut self, end: T) -> Self {
    self.horizon = Some(end);
    self
  }
  /// Names of the other places that a finding shows.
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

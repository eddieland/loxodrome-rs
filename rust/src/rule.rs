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
  of: PhantomData<T>,
}

/// The largest allowed value. Exactly this much passes.
#[allow(non_snake_case)] // As in the other languages.
pub const fn AtMost<T: Value>(name: &'static str) -> Limit<T> {
  Limit {
    name,
    stricter: 1,
    of: PhantomData,
  }
}

/// The smallest allowed value. Exactly this much passes.
#[allow(non_snake_case)] // As in the other languages.
pub const fn AtLeast<T: Value>(name: &'static str) -> Limit<T> {
  Limit {
    name,
    stricter: -1,
    of: PhantomData,
  }
}

/// The rule itself. Its meaning is the text at the top of its file.
#[derive(Debug, Clone, Copy)]
pub struct Rule<T: 'static> {
  pub(crate) id: &'static str,
  pub(crate) version: u32,
  pub(crate) limit: Limit<T>,
  pub(crate) link: Option<&'static str>,
  /// Numbers of the kinds that the link leads to.
  pub(crate) ends: &'static [i32],
  pub(crate) shows: &'static [&'static str],
  pub(crate) reach: Option<Length>,
}

impl<T: Value> Rule<T> {
  /// A rule on each thing of the kind that its `judge` takes.
  pub const fn new(id: &'static str, version: u32, limit: Limit<T>) -> Self {
    Self {
      id,
      version,
      limit,
      link: None,
      ends: &[],
      shows: &[],
      reach: None,
    }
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
  /// Names of the other places that a finding shows.
  pub const fn shows(mut self, names: &'static [&'static str]) -> Self {
    self.shows = names;
    self
  }
}

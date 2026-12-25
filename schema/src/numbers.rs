//! The numbers that the engine counts with, for printed code that has them in
//! it. They hold for exactly one digest of a layout.

use crate::layout::{Layout, Property};

impl Layout {
  /// Every property where it is declared: its kind, its name, and itself. The
  /// place in the list is its number.
  pub(crate) fn all_properties(&self) -> impl Iterator<Item = (&str, &str, &Property)> {
    self.kinds.iter().flat_map(|(kind, all)| {
      let own = all.properties.iter().filter(move |(_, one)| one.of == *kind);
      own.map(move |(name, one)| (kind.as_str(), name.as_str(), one))
    })
  }

  /// Every text that a property can be. A module gets the number of each on the
  /// open map.
  pub(crate) fn texts(&self) -> Vec<&str> {
    let all = self.all_properties().flat_map(|(.., one)| one.choices.iter().flatten());
    all.map(String::as_str).collect()
  }

  /// The number of a property, and where its texts begin in the list of all.
  pub(crate) fn number(&self, name: &str, one: &Property) -> (usize, usize) {
    let mut first = 0;
    for (number, (of, other, there)) in self.all_properties().enumerate() {
      if of == one.of && other == name {
        return (number, first);
      }
      first += there.choices.as_ref().map_or(0, Vec::len);
    }
    unreachable!("a property stands in the kind that declares it")
  }

  /// Numbers of the kinds that a thing of this kind can be.
  pub(crate) fn covers(&self, kind: &str) -> Vec<usize> {
    let split = |name: &str| self.kinds.values().any(|one| one.is.iter().any(|base| base == name));
    let tables = self.kinds.keys().filter(|name| !split(name)).enumerate();
    tables
      .filter(|(_, name)| self.is(name, kind))
      .map(|(number, _)| number)
      .collect()
  }
}

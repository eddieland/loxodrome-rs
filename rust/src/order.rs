//! List operations within one judgement.
use std::cell::Cell;
use std::cmp::Ordering;
use std::collections::HashSet;

use crate::{Known, NoVerdict, Reason, Thing, Value};

thread_local! {
  pub(crate) static FIRST: Cell<i32> = const { Cell::new(-1) };
}

/// Copy things in ascending map id order, retaining repeated links.
///
/// # Panics
/// Comparing distinct ids needs the WebAssembly host.
pub fn in_order<T: Thing>(things: &[T]) -> Vec<T> {
  let mut result = things.to_vec();
  result.sort_by(ids);
  result
}

/// A numeric reading for [`in_order_by`]. Compare the original keys so that
/// adjacent whole counts remain distinct even above 2⁵³.
pub trait OrderKey: PartialOrd {
  /// Whether this reading can take part in a total order of finite values.
  fn finite(&self) -> bool;
}

impl OrderKey for f64 {
  fn finite(&self) -> bool {
    self.is_finite()
  }
}

impl<K: Value + PartialOrd> OrderKey for K {
  fn finite(&self) -> bool {
    self.base().is_finite()
  }
}

/// Copy things in ascending reading order with ties in ascending id order.
/// Read the key once per occurrence, in the original order.
///
/// # Errors
/// Propagates the first error from the reading. A non-finite key gives
/// [`Reason::Arithmetic`] on the thing that produced it.
///
/// # Panics
/// Comparing distinct ids needs the WebAssembly host. Keys must have a total
/// order.
pub fn in_order_by<T: Thing, K: OrderKey>(things: &[T], mut key: impl FnMut(T) -> Known<K>) -> Known<Vec<T>> {
  let mut keyed = Vec::with_capacity(things.len());
  for &thing in things {
    let value = key(thing)?;
    if !value.finite() {
      return Err(NoVerdict::on(Reason::Arithmetic, thing));
    }
    keyed.push((value, thing));
  }
  keyed.sort_by(|(x, a), (y, b)| x.partial_cmp(y).expect("unordered reading").then_with(|| ids(a, b)));
  Ok(keyed.into_iter().map(|(_, thing)| thing).collect())
}

fn ids<T: Thing>(a: &T, b: &T) -> Ordering {
  if a.number() == b.number() {
    return Ordering::Equal;
  }
  // Keep the judged handle second to avoid claiming a symmetric pair.
  let earlier = if FIRST.get() == a.number() {
    !b.precedes(*a)
  } else {
    a.precedes(*b)
  };
  if earlier { Ordering::Less } else { Ordering::Greater }
}

/// All other reachable things once, by hop count and then by id.
///
/// # Errors
/// Propagates the first error returned by the neighbour function.
///
/// # Panics
/// Comparing distinct ids needs the WebAssembly host.
pub fn reachable<T: Thing>(start: T, neighbours: impl FnMut(T) -> Known<Vec<T>>) -> Known<Vec<T>> {
  reachable_with_limit(start, neighbours, i64::MAX)
}

/// As [`reachable`], checking for another step on the last allowed layer.
///
/// # Errors
/// Propagates neighbour errors. A negative limit or a new thing beyond
/// the step limit gives [`Reason::CannotMeasure`] at the frontier.
///
/// # Panics
/// Comparing distinct ids needs the WebAssembly host.
pub fn reachable_with_limit<T: Thing>(
  start: T,
  mut neighbours: impl FnMut(T) -> Known<Vec<T>>,
  mut steps: i64,
) -> Known<Vec<T>> {
  if steps < 0 {
    return Err(NoVerdict::on(Reason::CannotMeasure, start));
  }
  let mut seen = HashSet::from([start.number()]);
  let mut result = Vec::new();
  let mut layer = vec![start];
  let mut next = Vec::new();
  while !layer.is_empty() {
    for here in layer.drain(..) {
      for other in neighbours(here)? {
        if seen.insert(other.number()) {
          if steps == 0 {
            return Err(NoVerdict::on(Reason::CannotMeasure, here));
          }
          next.push(other);
        }
      }
    }
    next.sort_by(ids);
    result.extend_from_slice(&next);
    std::mem::swap(&mut layer, &mut next);
    steps -= 1;
  }
  Ok(result)
}

#[cfg(test)]
mod tests {
  use super::in_order_by;
  use crate::{AnyThing, Length, NoVerdict, Reason, Thing};

  #[test]
  fn checking_keys_preserves_adjacent_whole_counts() {
    let (b, c) = (AnyThing::at(1), AnyThing::at(2));
    let result = in_order_by(&[b, c], |one| Ok(i64::MAX - i64::from(one.number()))).unwrap();
    assert_eq!(result[0].number(), c.number());
  }

  #[test]
  fn a_nonfinite_key_is_a_gap_even_without_a_comparison() {
    let (b, c) = (AnyThing::at(1), AnyThing::at(2));
    let gap = NoVerdict::on(Reason::Arithmetic, c);
    for things in [&[b, c][..], &[c, b], &[c]] {
      let result = in_order_by(things, |one| Ok(f64::from(one.number()) * 1e308 * 0.0));
      assert_eq!(result.unwrap_err(), gap);
    }
    for value in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
      let result = in_order_by(&[c], |_| Ok(Length::of_base(value)));
      assert_eq!(result.unwrap_err(), gap);
    }
  }
}

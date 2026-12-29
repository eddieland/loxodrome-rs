//! List operations within one judgement.
use std::cell::Cell;
use std::cmp::Ordering;

use crate::{Known, Thing};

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

/// Copy things in ascending reading order with ties in ascending id order.
/// Read the key once per occurrence, in the original order.
///
/// # Errors
/// Propagates the first error from the reading.
///
/// # Panics
/// Comparing distinct ids needs the WebAssembly host. Keys must have a total
/// order.
pub fn in_order_by<T: Thing, K: PartialOrd>(things: &[T], mut key: impl FnMut(T) -> Known<K>) -> Known<Vec<T>> {
  let mut keyed = Vec::with_capacity(things.len());
  for &thing in things {
    keyed.push((key(thing)?, thing));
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

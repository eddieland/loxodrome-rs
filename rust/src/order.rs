//! List operations within one judgement.
use std::cell::Cell;
use std::cmp::Ordering;
use std::collections::HashSet;

use crate::{Known, NoVerdict, Reason, Thing};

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

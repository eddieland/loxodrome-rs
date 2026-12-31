//! How a value and a gap go from one module to another. Outside a module there
//! is no engine, so these few words stand in for it.

use std::cell::Cell;

use super::*;
use crate::{Length, mm};

thread_local! {
  /// The number of the last gap, or -1.
  static WHY: Cell<i32> = const { Cell::new(-1) };
  /// Elsewhere the words refuse, as they do outside a module.
  static STANDS_IN: Cell<bool> = const { Cell::new(false) };
}

pub mod core {
  pub use crate::core::*;

  /// The number of the last gap, once.
  pub fn why() -> i32 {
    super::WHY.replace(-1)
  }
  pub fn unknown(reason: i32, about: i32, subject: i32, property: i32) -> i32 {
    if !super::STANDS_IN.get() {
      return crate::core::unknown(reason, about, subject, property);
    }
    super::WHY.set(10 * reason + subject);
    0
  }
}

pub mod answer {
  pub fn watch(file: &'static str) {
    if !super::STANDS_IN.get() {
      crate::answer::watch(file);
    }
  }
}

fn gap() -> NoVerdict {
  NoVerdict::about(Reason::TooShort, 3)
}

/// What a caller gets of what the other module made.
fn passed<T: Passed>(make: impl FnOnce() -> Known<T>) -> Known<T> {
  STANDS_IN.set(true);
  let told = measured(|| made(make));
  STANDS_IN.set(false);
  told
}

/// What is known, or whether the caller has to say why not.
fn known<T: Passed + Clone>(value: &Known<T>) -> Option<T> {
  passed(|| value.clone()).ok()
}

#[test]
fn a_gap_of_a_measurement_is_not_the_same_as_none() {
  assert_eq!(known(&Ok(None::<Length>)), Some(None));
  assert_eq!(known(&Err::<Option<Length>, _>(gap())), None);
  assert_eq!(known(&Ok(None::<f64>)), Some(None));
  assert_eq!(known(&Err::<Option<f64>, _>(gap())), None);
  assert_eq!(known(&Ok(None::<i64>)), Some(None));
  assert_eq!(known(&Err::<Option<i64>, _>(gap())), None);
  assert_eq!(known(&Ok(None::<bool>)), Some(None));
  assert_eq!(known(&Err::<Option<bool>, _>(gap())), None);
  assert_eq!(known(&Ok(Some(mm(2.0)))), Some(Some(mm(2.0))));
}

#[test]
fn a_gap_arrives_with_the_reason_that_was_given() {
  // An older reason is gone.
  WHY.set(7);
  let told = passed(|| Err::<f64, _>(gap())).unwrap_err();
  let [_, _, number, _] = told.said;
  assert_eq!(number, 10 * gap().said[0] + 3);
  assert_eq!(WHY.get(), -1);
}

#[test]
fn a_gap_without_a_reason_stops_the_caller() {
  WHY.set(7);
  let none = std::panic::catch_unwind(|| measured::<f64>(|| f64::NAN).is_ok());
  assert!(none.is_err());
}

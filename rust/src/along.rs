//! A value along a line or a chain. Distances follow the first side.
//!
//! All questions return a reason with no verdict for a missing stretch or
//! required height. As for other measurements, using numbers from another
//! judgement or exhausting the engine's storage stops the rule.

use crate::measure::{Passed, measured};
use crate::{Known, Length, Line, NoVerdict, Place, Value, core};

/// A line or several consecutive lines, each drawn in either direction.
pub trait WithSurvey: Line {}

/// A line or a chain of lines.
pub trait Side<T: Line> {
  #[doc(hidden)]
  fn lines(self) -> i32;
}

impl<T: Line> Side<T> for T {
  fn lines(self) -> i32 {
    [self].as_slice().out()
  }
}

impl<T: Line> Side<T> for &[T] {
  fn lines(self) -> i32 {
    self.out()
  }
}

impl<T: Line> Side<T> for Vec<T> {
  fn lines(self) -> i32 {
    self.out()
  }
}

impl<T: Line, const N: usize> Side<T> for [T; N] {
  fn lines(self) -> i32 {
    self.as_slice().out()
  }
}

/// Distance from each place on the left to the nearest place on the entire
/// right. A section cuts only the left.
///
/// # Errors
/// Either side is empty, disconnected, upright or too far away.
pub fn nearest_gap<L: Line, R: Line>(left: impl Side<L>, right: impl Side<R>) -> Known<Profile> {
  known(core::along_open(3, left.lines(), right.lines())).map(Profile)
}

/// Plan distance between places the same fraction along each side.
/// The second side turns to match ends.
///
/// # Errors
/// Either side is empty, disconnected, upright or too far away.
pub fn paired_gap<L: Line, R: Line>(left: impl Side<L>, right: impl Side<R>) -> Known<Profile> {
  known(core::along_open(0, left.lines(), right.lines())).map(Profile)
}

/// Signed height of the first side above the second, paired as for
/// [`paired_gap`].
///
/// # Errors
/// As for [`paired_gap`]. A question that needs an unknown height gives no
/// verdict.
pub fn height_above<L: WithSurvey, R: WithSurvey>(left: impl Side<L>, right: impl Side<R>) -> Known<Profile> {
  known(core::along_open(1, left.lines(), right.lines())).map(Profile)
}

/// Height above zero. Its rate of change is the signed slope.
///
/// # Errors
/// As for [`height_above`].
pub fn heights<L: WithSurvey>(line: impl Side<L>) -> Known<Profile> {
  known(core::along_open(2, line.lines(), -1)).map(Profile)
}

fn known(handle: i32) -> Known<i32> {
  if handle >= 0 {
    return Ok(handle);
  }
  let why = core::why();
  assert!(why >= 0, "the profile is too large or from another judgement");
  Err(NoVerdict::as_said(why))
}

/// A stretch of a line, for this judgement only.
#[derive(Clone, Copy, Debug)]
pub struct Profile(i32);

/// One value and where it holds.
#[derive(Clone, Copy, Debug)]
pub struct Reading {
  pub value: Length,
  /// From the original start, also on a shorter stretch.
  pub after: Length,
  /// The place on the first side.
  pub at: Place,
  /// The matching place on the second side, or the first for heights.
  pub beside: Place,
}

impl Reading {
  fn new(handle: i32) -> Self {
    Self {
      value: Length::of_base(core::reading_length(handle, 0)),
      after: Length::of_base(core::reading_length(handle, 1)),
      at: Place::of(core::reading_place(handle, 0)),
      beside: Place::of(core::reading_place(handle, 1)),
    }
  }
}

impl Profile {
  /// First least value, even between drawn places.
  ///
  /// # Errors
  /// A height needed on this stretch is unknown.
  pub fn min(self) -> Known<Reading> {
    known(core::along_read(self.0, 0, 0.)).map(Reading::new)
  }
  /// First greatest value.
  ///
  /// # Errors
  /// As for [`Self::min`].
  pub fn max(self) -> Known<Reading> {
    known(core::along_read(self.0, 1, 0.)).map(Reading::new)
  }
  /// At an offset from the start of this stretch.
  ///
  /// # Errors
  /// Outside the stretch or missing a required height.
  pub fn at(self, after: Length) -> Known<Reading> {
    known(core::along_read(self.0, 2, after.base())).map(Reading::new)
  }
  /// Mean weighted by length.
  ///
  /// # Errors
  /// As for [`Self::min`].
  pub fn mean(self) -> Known<Length> {
    measured(|| core::along_stat(self.0, 0, 0.))
  }
  /// Greatest absolute change per unit of length.
  ///
  /// # Errors
  /// As for [`Self::min`].
  pub fn max_rate(self) -> Known<f64> {
    measured(|| core::along_stat(self.0, 1, 0.))
  }
  /// Fraction of the length strictly below a limit such as `mm(850.0)`, from 0
  /// to 1.
  ///
  /// # Errors
  /// As for [`Self::min`].
  pub fn share_below(self, limit: Length) -> Known<f64> {
    measured(|| core::along_stat(self.0, 2, limit.base()))
  }
  /// Signed change per length, looking ahead except at the end.
  ///
  /// # Errors
  /// As for [`Self::at`].
  pub fn rate_at(self, after: Length) -> Known<f64> {
    measured(|| core::along_stat(self.0, 3, after.base()))
  }
  /// Length of the stretch on the first side.
  pub fn length(self) -> Length {
    Length::of_base(core::along_stat(self.0, 4, 0.))
  }
  /// Require this much from the start. Use [`Self::up_to`] to accept less.
  ///
  /// # Errors
  /// The requested stretch is empty or extends beyond this one.
  pub fn first(self, length: Length) -> Known<Self> {
    known(core::along_slice(self.0, 0, length.base(), 0.)).map(Self)
  }
  /// Take this much from the start or the whole stretch if shorter.
  ///
  /// # Errors
  /// The requested length is zero or negative.
  pub fn up_to(self, length: Length) -> Known<Self> {
    known(core::along_slice(self.0, 3, length.base(), 0.)).map(Self)
  }
  /// Leave out this much at both ends.
  ///
  /// # Errors
  /// A negative length or no stretch left.
  pub fn trim(self, length: Length) -> Known<Self> {
    known(core::along_slice(self.0, 1, length.base(), 0.)).map(Self)
  }
  /// Between offsets from the start of this stretch.
  ///
  /// # Errors
  /// As for [`Self::first`].
  pub fn between(self, start: Length, end: Length) -> Known<Self> {
    known(core::along_slice(self.0, 2, start.base(), end.base())).map(Self)
  }
  /// The ends, breaks and interior minima, in order.
  ///
  /// # Errors
  /// As for [`Self::min`].
  pub fn readings(self) -> Known<Vec<Reading>> {
    let list = known(core::along_walk(self.0))?;
    Ok(
      (0..core::list_count(list))
        .map(|i| Reading::new(core::list_at(list, i) as i32))
        .collect(),
    )
  }
}

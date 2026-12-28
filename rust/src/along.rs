//! A value along a line or a chain. Distances follow the first side.
//!
//! All questions return a reason with no verdict for a missing stretch or
//! required height. As for other measurements, using numbers from another
//! judgement or exhausting the engine's storage stops the rule.

use crate::measure::{Passed, measured};
use crate::{Known, Length, Line, NoVerdict, Place, Value, core};

/// Generated marker for a surveyed line. Individual samples may be
/// missing. A plan-only line cannot enter [`heights`].
pub trait WithSurvey: Line {}

/// One line, array, slice or vector in walking order. Ends must meet
/// exactly. The engine may reverse individual lines to make the joins.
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
/// # Panics
/// A native call, stale handle or exhausted [`Profile`] storage.
pub fn nearest_gap<L: Line, R: Line>(left: impl Side<L>, right: impl Side<R>) -> Known<Profile> {
  known(core::along_open(3, left.lines(), right.lines())).map(Profile)
}

#[doc = include_str!("docs/along-paired_gap.md")]
pub fn paired_gap<L: Line, R: Line>(left: impl Side<L>, right: impl Side<R>) -> Known<Profile> {
  known(core::along_open(0, left.lines(), right.lines())).map(Profile)
}

#[doc = "Signed height of the first side above the second, paired as for\n[`paired_gap`].\n"]
/// # Errors
/// As for [`paired_gap`]. A question that needs an unknown height gives no
/// verdict.
/// # Panics
/// A native call, stale handle or exhausted [`Profile`] storage.
pub fn height_above<L: WithSurvey, R: WithSurvey>(left: impl Side<L>, right: impl Side<R>) -> Known<Profile> {
  known(core::along_open(1, left.lines(), right.lines())).map(Profile)
}

/// Signed height above zero. The rate is rise divided by plan
/// length. A missing sample outside the requested stretch need not
#[doc = "affect the answer.\n\n# Errors\nAs for [`height_above`].\n# Panics"]
/// A native call, stale handle or exhausted [`Profile`] storage.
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

/// A continuous measurement along the first side, valid for one judgement.
/// Use [`paired_gap`] for matching fractions, [`nearest_gap`] for clearance
/// and [`heights`] for slope. Offsets and lengths follow Earth chords.
/// All vertices must fit within 20 km of the first. The plane rounds
/// each axis to 1 µm. At fixed fractions that contributes at most √2 µm
/// to a gap. See the [derivation and limits](https://github.com/eddieland/loxodrome-rs/blob/main/docs/wiki/Along-a-line.md).
/// It gives no bound on geodesic error.
///
/// One pass over the pieces supplies extrema, mean and maximum rate.
/// Later calls reuse the summary. A spot uses binary search. A threshold
/// or a walk takes another pass. Offsets are relative to the current
/// slice. An excess up to 1 µm at the end counts as the end.
///
/// # Panics
/// All profile calls require the WebAssembly host. Stale handles and
/// exhausted storage can stop the rule. Cap a judgement at 1,000,000
/// input positions, 1,000,000 nearest pieces and 2,000,000 walk readings.
#[derive(Clone, Copy, Debug)]
pub struct Profile(i32);

/// One value and where it holds.
#[derive(Clone, Copy, Debug)]
pub struct Reading {
  /// Unrounded gap or signed height in base micrometres. Comparing the
  /// two rounded map pins again can give a different value.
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
  /// Read at a nonnegative offset from this stretch's start, including
  /// both ends. [`Reading::after`] still counts from the original start.
  /// A spot exactly on a vertex needs only its own height.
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
  /// Allocate the ends, breaks, nearest switches and interior minima in
  /// walking order. Use [`Self::min`] to avoid allocating the full list.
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

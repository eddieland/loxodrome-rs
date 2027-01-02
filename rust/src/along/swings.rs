//! Track both extremes until the first qualifying move. Then freeze
//! the start and follow the other extreme until a qualifying reversal.

use super::{Length, Profile, Reading, Value, core, known};
use crate::Known;

/// One rise or fall in walking order.
#[derive(Clone, Copy, Debug)]
pub struct ProfileSwing {
  /// End value less start value.
  pub change: Length,
  /// Distance along the first side.
  pub length: Length,
  /// Last visit to the starting extreme.
  pub start: Reading,
  /// First visit to the ending extreme.
  pub end: Reading,
}

impl Profile {
  /// Rises and falls of at least this size. Ignore smaller reversals.
  /// The readings include every turning point, but a change that matches
  /// the limit to the last digit can fall on either side because of
  /// ordinary floating-point rounding far below a micrometer.
  /// Only equal readings tie, even on a nearly level stretch.
  ///
  /// # Errors
  /// As for [Self::readings].
  /// # Panics
  /// As for [Self::readings], or unless the threshold is positive and finite.
  pub fn swings(self, at_least: Length) -> Known<Vec<ProfileSwing>> {
    let limit = at_least.base();
    assert!(limit.is_finite() && limit > 0., "expected a positive finite length");
    let list = known(core::along_walk(self.0))?;
    let samples = (0..core::list_count(list)).map(|i| {
      let r = core::list_at(list, i) as i32;
      (r, core::reading_length(r, 0))
    });
    let mut result = Vec::new();
    // Only fetch offsets and pins for the result. Adjacent swings
    // share a reading unless there was a tie at the turn.
    let mut previous = None;
    scan(samples, limit, |(a, x), (b, y)| {
      let start = match previous {
        Some((handle, reading)) if handle == a => reading,
        _ => Reading::with_value(a, x),
      };
      let end = Reading::with_value(b, y);
      previous = Some((b, end));
      result.push(ProfileSwing {
        change: end.value - start.value,
        length: end.after - start.after,
        start,
        end,
      });
    });
    Ok(result)
  }
}

#[derive(Clone, Copy)]
struct Extreme<T> {
  first: T,
  last: T,
  value: f64,
}

impl<T: Copy> Extreme<T> {
  fn new(at: T, value: f64) -> Self {
    Self {
      first: at,
      last: at,
      value,
    }
  }
}

fn scan<T: Copy>(mut samples: impl Iterator<Item = (T, f64)>, limit: f64, mut give: impl FnMut((T, f64), (T, f64))) {
  let mut emit = |start: Extreme<T>, end: Extreme<T>| give((start.last, start.value), (end.first, end.value));
  let Some((at, value)) = samples.next() else { return };
  let mut low = Extreme::new(at, value);
  let mut high = low;
  let mut direction = 0;
  for (at, value) in samples {
    if direction <= 0 && value - low.value >= limit {
      if direction < 0 {
        emit(high, low);
      }
      direction = 1;
      high = Extreme::new(at, value);
    } else if direction >= 0 && high.value - value >= limit {
      if direction > 0 {
        emit(low, high);
      }
      direction = -1;
      low = Extreme::new(at, value);
    } else {
      if direction <= 0 && value <= low.value {
        if value < low.value {
          low = Extreme::new(at, value);
        }
        low.last = at;
      }
      if direction >= 0 && value >= high.value {
        if value > high.value {
          high = Extreme::new(at, value);
        }
        high.last = at;
      }
    }
  }
  if direction > 0 {
    emit(low, high);
  } else if direction < 0 {
    emit(high, low);
  }
}

#[cfg(test)]
mod tests {
  use super::scan;

  fn swings(line: &[i32], limit: i32) -> Vec<(usize, usize)> {
    let mut result = Vec::new();
    scan(line.iter().copied().map(f64::from).enumerate(), limit.into(), |a, b| {
      result.push((a.0, b.0))
    });
    result
  }

  #[test]
  fn leave_late_and_arrive_early() {
    assert_eq!(swings(&[2, 0, 0, 3, 7, 5, 10, 10, 9, 10, 0, 1], 10), [(2, 6), (9, 10)]);
    assert_eq!(swings(&[0, 1, 2, 3, 4], 4), [(0, 4)]);
    assert!(swings(&[1, 3, 0, 3], 4).is_empty());
    assert_eq!(swings(&[0, 100, 101, 100, 0], 100), [(0, 2), (2, 4)]);
  }

  // Search all earlier readings for the first qualifying pair, then
  // search each growing prefix afresh for a reversal from its extreme.
  fn slow(v: &[i32], limit: i32) -> Vec<(usize, usize)> {
    let mut result = vec![];
    let Some(mut i) = (1..v.len()).find(|&i| v[..i].iter().any(|x| (v[i] - x).abs() >= limit)) else {
      return result;
    };
    let mut sign = if v[i] - v[..i].iter().min().unwrap() >= limit {
      1
    } else {
      -1
    };
    let mut start = (0..i).rev().min_by_key(|&j| sign * v[j]).unwrap();
    loop {
      let stop = (i + 1..v.len())
        .find(|&k| (i..k).any(|j| sign * (v[j] - v[k]) >= limit))
        .unwrap_or(v.len());
      let end = (i..stop).min_by_key(|&j| -sign * v[j]).unwrap();
      result.push((start, end));
      if stop == v.len() {
        return result;
      }
      start = (i..stop).rev().find(|&j| v[j] == v[end]).unwrap();
      sign = -sign;
      i = stop;
    }
  }

  #[test]
  fn random_walks_both_ways() {
    let mut seed = 731_u32;
    let mut next = || {
      seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
      (seed >> 16) as i32
    };
    for _ in 0..5000 {
      let mut h = 0;
      let mut v: Vec<_> = (0..next() % 48)
        .map(|_| {
          h += next() % 9 - 4;
          h
        })
        .collect();
      let limit = 1 + next() % 12;
      let actual = swings(&v, limit);
      assert_eq!(actual, slow(&v, limit), "{v:?} at {limit}");
      v.reverse();
      let mirrored: Vec<_> = actual
        .into_iter()
        .rev()
        .map(|(a, b)| (v.len() - 1 - b, v.len() - 1 - a))
        .collect();
      assert_eq!(swings(&v, limit), mirrored);
    }
  }
}

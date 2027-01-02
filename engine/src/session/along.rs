//! Profiles and readings live for one judgement, like places. Sections share
//! the track. Only places that somebody asks to see go onto the place shelf.

use super::{Session, Shelf, handle, number, with};
use crate::along::{Error, Field, Profile, Reading, Work};
use crate::judge::TOO_SHORT;
use crate::made;
use crate::map::Thing;

const MISSING_HEIGHT: i32 = 3;
// A list can repeat a very long line. Bound the expansion before allocating.
const MOST: usize = 1_000_000;

#[derive(Default)]
pub(super) struct Along {
  profiles: Shelf<Profile>,
  readings: Shelf<(i32, Reading)>,
  last: Option<(Field, Vec<Thing>, Vec<Thing>, i32)>,
  positions: usize,
  kept_pieces: usize,
  work: Work,
  rule_limit: Option<i32>,
  host_limit: Option<i32>,
}

impl Along {
  pub fn clear(&mut self) {
    self.profiles.clear();
    self.readings.clear();
    self.last = None;
    self.positions = 0;
    self.kept_pieces = 0;
    self.work = Work::default();
    self.rule_limit = None;
    self.host_limit = None;
  }

  fn start(&mut self) {
    let rule = self.rule_limit.take().unwrap_or(i32::MAX);
    let host = self.host_limit.take().unwrap_or(i32::MAX);
    self.work = Work::new(rule.min(host));
  }
}

impl Session {
  fn trouble(&mut self, error: Error) {
    let (reason, line) = match error {
      Error::Limit => return,
      Error::Short(line) => (TOO_SHORT, line),
      Error::Height(line, index) => {
        // A 0.1.0 survey wrapper reported the judgement's first subject.
        let source = self.map().and_then(|m| m.made.extended(line)?.missing_height(index));
        (MISSING_HEIGHT, source.unwrap_or(line))
      }
    };
    let subject = if line < made::FIRST {
      line
    } else {
      self.call.named.first().copied().unwrap_or(line)
    };
    self.not_known(reason, subject);
  }

  fn side(&mut self, list: i32) -> Option<Vec<Thing>> {
    let count = self.full_list(list)?.len();
    if count > MOST {
      return None;
    }
    self.along.work.charge(count as i32 * 16).ok()?;
    let mut side = Vec::with_capacity(count);
    for i in 0..count {
      let value = self.lists.get(list)?[i];
      let line = self.drawn(value as i32)?;
      if value != f64::from(line) {
        return None;
      }
      side.push(line);
    }
    Some(side)
  }

  fn open_profile(&mut self, field: Field, left: Vec<Thing>, right: Vec<Thing>) -> Option<i32> {
    if left.is_empty() || (field != Field::Height && right.is_empty()) {
      let &subject = self.call.named.first().or(left.first()).or(right.first())?;
      self.trouble(Error::Short(subject));
      return None;
    }
    // Lines made by a measurement can still grow.
    let stable = left.iter().chain(&right).all(|&line| line < made::FIRST);
    if stable
      && let Some((kind, a, b, number)) = &self.along.last
      && (*kind, a, b) == (field, &left, &right)
    {
      return Some(*number);
    }
    for &line in left.iter().chain(&right) {
      if matches!(field, Field::Height | Field::Above) {
        self.check_survey(line)?;
      }
      let count = self.map()?.ecef(line).len();
      if count < 2 || self.map()?.is_area(line) {
        self.trouble(Error::Short(line));
        return None;
      }
      self.along.positions += count;
      if self.along.positions > MOST {
        return None;
      }
      self.along.work.charge(count as i32 * 128).ok()?;
    }
    let mut work = std::mem::take(&mut self.along.work);
    let profile = self
      .map()
      .map(|map| Profile::new(map, field, &left, &right, &mut work, MOST - self.along.kept_pieces));
    self.along.work = work;
    let profile = profile?.map_err(|e| self.trouble(e)).ok()?;
    if field == Field::Nearest {
      self.along.kept_pieces += profile.count();
    }
    let number = self.along.profiles.put(profile);
    if stable {
      self.along.last = Some((field, left, right, number));
    }
    Some(number)
  }

  fn query<T>(&mut self, profile: i32, cost: Cost, ask: impl FnOnce(&Profile) -> Result<T, Error>) -> Option<T> {
    self.why = None;
    let p = self.along.profiles.get(profile)?;
    let each = match cost {
      Cost::Summary if !p.summarized() => 160,
      Cost::Walk => 80,
      _ => 0,
    };
    if each != 0 {
      self.along.work.charge(each * p.count() as i32).ok()?;
    }
    ask(p).map_err(|e| self.trouble(e)).ok()
  }
}

enum Cost {
  Fixed,
  Summary,
  Walk,
}

/// Supply the rule's remaining steps for its next profile operation.
/// Pass a nonnegative whole count. The conversion truncates and saturates
/// at `i32::MAX`. Returns zero.
pub fn along_budget(steps: f64) -> i32 {
  with(|s| s.along.rule_limit = Some(steps as i32));
  0
}

/// Limit the next profile operation by the host's own remaining fuel.
/// A larger allowance saturates at `i32::MAX`.
pub fn along_host_budget(steps: u64) {
  with(|s| s.along.host_limit = Some(i32::try_from(steps).unwrap_or(i32::MAX)));
}

/// Steps taken by the last operation, or the allowance plus one if it stopped
/// early.
pub fn along_steps() -> i32 {
  with(|s| s.along.work.steps())
}

/// Build a profile from line lists. Choose 0 for paired, 1 for above,
/// 2 for height (ignores the right list) or 3 for nearest. Returns −1
/// on failure. Check [`super::why`]. See the [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md).
pub fn along_open(field: i32, left: i32, right: i32) -> i32 {
  handle(with(|s| {
    s.why = None;
    s.along.start();
    let field = match field {
      0 => Field::Paired,
      1 => Field::Above,
      2 => Field::Height,
      3 => Field::Nearest,
      _ => return None,
    };
    let left = s.side(left)?;
    let right = if field == Field::Height {
      Vec::new()
    } else {
      s.side(right)?
    };
    s.open_profile(field, left, right)
  }))
}

/// Make a profile of signed differences over a positive window in
/// micrometres. Returns −1 on failure. Check [`super::why`].
pub fn along_change(profile: i32, over: f64) -> i32 {
  handle(with(|s| {
    s.why = None;
    s.along.start();
    let p = s.along.profiles.get(profile)?;
    let change = p
      .change(over, &mut s.along.work, MOST - s.along.kept_pieces)
      .map_err(|e| s.trouble(e))
      .ok()?;
    s.along.kept_pieces += change.count();
    Some(s.along.profiles.put(change))
  }))
}

/// Share a section of the track. Modes 0–3 select the first `a`,
/// trim `a` from both ends, take `a` to `b`, or take up to `a`.
/// Use finite micrometres. Invalid requests give −1.
pub fn along_slice(profile: i32, how: i32, a: f64, b: f64) -> i32 {
  handle(with(|s| {
    if !(0..=3).contains(&how) || !a.is_finite() || !b.is_finite() {
      s.why = None;
      return None;
    }
    let section = s.query(profile, Cost::Fixed, |p| match how {
      0 => p.section(0., a),
      1 => p.section(a, p.length() - a),
      2 => p.section(a, b),
      _ => p.section(0., a.min(p.length())),
    })?;
    Some(s.along.profiles.put(section))
  }))
}

/// Modes 0 and 1 request the minimum and maximum. Mode 2 reads at
/// `offset` micrometres. A nonfinite offset fails even in modes 0 and 1.
/// Returns a reading handle or −1.
pub fn along_read(profile: i32, how: i32, offset: f64) -> i32 {
  handle(with(|s| {
    s.along.start();
    if !(0..=2).contains(&how) || !offset.is_finite() {
      s.why = None;
      return None;
    }
    let cost = if how == 2 { Cost::Fixed } else { Cost::Summary };
    let reading = s.query(profile, cost, |p| match how {
      0 => p.min(),
      1 => p.max(),
      _ => p.at(offset),
    })?;
    Some(s.along.readings.put((profile, reading)))
  }))
}

/// Modes 0–4 give mean (µm), maximum rate, share below `value` (µm),
/// rate at `value` (µm) or length (µm). Rates and shares are ratios.
/// The share walks the profile. Invalid input or failure gives NaN.
pub fn along_stat(profile: i32, how: i32, value: f64) -> f64 {
  number(with(|s| {
    s.along.start();
    if !(0..=4).contains(&how) || !value.is_finite() {
      s.why = None;
      return None;
    }
    let cost = match how {
      0 | 1 => Cost::Summary,
      2 => Cost::Walk,
      _ => Cost::Fixed,
    };
    s.query(profile, cost, |p| match how {
      0 => p.mean(),
      1 => p.max_rate(),
      2 => p.share_below(value),
      3 => p.rate_at(value),
      _ => Ok(p.length()),
    })
    .filter(|v| v.is_finite())
  }))
}

/// A list of readings at the ends, breaks and interior minima.
/// The list contains handles. Returns −1 on failure, including a total
/// over two million stored readings. Requires a walk of the track.
pub fn along_walk(profile: i32) -> i32 {
  handle(with(|s| {
    s.along.start();
    let all = s.query(profile, Cost::Walk, Profile::readings)?;
    if s.along.readings.all.len() + all.len() > 2 * MOST {
      return None;
    }
    let numbers = all
      .into_iter()
      .map(|r| f64::from(s.along.readings.put((profile, r))))
      .collect();
    Some(s.lists.put(numbers))
  }))
}

/// Pass 0 for value or 1 for distance along the original first side,
/// both in micrometres. An invalid selector or handle gives NaN.
pub fn reading_length(reading: i32, after: i32) -> f64 {
  number(with(|s| {
    let (_, r) = s.along.readings.get(reading)?;
    match after {
      0 => Some(r.value),
      1 => Some(r.after),
      _ => None,
    }
  }))
}

/// Pass 0 for the first side or 1 for the second. A bad handle or
/// selector gives −1. A height profile uses the first side for both.
pub fn reading_place(reading: i32, side: i32) -> i32 {
  handle(with(|s| {
    let &(profile, r) = s.along.readings.get(reading)?;
    let other = match side {
      0 => false,
      1 => true,
      _ => return None,
    };
    let place = s.along.profiles.get(profile)?.place(s.map()?, r, other);
    Some(s.places.put(Ok(place)))
  }))
}

#[cfg(test)]
mod tests {
  use super::*;
  use crate::session::{begin, list_add, list_at, list_count, list_new, place_thing, why};
  use crate::tests::{draw, open};

  fn side(lines: &[i32]) -> i32 {
    let list = list_new();
    for &line in lines {
      list_add(list, f64::from(line));
    }
    list
  }

  #[test]
  fn one_observation_suffices_for_a_spot_but_not_a_rate() {
    let mut map = open();
    crate::rows::edit(
      &mut map,
      r#"{"crs":"OGC:CRS84","line":[
      {"id":"A","plan":[[0,0,700],[0,1000,null]]},
      {"id":"B","plan":[[0,1000,null],[0,0,700]]}
    ]}"#,
    )
    .unwrap();
    with(|s| s.hold_map(map));
    begin(0, -1);
    let height = along_open(2, side(&[0]), -1);
    let above = along_open(1, side(&[0]), side(&[1]));
    for (profile, value) in [(height, 700_000.), (above, 0.)] {
      assert_eq!(reading_length(along_read(profile, 2, 0.), 0), value);
      assert_eq!(along_read(profile, 2, 1.), -1);
      assert!(along_stat(profile, 3, 0.).is_nan());
      assert!(along_stat(profile, 0, 0.).is_nan());
    }
    let back = along_open(2, side(&[1]), -1);
    let end = along_stat(back, 4, 0.);
    assert_eq!(reading_length(along_read(back, 2, end), 0), 700_000.);
  }

  #[test]
  fn missing_height_follows_the_source_through_a_second_join() {
    use crate::session::{line_add, line_extend, line_length, line_new, place_along, place_on};

    let mut map = open();
    crate::rows::edit(
      &mut map,
      r#"{"crs":"OGC:CRS84","line":[
      {"id":"A","plan":[[0,0,700],[0,1000,800]]},
      {"id":"B","plan":[[1000,0,null],[1000,1000,null]]}
    ]}"#,
    )
    .unwrap();
    with(|s| s.hold_map(map));
    begin(0, -1);
    let (a, b) = (place_on(0, 0), place_on(1, 0));
    let join = line_new();
    assert_eq!(line_extend(join, a, b), 2);
    let middle = place_along(join, line_length(join) / 2.);
    assert_eq!(place_thing(middle), 0);
    let next = line_new();
    assert_eq!(line_extend(next, middle, place_on(0, 1)), 2);
    let profile = along_open(2, side(&[next]), -1);
    assert_eq!(reading_length(along_read(profile, 2, line_length(next)), 0), 800_000.);
    assert_eq!(along_read(profile, 2, 0.), -1);
    let n = why();
    with(|s| {
      let gap = s.reason(n).unwrap();
      assert_eq!((gap.reason, gap.subject), (MISSING_HEIGHT, 1));
    });

    // Using both constructors in one judgement must not change the old one.
    let old = line_new();
    line_add(old, a);
    line_add(old, b);
    let profile = along_open(2, side(&[old]), -1);
    assert!(along_stat(profile, 0, 0.).is_nan());
    let n = why();
    with(|s| {
      let gap = s.reason(n).unwrap();
      assert_eq!((gap.reason, gap.subject), (MISSING_HEIGHT, 0));
    });
  }

  #[test]
  fn moving_a_symmetric_pair_cannot_exchange_the_heights() {
    let mut map = open();
    crate::rows::edit(
      &mut map,
      r#"{"crs":"OGC:CRS84","line":[
      {"id":"A","plan":[[10,0,2000],[10,1,2000]]},
      {"id":"B","plan":[[9,0,1000],[11,0,0]]},
      {"id":"C","plan":[[11,0,0],[9,0,1000]]}
    ]}"#,
    )
    .unwrap();
    with(|s| s.hold_map(map));
    begin(0, -1);
    // Reflection through the meridian of A swaps the ends of B.
    // At a tie pair the southern end of A with the western end of B.
    for other in [1, 2] {
      let profile = along_open(1, side(&[0]), side(&[other]));
      assert_eq!(reading_length(along_read(profile, 2, 0.), 0), 1_000_000.);
    }
  }

  #[test]
  fn averaging_a_ramp_keeps_a_half_millimetre() {
    let mut map = open();
    crate::rows::edit(
      &mut map,
      r#"{"crs":"OGC:CRS84","line":[
      {"id":"A","plan":[[0,0,0],[5,0,2001]]},
      {"id":"B","plan":[[0,0,0],[7,0,5999]]},
      {"id":"C","plan":[[5,0,2001],[0,0,0],[9,0,2001]]}
    ]}"#,
    )
    .unwrap();
    with(|s| s.hold_map(map));
    begin(0, -1);
    for (line, value) in [(0, 1_000_500.), (1, 2_999_500.), (2, 1_000_500.)] {
      let height = along_open(2, side(&[line]), -1);
      assert_eq!(along_stat(height, 0, 0.), value);
    }
  }

  #[test]
  fn unequal_banks_and_a_crossing_between_drawn_places() {
    let mut map = open();
    // The minimum is zero, halfway between the drawn places on both.
    draw(&mut map, "line", "a", &[[0., 0.], [4., 0.]]);
    draw(&mut map, "line", "b", &[[4., 2.], [0., -2.]]);
    with(|s| s.hold_map(map));
    begin(0, -1);
    let profile = along_open(0, side(&[0]), side(&[1]));
    assert!(along_steps() >= 4 * 128);
    let min = along_read(profile, 0, 0.);
    assert!(along_steps() > 0);
    let max = along_read(profile, 1, 0.);
    assert_eq!(along_steps(), 0);
    let close = |a: f64, b: f64| assert!((a - b).abs() < 200., "{a} vs {b}");
    close(reading_length(min, 0), 0.);
    close(reading_length(min, 1), 2e6);
    close(reading_length(max, 0), 2e6);
    close(along_stat(profile, 0, 0.), 1e6);
    assert!((along_stat(profile, 2, 1e6) - 0.5).abs() < 0.0001);
    assert!((along_stat(profile, 1, 0.) - 1.).abs() < 0.0001);
    let all = along_walk(profile);
    assert_eq!(list_count(all), 3);
    assert_eq!(reading_length(list_at(all, 1) as i32, 0), reading_length(min, 0));
    assert_eq!(place_thing(reading_place(min, 0)), 0);
    assert_eq!(place_thing(reading_place(min, 1)), 1);
    assert_eq!(along_open(0, side(&[0]), side(&[1])), profile);
    assert_eq!(along_steps(), 32);
    let first = along_slice(profile, 0, 1e6, 0.);
    close(reading_length(along_read(first, 0, 0.), 0), 1e6);
    assert_eq!(along_slice(first, 1, 5e5, 0.), -1);
    assert!(why() >= 0);
    assert_eq!(along_read(first, 2, 2e6), -1);
    assert!(why() >= 0);
    begin(0, -1);
    assert!(reading_length(min, 0).is_nan());
    assert_eq!(along_read(profile, 0, 0.), -1);
    assert_eq!(why(), -1);
  }

  #[test]
  fn nearest_keeps_the_target_and_the_work_of_a_switch() {
    let mut map = open();
    draw(&mut map, "line", "a", &[[0., 0.], [10., 0.]]);
    draw(&mut map, "line", "b", &[[0., 1.], [0., 8.], [10., 8.]]);
    draw(&mut map, "line", "c", &[[10., 1.], [10., 8.]]);
    with(|s| s.hold_map(map));
    begin(0, -1);
    let (left, right) = (side(&[0]), side(&[1, 2]));
    let p = along_open(3, left, right);
    assert!(along_steps() > 7 * 128 + 3 * 16);
    let widest = along_read(p, 1, 0.);
    assert!(along_steps() >= 320);
    assert!((reading_length(widest, 0) - 26_f64.sqrt() * 1e6).abs() < 200.);
    let after = reading_length(widest, 1);
    assert!((after - 5e6).abs() < 200.);
    let other = |reading| place_thing(reading_place(reading, 1));
    assert_eq!(other(widest), 1);
    assert_eq!(other(along_read(p, 2, after)), 1);
    assert_eq!(other(along_read(p, 2, after + 1e6)), 2);
    assert_eq!(along_open(3, left, right), p);
    assert_eq!(along_steps(), 3 * 16);
    assert!(along_stat(p, 0, 0.) > 1e6);
    assert_eq!(along_steps(), 0);
    assert_ne!(along_open(0, left, right), p);
    assert!(along_stat(p, 4, 0.) > 9.9e6);
    let clipped = along_slice(p, 3, 12e6, 0.);
    assert_eq!(along_stat(clipped, 4, 0.), along_stat(p, 4, 0.));
    assert_eq!(along_slice(p, 0, 12e6, 0.), -1);
    assert!(why() >= 0);
  }

  #[test]
  fn original_lines_survive_turning_and_slicing() {
    let mut map = open();
    for (id, xy) in [
      ("a", [[1., 0.], [0., 0.]]),
      ("b", [[1., 0.], [5., 0.]]),
      ("c", [[5., 2.], [3., 2.]]),
      ("d", [[0., 2.], [3., 2.]]),
    ] {
      draw(&mut map, "line", id, &xy);
    }
    with(|s| s.hold_map(map));
    begin(0, -1);
    let left = side(&[0, 1]);
    let right = side(&[2, 3]);
    let p = along_open(0, left, right);
    let slice = along_slice(p, 2, 2e6, 4e6);
    let r = along_read(slice, 2, 0.);
    assert_eq!(reading_length(r, 1), 2e6);
    assert!((reading_length(r, 0) - 2e6).abs() < 200.);
    assert_eq!(place_thing(reading_place(r, 0)), 1);
    assert_eq!(place_thing(reading_place(r, 1)), 3);
    assert_eq!(place_thing(reading_place(along_read(slice, 2, 1.5e6), 1)), 2);
    assert_eq!(with(|s| s.touched().to_vec()), [0, 1, 2, 3]);

    let reason = || {
      let n = why();
      with(|s| s.reason(n).unwrap().reason)
    };
    assert_eq!(along_open(0, left, side(&[])), -1);
    assert_eq!(reason(), TOO_SHORT);
    assert_eq!(along_open(0, left, side(&[1, 2])), -1);
    assert_eq!(reason(), TOO_SHORT);
    let above = along_open(1, left, right);
    assert!(along_stat(above, 0, 0.).is_nan());
    assert_eq!(reason(), MISSING_HEIGHT);
  }
}

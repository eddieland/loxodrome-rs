//! Merge the bends of a height profile with the same bends one window earlier.
use std::cell::OnceCell;
use std::collections::HashMap;
use std::rc::Rc;

use super::{Answer, Curve, Edge, Error, Piece, Profile, Track, Work};

pub(super) struct Window {
  pub over: f64,
  pub slopes: Vec<f64>,
  // A missing curve may still have a measured end. Keep these answers
  // here so repeated changes never need to recurse into earlier profiles.
  ends: HashMap<usize, [Answer<f64>; 2]>,
}

impl Window {
  pub fn spot(&self, index: usize, p: &Piece, after: f64, error: Error) -> Answer<f64> {
    if after == p.start || after == p.end {
      return self.ends[&index][usize::from(after != p.start)];
    }
    Err(error)
  }
}

// Shifting a bend can lose the last bit of either station. Treat
// breaks with no representable station between them at either end as one.
fn together(a: f64, b: f64, over: f64) -> bool {
  let (lo, hi) = (a.min(b), a.max(b));
  lo.next_up() >= hi || (lo + over).next_up() >= hi + over
}

impl Profile {
  // Keep derivatives independent of the subtraction of rounded heights.
  // For height above, either side may have split the other side's edge.
  fn slope(&self, index: usize) -> f64 {
    let track = &self.track;
    if let Some(w) = &track.change {
      return w.slopes[index];
    }
    let p = &track.pieces[index];
    let slope = |e: &Edge| (e.b[0] - e.a[0]) / (e.end - e.start);
    slope(&track.left[p.left]) - track.right.get(p.right).map_or(0., slope)
  }

  pub fn change(&self, over: f64, work: &mut Work, remaining: usize) -> Answer<Self> {
    if self.track.pieces[0].curve.is_ok_and(|c| !c.signed) || !over.is_finite() || over <= 0. {
      return Err(Error::Limit);
    }
    if over > self.length() + 1. {
      return Err(self.short());
    }
    let over = over.min(self.length());
    // Subtracting the length of a slice from its end need not recover
    // its exact start. A full window must still have only one reading.
    let end = if over == self.length() {
      self.start
    } else {
      self.end - over
    };
    let all = &self.track.pieces;
    let mut window = Window {
      over,
      slopes: Vec::new(),
      ends: HashMap::new(),
    };
    let mut pieces = Vec::new();
    let mut start = self.start;
    let range = self.range();
    let last = range.end - 1;
    let mut i = range.start;
    let mut j = all.partition_point(|p| p.end - over <= start).min(last);
    let mut previous = None;
    loop {
      if pieces.len() == remaining {
        return Err(Error::Limit);
      }
      work.charge(160)?;
      // Advance both walks past *all* breaks at this station. Only a
      // window spanning the whole stretch can give a zero-length piece.
      while i < last && (all[i].end <= start || together(start, all[i].end, over)) {
        i += 1;
      }
      while j < last && (all[j].end - over <= start || together(start, all[j].end - over, over)) {
        j += 1;
      }
      let (a, b) = (&all[i], &all[j]);
      let shifted = b.end - over;
      let next = if together(a.end, shifted, over) {
        a.end
      } else {
        a.end.min(shifted)
      };
      let stop = if next >= end || together(next, end, over) {
        end
      } else {
        next
      };
      let (here, there) = (self.slope(i), self.slope(j));
      window.slopes.push(there - here);
      // A window on one ramp, which can be longer than the ramp by the
      // rounding of its ends, never rises more than the ramp does. So
      // every answer below is one of a window that is really there.
      // The rate of an earlier change belongs to the edges as drawn, and its
      // rounded pieces can rise a little less: take the piece's own rise.
      let on = |slope: f64, ramp: &Piece| {
        let length = ramp.end - ramp.start;
        match ramp.curve {
          Ok(c) if self.track.change.is_some() => {
            let rise = c.b[0] - c.a[0];
            if over >= length { rise } else { rise / length * over }
          }
          _ => slope * over.min(length),
        }
      };
      let difference = |s| {
        // At a shared bend prefer the value of the whole window on
        // one ramp, including when that ramp is the next piece.
        if a.curve.is_ok() && (i == j || a.end == b.start && together(s, a.end - over, over)) {
          return Ok(on(here, a));
        }
        if b.curve.is_ok() && a.end == b.start && s == a.end {
          return Ok(on(there, b));
        }
        let far = if s == end {
          self.end
        } else if together(s, shifted, over) {
          b.end
        } else if together(s, b.start - over, over) {
          b.start
        } else {
          s + over
        };
        // A station within rounding of a bend may lie just outside its
        // piece. Stop at the bend, never extend a steep edge past it.
        let near = self.value(i, s.clamp(a.start, a.end))?;
        Ok(self.value(j, far.clamp(b.start, b.end))? - near)
      };
      // A join may have a missing observation on only one of its
      // lines. Share a measured value without carrying an error across.
      let first = match previous {
        Some(Ok(value)) if a.curve.is_ok() && b.curve.is_ok() => Ok(value),
        _ => difference(start),
      };
      let values = [first, if start == stop { first } else { difference(stop) }];
      previous = Some(values[1]);
      // Both ends can be measured while the starts between them need a
      // height that nobody measured, such as where only one line has it.
      let between = if start == stop {
        Ok(())
      } else {
        a.curve.and(b.curve).map(|_| ())
      };
      let curve = match (values, between) {
        ([Ok(x), Ok(y)], Ok(())) => Ok(Curve {
          a: [x, 0.],
          b: [y, 0.],
          signed: true,
        }),
        ([Err(e), _] | [_, Err(e)], _) | (_, Err(e)) => {
          window.ends.insert(pieces.len(), values);
          Err(e)
        }
      };
      pieces.push(Piece {
        start,
        end: stop,
        left: a.left,
        right: b.left,
        curve,
      });
      if stop == end {
        break;
      }
      start = stop;
    }
    Ok(Self {
      track: Rc::new(Track {
        nearest: false,
        left: self.track.left.clone(),
        right: Vec::new(),
        pieces,
        change: Some(window),
      }),
      start: self.start,
      end,
      summary: OnceCell::new(),
    })
  }
}

#[cfg(test)]
mod tests {
  use super::*;
  use crate::along::Field;
  use crate::session::*;
  use crate::tests::open;

  const M: f64 = 1_000_000.;

  // Exact stations in mm, independent of rounding a park onto the map grid.
  fn ramp(points: &[(i32, i32)]) -> Profile {
    ramp_um(
      &points
        .iter()
        .map(|&(s, z)| (f64::from(s) * 1000., z))
        .collect::<Vec<_>>(),
    )
  }

  fn ramp_um(points: &[(f64, i32)]) -> Profile {
    let mut edges = Vec::new();
    let mut pieces = Vec::new();
    for (index, pair) in points.windows(2).enumerate() {
      let [(start, a), (end, b)] = [pair[0], pair[1]].map(|(s, z)| (s, [f64::from(z) * 1000., 0.]));
      edges.push(Edge {
        line: 0,
        index,
        backwards: false,
        start,
        end,
        a,
        b,
        known: [true; 2],
      });
      pieces.push(Piece {
        start,
        end,
        left: index,
        right: 0,
        curve: Ok(Curve { a, b, signed: true }),
      });
    }
    let length = edges.last().unwrap().end;
    Profile::whole(edges, vec![], pieces, false, length)
  }

  fn change(p: &Profile, over: f64) -> Profile {
    p.change(over, &mut Work::default(), 1000).unwrap()
  }

  #[test]
  fn equal_legs_do_not_make_a_steep_sliver() {
    let leg = M + 0.3;
    let p = ramp_um(&[(0., -40), (leg, -30), (2. * leg, -20), (3. * leg, -10), (4. * leg, 0)]);
    let w = change(&p, p.length() / 2.);
    assert!(w.max_rate().unwrap() < 1e-16);
    assert!(w.rate_at(leg).unwrap().abs() < 1e-16);
  }

  #[test]
  fn a_short_piece_keeps_the_difference_of_slopes() {
    // A one-micrometre window straddles the start of a 1-in-1000 rise.
    let p = ramp(&[(0, 1000000), (1000, 1000000), (2000, 1000001)]);
    let w = change(&p, 1.);
    assert_eq!(w.max_rate(), Ok(0.001));
    assert_eq!(w.rate_at(M - 0.5), Ok(0.001));
    let twice = change(&w, M / 2.);
    assert_eq!(twice.rate_at(M - 0.5), Ok(-0.001));
    assert_eq!(twice.max_rate(), Ok(0.001));
  }

  #[test]
  fn the_first_whole_window_on_a_ramp_wins() {
    let p = ramp(&[(0, 0), (1113, 0), (4443, 3), (5443, 3)]);
    let w = change(&p, M);
    assert_eq!(w.max().unwrap().after, 1113000.);
    for r in w.readings().unwrap() {
      assert_eq!(r.value.to_bits(), w.at(r.after).unwrap().value.to_bits());
    }
  }

  #[test]
  fn a_single_window_uses_the_effective_length_on_a_ramp() {
    let p = ramp(&[(0, 0), (3000, 10)]).section(1., M + 1.).unwrap();
    let expected = 10000. / (3. * M) * M;
    for over in [M, M + 1.] {
      let w = change(&p, over);
      assert_eq!(w.share_below(expected), Ok(0.));
      assert_eq!(w.mean(), Ok(expected));
    }
  }

  #[test]
  fn coincident_breaks_give_one_reading_even_after_another_change() {
    let p = ramp(&[(0, 0), (1000, 10), (2000, 30), (3000, 40)]);
    let first = change(&p, M.next_down());
    // The two breaks at one metre round to the same station after this shift.
    let shift = 125000. + (M.next_up() - M) / 2.;
    let second = change(&first, shift);
    assert_eq!(first.readings().unwrap().len(), 3);
    for w in [&second, &first] {
      let readings = w.readings().unwrap();
      assert!(readings.windows(2).all(|pair| pair[0].after.next_up() < pair[1].after));
    }
  }

  #[test]
  fn a_steep_edge_is_never_read_past_its_bend() {
    // A spike of 100 m within 2 mm of walk, far enough out that stations
    // are 2e-6 um apart. Every window ends on the level ground after it.
    let (bend, top, foot) = (8.9e9 + 0.3, 8.9e9 + 1000.3, 8.9e9 + 2000.3);
    let spike = ramp_um(&[(0., 0), (bend, 0), (top, 100_000), (foot, 0), (foot + 10. * M, 0)]);
    let mut starts = [bend, top, foot];
    for _ in 0..4 {
      for start in starts {
        let w = change(&spike.section(start, spike.length()).unwrap(), 3. * M);
        assert!(w.max().unwrap().value <= 0., "{start}");
        assert!(w.min().unwrap().value >= -100_000_000., "{start}");
        // The mirror of it: windows that end at the spike.
        let w = change(&spike.section(0., start).unwrap(), 3. * M);
        assert!(w.min().unwrap().value >= 0., "{start}");
        assert!(w.max().unwrap().value <= 100_000_000., "{start}");
      }
      starts = starts.map(f64::next_down);
    }
  }

  #[test]
  fn a_window_on_a_steep_ramp_never_rises_more_than_the_ramp() {
    let (bend, top, foot) = (8.9e9 + 0.3, 8.9e9 + 111.3, 8.9e9 + 222.3);
    for peak in [100_000, -100_000] {
      let spike = ramp_um(&[(0., 0), (bend, 0), (top, peak), (foot, 0), (foot + 10. * M, 0)]);
      let steps = |at: f64| {
        [
          at.next_down().next_down(),
          at.next_down(),
          at,
          at.next_up(),
          at.next_up().next_up(),
        ]
      };
      for (from, to) in [(bend, top), (top, foot)] {
        for start in steps(from) {
          for end in steps(to) {
            let part = spike.section(start, end).unwrap();
            for over in [part.length(), part.length().next_down(), part.length() / 2.] {
              let w = change(&part, over);
              let most = w.max().unwrap().value.abs().max(w.min().unwrap().value.abs());
              // The last bit of the product, not a step of 1.7 um.
              assert!(most <= 100_000_000. + 1e-6, "{start} {end} {over} {most}");
              if w.length() > 0. {
                let twice = change(&w, w.length() / 2.);
                let most = twice.max().unwrap().value.abs().max(twice.min().unwrap().value.abs());
                assert!(most <= 200_000_000. + 1e-6, "{start} {end} {over} {most}");
              }
            }
          }
        }
      }
    }
  }

  #[test]
  fn a_second_change_stays_between_the_values_of_the_first() {
    for k in 0..200 {
      // So far out the two sides of a spike often round to unequal widths.
      let (bend, width) = (8.9e9, 111. + 0.0037 * f64::from(k));
      let (top, foot) = (bend + width, bend + 2. * width);
      for peak in [100_000, -100_000] {
        let spike = ramp_um(&[(0., 0), (bend, 0), (top, peak), (foot, 0), (foot + 10. * M, 0)]);
        for over in [top - bend, foot - top] {
          let once = change(&spike, over);
          let (least, most) = (once.min().unwrap().value, once.max().unwrap().value);
          let twice = change(&once, over);
          let found = twice.max().unwrap().value.max(-twice.min().unwrap().value);
          assert!(found <= most - least + 1e-6, "{k} {peak} {over} {found}");
        }
      }
    }
  }

  fn chute() -> Profile {
    ramp(&[(0, 800), (3000, 800), (7000, 0), (10000, 0)])
  }

  #[test]
  fn a_window_ends_at_a_bend() {
    let p = change(&chute(), 5. * M);
    let least = p.min().unwrap();
    assert_eq!((least.after, least.value), (2. * M, -800000.));
    let greatest = p.max().unwrap();
    assert_eq!((greatest.after, greatest.value), (0., -400000.));
    assert_eq!(p.mean(), Ok(-640000.));
    assert_eq!(p.share_below(-600000.), Ok(0.6));
    assert_eq!(p.rate_at(0.), Ok(-0.2));
    assert_eq!(p.max_rate(), Ok(0.2));
    let readings: Vec<_> = p
      .readings()
      .unwrap()
      .iter()
      .map(|r| (r.after / M, r.value / 1000.))
      .collect();
    assert_eq!(readings, [(0., -400.), (2., -800.), (3., -800.), (5., -400.)]);
    let trim = p.section(M, 4. * M).unwrap();
    assert_eq!(trim.at(0.).unwrap().value, -600000.);
    assert_eq!(trim.readings().unwrap().last().unwrap().after, 4. * M);
    assert_eq!(trim.section(M, 2. * M).unwrap().mean(), Ok(-800000.));
  }

  fn spike() -> Profile {
    ramp(&[(0, 2000), (4900, 1020), (5000, 1020), (5100, 980), (10000, 0)])
  }

  #[test]
  fn one_wrong_height_adds_at_most_itself() {
    assert_eq!(spike().max_rate(), Ok(0.4));
    assert_eq!(change(&spike(), M).min().unwrap().value, -220000.);
  }

  #[test]
  fn one_straight_edge_points_at_its_start() {
    for (a, b) in [(1457, 1), (1, 1457)] {
      let p = ramp(&[(0, a), (17011, b)]);
      for part in [&p, &p.section(100003., 16000123.).unwrap()] {
        let windows = change(part, 700003.);
        assert_eq!(windows.min().unwrap().after, part.start);
        assert_eq!(windows.max().unwrap().after, part.start);
        assert_eq!(
          windows.at(0.).unwrap().value.to_bits(),
          windows.at(windows.length()).unwrap().value.to_bits()
        );
      }
    }
  }

  #[test]
  fn a_window_as_long_as_the_line_is_one_window() {
    let p = chute();
    let slice = p.section(0.1, 9. * M).unwrap();
    let one = change(&slice, slice.length());
    assert_eq!(one.length(), 0.);
    assert_eq!(one.min().unwrap().after, 0.1);
    for extra in [0., 1.] {
      let w = change(&p, p.length() + extra);
      assert_eq!(w.length(), 0.);
      assert_eq!(w.count(), 1);
      assert_eq!(w.readings().unwrap().len(), 1);
      assert_eq!(w.mean(), Ok(-800000.));
      for r in [w.min(), w.max(), w.at(0.)] {
        assert_eq!(r.unwrap().value, -800000.);
      }
      assert_eq!(w.share_below(-800000.), Ok(0.));
      assert_eq!(w.share_below(0.), Ok(1.));
      assert_eq!(w.rate_at(0.), Err(Error::Short(0)));
      assert_eq!(w.max_rate(), Err(Error::Short(0)));
    }
    assert!(matches!(
      p.change(p.length() + 2., &mut Work::default(), 1),
      Err(Error::Short(0))
    ));
  }

  #[test]
  fn windows_of_a_slice_and_a_slice_of_windows() {
    let p = chute();
    let first = change(&p.section(0., 6. * M).unwrap(), 3. * M);
    let after = change(&p, 3. * M).section(0., 6. * M).unwrap();
    assert_eq!(first.length(), 3. * M);
    assert_eq!(after.length(), 6. * M);
    assert_eq!(first.at(first.length()).unwrap().value, -600000.);
    assert_eq!(after.at(after.length()).unwrap().value, -200000.);
  }

  #[test]
  fn twice_finds_a_spike() {
    let second = change(&change(&spike(), 200000.), 200000.);
    let r = second.min().unwrap();
    assert_eq!((r.after, r.value), (4800000., -40000.));
    let mut map = open();
    crate::rows::edit(
      &mut map,
      r#"{"crs":"OGC:CRS84","line":[
      {"id":"A","plan":[[0,0,2000],[49000,0,1020],[50000,0,1020],[51000,0,980],[100000,0,0]]}
    ]}"#,
    )
    .unwrap();
    assert_eq!(second.place(&map, r, true).position, map.vertex(0, 2));
    let even = ramp(&[(0, 2000), (10000, 0)]);
    assert_eq!(change(&change(&even, 200000.), 200000.).mean(), Ok(0.));
  }

  #[test]
  fn dense_samples_never_beat_it() {
    let mut seed = 71_u32;
    let mut next = || {
      seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
      (seed % 1000) as i32
    };
    for _ in 0..96 {
      let mut x = 0;
      let points: Vec<_> = (0..12)
        .map(|_| {
          let p = (x, next());
          x += next() + 1;
          p
        })
        .collect();
      let p = ramp(&points);
      let width = p.length() * f64::from(next() + 1) / 1001.;
      let w = change(&p, width);
      let exact = |s| p.at(s + width).unwrap().value - p.at(s).unwrap().value;
      let mut low = f64::INFINITY;
      let mut high = f64::NEG_INFINITY;
      for bend in p.readings().unwrap() {
        for s in [bend.after, bend.after - width] {
          if (0.0..=w.length()).contains(&s) {
            low = low.min(exact(s));
            high = high.max(exact(s));
          }
        }
      }
      assert!((low - w.min().unwrap().value).abs() < 1e-6);
      assert!((high - w.max().unwrap().value).abs() < 1e-6);
      for k in 0..=128 {
        let s = w.length() * f64::from(k) / 128.;
        let v = exact(s);
        assert!(v >= low - 1e-6 && v <= high + 1e-6);
        assert!((v - w.at(s).unwrap().value).abs() < 1e-6);
      }
    }
  }
  fn list(lines: &[i32]) -> i32 {
    let list = list_new();
    for &line in lines {
      list_add(list, f64::from(line));
    }
    list
  }

  fn park() {
    let mut map = open();
    crate::rows::edit(
      &mut map,
      r#"{"crs":"OGC:CRS84","line":[
      {"id":"A","plan":[[0,0,0],[10000,0,10]]},
      {"id":"B","plan":[[10000,0,10],[20000,0,null],[30000,0,40],[40000,0,50]]}
    ]}"#,
    )
    .unwrap();
    with(|s| s.hold_map(map));
    begin(0, -1);
  }

  #[test]
  fn a_window_steps_over_an_unknown_height() {
    park();
    let h = along_open(2, list(&[0, 1]), -1);
    let whole = along_stat(h, 4, 0.);
    let last = along_change(h, whole);
    assert_eq!(along_stat(last, 0, 0.), 50000.);
    let w = along_change(h, whole - 500000.);
    assert!(along_read(w, 0, 0.) >= 0);
    let w = along_change(h, whole - 1500000.);
    let r = along_read(w, 2, 750000.);
    assert!(r >= 0);
    assert_eq!(place_thing(reading_place(r, 0)), 0);
    assert_eq!(place_thing(reading_place(r, 1)), 1);
    assert_eq!(along_read(w, 0, 0.), -1);
    let n = why();
    with(|s| {
      let missing = s.reason(n).unwrap();
      assert_eq!((missing.reason, missing.subject), (3, 1));
    });
    let ends = along_change(h, line_length(0));
    assert_eq!(reading_length(along_read(ends, 2, 0.), 0), 10000.);
    assert_eq!(along_read(ends, 2, 1.), -1);
  }

  #[test]
  fn a_height_on_one_line_of_a_join_does_not_fill_the_other() {
    for (one, two) in [
      ("[0,0,0],[10000,0,null]", "[10000,0,10],[20000,0,30]"),
      ("[0,0,0],[10000,0,20]", "[10000,0,null],[20000,0,30]"),
    ] {
      let mut map = open();
      let rows = format!(r#"{{"crs":"OGC:CRS84","line":[{{"id":"A","plan":[{one}]}},{{"id":"B","plan":[{two}]}}]}}"#);
      crate::rows::edit(&mut map, &rows).unwrap();
      with(|s| s.hold_map(map));
      begin(0, -1);
      let h = along_open(2, list(&[0, 1]), -1);
      let d = line_length(0);
      let w = along_change(h, d);
      assert_eq!(along_read(w, 2, d / 2.), -1);
      assert_eq!(along_read(w, 0, 0.), -1);
      assert!(along_stat(w, 0, 0.).is_nan());
      assert!(along_stat(w, 1, 0.).is_nan());
      let n = why();
      with(|s| assert_eq!(s.reason(n).unwrap().reason, 3));
      // One window over both lines needs only their outer ends.
      assert!(along_read(along_change(h, 2. * d), 0, 0.) >= 0);
    }
  }

  #[test]
  fn a_gap_has_no_change() {
    park();
    for field in [0, 3] {
      let gap = along_open(field, list(&[0]), list(&[1]));
      assert!(gap >= 0);
      assert_eq!(along_change(gap, 10.), -1);
      assert_eq!(why(), -1);
    }
    let height = along_open(2, list(&[0]), -1);
    for width in [0., -1., f64::NAN, f64::INFINITY] {
      assert_eq!(along_change(height, width), -1);
      assert_eq!(why(), -1);
    }
  }

  #[test]
  fn each_piece_must_fit_before_it_is_made() {
    park();
    let h = along_open(2, list(&[0]), -1);
    for limit in [0, 159, 160] {
      along_host_budget(limit);
      along_budget(200.);
      let w = along_change(h, 100.);
      assert_eq!(w >= 0, limit == 160);
      assert_eq!(along_steps(), 160.min(limit as i32 + 1));
      assert_eq!(why(), -1);
    }
    let mut work = Work::new(479);
    assert!(matches!(chute().change(5. * M, &mut work, 3), Err(Error::Limit)));
    assert_eq!(work.steps(), 480);
    let mut work = Work::default();
    assert!(matches!(chute().change(5. * M, &mut work, 2), Err(Error::Limit)));
    assert_eq!(work.steps(), 320);
  }

  #[test]
  fn a_chain_in_parts_gives_the_same_bits() {
    let mut map = open();
    let points: Vec<_> = (0..=8).map(|i| [10000 * i, 0, i * i * 11]).collect();
    let mut lines = vec![serde_json::json!({"id":"A","plan":points})];
    for (i, pair) in points.windows(2).enumerate() {
      let mut part = pair.to_vec();
      if i % 2 == 0 {
        part.reverse();
      }
      lines.push(serde_json::json!({"id":format!("B{i}"),"plan":part}));
    }
    crate::rows::edit(
      &mut map,
      &serde_json::json!({"crs":"OGC:CRS84","line":lines}).to_string(),
    )
    .unwrap();
    let bits = |side: &[u32]| {
      let h = Profile::new(&map, Field::Height, side, &[], &mut Work::default(), 1000).unwrap();
      let w = change(&h, 1.5 * M);
      w.readings()
        .unwrap()
        .into_iter()
        .map(|r| {
          (
            r.after.to_bits(),
            r.value.to_bits(),
            w.place(&map, r, false).position,
            w.place(&map, r, true).position,
          )
        })
        .collect::<Vec<_>>()
    };
    assert_eq!(bits(&[0]), bits(&[1, 2, 3, 4, 5, 6, 7, 8]));
  }
}

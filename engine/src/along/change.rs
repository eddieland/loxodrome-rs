//! Merge the bends of a height profile with the same bends one window earlier.
use std::cell::OnceCell;
use std::collections::HashMap;
use std::rc::Rc;

use super::{Answer, Curve, Error, Piece, Profile, Track, Work};

pub(super) struct Window {
  pub over: f64,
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

impl Profile {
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
      ends: HashMap::new(),
    };
    let mut pieces = Vec::new();
    let mut start = self.start;
    let mut i = self.range().start;
    let mut j = if end == start {
      self.range().end - 1
    } else {
      all.partition_point(|p| p.end - over <= start)
    };
    loop {
      if pieces.len() == remaining {
        return Err(Error::Limit);
      }
      work.charge(160)?;
      let (a, b) = (&all[i], &all[j]);
      let stop = end.min(a.end).min(b.end - over).max(start);
      // Snap a shifted break back to its exact station. Adding the
      // window back can round past an observed end into a missing edge.
      let difference = |s| {
        let there = if s == end {
          self.end
        } else if s == b.end - over {
          b.end
        } else if s == b.start - over {
          b.start
        } else {
          s + over
        };
        let here = self.value(i, s)?;
        Ok(self.value(j, there)? - here)
      };
      let values = if i == j
        && start < stop
        && let Ok(c) = a.curve
      {
        // Every start on this ramp ties, even after slicing.
        [Ok((c.b[0] - c.a[0]) / (a.end - a.start) * over); 2]
      } else {
        [difference(start), difference(stop)]
      };
      let curve = match values {
        [Ok(x), Ok(y)] => Ok(Curve {
          a: [x, 0.],
          b: [y, 0.],
          signed: true,
        }),
        [Err(e), _] | [_, Err(e)] => {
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
      if stop == a.end {
        i += 1;
      }
      if stop == b.end - over {
        j += 1;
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
  use crate::along::{Edge, Field};
  use crate::session::*;
  use crate::tests::open;

  const M: f64 = 1_000_000.;

  // Exact stations in mm, independent of rounding a park onto the map grid.
  fn ramp(points: &[(i32, i32)]) -> Profile {
    let mut edges = Vec::new();
    let mut pieces = Vec::new();
    for (index, pair) in points.windows(2).enumerate() {
      let [(start, a), (end, b)] = [pair[0], pair[1]].map(|(s, z)| (f64::from(s) * 1000., [f64::from(z) * 1000., 0.]));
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

//! Distance from a moving point to a chain. On one edge of the walk the
//! nearest point of a segment is its start, its perpendicular foot or its
//! end. Each has a quadratic squared distance on its part of the walk.
//! Merge these functions in pairs, keeping the lower one between roots.

use super::curve::{Curve, dot, minus};
use super::{Answer, Edge, Error, Piece, Work};

type Point = [f64; 2];

fn square(p: Point) -> f64 {
  dot(p, p)
}

pub(super) fn projection(p: Point, edge: &Edge) -> f64 {
  let v = minus(edge.b, edge.a);
  let whole = square(v);
  if whole == 0. {
    0.
  } else {
    (dot(minus(p, edge.a), v) / whole).clamp(0., 1.)
  }
}

// Cover consecutive runs of edges in a balanced tree. The children of a
// run of n edges follow it, occupying 2*(n/2)-1 and 2*(n-n/2)-1 slots.
#[derive(Clone, Copy)]
struct Bounds {
  low: Point,
  high: Point,
}

impl Bounds {
  fn of(edge: &Edge) -> Self {
    Self {
      low: [0, 1].map(|i| edge.a[i].min(edge.b[i])),
      high: [0, 1].map(|i| edge.a[i].max(edge.b[i])),
    }
  }

  fn build(tree: &mut Vec<Self>, edges: &[Edge]) -> Self {
    let at = tree.len();
    tree.push(Self::of(&edges[0]));
    if edges.len() > 1 {
      let (left, right) = edges.split_at(edges.len() / 2);
      let a = Self::build(tree, left);
      let b = Self::build(tree, right);
      tree[at] = Self {
        low: [0, 1].map(|i| a.low[i].min(b.low[i])),
        high: [0, 1].map(|i| a.high[i].max(b.high[i])),
      };
    }
    tree[at]
  }

  fn distance2(self, other: Self) -> f64 {
    square([0, 1].map(|i| (self.low[i] - other.high[i]).max(other.low[i] - self.high[i]).max(0.)))
  }
}

// When the walk meets a tip, a switch to the perpendicular foot
// belongs at that very fraction. The projected vertices are whole µm.
fn contact(walk: &Edge, tip: Point) -> Option<f64> {
  let [dx, dy] = minus(walk.b, walk.a);
  let [x, y] = minus(tip, walk.a);
  // Equal integer products round alike. Only a tie needs the exact test.
  if x * dy != y * dx || x as i128 * dy as i128 != y as i128 * dx as i128 {
    return None;
  }
  let t = if dx != 0. {
    x / dx
  } else if dy != 0. {
    y / dy
  } else {
    return None;
  };
  (0. < t && t < 1.).then_some(t)
}

// a and b are for the entire left edge (fraction 0 to 1). Only the part
// up to end, starting where the previous span ended, belongs to this site.
#[derive(Clone, Copy)]
struct Span {
  end: f64,
  // Even numbers are vertices and odd numbers the interiors between
  // them. Adjacent edges give their shared vertex the same number.
  site: usize,
  a: Point,
  b: Point,
}

impl Span {
  fn edge(self) -> usize {
    // Either edge contains a shared tip. Show the earlier one.
    self.site.saturating_sub(1) / 2
  }

  fn curve(self) -> Curve {
    Curve {
      a: self.a,
      b: self.b,
      signed: false,
    }
  }

  fn tip_station(self, walk: &Edge, edge: &Edge) -> Option<f64> {
    let t = if self.site % 2 == 1 {
      contact(walk, edge.a).or_else(|| contact(walk, edge.b))
    } else {
      // edge() assigns a shared tip to the preceding edge.
      contact(walk, if self.site == 0 { edge.a } else { edge.b })
    }?;
    Some(walk.start + (walk.end - walk.start) * t)
  }
}

// Reuse the two buffers for every edge. The stack holds partial answers
// from disjoint subtrees. A merge consumes just the last two answers.
#[derive(Default)]
struct Search {
  stack: Vec<Span>,
  merged: Vec<Span>,
  bound2: f64,
}

impl Search {
  fn segment(&mut self, walk: &Edge, right: usize, edge: &Edge) {
    let v = minus(edge.b, edge.a);
    let whole = square(v);
    let a = minus(walk.a, edge.a);
    let b = minus(walk.b, edge.a);
    let (u, w) = (dot(a, v), dot(b, v));
    let fixed = |point, end| Span {
      end,
      site: 2 * right + if point == edge.a { 0 } else { 2 },
      a: minus(walk.a, point),
      b: minus(walk.b, point),
    };
    let start = self.stack.len();
    if whole == 0. || u.max(w) <= 0. {
      self.stack.push(fixed(edge.a, 1.));
    } else if u.min(w) >= whole {
      self.stack.push(fixed(edge.b, 1.));
    } else {
      let (from, to, first, last) = if u <= w {
        (u, w, edge.a, edge.b)
      } else {
        (whole - u, whole - w, edge.b, edge.a)
      };
      if from < 0. {
        let end = contact(walk, first).unwrap_or(-from / (to - from));
        self.stack.push(fixed(first, end));
      }
      // In axes along and across the right edge the foot has just one
      // component. Keep its sign so that a crossing gives a true zero.
      // These are original projected vertices, still whole µm. Two
      // large rounded products can put a parallel walk wholly on the
      // wrong side of a strict limit, even when its slope stays zero.
      let [dx, dy] = v.map(|n| n as i128);
      let length2 = dx * dx + dy * dy;
      let across = |p: Point| {
        let area = p[0] as i128 * dy - p[1] as i128 * dx;
        let distance = crate::frame::altitude(area.abs(), length2);
        [if area < 0 { -distance } else { distance }, 0.]
      };
      let end = if to > whole {
        contact(walk, last).unwrap_or((whole - from) / (to - from))
      } else {
        1.
      };
      self.stack.push(Span {
        end,
        site: 2 * right + 1,
        a: across(a),
        b: across(b),
      });
      if end < 1. {
        self.stack.push(fixed(last, 1.));
      }
    }
    // Distance to one segment is convex. Its greater end distance bounds
    // the answer over the whole walk. Round outwards for box comparisons.
    let limit = square(self.stack[start].a).max(square(self.stack.last().unwrap().b));
    self.bound2 = self.bound2.min(limit * (1. + 1e-12) + 1.);
  }

  fn visit(
    &mut self,
    walk: &Edge,
    bounds: Bounds,
    tree: &[Bounds],
    edges: &[Edge],
    index: usize,
    work: &mut Work,
  ) -> Answer<()> {
    if edges.len() == 1 {
      work.charge(96)?;
      self.segment(walk, index, &edges[0]);
      return Ok(());
    }
    work.charge(24)?;
    let half = edges.len() / 2;
    let a = (&tree[1..], &edges[..half], index);
    let b = (&tree[2 * half..], &edges[half..], index + half);
    let (p, q) = (bounds.distance2(a.0[0]), bounds.distance2(b.0[0]));
    if p.min(q) > self.bound2 {
      return Ok(());
    }
    let (first, second, farther) = if p <= q { (a, b, q) } else { (b, a, p) };
    let start = self.stack.len();
    self.visit(walk, bounds, first.0, first.1, first.2, work)?;
    if farther <= self.bound2 {
      let mid = self.stack.len();
      self.visit(walk, bounds, second.0, second.1, second.2, work)?;
      if start < mid && mid < self.stack.len() {
        self.merge(start, mid, work)?;
      }
    }
    Ok(())
  }

  fn merge(&mut self, start: usize, mid: usize, work: &mut Work) -> Answer<()> {
    let (mut i, mut j, mut lo) = (start, mid, 0.);
    self.merged.clear();
    while i < mid && j < self.stack.len() {
      work.charge(80)?;
      let (a, b) = (self.stack[i], self.stack[j]);
      let hi = a.end.min(b.end);
      if hi > lo {
        lower(a, b, lo, hi, &mut self.merged);
      }
      if hi == a.end {
        i += 1;
      }
      if hi == b.end {
        j += 1;
      }
      lo = hi;
    }
    self.stack.truncate(start);
    self.stack.extend_from_slice(&self.merged);
    Ok(())
  }
}

fn append(out: &mut Vec<Span>, span: Span, end: f64) {
  if let Some(last) = out.last_mut()
    && last.site == span.site
  {
    last.end = end;
    return;
  }
  out.push(Span { end, ..span });
}

// Difference of squared distances A t² + B t + C. It has at most two
// zeros. Use the product of the roots for the smaller one, to avoid
// subtracting almost equal numbers. A tangent does not switch winners.
fn lower(one: Span, two: Span, lo: f64, hi: f64, out: &mut Vec<Span>) {
  // A foot on a segment is always at least as close as either of
  // its tips. Solving the double root here can invent a tiny extra span.
  if one.site.abs_diff(two.site) <= 1 {
    append(out, if one.site % 2 == 1 { one } else { two }, hi);
    return;
  }
  let u = minus(one.b, one.a);
  let v = minus(two.b, two.a);
  let difference = |x: Point, y: Point| dot(minus(x, y), [x[0] + y[0], x[1] + y[1]]);
  let a = difference(u, v);
  let b = 2. * (dot(one.a, u) - dot(two.a, v));
  let c = difference(one.a, two.a);
  let mut part = |end, negative| append(out, if negative { one } else { two }, end);
  if a == 0. {
    if b == 0. {
      part(hi, c < 0. || (c == 0. && one.site < two.site));
    } else {
      let root = -c / b;
      if lo < root && root < hi {
        part(root, b > 0.);
      }
      part(hi, (hi <= root) == (b > 0.));
    }
    return;
  }
  // For two feet the squared distances are squares of linear
  // functions. Factor their difference before solving near a crossing.
  let root_disc = if one.site % 2 == 1 && two.site % 2 == 1 {
    2. * (one.a[0] * two.b[0] - one.b[0] * two.a[0]).abs()
  } else {
    (b * b - 4. * a * c).max(0.).sqrt()
  };
  if root_disc == 0. {
    part(hi, a < 0.);
    return;
  }
  let q = -0.5 * (b + root_disc.copysign(b));
  let (r, s) = (q / a, c / q);
  let (first, second) = (r.min(s), r.max(s));
  if lo < first && first < hi {
    part(first, a < 0.);
  }
  if lo < second && second < hi {
    part(second, a > 0.);
  }
  part(hi, (hi <= first || hi > second) == (a < 0.));
}

pub(super) fn pieces(left: &[Edge], right: &[Edge], work: &mut Work, remaining: usize) -> Answer<Vec<Piece>> {
  let mut tree = Vec::with_capacity(2 * right.len());
  Bounds::build(&mut tree, right);
  let mut search = Search::default();
  let mut pieces = Vec::with_capacity((left.len() + right.len()).min(remaining));
  for (i, walk) in left.iter().enumerate() {
    search.stack.clear();
    search.bound2 = f64::INFINITY;
    search.visit(walk, Bounds::of(walk), &tree, right, 0, work)?;
    let mut start = walk.start;
    for &span in &search.stack {
      let end = if span.end == 1. {
        walk.end
      } else {
        walk.start + (walk.end - walk.start) * span.end
      };
      if end <= start {
        continue;
      }
      let mut curve = span.curve().clip(walk.fraction(start), walk.fraction(end));
      let mut push = |start, end, curve| {
        if pieces.len() >= remaining {
          return Err(Error::Limit);
        }
        pieces.push(Piece {
          start,
          end,
          left: i,
          right: span.edge(),
          curve: Ok(curve),
        });
        Ok(())
      };
      // Keep the proven zero on both sides. At a perpendicular tip the
      // same vertex can stay nearest across the minimum, with no switch.
      if let Some(at) = span.tip_station(walk, &right[span.edge()])
        && start <= at
        && at <= end
      {
        if start < at && at < end {
          push(start, at, Curve { b: [0.; 2], ..curve })?;
          start = at;
        }
        if start == at {
          curve.a = [0.; 2];
        } else {
          curve.b = [0.; 2];
        }
      }
      push(start, end, curve)?;
      start = end;
    }
  }
  Ok(pieces)
}

#[cfg(test)]
mod tests {
  use super::*;
  use crate::along::Profile;
  use crate::frame::nearest_on_segment;

  fn edge(a: Point, b: Point) -> Edge {
    Edge {
      line: 0,
      index: 0,
      backwards: false,
      start: 0.,
      end: square(minus(b, a)).sqrt(),
      a,
      b,
      known: [true; 2],
    }
  }

  fn profile(points: &[Point]) -> Profile {
    let left = vec![edge([0., 0.], [10., 0.])];
    let right: Vec<_> = points.windows(2).map(|pair| edge(pair[0], pair[1])).collect();
    let spans = pieces(&left, &right, &mut Work::default(), 100).unwrap();
    Profile::whole(left, right, spans, true, 10.)
  }

  #[test]
  fn a_tip_touches_the_middle_of_the_walk_after_a_bend() {
    let first = edge([0., 0.], [1., 0.]);
    let mut last = edge([1., 0.], [7., 2.]);
    last.start = first.end;
    last.end += first.end;
    let length = last.end;
    let left = vec![first, last];
    let right = vec![edge([4., 1.], [4., 2.])];
    let spans = pieces(&left, &right, &mut Work::default(), 100).unwrap();
    let walk = Profile::whole(left, right, spans, true, length);
    assert_eq!(walk.min().unwrap().value, 0.);
    assert_eq!(walk.at(1. + 10_f64.sqrt()).unwrap().value, 0.);
  }

  #[test]
  fn widest_at_a_switch_between_two_ends() {
    let p = profile(&[[0., 1.], [0., 8.], [10., 8.], [10., 1.]]);
    let top = p.max().unwrap();
    assert_eq!((top.after, top.value), (5., 26_f64.sqrt()));
    assert_eq!(p.min().unwrap().after, 0.);
    assert!((p.share_below(5_f64.sqrt()).unwrap() - 0.4).abs() < 1e-14);
    assert!((p.mean().unwrap() - (26_f64.sqrt() + 5_f64.asinh() / 5.) / 2.).abs() < 1e-14);
    assert_eq!(p.rate_at(5.).unwrap(), -5. / top.value);
    assert_eq!(p.section(0., 5.).unwrap().rate_at(5.).unwrap(), 5. / top.value);
    assert_eq!(p.readings().unwrap().len(), 3);
    assert_eq!(p.section(1., 4.).unwrap().max().unwrap().after, 4.);
  }

  #[test]
  fn clamped_projection_and_a_crossing_between_drawn_positions() {
    let p = profile(&[[3., 2.], [8., 2.]]);
    assert_eq!(p.min().unwrap().after, 3.);
    assert_eq!(p.max().unwrap().value, 13_f64.sqrt());
    assert_eq!(p.share_below(2.).unwrap(), 0.);
    assert_eq!(p.share_below(2.5).unwrap(), 0.8);
    let p = profile(&[[2., -1.], [6., 1.]]);
    assert!((p.min().unwrap().after - 4.).abs() < 1e-14);
    assert!(p.min().unwrap().value < 1e-14);
    assert_eq!(p.max().unwrap().value, 17_f64.sqrt());
  }

  #[test]
  fn rate_at_the_end_of_a_clip_looks_back_at_a_crossing() {
    let cross = profile(&[[4., -2.], [4., 2.]]);
    assert_eq!(cross.rate_at(4.).unwrap(), 1.);
    assert_eq!(cross.section(0., 4.).unwrap().rate_at(4.).unwrap(), -1.);
  }

  #[test]
  fn parallel_banks_at_a_limit_have_nothing_below_it() {
    // Both banks run in the direction (3,4), separated by exactly
    // 1000.5 mm. A binary determinant lost the half at both ends.
    let left = vec![edge([0., 0.], [82_599., 110_132.])];
    let right = vec![edge([-301_039_740., -399_718_820.], [299_564_757., 401_087_176.])];
    let spans = pieces(&left, &right, &mut Work::default(), 10).unwrap();
    let end = left[0].end;
    let gap = Profile::whole(left, right, spans, true, end);
    assert_eq!(gap.share_below(1_000_500.).unwrap(), 0.);
    assert_eq!(gap.min().unwrap().value, 1_000_500.);
    assert_eq!(gap.max().unwrap().value, 1_000_500.);
    assert_eq!(gap.max_rate().unwrap(), 0.);
  }

  #[test]
  fn clipping_a_long_slightly_sloped_gap_keeps_its_rate() {
    let left = vec![edge([0., 0.], [19e9, 0.])];
    let right = vec![edge([0., 1e9], [19e9, 1e9 + 1000.])];
    let spans = pieces(&left, &right, &mut Work::default(), 10).unwrap();
    let gap = Profile::whole(left, right, spans, true, 19e9);
    let section = gap.section(10e9, 10e9 + 1.).unwrap();
    let rate = 1000. / 19e9;
    assert!((section.rate_at(0.).unwrap() - rate).abs() < 1e-14);
    assert!((section.max_rate().unwrap() - rate).abs() < 1e-14);
  }

  #[test]
  fn the_foot_meets_the_shared_tip_only_once() {
    let walk = [edge([0., 0.], [1e6, 0.])];
    let tip = [300000., 2e6];
    let bank = [edge([-700000., 1997000.], tip), edge(tip, [300000., 3e6])];
    let spans = pieces(&walk, &bank, &mut Work::default(), 10).unwrap();
    assert_eq!(spans.len(), 2);
    assert_eq!(spans[0].end, 306000.);
  }

  #[test]
  fn a_foot_and_an_endpoint_can_exchange_twice() {
    let fixed = Span {
      site: 0,
      end: 1.,
      a: [-5., 1.],
      b: [5., 1.],
    };
    let foot = Span {
      site: 3,
      end: 1.,
      a: [5_f64.sqrt(), 0.],
      b: [5_f64.sqrt(), 0.],
    };
    for (a, b) in [(fixed, foot), (foot, fixed)] {
      let mut out = vec![];
      lower(a, b, 0., 1., &mut out);
      assert_eq!(out.iter().map(|s| s.edge()).collect::<Vec<_>>(), [1, 0, 1]);
      assert!((out[0].end - 0.3).abs() < 1e-14);
      assert!((out[1].end - 0.7).abs() < 1e-14);
    }
  }

  #[test]
  fn folds_and_repeated_vertices_agree_with_exhaustive_segment_search() {
    let mut seed = 5147_u64;
    let mut number = || {
      seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
      (seed >> 32) as i64 % 10001 - 5000
    };
    for n in 2..55 {
      let mut points: Vec<_> = (0..n).map(|_| [number(), number()]).collect();
      if n > 4 {
        points[3] = points[2];
      }
      let right: Vec<_> = points
        .windows(2)
        .map(|pair| edge(pair[0].map(|v| v as f64), pair[1].map(|v| v as f64)))
        .collect();
      let left = vec![edge([-5000., 0.], [5000., 0.])];
      let spans = pieces(&left, &right, &mut Work::default(), 1000).unwrap();
      let p = Profile::whole(left, right, spans, true, 10000.);
      for x in (-5000..=5000).step_by(25) {
        let actual = p.at((x + 5000) as f64).unwrap();
        let distance = |pair: &[[i64; 2]]| nearest_on_segment([x, 0], pair).0;
        let want = points.windows(2).map(distance).fold(f64::INFINITY, f64::min);
        let witness = p.track.pieces[actual.piece].right;
        assert!(
          (actual.value - want).abs() < 1e-8,
          "{n} {x}: {} vs {want}",
          actual.value
        );
        assert!((distance(&points[witness..]) - want).abs() < 1e-8);
      }
      assert!(p.max_rate().unwrap() <= 1.00000001, "{n}: {}", p.max_rate().unwrap());
    }
  }
}

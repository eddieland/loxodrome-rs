//! Decide contact before a nearest switch, section or trim rounds either
//! end of a piece. Store the closed interval in original walk stations.
use num_bigint::BigInt;
use num_rational::{BigRational as Fraction, Ratio};
use num_traits::{Float, ToPrimitive, Zero};

use super::{Edge, Map, chord_m};
use crate::frame::PlanePoint;
use crate::meet::segment_contacts;

fn ends(edge: &Edge) -> [PlanePoint; 2] {
  [edge.a, edge.b].map(|p| p.map(|v| v as i64))
}

fn fractions(one: [PlanePoint; 2], other: [PlanePoint; 2]) -> Option<[f64; 2]> {
  let mut first = f64::INFINITY;
  let mut last = f64::NEG_INFINITY;
  segment_contacts(one, other, |n, d| {
    let t = Ratio::new_raw(n, d).to_f64().unwrap();
    first = first.min(t);
    last = last.max(t);
  });
  (first <= last).then_some([first, last])
}

fn interval(walk: &Edge, one: [PlanePoint; 2], other: [PlanePoint; 2]) -> Option<[f64; 2]> {
  Some(fractions(one, other)?.map(|t| {
    if t == 1. {
      walk.end
    } else {
      walk.start + (walk.end - walk.start) * t
    }
  }))
}

pub(super) fn nearest(walk: &Edge, other: &Edge) -> Option<[f64; 2]> {
  interval(walk, ends(walk), ends(other))
}

// A paired contact requires the same fraction of both chains. The
// accumulated floating stations may differ even at a common midpoint.
// Sum the original binary chord lengths exactly, only for chains that
// actually intersect. The merge visits each chain in increasing order.
#[derive(Default)]
struct Progress {
  total: BigInt,
  before: BigInt,
  exponent: i16,
  index: usize,
}

impl Progress {
  // Every chord is a binary fraction. Count in units of the finest
  // binary place present on this chain, without rounding any length.
  fn advance(&mut self, map: &Map, chain: &[Edge], index: usize) -> BigInt {
    let parts = |edge: &Edge| {
      let points = map.ecef(edge.line);
      chord_m(points[edge.index], points[edge.index + 1]).integer_decode()
    };
    if self.total.is_zero() {
      self.exponent = chain.iter().map(|edge| parts(edge).1).min().unwrap();
    }
    let length = |edge: &Edge| {
      let (digits, exponent, _) = parts(edge);
      BigInt::from(digits) << (exponent - self.exponent) as usize
    };
    if self.total.is_zero() {
      self.total = chain.iter().map(length).sum();
    }
    for edge in &chain[self.index..index] {
      self.before += length(edge);
    }
    self.index = index;
    length(&chain[index])
  }
}

#[derive(Default)]
pub(super) struct Paired {
  left: Progress,
  right: Progress,
}

impl Paired {
  pub(super) fn contact(&mut self, map: &Map, left: &[Edge], right: &[Edge], i: usize, j: usize) -> Option<[f64; 2]> {
    let walk = &left[i];
    let (a, b) = (ends(walk), ends(&right[j]));
    if left.len() == 1 && right.len() == 1 {
      // The displacement is itself a segment on the integer grid.
      let relative = [0, 1].map(|k| [0, 1].map(|axis| a[k][axis] - b[k][axis]));
      return interval(walk, relative, [[0; 2]; 2]);
    }
    let [first, last] = fractions(a, b)?;
    if first == last {
      if i == 0 && j == 0 && a[0] == b[0] {
        return Some([0.; 2]);
      }
      if i + 1 == left.len() && j + 1 == right.len() && a[1] == b[1] {
        return Some([walk.end; 2]);
      }
    }
    let l = self.left.advance(map, left, i);
    let r = self.right.advance(map, right, j);
    // At fraction t the left point is a0 + (a1-a0) * (total*t-before)/l.
    // Multiply the difference of the two positions by l*r. The same
    // t must cancel both components, and lie on both edges.
    let mut root = None;
    for axis in 0..2 {
      let u = &r * (a[1][axis] - a[0][axis]);
      let v = &l * (b[1][axis] - b[0][axis]);
      let offset = &l * &r * (a[0][axis] - b[0][axis]) - &u * &self.left.before + &v * &self.right.before;
      let speed = &v * &self.right.total - &u * &self.left.total;
      if speed.is_zero() {
        if !offset.is_zero() {
          return None;
        }
      } else {
        let t = Fraction::new(offset, speed);
        if root.as_ref().is_some_and(|other| other != &t) {
          return None;
        }
        root = Some(t);
      }
    }
    let start = walk.start.max(right[j].start);
    let end = walk.end.min(right[j].end);
    let Some(t) = root else {
      return Some([start, end]);
    };
    let mut after = t.to_f64().unwrap() * left[left.len() - 1].end;
    for (side, length) in [(&self.left, l), (&self.right, r)] {
      let distance = &side.total * t.numer() - &side.before * t.denom();
      let width = length * t.denom();
      if distance < BigInt::zero() || distance > width {
        return None;
      }
      if distance.is_zero() {
        after = start;
      } else if distance == width {
        after = end;
      }
    }
    Some([after; 2])
  }
}

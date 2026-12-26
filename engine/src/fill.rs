//! Even-odd interiors in the plane of a measurement.

use num_rational::BigRational as Fraction;
use num_traits::ToPrimitive;

use crate::frame::PlanePoint;
use crate::meet::{At, meet, meet_itself};

/// Whether every filled part of `one` lies in `other`. Check the drawn border
/// separately, since an edge can run back over itself and enclose nothing.
pub(crate) fn covered(one: &[PlanePoint], other: &[PlanePoint]) -> bool {
  let mut levels = heights(one, meet_itself(one, true));
  levels.extend(heights(other, meet_itself(other, true)));
  levels.extend(meet((one, true), (other, true)).into_iter().map(|at| height(one, at)));
  bands(levels).all(|(y, _)| {
    let mut edges = cuts(one, &y, 1);
    edges.extend(cuts(other, &y, 2));
    edges.sort_unstable_by(|a, b| a.0.cmp(&b.0));
    let mut inside = 0;
    for pair in edges.windows(2) {
      inside ^= pair[0].1;
      if inside == 1 && pair[0].0 < pair[1].0 {
        return false;
      }
    }
    true
  })
}

/// A simple ring has one winding throughout, so keep its exact integer
/// sum. Where edges meet again, measure the intervals inside instead.
pub(crate) fn size_m2(ring: &[PlanePoint]) -> f64 {
  let contacts = meet_itself(ring, true);
  if !contacts.is_empty() {
    let mut area = 0.0;
    for (y, height) in bands(heights(ring, contacts)) {
      let mut edges = cuts(ring, &y, 1);
      edges.sort_unstable_by(|a, b| a.0.cmp(&b.0));
      // Each width varies linearly, so its middle value is its mean.
      for [left, right] in edges.as_chunks::<2>().0 {
        // Convert widths after subtraction. Coincident edges must cancel
        // even when one contains more drawn positions than the other.
        let width = &right.0 - &left.0;
        area += height.to_f64().unwrap() * width.to_f64().unwrap();
      }
    }
    return area / 1e12;
  }
  let mut twice = 0_i128;
  for (index, &[ax, ay]) in ring.iter().enumerate() {
    let [bx, by] = ring[(index + 1) % ring.len()];
    twice += i128::from(ax) * i128::from(by) - i128::from(bx) * i128::from(ay);
  }
  (twice as f64 / 2e12).abs()
}

fn integer(value: i64) -> Fraction {
  Fraction::from_integer(value.into())
}

fn height(ring: &[PlanePoint], (index, along, whole): At) -> Fraction {
  let y = i128::from(ring[index][1]);
  let next = i128::from(ring[(index + 1) % ring.len()][1]);
  Fraction::new((y * (whole - along) + next * along).into(), whole.into())
}

fn heights(ring: &[PlanePoint], contacts: Vec<At>) -> Vec<Fraction> {
  let mut levels: Vec<_> = ring.iter().map(|point| integer(point[1])).collect();
  levels.extend(contacts.into_iter().map(|at| height(ring, at)));
  levels
}

/// Between consecutive corners and crossings no two edges change order.
/// Keep the cut exact: close crossings can round to the same height.
fn bands(mut levels: Vec<Fraction>) -> impl Iterator<Item = (Fraction, Fraction)> {
  levels.sort_unstable();
  levels.dedup();
  (1..levels.len()).map(move |i| {
    let low = &levels[i - 1];
    let high = &levels[i];
    ((high + low) / integer(2), high - low)
  })
}

/// Crossing an edge toggles the bit of its ring, also on a retraced edge.
fn cuts(ring: &[PlanePoint], y: &Fraction, bit: u8) -> Vec<(Fraction, u8)> {
  let mut edges = Vec::new();
  for (index, &a) in ring.iter().enumerate() {
    let b = ring[(index + 1) % ring.len()];
    let ([ax, ay], [bx, by]) = if a[1] < b[1] { (a, b) } else { (b, a) };
    if ay < by {
      let low = integer(ay);
      if &low <= y && y < &integer(by) {
        let x = integer(ax) + (y - low) * integer(bx - ax) / integer(by - ay);
        edges.push((x, bit));
      }
    }
  }
  edges
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn subdividing_a_retraced_edge_does_not_create_an_interior() {
    let ring = [[0, 0], [999_999_999, 999_999_999], [1, 1]];
    assert_eq!(size_m2(&ring), 0.0);
    assert!(covered(&ring, &[]));
    assert!(crate::measure::in_ring(&ring, [200, 200]));
    assert!(!crate::measure::in_ring(&ring, [200, 201]));
  }

  #[test]
  fn touching_loops_add_and_a_second_traversal_cancels() {
    let ring = [[0, 0], [2, 0], [2, 2], [0, 2], [0, 0], [-2, 0], [-2, -2], [0, -2]];
    let mut opposite = ring;
    opposite[5..].reverse();
    for ring in [ring, opposite] {
      assert_eq!(size_m2(&ring), 8e-12);
      assert!(crate::measure::in_ring(&ring, [1, 1]));
      assert!(crate::measure::in_ring(&ring, [-1, -1]));
      let twice = ring.repeat(2);
      assert_eq!(size_m2(&twice), 0.0);
      assert!(!crate::measure::in_ring(&twice, [1, 1]));
      assert!(crate::measure::in_ring(&twice, [0, 0]));
    }
  }

  #[test]
  fn the_cut_moves_past_crossings_and_holes() {
    // The diagonals cross halfway up, between corners.
    let bow = [[0, 0], [10, 9], [0, 9], [10, 0]];
    assert_eq!(size_m2(&bow), 45e-12);
    let square = [[0, 0], [10, 0], [10, 10], [0, 10]];
    let mut hole = square.to_vec();
    hole.extend([[0, 0], [2, 2], [8, 2], [8, 8], [2, 8], [2, 2]]);
    assert_eq!(size_m2(&hole), 64e-12);
    assert!(covered(&hole, &square));
    assert!(!covered(&square, &hole));
    assert!(covered(&bow, &square));
    assert!(!covered(&square, &bow));
    assert!(!covered(&square, &square.repeat(2)));
  }
}

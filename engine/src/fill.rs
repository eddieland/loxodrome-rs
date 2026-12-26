//! Even-odd interiors in the plane of a measurement.

use crate::frame::PlanePoint;
use crate::meet::{At, meet, meet_itself};

/// Whether every filled part of `one` lies in `other`. Check the drawn border
/// separately, since an edge can run back over itself and enclose nothing.
pub(crate) fn covered(one: &[PlanePoint], other: &[PlanePoint]) -> bool {
  let mut levels = heights(one, meet_itself(one, true));
  levels.extend(heights(other, meet_itself(other, true)));
  levels.extend(meet((one, true), (other, true)).into_iter().map(|at| height(one, at)));
  bands(levels).all(|(y, _)| {
    let mut edges = cuts(one, y, 1);
    edges.extend(cuts(other, y, 2));
    edges.sort_unstable_by(|a, b| a.0.total_cmp(&b.0));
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
      let mut edges = cuts(ring, y, 1);
      edges.sort_unstable_by(|a, b| a.0.total_cmp(&b.0));
      // Each width varies linearly, so its middle value is its mean.
      for [left, right] in edges.as_chunks::<2>().0 {
        area += height * (right.0 - left.0);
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

fn height(ring: &[PlanePoint], (index, along, whole): At) -> f64 {
  let y = ring[index][1];
  let next = ring[(index + 1) % ring.len()][1];
  y as f64 + (next - y) as f64 * (along as f64 / whole as f64)
}

fn heights(ring: &[PlanePoint], contacts: Vec<At>) -> Vec<f64> {
  let mut levels: Vec<_> = ring.iter().map(|point| point[1] as f64).collect();
  levels.extend(contacts.into_iter().map(|at| height(ring, at)));
  levels
}

/// Between consecutive corners and crossings no two edges change order.
/// One horizontal cut halfway up therefore sees every filled interval.
fn bands(mut levels: Vec<f64>) -> impl Iterator<Item = (f64, f64)> {
  levels.sort_unstable_by(f64::total_cmp);
  levels.dedup();
  (1..levels.len()).map(move |i| ((levels[i] + levels[i - 1]) / 2.0, levels[i] - levels[i - 1]))
}

/// Crossing an edge toggles the bit of its ring, also on a retraced edge.
fn cuts(ring: &[PlanePoint], y: f64, bit: u8) -> Vec<(f64, u8)> {
  let mut edges = Vec::new();
  for (index, &a) in ring.iter().enumerate() {
    let b = ring[(index + 1) % ring.len()];
    let ([ax, ay], [bx, by]) = if a[1] < b[1] { (a, b) } else { (b, a) };
    if ay as f64 <= y && y < by as f64 {
      let x = ax as f64 + (bx - ax) as f64 * ((y - ay as f64) / (by - ay) as f64);
      edges.push((x, bit));
    }
  }
  edges
}

#[cfg(test)]
mod tests {
  use super::*;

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

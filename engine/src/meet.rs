//! Where drawn lines meet, on the integer grid of a plane and without
//! rounding.

use crate::frame::{PlanePoint, nearest_on_segment};

/// Edges in one box, so that far ones are passed over together.
const BLOCK: usize = 16;

/// A part of a thing between two drawn positions, or its only point.
#[derive(Debug, Clone, Copy)]
struct Edge {
  /// Its first position.
  index: usize,
  ends: [PlanePoint; 2],
}

/// A place on a line: the position that comes before it, and the exact part of
/// the way to the next, as a fraction.
pub type At = (usize, i128, i128);

/// Smallest and largest of each axis.
type Box = [[i64; 2]; 2];

fn edges(points: &[PlanePoint], is_closed: bool) -> Vec<Edge> {
  let count = points.len() - usize::from(!is_closed && !points.is_empty());
  let edge = |index: usize| Edge {
    index,
    ends: [points[index], points[(index + 1) % points.len()]],
  };
  let mut all: Vec<_> = (0..count).map(edge).filter(|one| one.ends[0] != one.ends[1]).collect();
  // A run of equal positions belongs to its adjacent edges. If there
  // are none, the first position can still touch another line.
  if all.is_empty() && !points.is_empty() {
    all.push(edge(0));
  }
  all
}

fn box_of(edges: &[Edge]) -> Box {
  let mut all = [[i64::MAX, i64::MIN]; 2];
  for point in edges.iter().flat_map(|one| one.ends) {
    for (axis, side) in all.iter_mut().enumerate() {
      *side = [side[0].min(point[axis]), side[1].max(point[axis])];
    }
  }
  all
}

fn is_apart(one: &Box, other: &Box) -> bool {
  (0..2).any(|axis| one[axis][1] < other[axis][0] || other[axis][1] < one[axis][0])
}

fn overlapping_blocks(tree: &[Box], at: usize, want: &Box, each: &mut impl FnMut(usize)) {
  if is_apart(want, &tree[at]) {
    return;
  }
  let leaves = tree.len() / 2;
  if at >= leaves {
    each(at - leaves);
  } else {
    overlapping_blocks(tree, at * 2, want, each);
    overlapping_blocks(tree, at * 2 + 1, want, each);
  }
}

/// Every pair of edges whose boxes overlap, by number.
fn near(one: &[Edge], other: &[Edge], mut each: impl FnMut(usize, usize)) {
  let blocks: Vec<Box> = other.chunks(BLOCK).map(box_of).collect();
  // On a long border most groups are far from the edge in question.
  // Keep groups in drawn order so overlapping pairs are visited as before.
  let tree = (blocks.len() > 4).then(|| {
    let leaves = blocks.len().next_power_of_two();
    let mut tree = vec![box_of(&[]); leaves * 2];
    tree[leaves..leaves + blocks.len()].copy_from_slice(&blocks);
    for at in (1..leaves).rev() {
      let (left, right) = (tree[at * 2], tree[at * 2 + 1]);
      tree[at] = [0, 1].map(|axis| [left[axis][0].min(right[axis][0]), left[axis][1].max(right[axis][1])]);
    }
    tree
  });
  for (first, edge) in one.iter().enumerate() {
    let own = box_of(std::slice::from_ref(edge));
    let mut visit = |number| {
      let start = number * BLOCK;
      for second in start..other.len().min(start + BLOCK) {
        if !is_apart(&own, &box_of(&other[second..=second])) {
          each(first, second);
        }
      }
    };
    if let Some(tree) = &tree {
      overlapping_blocks(tree, 1, &own, &mut visit);
    } else {
      for (number, _) in blocks.iter().enumerate().filter(|(_, block)| !is_apart(&own, block)) {
        visit(number);
      }
    }
  }
}

/// Twice the signed area of the triangle `a b c`: above 0 if `c` lies to the
/// left of the way from `a` to `b`.
pub fn side(a: PlanePoint, b: PlanePoint, c: PlanePoint) -> i128 {
  let product = |x: i64, y: i64| i128::from(x) * i128::from(y);
  product(b[0] - a[0], c[1] - a[1]) - product(b[1] - a[1], c[0] - a[0])
}

/// Where two edges meet, as parts of the first one: where they cross, or each
/// end that lies on the other.
fn contacts(one: &Edge, other: &Edge, mut each: impl FnMut(At)) {
  let ([p0, p1], [q0, q1]) = (one.ends, other.ends);
  let of_other = [side(p0, p1, q0), side(p0, p1, q1)];
  let own = [side(q0, q1, p0), side(q0, q1, p1)];
  let is_across = |[a, b]: [i128; 2]| a.signum() * b.signum() < 0;
  if is_across(of_other) && is_across(own) {
    each((one.index, own[0].abs(), own[0].abs() + own[1].abs()));
    return;
  }
  let lies_on = |edge: &Edge, point: PlanePoint, side: i128| {
    side == 0 && !is_apart(&box_of(std::slice::from_ref(edge)), &point.map(|along| [along; 2]))
  };
  for (end, along) in [(0, 0), (1, 1)] {
    if lies_on(other, one.ends[end], own[end]) {
      each((one.index, along, 1));
    }
    if lies_on(one, other.ends[end], of_other[end]) {
      // It lies on the edge, so the nearest point is that one.
      let (_, along, whole) = nearest_on_segment(other.ends[end], &one.ends);
      each((one.index, along, whole));
    }
  }
}

/// Where a line meets another one: each place on the first line, in any order,
/// and some more than once. `true`: it is closed, as the border of an area is.
pub fn meet(one: (&[PlanePoint], bool), other: (&[PlanePoint], bool)) -> Vec<At> {
  let (one, other) = (edges(one.0, one.1), edges(other.0, other.1));
  let mut found = Vec::new();
  near(&one, &other, |first, second| {
    contacts(&one[first], &other[second], |at| found.push(at))
  });
  found
}

/// Where a line meets itself, the same way: on the edge that comes first. Edges
/// that follow each other meet only where the second runs back over the first.
/// If the line ends where it starts, its first edge follows the last one.
pub fn meet_itself(points: &[PlanePoint], is_closed: bool) -> Vec<At> {
  let all = edges(points, is_closed);
  if is_closed && turns_once(&all) {
    return Vec::new();
  }
  let is_ring = is_closed || points.first() == points.last();
  let mut found = Vec::new();
  near(&all, &all, |first, second| {
    let (one, other) = (&all[first], &all[second]);
    let follows = second == first + 1;
    let is_seam = is_ring && first == 0 && second + 1 == all.len();
    if follows && runs_back(one, other) {
      found.push((one.index, 1, 1));
    }
    if is_seam && first != second && runs_back(other, one) {
      found.push((one.index, 0, 1));
    }
    if first < second && !follows && !is_seam {
      contacts(one, other, |at| found.push(at));
    }
  });
  found
}

/// A closed border is convex if all its turns have the same sign and its
/// edge directions go round exactly once. A star can turn the same way at
/// each corner too, so count crossings of the horizontal axis.
fn turns_once(all: &[Edge]) -> bool {
  let way = |edge: &Edge| [0, 1].map(|axis| i128::from(edge.ends[1][axis] - edge.ends[0][axis]));
  let upper = |[x, y]: [i128; 2]| y > 0 || (y == 0 && x > 0);
  let mut turn = 0;
  let mut changes = 0;
  for (one, other) in all.iter().zip(all.iter().cycle().skip(1)) {
    let ([ax, ay], [bx, by]) = (way(one), way(other));
    let cross = (ax * by - ay * bx).signum();
    if cross == 0 {
      if ax * bx + ay * by <= 0 {
        return false;
      }
    } else if turn == 0 {
      turn = cross;
    } else if turn != cross {
      return false;
    }
    changes += usize::from(upper([ax, ay]) != upper([bx, by]));
  }
  changes == 2
}

/// Whether an edge goes back over the one before it.
fn runs_back(one: &Edge, next: &Edge) -> bool {
  let way = |edge: &Edge, axis: usize| i128::from(edge.ends[1][axis] - edge.ends[0][axis]);
  let along = way(one, 0) * way(next, 0) + way(one, 1) * way(next, 1);
  side(one.ends[0], one.ends[1], next.ends[1]) == 0 && along < 0
}

#[cfg(test)]
mod tests {
  use super::*;

  fn sorted(mut found: Vec<At>) -> Vec<(usize, f64)> {
    found.sort_by(|a, b| (a.0, a.1 * b.2).cmp(&(b.0, b.1 * a.2)));
    let mut found: Vec<_> = found.iter().map(|at| (at.0, at.1 as f64 / at.2 as f64)).collect();
    found.dedup();
    found
  }

  #[test]
  fn two_lines_cross_or_touch() {
    let flat = [[0, 0], [100, 0], [200, 0]];
    let meets = |other: &[PlanePoint]| sorted(meet((&flat, false), (other, false)));
    assert_eq!(meets(&[[25, -5], [25, 15]]), [(0, 0.25)]);
    // An end that lies on it touches, and one that stops before does not.
    assert_eq!(meets(&[[25, 0], [25, 15]]), [(0, 0.25)]);
    assert_eq!(meets(&[[25, 1], [25, 15]]), []);
    // Through a position it is there twice, as the end of one part and the
    // start of the next.
    assert_eq!(meets(&[[100, -5], [100, 5]]), [(0, 1.0), (1, 0.0)]);
    // On each other: where that begins, where the other one has a position, and
    // where it ends.
    assert_eq!(
      meets(&[[-10, 0], [50, 0], [150, 0]]),
      [(0, 0.0), (0, 0.5), (0, 1.0), (1, 0.0), (1, 0.5)]
    );
    assert_eq!(meets(&[[0, 1], [200, 1]]), []);
    // In line with it, and beyond its end.
    assert_eq!(meets(&[[201, 0], [300, 0]]), []);
  }

  #[test]
  fn a_border_is_closed() {
    let ring = [[0, 0], [10, 0], [10, 10], [0, 10]];
    let line = [[-5, 5], [5, 5]];
    assert_eq!(sorted(meet((&ring, true), (&line, false))), [(3, 0.5)]);
    assert_eq!(sorted(meet((&ring, false), (&line, false))), []);
    assert_eq!(sorted(meet((&line, false), (&ring, true))), [(0, 0.5)]);
    // Its first position again at the end changes nothing.
    let again = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]];
    assert_eq!(sorted(meet((&again, true), (&line, false))), [(3, 0.5)]);
    assert_eq!(meet_itself(&ring, true), []);
    assert_eq!(meet_itself(&again, true), []);
    assert_eq!(meet_itself(&again, false), []);
  }

  #[test]
  fn a_line_meets_itself() {
    let meets = |line: &[PlanePoint], is_closed| sorted(meet_itself(line, is_closed));
    let knot = [[0, 0], [100, 0], [100, 50], [25, 50], [25, -50]];
    assert_eq!(meets(&knot, false), [(0, 0.25)]);
    let bow = [[0, 0], [10, 10], [10, 0], [0, 10]];
    assert_eq!(meets(&bow, true), [(0, 0.5)]);
    // Back over itself, also with the same position twice where it turns.
    assert_eq!(meets(&[[0, 0], [10, 0], [5, 0]], false), [(0, 1.0)]);
    assert_eq!(meets(&[[0, 0], [10, 0], [10, 0], [5, 0]], false), [(0, 1.0)]);
    assert_eq!(meets(&[[0, 0], [10, 0], [20, 0]], false), []);
    // The border of an area turns back where it begins.
    assert_eq!(meets(&[[0, 0], [10, 0], [10, 10], [5, 0]], true), [(0, 0.0), (0, 0.5)]);
    assert_eq!(meets(&[[3, 3], [3, 3]], false), []);
    assert_eq!(meets(&[], true), []);
  }

  #[test]
  fn a_star_turns_the_same_way_but_goes_round_twice() {
    let ring = [[0, 10], [6, -8], [-10, 3], [10, 3], [-6, -8]];
    assert!(!turns_once(&edges(&ring, true)));
    assert_eq!(meet_itself(&ring, true).len(), 5);
    let square = [[0, 0], [5, 0], [10, 0], [10, 10], [0, 10]];
    assert!(turns_once(&edges(&square, true)));
    let reversed: Vec<_> = square.into_iter().rev().collect();
    assert!(turns_once(&edges(&reversed, true)));
  }

  /// Every pair, without a look at boxes.
  fn slowly(one: &[Edge], other: &[Edge]) -> Vec<At> {
    let mut found = Vec::new();
    for (first, second) in one.iter().flat_map(|one| other.iter().map(move |other| (one, other))) {
      contacts(first, second, |at| found.push(at));
    }
    found
  }

  #[test]
  fn boxes_lose_nothing() {
    // So coarse that they often touch.
    let mut state = 7_u64;
    let mut next = |below: i64| {
      state = state
        .wrapping_mul(6_364_136_223_846_793_005)
        .wrapping_add(1_442_695_040_888_963_407);
      ((state >> 33) as i64) % below
    };
    let mut met = 0;
    for _ in 0..300 {
      let mut line = |count: usize| -> Vec<PlanePoint> { (0..count).map(|_| [next(40), next(40)]).collect() };
      let (one, other) = (line(12), line(145));
      let found = sorted(meet((&one, false), (&other, true)));
      assert_eq!(found, sorted(slowly(&edges(&one, false), &edges(&other, true))));
      met += found.len();
    }
    assert!(met > 1000, "{met}");
  }
}

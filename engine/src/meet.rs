//! Where drawn lines meet, on the integer grid of a plane and without
//! rounding.

use crate::frame::{PlanePoint, nearest_on_segment};
use crate::space::Space;

/// Edges in one box, so that far ones are passed over together.
const BLOCK: usize = 16;

/// A part of a thing between two drawn positions, or its only point.
#[derive(Debug, Clone, Copy)]
struct Edge {
  /// Its first position.
  index: usize,
  ends: [PlanePoint; 2],
}

impl Edge {
  fn way(&self) -> [i128; 2] {
    [0, 1].map(|axis| i128::from(self.ends[1][axis] - self.ends[0][axis]))
  }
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

/// Every pair of edges whose boxes overlap, by number. On one line
/// visit each pair only once, in drawing order.
fn near(one: &[Edge], other: Option<&[Edge]>, mut each: impl FnMut(usize, usize)) {
  let same = other.is_none();
  let other = other.unwrap_or(one);
  // A single block cannot exclude any edge of the line itself.
  let blocks: Vec<Box> = if same && one.len() <= BLOCK {
    Vec::new()
  } else {
    other.chunks(BLOCK).map(box_of).collect()
  };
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
    let begin = if same { first + 1 } else { 0 };
    let mut visit = |number: usize| {
      let start = number * BLOCK;
      for second in start.max(begin)..other.len().min(start + BLOCK) {
        if !is_apart(&own, &box_of(&other[second..=second])) {
          each(first, second);
        }
      }
    };
    if let Some(tree) = &tree {
      overlapping_blocks(tree, 1, &own, &mut visit);
    } else if blocks.is_empty() {
      visit(0);
    } else {
      for (number, _) in blocks.iter().enumerate().filter(|(_, block)| !is_apart(&own, block)) {
        visit(number);
      }
    }
  }
}

/// Twice the signed area of the triangle `a b c`: above 0 if `c` lies to the
/// left of the way from `a` to `b`.
/// Zero means collinear. With local micrometre coordinates the result
#[doc = "is exact in square micrometres.\n\n# Panics\nExtreme coordinates can overflow checked integer arithmetic."]
pub fn side(a: PlanePoint, b: PlanePoint, c: PlanePoint) -> i128 {
  let product = |x: i64, y: i64| i128::from(x) * i128::from(y);
  product(b[0] - a[0], c[1] - a[1]) - product(b[1] - a[1], c[0] - a[0])
}

#[doc = "Where two edges meet, as parts of the first one: where they cross, or each\nend that lies on the other."]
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

#[doc = include_str!("docs/meet-meet.md")]
pub fn meet(one: (&[PlanePoint], bool), other: (&[PlanePoint], bool)) -> Vec<At> {
  let (one, other) = (edges(one.0, one.1), edges(other.0, other.1));
  let mut found = Vec::new();
  near(&one, Some(&other), |first, second| {
    contacts(&one[first], &other[second], |at| found.push(at))
  });
  found
}

/// Where a line meets itself, the same way: on the edge that comes first. Edges
/// that follow each other meet only at a reversal, allowing 0.1 mm of drift
/// when the shared run exceeds 0.1 mm.
#[doc = include_str!("docs/meet-meet_itself.md")]
pub fn meet_itself(points: &[PlanePoint], is_closed: bool) -> Vec<At> {
  meet_itself_within(points, is_closed, Space::WGS84.retrace_um())
}

/// The same with the drift that the grid of a map allows.
pub(crate) fn meet_itself_within(points: &[PlanePoint], is_closed: bool, retrace_um: i128) -> Vec<At> {
  self_contacts(points, is_closed, retrace_um)
}

/// Area and survey checks need exact contacts, even on a very thin ring.
pub(crate) fn ring_contacts(points: &[PlanePoint]) -> Vec<At> {
  self_contacts(points, true, 0)
}

fn self_contacts(points: &[PlanePoint], is_closed: bool, tolerance_um: i128) -> Vec<At> {
  let all = edges(points, is_closed);
  if is_closed && turns_once(&all, tolerance_um) {
    return Vec::new();
  }
  let is_ring = is_closed || points.first() == points.last();
  let mut found = Vec::new();
  near(&all, None, |first, second| {
    let (one, other) = (&all[first], &all[second]);
    let follows = second == first + 1;
    let is_seam = is_ring && first == 0 && second + 1 == all.len();
    if follows && runs_back(one.way(), other.way(), tolerance_um) {
      found.push((one.index, 1, 1));
    }
    if is_seam && runs_back(other.way(), one.way(), tolerance_um) {
      found.push((one.index, 0, 1));
    }
    if !follows && !is_seam {
      contacts(one, other, |at| found.push(at));
    }
  });
  found
}

/// A closed border is convex if all its turns have the same sign and its
/// edge directions go round exactly once. A star can turn the same way at
/// each corner too, so count crossings of the horizontal axis.
fn turns_once(all: &[Edge], tolerance_um: i128) -> bool {
  let upper = |[x, y]: [i128; 2]| y > 0 || (y == 0 && x > 0);
  let mut turn = 0;
  let mut changes = 0;
  for (one, other) in all.iter().zip(all.iter().cycle().skip(1)) {
    let (a, b) = (one.way(), other.way());
    // A convex corner can still run back, but only if it changes
    // direction on at least one axis.
    if a.map(i128::is_negative) != b.map(i128::is_negative) && runs_back(a, b, tolerance_um) {
      return false;
    }
    let cross = (a[0] * b[1] - a[1] * b[0]).signum();
    if turn == 0 {
      turn = cross;
    } else if cross != 0 && turn != cross {
      return false;
    }
    changes += usize::from(upper(a) != upper(b));
  }
  changes == 2
}

/// Whether an edge goes back over the one before it.
#[inline]
fn runs_back([ax, ay]: [i128; 2], [bx, by]: [i128; 2], tolerance_um: i128) -> bool {
  let along = ax * bx + ay * by;
  if along >= 0 {
    return false;
  }
  let cross = ax * by - ay * bx;
  if cross == 0 || tolerance_um == 0 {
    return cross == 0;
  }
  // The sum of absolute components bounds the length from above.
  // Only square products within the scaled bound to avoid overflow
  // on long edges (at most 40 km between two positions of a drawing).
  let bound = tolerance_um * (ax.abs() + ay.abs()).max(bx.abs() + by.abs());
  if cross.abs() > bound {
    return false;
  }
  // Project the shorter edge onto the longer, so only the part
  // they share counts. Require more than a step of overlap before
  // allowing a step sideways. Exact returns count at any length.
  let longer2 = (ax * ax + ay * ay).max(bx * bx + by * by);
  let limit2 = (tolerance_um * tolerance_um).checked_mul(longer2);
  // On a flat plane with counts of more than 162 m these squares do not fit.
  let is_short = |length: i128| match (length.checked_mul(length), limit2) {
    (Some(square), Some(limit2)) => square <= limit2,
    _ => is_at_most(length.abs(), tolerance_um, longer2),
  };
  is_short(cross) && (-along > bound || !is_short(along))
}

/// Whether `value` is at most `times` × √`square`, without squaring `value`.
/// Take out whole multiples of `times` and compare squares of what is left.
/// Use `times` up to 2³⁵ and `square` up to 2⁷².
#[cold]
fn is_at_most(value: i128, times: i128, square: i128) -> bool {
  let (whole, rest) = (value / times, value % times);
  let left = square - whole * whole;
  // (whole + rest / times)² ≤ square. The left side adds at most
  // 2 × whole + 1 to whole².
  left > 2 * whole || left >= 0 && rest * (2 * whole * times + rest) <= left * times * times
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
  fn only_the_shared_run_has_to_fit_within_a_grid_step() {
    let turn = [(0, 1, 1)];
    for offset in [0_i64, 99, 100, -100, 101, -101] {
      let expected = if offset.abs() <= 100 { &turn[..] } else { &[] };
      let [a, b, c] = [[0, 0], [10_000_000, 0], [8_000_000, offset]];
      // In reverse order the return extends well past the start.
      for line in [[a, b, c], [c, b, a]] {
        assert_eq!(meet_itself(&line, false), expected, "{line:?}");
      }
      assert_eq!(meet_itself(&[a, b, b, c], false), expected);
    }

    // A tiny exact return counts. A step of uncertainty must not
    // turn every obtuse bend on the scale of the grid into a return.
    let short = |end| meet_itself(&[[0, 0], [200, 0], end], false);
    assert_eq!(short([199, 0]), turn);
    assert_eq!(short([199, 80]), []);
    assert_eq!(short([100, 1]), []);
    assert_eq!(short([99, 1]), turn);
    assert_eq!(short([200, 50]), []);
    assert_eq!(short([500, 1]), []);
    // Products of components fit in i128 even when their squares do not.
    let far = 20_000_000_000;
    assert_eq!(meet_itself(&[[0, 0], [far, 0], [1, 100]], false), turn);
    assert_eq!(meet_itself(&[[0, 0], [far, 0], [1, far - 1]], false), []);
  }

  #[test]
  fn a_coarse_grid_compares_squares_that_do_not_fit() {
    // Small numbers, where the squares say it too.
    for value in 0..60 {
      for times in 1..12 {
        for square in 0..40 {
          let expected = value * value <= times * times * square;
          assert_eq!(is_at_most(value, times, square), expected, "{value} {times} {square}");
        }
      }
    }
    // The largest allowance and edge. One less on either side tells.
    let times = 28_284_271_249;
    let length = 56_568_542_494;
    assert!(is_at_most(times * length, times, length * length));
    assert!(!is_at_most(times * length + 1, times, length * length));
    assert!(!is_at_most(times * length, times, length * length - 1));
    // The same drawing in metres and in counts of 1 km, whose squares do
    // not fit. Both sides of the limit, and of the shared run.
    for scale in [1_000, 1_000_000_000] {
      let line = |points: [[i64; 2]; 3]| points.map(|point| point.map(|n| n * scale));
      let turns = |points, allowed: i128| meet_itself_within(&line(points), false, allowed * i128::from(scale));
      let found = [(0, 1, 1)];
      assert_eq!(turns([[0, 0], [20, 0], [2, 3]], 3), found);
      assert_eq!(turns([[0, 0], [20, 0], [2, 4]], 3), []);
      assert_eq!(turns([[2, -3], [20, 0], [0, 0]], 3), found);
      assert_eq!(turns([[0, 0], [20, 0], [17, 1]], 3), []);
      assert_eq!(turns([[0, 0], [20, 0], [16, 1]], 3), found);
    }
    // Edges of 40 km on the coarsest grid.
    let count = 20_000_000_000;
    assert_eq!(
      meet_itself_within(&[[-count, 0], [count, 0], [0, count]], false, times),
      []
    );
  }

  #[test]
  fn a_turn_between_blocks_and_a_crossing_at_the_far_end() {
    let mut line: Vec<_> = (0..=160).map(|i| [i * 1000, 0]).collect();
    line.extend([[159_500, 100], [159_500, 1000], [500, 1000], [500, -1000]]);
    assert_eq!(sorted(meet_itself(&line, false)), [(0, 0.5), (159, 1.0)]);
  }

  #[test]
  fn a_thin_convex_border_can_turn_back_at_its_seam() {
    let [a, b, c, d] = [[0, 0], [2_000_000, 50], [10_000_000, 200], [10_000_000, 0]];
    assert_eq!(meet_itself(&[a, b, c, d], true), [(0, 0, 1)]);
    assert_eq!(meet_itself(&[a, b, c, d, a], true), [(0, 0, 1)]);
    assert_eq!(meet_itself(&[a, b, c, d, a], false), [(0, 0, 1)]);
    assert_eq!(meet_itself(&[d, a, b, c], true), [(0, 1, 1)]);
    // The border is still simple for area and coverage calculations.
    assert_eq!(ring_contacts(&[a, b, c, d]), []);
  }

  #[test]
  fn a_close_pass_is_not_a_contact() {
    let [a, b, c, d, e] = [[0, 0], [1000, 0], [1000, 1000], [500, 1000], [500, 1]];
    assert_eq!(meet_itself(&[a, b, c, d, e], false), []);
    assert_eq!(meet((&[a, b], false), (&[d, e], false)), []);
  }

  #[test]
  fn turned_returns_agree_with_a_search_along_the_longer_edge() {
    use crate::frame::LocalFrame;
    use crate::measure::drawn_at;

    // Find the nearest point by narrowing thirds of the long segment.
    // This needs neither a cross product nor a projection onto the edge.
    fn gap_um(a: PlanePoint, b: PlanePoint, c: PlanePoint) -> f64 {
      let distance = |t: f64| {
        let delta = |i: usize| (a[i] - c[i]) as f64 + t * (b[i] - a[i]) as f64;
        delta(0).hypot(delta(1))
      };
      let (mut low, mut high) = (0., 1.);
      for _ in 0..95 {
        let third = (high - low) / 3.;
        if distance(low + third) < distance(high - third) {
          high -= third;
        } else {
          low += third;
        }
      }
      distance((low + high) / 2.)
    }

    // Rounding to nanodegrees can move even a straight return beyond
    // 100 um, so measure the positions that actually reached the map.
    for i in 0..32 {
      let lon = f64::from((i * 239) % 360 - 180);
      let lat = f64::from((i * 101) % 179 - 89);
      for degrees in (0..360).step_by(5) {
        let draw = |xy| drawn_at(lat, lon, f64::from(degrees), xy).unwrap();
        let start = draw([1., 0.]);
        let frame = LocalFrame::at(start.position);
        let a = frame.project(start.ecef);
        let b = frame.project(draw([1., 10.]).ecef);
        for offset_m in [0., 0.0001, -0.0001, 0.001] {
          let c = frame.project(draw([1. + offset_m, 8.]).ecef);
          let gap = gap_um(a, b, c);
          // Exactly on the limit the search can miss by its own rounding.
          // `only_the_shared_run_has_to_fit_within_a_grid_step` has that case.
          if (gap - 100.0).abs() < 1e-9 {
            continue;
          }
          let expected = if gap <= 100.0 { &[(0, 1, 1)][..] } else { &[] };
          let moved = [a, b, c].map(|[x, y]| [x - 9_000_000_000, y + 12_000_000_000]);
          for line in [[a, b, c], [c, b, a], moved] {
            assert_eq!(
              meet_itself(&line, false),
              expected,
              "{lon} {lat} {degrees} {line:?} {gap}"
            );
          }
        }
      }
    }
  }

  #[test]
  fn a_star_turns_the_same_way_but_goes_round_twice() {
    let ring = [[0, 10], [6, -8], [-10, 3], [10, 3], [-6, -8]];
    assert!(!turns_once(&edges(&ring, true), Space::WGS84.retrace_um()));
    assert_eq!(meet_itself(&ring, true).len(), 5);
    let square = [[0, 0], [5, 0], [10, 0], [10, 10], [0, 10]];
    assert!(turns_once(&edges(&square, true), Space::WGS84.retrace_um()));
    let reversed: Vec<_> = square.into_iter().rev().collect();
    assert!(turns_once(&edges(&reversed, true), Space::WGS84.retrace_um()));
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

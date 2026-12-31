//! Finds what lies near something, seen from above.
//!
//! A tree of boxes in space says what can be near, so neither the poles nor the
//! antimeridian need a special case. How far it really is, a plane says.

use crate::frame::{Ecef, LocalFrame, PlanePoint, chord_m, nearest_on_segment, plane_distance_um};
use crate::map::{Map, Thing};
use crate::measure::{in_ring, nearest_edge};
use crate::meet::meet;

/// So many things lie in the last boxes.
const LEAF: usize = 8;
/// Curvature of the Earth in 1/m, a little more than there is anywhere.
const CURVATURE: f64 = 1.0 / 6.3e6;

/// Smallest and largest of each axis, in meters.
#[derive(Debug, Clone, Copy)]
struct Extent {
  low: Ecef,
  high: Ecef,
}

impl Extent {
  /// Around everything between these positions, also what bulges out of the
  /// straight lines between them.
  fn of(positions: &[Ecef]) -> Self {
    let mut all = Self {
      low: [f64::INFINITY; 3],
      high: [f64::NEG_INFINITY; 3],
    };
    for &one in positions {
      all.add(&Self { low: one, high: one });
    }
    if positions.len() < 2 {
      return all;
    }
    let across = chord_m(all.low, all.high);
    all.wider(across * across * CURVATURE / 8.0)
  }
  fn add(&mut self, other: &Self) {
    for axis in 0..3 {
      self.low[axis] = self.low[axis].min(other.low[axis]);
      self.high[axis] = self.high[axis].max(other.high[axis]);
    }
  }
  fn wider(self, by: f64) -> Self {
    Self {
      low: self.low.map(|at| at - by),
      high: self.high.map(|at| at + by),
    }
  }
  fn meets(&self, other: &Self) -> bool {
    (0..3).all(|axis| self.low[axis] <= other.high[axis] && other.low[axis] <= self.high[axis])
  }
  fn middle(&self, axis: usize) -> f64 {
    self.low[axis] + self.high[axis]
  }
}

/// Same conservative test for an omitted outline as for a tree leaf.
pub(crate) fn candidate(positions: &[Ecef], other: &[Ecef], within_m: f64) -> bool {
  Extent::of(positions)
    .wider(within_m * 1.001 + 0.01)
    .meets(&Extent::of(other))
}

// Both ends of a point box are identical. Keep just one copy of that
// coordinate. Wider boxes keep their exact upper corner in a side array.
#[derive(Debug, Clone, Copy)]
struct Item {
  low: Ecef,
  upper: u32,
  thing: Thing,
}

impl Item {
  fn new(thing: Thing, bounds: Extent, high: &mut Vec<Ecef>) -> Self {
    let upper = if bounds.low.map(f64::to_bits) == bounds.high.map(f64::to_bits) {
      u32::MAX
    } else {
      high.push(bounds.high);
      (high.len() - 1) as u32
    };
    Self {
      low: bounds.low,
      upper,
      thing,
    }
  }

  fn bounds(self, high: &[Ecef]) -> Extent {
    Extent {
      low: self.low,
      high: high.get(self.upper as usize).copied().unwrap_or(self.low),
    }
  }
}

/// Only interior nodes need a box. The leaves test the items directly.
#[derive(Clone, Debug)]
struct Part {
  around: Extent,
  /// Where the second half is. The first one follows this part.
  second: usize,
}
/// Where everything on a map lies. After an edit it is made anew.
#[derive(Clone, Debug, Default)]
pub struct Tree {
  things: Vec<Item>,
  high: Vec<Ecef>,
  parts: Vec<Part>,
  // One witness per table suffices to disprove completeness. Stable
  // across load order, edits and different numbering on workers.
  pub(crate) unknown: std::collections::BTreeMap<u8, Thing>,
}

impl Tree {
  /// Index every live drawing with positions. Scans the id space, then
  /// partitions bounding boxes. Prefer [`Map::tree`] to share this work.
  pub fn new(map: &Map) -> Self {
    let mut high = Vec::new();
    let mut things = Vec::new();
    let mut unknown = std::collections::BTreeMap::new();
    for thing in 0..map.ids.count() as Thing {
      let positions = map.ecef(thing);
      if map.kind(thing) != crate::map::NOT_HERE && !positions.is_empty() {
        things.push(Item::new(thing, Extent::of(positions), &mut high));
      } else if map.drawing_property(thing).is_some() {
        let first = unknown.entry(map.kind(thing)).or_insert(thing);
        if map.id(thing) < map.id(*first) {
          *first = thing;
        }
      }
    }
    let mut parts = Vec::new();
    halve(&mut things, &high, &mut parts);
    Self {
      things,
      high,
      parts,
      unknown,
    }
  }
  /// Everything drawn. What follows in this list lies near, as a rule.
  pub(crate) fn in_order(&self) -> impl Iterator<Item = Thing> + '_ {
    self.things.iter().map(|one| one.thing)
  }
  #[doc = include_str!("docs/nearby-around.md")]
  pub fn around(&self, positions: &[Ecef], within_m: f64) -> Vec<Thing> {
    let mut found = Vec::new();
    if !positions.is_empty() && !self.things.is_empty() {
      // A plane shortens a length by a few parts in 1,000,000.
      let wanted = Extent::of(positions).wider(within_m * 1.001 + 0.01);
      self.search(&wanted, 0, &self.things, &mut found);
    }
    found
  }

  fn search(&self, wanted: &Extent, at: usize, things: &[Item], found: &mut Vec<Thing>) {
    if things.len() <= LEAF {
      found.extend(
        things
          .iter()
          .filter(|one| one.bounds(&self.high).meets(wanted))
          .map(|one| one.thing),
      );
      return;
    }
    let part = &self.parts[at];
    if !part.around.meets(wanted) {
      return;
    }
    let (first, second) = things.split_at(things.len() / 2);
    self.search(wanted, at + 1, first, found);
    self.search(wanted, part.second, second, found);
  }
}

/// Bring what lies together into the same half.
fn halve(things: &mut [Item], high: &[Ecef], parts: &mut Vec<Part>) {
  if things.len() <= LEAF {
    return;
  }
  let mut around = things[0].bounds(high);
  for item in &things[1..] {
    around.add(&item.bounds(high));
  }
  let own = parts.len();
  parts.push(Part { around, second: 0 });
  let long = |axis: &usize| around.high[*axis] - around.low[*axis];
  let axis = (0..3).max_by(|one, other| long(one).total_cmp(&long(other)));
  let axis = axis.unwrap_or_default();
  let half = things.len() / 2;
  things.select_nth_unstable_by(half, |one, other| {
    let middle = one
      .bounds(high)
      .middle(axis)
      .total_cmp(&other.bounds(high).middle(axis));
    middle.then(one.thing.cmp(&other.thing))
  });
  let (one, other) = things.split_at_mut(half);
  halve(one, high, parts);
  parts[own].second = parts.len();
  halve(other, high, parts);
}

#[test]
fn small_and_large_trees_match_an_exhaustive_box_search() {
  for n in [0, 1, LEAF, LEAF + 1, 2 * LEAF + 1, 257] {
    let mut tree = Tree::default();
    let boxes: Vec<_> = (0..n)
      .map(|i| {
        let at = [(i % 17) as f64, (i % 5) as f64, (i % 7) as f64];
        if i % 3 == 0 {
          Extent::of(&[at])
        } else {
          Extent::of(&[at, [at[0] + 2.0, at[1], at[2] + 0.1]])
        }
      })
      .collect();
    for (i, &bounds) in boxes.iter().enumerate() {
      tree.things.push(Item::new(i as Thing, bounds, &mut tree.high));
    }
    halve(&mut tree.things, &tree.high, &mut tree.parts);
    for bounds in &boxes {
      let mut got = Vec::new();
      tree.search(bounds, 0, &tree.things, &mut got);
      got.sort_unstable();
      let want: Vec<_> = boxes
        .iter()
        .enumerate()
        .filter(|(_, b)| b.meets(bounds))
        .map(|(i, _)| i as Thing)
        .collect();
      assert_eq!(got, want);
    }
  }
}

/// Positions in a plane, and whether the last one is joined to the first.
pub type Shape = (Vec<PlanePoint>, bool);

/// Project the drawing to micrometres. The flag closes an area. A missing
/// drawing gives an empty vector. Use the same frame for both operands.
pub fn shape(map: &Map, frame: &LocalFrame, thing: Thing) -> Shape {
  let project = |(index, &point)| frame.project_drawn(point, || map.vertex(thing, index));
  let points = map.ecef(thing).iter().enumerate().map(project).collect();
  (points, map.is_area(thing))
}

/// Both searches and direct distances use this test. A single point needs
#[doc = "only the closest edge of a line, so it can reuse the projection and boxes\nused to find a pin."]
pub(crate) fn to_thing_um(
  map: &Map,
  frame: &LocalFrame,
  (own, positions): (&Shape, &[Ecef]),
  other: Thing,
  within: f64,
) -> Option<f64> {
  if let [here] = positions
    && !map.is_area(other)
  {
    let distance = nearest_edge(map, *frame, other, *here, within)?.distance_um;
    return (distance <= within).then_some(distance);
  }
  apart_um(own, &shape(map, frame, other), within)
}

#[doc = include_str!("docs/nearby-apart_um.md")]
pub fn apart_um(one: &Shape, other: &Shape, within: f64) -> Option<f64> {
  let (first, second) = (*one.0.first()?, *other.0.first()?);
  let is_in = |area: &Shape, point| area.1 && in_ring(&area.0, point);
  if is_in(one, second) || is_in(other, first) || !meet((&one.0, one.1), (&other.0, other.1)).is_empty() {
    return Some(0.0);
  }
  // If they do not meet, one of them is nearest at a position.
  let mut best = None;
  nearest(one, other, within, &mut best);
  nearest(other, one, within, &mut best);
  best
}
/// Whether nothing of the first shape is farther from the second than `most`,
/// in micrometers. For the inside of an area it can say no where a longer look
/// would say yes, and never the other way round. It looks at the border, and
/// takes from `most` how deep the inside can lie.
/// Use nonempty drawings in one frame and a nonnegative limit. This is
/// directional. A long segment may require repeated subdivision.
pub fn is_within(one: &Shape, other: &Shape, most: f64) -> bool {
  let edges = |(points, is_closed): &Shape| -> Vec<[PlanePoint; 2]> {
    let last = points.len() - usize::from(!is_closed && points.len() > 1);
    (0..last)
      .map(|at| [points[at], points[(at + 1) % points.len()]])
      .collect()
  };
  let around = edges(other);
  let is_near = |point: PlanePoint, edge: &[PlanePoint; 2], limit: f64| nearest_on_segment(point, edge).0 <= limit;
  // Around one edge that is a shape without a bay, so it holds all that lies
  // between positions in it.
  let one_holds = |points: &[PlanePoint], limit: f64| {
    let mut edges = around.iter();
    edges.any(|edge| points.iter().all(|&point| is_near(point, edge, limit)))
  };
  let is_in = |point| other.1 && in_ring(&other.0, point);
  if one.1 {
    let mut border = one.0.clone();
    border.extend(one.0.first());
    // A hole can touch the border at every corner. Looking only at
    // corners, or even at the whole border, cannot rule it out.
    let left = most - deepest_um(&one.0);
    return one_holds(&one.0, most)
      || other.1 && crate::fill::covered(&one.0, &other.0) && is_within(&(border.clone(), false), other, most)
      || left >= 0.0 && is_within(&(border, false), other, left);
  }
  let mut parts: Vec<_> = edges(one).into_iter().map(|edge| (edge, most)).collect();
  while let Some(([from, to], limit)) = parts.pop() {
    let (from_in, to_in) = (is_in(from), is_in(to));
    let has_place = |point, is_in| is_in || around.iter().any(|edge| is_near(point, edge, limit));
    if !has_place(from, from_in) || !has_place(to, to_in) {
      return false;
    }
    let is_inside = from_in && to_in && {
      let hits = meet((&[from, to], false), (&other.0, true));
      // A segment may touch the boundary only at an end. With no
      // interior contact, one exact midpoint settles the open segment.
      hits.is_empty()
        || hits.iter().all(|&(_, n, d)| n == 0 || n == d) && {
          let twice: Vec<_> = other.0.iter().map(|p| p.map(|v| 2 * v)).collect();
          in_ring(&twice, [from[0] + to[0], from[1] + to[1]])
        }
    };
    if is_inside || one_holds(&[from, to], limit) {
      continue;
    }
    let half = [0, 1].map(|axis| from[axis] + (to[axis] - from[axis]) / 2);
    // Ends on opposite sides of a narrow bay prove nothing about
    // its middle. If the split moved sideways, reserve a micrometre
    // for the two rounded half-segments. Give up towards a gap.
    if half == from {
      return false;
    }
    let left = if crate::meet::side(from, to, half) == 0 {
      limit
    } else {
      limit - 1.
    };
    if left < 0. {
      return false;
    }
    parts.extend([([from, half], left), ([half, to], left)]);
  }
  true
}

/// Nothing inside of a ring is farther from it: half of its width, seen along
/// the edge that makes it the narrowest.
fn deepest_um(ring: &[PlanePoint]) -> f64 {
  let edges = (0..ring.len()).map(|at| [ring[at], ring[(at + 1) % ring.len()]]);
  let wide = edges.filter(|[from, to]| from != to).map(|[from, to]| {
    let [x, y] = [0, 1].map(|axis| (to[axis] - from[axis]) as f64 / plane_distance_um(from, to));
    let beside = ring
      .iter()
      .map(|point| (point[1] - from[1]) as f64 * x - (point[0] - from[0]) as f64 * y);
    let (low, high) = beside.fold((0.0_f64, 0.0_f64), |(low, high), one| (low.min(one), high.max(one)));
    high - low
  });
  wide.fold(f64::INFINITY, f64::min) / 2.0
}

/// From a position of the first shape to an edge of the second.
fn nearest(one: &Shape, other: &Shape, within: f64, best: &mut Option<f64>) {
  let points = &other.0;
  let last = points.len() - usize::from(!other.1 && points.len() > 1);
  for at in 0..last {
    let edge = [points[at], points[(at + 1) % points.len()]];
    let [low, high] = [i64::min, i64::max].map(|of| [0, 1].map(|axis| of(edge[0][axis], edge[1][axis])));
    for &point in &one.0 {
      let limit = best.unwrap_or(within);
      // Most are too far away along one axis alone.
      let is_far = (0..2).any(|axis| (low[axis] - point[axis]).max(point[axis] - high[axis]) as f64 > limit);
      if !is_far {
        let distance = nearest_on_segment(point, &edge).0;
        if distance <= limit {
          *best = Some(distance);
        }
      }
    }
  }
}

#[cfg(test)]
mod tests {
  use super::*;

  fn line(points: &[PlanePoint]) -> Shape {
    (points.to_vec(), false)
  }

  #[test]
  fn shapes_are_so_far_apart() {
    let ring: Shape = (vec![[0, 0], [100, 0], [100, 100], [0, 100]], true);
    let far = f64::INFINITY;
    for (one, wanted) in [
      (line(&[[50, 50]]), 0.0),
      (line(&[[40, 40], [60, 60]]), 0.0),
      (line(&[[-10, 50], [110, 50]]), 0.0),
      // The last edge joins the first position.
      (line(&[[-3, -4]]), 5.0),
      (line(&[[-7, 50]]), 7.0),
      (line(&[[107, -10], [107, 110]]), 7.0),
      // Only the corner is near.
      (line(&[[90, 120], [120, 90]]), (50.0_f64).sqrt()),
      (line(&[[100, 100], [200, 200]]), 0.0),
    ] {
      assert_eq!(apart_um(&one, &ring, far), Some(wanted), "{one:?}");
      assert_eq!(apart_um(&ring, &one, wanted), Some(wanted), "{one:?}");
      assert!(wanted == 0.0 || apart_um(&ring, &one, wanted - 0.01).is_none());
    }
    assert_eq!(apart_um(&line(&[]), &ring, far), None);
    assert_eq!(apart_um(&line(&[[0, 0]]), &line(&[[3, 4]]), far), Some(5.0));
  }

  #[test]
  fn even_a_short_bridge_must_fit_the_reach() {
    let bay = line(&[[0, 0], [0, 100], [80, 100], [80, 0]]);
    let bridge = line(&[[0, 0], [80, 0]]);
    assert!(!is_within(&bridge, &bay, 39.));
    assert!(is_within(&bridge, &bay, 40.));
    // The exact middle lies half a step beyond the rounded split.
    let odd = line(&[[0, 0], [0, 100], [81, 100], [81, 0]]);
    assert!(!is_within(&line(&[[0, 0], [81, 0]]), &odd, 40.));
  }

  /// All of it, and not only its nearest point or its positions.
  #[test]
  fn a_shape_that_lies_within_so_much_of_another() {
    let scaled = |points: &[[i64; 2]]| points.iter().map(|one| one.map(|x| x * 1_000_000)).collect::<Vec<_>>();
    let line_of = |points: &[[i64; 2]]| (scaled(points), false);
    let area_of = |points: &[[i64; 2]]| (scaled(points), true);
    let path = line_of(&[[0, 0], [10, 0], [20, 0]]);
    let within = |one: &Shape, other: &Shape, meters: f64| is_within(one, other, meters * 1e6);
    assert!(within(&line_of(&[[1, 3], [19, 3]]), &path, 3.0));
    assert!(!within(&line_of(&[[5, 3], [5, 50]]), &path, 49.0));
    assert!(within(&line_of(&[[5, 3], [5, 50]]), &path, 50.0));
    // Both ends are near, and the middle is 10 m from both sides.
    let bay = line_of(&[[0, 0], [0, 30], [20, 30], [20, 0]]);
    let across = line_of(&[[0, 5], [20, 5]]);
    assert!(!within(&across, &bay, 9.9));
    assert!(within(&across, &bay, 10.0));
    let yard = area_of(&[[0, 0], [100, 0], [100, 100], [0, 100]]);
    assert!(within(&line_of(&[[1, 1], [99, 98]]), &yard, 0.0));
    assert!(!within(&line_of(&[[1, 1], [103, 98]]), &yard, 2.9));
    assert!(within(&line_of(&[[1, 1], [103, 98]]), &yard, 3.0));
    assert!(within(&area_of(&[[1, 1], [9, 1], [9, 9]]), &yard, 0.0));
    // The middle of the yard is far from what runs around it.
    assert!(!within(
      &yard,
      &line_of(&[[0, 0], [100, 0], [100, 100], [0, 100], [0, 0]]),
      40.0
    ));
    assert!(within(&yard, &yard, 0.0));
    assert!(within(&area_of(&[[0, 9], [80, 9], [80, 89], [0, 89]]), &yard, 0.0));
    // A strip of 200 by 4 m, 1 m beside a line with many edges.
    let strip = area_of(&[[0, 1], [200, 1], [200, 5], [0, 5]]);
    let edges: Vec<[i64; 2]> = (0..=20).map(|at| [at * 10, 0]).collect();
    assert!(within(&strip, &line_of(&edges), 7.0));
    assert!(!within(&strip, &line_of(&edges), 4.9));
    // One that has a bay in the middle, of 40 by 90 m, does not hold the yard,
    // also not if the bay is closed but for a slit.
    for left in [30, 70] {
      let around = area_of(&[
        [0, 0],
        [left, 0],
        [30, 90],
        [70, 90],
        [70, 0],
        [100, 0],
        [100, 100],
        [0, 100],
      ]);
      assert!(!within(&yard, &around, 5.0));
    }
  }

  #[test]
  fn a_closed_disk_can_be_tangent_near_the_pole() {
    let edge = [[-9_999_998, -1_000_033], [9_999_998, -1_000_033]];
    assert_eq!(nearest_on_segment([0, 0], &edge).0, 1_000_033.);
  }
}

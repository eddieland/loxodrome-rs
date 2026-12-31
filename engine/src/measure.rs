//! What can be measured on lines and areas.

use crate::frame::{
  Ecef, LocalFrame, PlanePoint, along_segment, chord_m, ecef, nearest_on_segment, plane_distance_um, sin_cos_deg,
};
use crate::grid::{GridPosition, MAX_EXTENT_M, NDEG};
use crate::map::{Map, Thing};
/// Beyond this latitude nothing is drawn in meters.
const NEAR_POLE_DEG: f64 = 89.0;
/// A place on a thing: a drawn position, or some part of the way to the next.
#[derive(Debug, Clone, Copy)]
pub struct Place {
  /// Map or temporary line number, `u32::MAX` for [`drawn_at`].
  pub thing: Thing,
  /// Zero-based vertex at or immediately before the place.
  pub index: usize,
  #[doc = "Fraction along the next chord. Zero at a vertex. The last edge of a ring\nwraps."]
  pub part: f64,
  // Among exact crossings on this edge that round to the same pin.
  pub(crate) occurrence: u32,
  interpolated_um: Option<f64>,
  /// Pin rounded to the nanodegree grid. Distinct stations may share it.
  pub position: GridPosition,
  /// Cartesian metres of the pin, independent of height.
  pub ecef: Ecef,
}

impl Place {
  /// A position as drawn.
  ///
  /// # Errors
  /// As for [`Map::position`] if the drawing or vertex is unavailable.
  pub fn drawn(map: &Map, thing: Thing, index: usize) -> Result<Self, String> {
    map.check_vertex(thing, index)?;
    Ok(Self::vertex(map, thing, index))
  }

  // For loops over the vertices of a known drawing.
  pub(crate) fn vertex(map: &Map, thing: Thing, index: usize) -> Self {
    Self {
      thing,
      index,
      part: 0.0,
      occurrence: 0,
      interpolated_um: None,
      position: map.vertex(thing, index),
      ecef: map.ecef(thing)[index],
    }
  }

  /// Such a part of the way from one position to the next. After the last one
  /// comes the first again, as in the border of an area.
  pub(crate) fn between(map: &Map, thing: Thing, index: usize, along: i128, whole: i128) -> Self {
    let after = (index + 1) % map.ecef(thing).len();
    if along == whole {
      return Self::vertex(map, thing, after);
    }
    let drawn = Self::vertex(map, thing, index);
    if along == 0 {
      return drawn;
    }
    let next = map.vertex(thing, after);
    let position = along_segment(drawn.position, next, along, whole);
    // Use the exact station before rounding the fraction. The largest
    // product is bounded by a survey height (2.15e12 µm) times twice
    // the squared edge length (edges are at most 40 km).
    let interpolated_um = map
      .height_um(thing, index)
      .zip(map.height_um(thing, after))
      .map(|(a, b)| {
        let sum = i128::from(a) * (whole - along) + i128::from(b) * along;
        (sum / whole) as f64 + (sum % whole) as f64 / whole as f64
      });
    Self {
      part: along as f64 / whole as f64,
      interpolated_um,
      position,
      ecef: ecef(position.lat_ndeg, position.lon_ndeg),
      ..drawn
    }
  }

  /// Micrometres above the declared datum. An exact vertex only needs its
  /// own reading. Interpolation needs both neighbours and uses the station
  /// before rounding the pin. Missing or invalid evidence gives `None`.
  pub fn height_um(&self, map: &Map) -> Option<f64> {
    if self.part == 0.0 {
      Some(map.height_um(self.thing, self.index)? as f64)
    } else {
      self.interpolated_um
    }
  }
}

#[doc = include_str!("docs/measure-drawn_at.md")]
pub fn drawn_at(lat_deg: f64, lon_deg: f64, turned_deg: f64, [x, y]: [f64; 2]) -> Option<Place> {
  let near = x.hypot(y) <= MAX_EXTENT_M;
  if !(near && lat_deg.abs() <= NEAR_POLE_DEG && lon_deg.abs() <= 180.0) {
    return None;
  }
  let home = GridPosition {
    lat_ndeg: (lat_deg * 1e9).round() as i64,
    lon_ndeg: (lon_deg * 1e9).round() as i64,
  };
  let (sin, cos) = sin_cos_deg(turned_deg);
  let wanted = [x * cos - y * sin, x * sin + y * cos].map(|m| m * 1e6);
  let frame = LocalFrame::at(home);
  let (_, cos_lat) = sin_cos_deg(lat_deg);
  // One degree is about 111 km. Each step takes away nearly all that is left.
  let mut position = home;
  for _ in 0..30 {
    let at = frame.project(ecef(position.lat_ndeg, position.lon_ndeg));
    let left = [wanted[0] - at[0] as f64, wanted[1] - at[1] as f64];
    let step = [left[1] / 111.3, left[0] / (111.3 * cos_lat)].map(|ndeg| ndeg.round() as i64);
    if step == [0, 0] {
      break;
    }
    position.lat_ndeg += step[0];
    position.lon_ndeg += step[1];
    position.lon_ndeg = (position.lon_ndeg + 180 * NDEG).rem_euclid(360 * NDEG) - 180 * NDEG;
  }
  Some(Place {
    thing: Thing::MAX,
    index: 0,
    part: 0.0,
    occurrence: 0,
    interpolated_um: None,
    position,
    ecef: ecef(position.lat_ndeg, position.lon_ndeg),
  })
}

/// The plane to measure in. It touches the Earth at `home`, or at the place
/// itself if that is so far away that the first plane does not hold.
#[derive(Debug, Clone, Copy)]
pub struct Home {
  origin: Ecef,
  frame: LocalFrame,
}

impl Home {
  /// Anchor the tangent plane here. Survey height plays no part.
  pub fn at(place: &Place) -> Self {
    Self {
      origin: place.ecef,
      frame: LocalFrame::at(place.position),
    }
  }
  pub(crate) fn plane_from(&self, place: &Place) -> LocalFrame {
    if chord_m(self.origin, place.ecef) > MAX_EXTENT_M {
      LocalFrame::at(place.position)
    } else {
      self.frame
    }
  }
  /// Horizontal micrometres, zero for equal pins. Above 20 km return the
  /// straight chord. Otherwise use the projected integer grid, moving the
  /// origin to `one` if it is more than 20 km from home.
  pub fn distance_um(&self, one: &Place, other: &Place) -> f64 {
    let direct_m = chord_m(one.ecef, other.ecef);
    if direct_m > MAX_EXTENT_M {
      return direct_m * 1e6;
    }
    let frame = self.plane_from(one);
    plane_distance_um(frame.project(one.ecef), frame.project(other.ecef))
  }
}

/// Whether an area holds a place. Its border belongs to it.
/// False for empty input or beyond 20 km of the first vertex.
/// Tests crossings of a ray in the first vertex's plane.
pub fn holds(map: &Map, area: Thing, place: &Place) -> bool {
  let Some(&first) = map.ecef(area).first() else {
    return false;
  };
  // No position of an area is farther from its first one. What is lies outside,
  // or even on the other side of the Earth, which a plane does not show.
  if chord_m(first, place.ecef) > MAX_EXTENT_M {
    return false;
  }
  let frame = area_frame(map, area);
  in_ring(&frame.project_all(map.ecef(area)), frame.project(place.ecef))
}

fn area_frame(map: &Map, area: Thing) -> LocalFrame {
  LocalFrame::at(Place::vertex(map, area, 0).position)
}

/// Whether a closed ring holds a point. Its border belongs to it.
pub(crate) fn in_ring(ring: &[PlanePoint], point: PlanePoint) -> bool {
  let mut inside = false;
  for (index, &a) in ring.iter().enumerate() {
    let Some(crosses) = crosses_ray(a, ring[(index + 1) % ring.len()], point) else {
      return true;
    };
    inside ^= crosses;
  }
  inside
}

/// Does this edge cross the ray to the right? None on the edge itself.
/// Count just one of the two edges through a vertex on a crossing.
pub(crate) fn crosses_ray(a: PlanePoint, b: PlanePoint, point: PlanePoint) -> Option<bool> {
  let side = crate::meet::side(a, b, point);
  if side == 0 && (0..2).all(|i| a[i].min(b[i]) <= point[i] && point[i] <= a[i].max(b[i])) {
    return None;
  }
  Some((a[1] > point[1]) != (b[1] > point[1]) && (side > 0) == (b[1] > a[1]))
}

/// Size of an area in square meters. `None` if it has no positions.
/// Project to the first vertex's plane. Self contacts require splitting
/// into bands and counting alternating spans. No height contribution.
pub fn size_m2(map: &Map, area: Thing) -> Option<f64> {
  if map.ecef(area).is_empty() {
    return None;
  }
  let ring = area_frame(map, area).project_all(map.ecef(area));
  Some(crate::fill::size_m2(&ring))
}
#[doc = include_str!("docs/measure-length_um.md")]
pub fn length_um(map: &Map, line: Thing) -> Option<f64> {
  let drawn = map.ecef(line);
  // Edges are chords, so their lengths add up in space without a plane.
  let meters: f64 = drawn.windows(2).map(|edge| chord_m(edge[0], edge[1])).sum();
  (!drawn.is_empty()).then_some(meters * 1e6)
}
#[doc = include_str!("docs/measure-nearest.md")]
pub fn nearest(map: &Map, home: &Home, line: Thing, from: &Place) -> Option<Place> {
  project_place(map, home, line, from, Choice::Closest)
}

/// Allow for four vertex displacements of 80 µm when comparing two
/// distances for display. This is never an allowance on a measurement.
const PIN_TIE_UM: f64 = 320.;

#[derive(Clone, Copy, PartialEq)]
enum Choice {
  Closest,
  FirstInBand,
}

/// For the pin, not for measuring. Prefer the first edge within about a third
/// of a millimetre of the minimum. At the 0.32 mm cutoff, rounding can tip
/// the choice either way. All languages agree on the native host and the page.
/// Count the closing edge of an area last. Same range and failure as
/// [`nearest`].
pub fn nearest_pin(map: &Map, home: &Home, line: Thing, from: &Place) -> Option<Place> {
  project_place(map, home, line, from, Choice::FirstInBand)
}

fn project_place(map: &Map, home: &Home, line: Thing, from: &Place, choice: Choice) -> Option<Place> {
  let drawn = map.ecef(line);
  if drawn
    .first()
    .is_none_or(|&first| chord_m(first, from.ecef) > MAX_EXTENT_M)
  {
    return None;
  }
  let frame = home.plane_from(from);
  let here = (frame.project(from.ecef), from.ecef);
  let foot = select_edge(map, frame, line, here, f64::INFINITY, choice)?;
  Some(foot.place(map, line))
}
/// Retain the distance before converting the fraction to a grid position.
#[derive(Clone, Copy, Debug)]
pub(crate) struct Foot {
  pub distance_um: f64,
  index: usize,
  along: i128,
  whole: i128,
}

impl Foot {
  pub(crate) fn place(&self, map: &Map, line: Thing) -> Place {
    Place::between(map, line, self.index, self.along, self.whole)
  }

  fn on(here: PlanePoint, index: usize, edge: &[PlanePoint]) -> Self {
    let (distance_um, along, whole) = nearest_on_segment(here, edge);
    Self {
      distance_um,
      index,
      along,
      whole,
    }
  }
}
/// The closest edge of a drawing, including the closing edge of an area. It
/// can say `None` if every edge is farther than `within`.
pub(crate) fn nearest_edge(map: &Map, frame: LocalFrame, line: Thing, from: Ecef, within: f64) -> Option<Foot> {
  select_edge(map, frame, line, (frame.project(from), from), within, Choice::Closest)
}

/// A plane shortens a length by less than a part in 1,000, and rounds to a
/// micrometre. The tree of the map allows as much.
fn in_space_m(plane_um: f64) -> f64 {
  plane_um / 1e6 * 1.001 + 0.01
}

/// Whether these positions, and what lies between them, can be so near.
fn can_be_near(points: &[Ecef], from: Ecef, most_m: f64) -> bool {
  let mut apart = 0.0;
  for axis in 0..3 {
    let (mut low, mut high) = (f64::INFINITY, f64::NEG_INFINITY);
    for point in points {
      low = low.min(point[axis]);
      high = high.max(point[axis]);
    }
    let beside = (low - from[axis]).max(from[axis] - high).max(0.0);
    apart += beside * beside;
  }
  apart <= most_m * most_m
}

/// Project only the parts of a line that can be near. The answer is that of
/// all edges, also on a tie, or `None` if all are farther than `within`.
fn edge_in_space(
  map: &Map,
  frame: &LocalFrame,
  line: Thing,
  (here, from): (PlanePoint, Ecef),
  within: f64,
) -> Option<Foot> {
  let drawn = map.ecef(line);
  let mut most_m = in_space_m(within);
  let last = drawn.len() - 1;
  let project = |index: usize| frame.project_drawn(drawn[index], || map.vertex(line, index));
  let mut best: Option<Foot> = None;
  let blocks = (0..last)
    .step_by(BLOCK)
    .map(|start| start..=(start + BLOCK).min(last))
    .chain(map.is_area(line).then_some(last..=last + 1));
  for block in blocks {
    let (start, end) = (*block.start(), *block.end());
    let closing = [drawn[last], drawn[0]];
    let points = if end > last { &closing } else { &drawn[block] };
    if !can_be_near(points, from, most_m) {
      continue;
    }
    let mut before = project(start);
    for index in start..end {
      let after = project(if index == last { 0 } else { index + 1 });
      let foot = Foot::on(here, index, &[before, after]);
      if best.as_ref().is_none_or(|best| foot.distance_um < best.distance_um) {
        most_m = most_m.min(in_space_m(foot.distance_um));
        best = Some(foot);
      }
      before = after;
    }
  }
  best
}

fn select_edge(
  map: &Map,
  frame: LocalFrame,
  line: Thing,
  (here, from): (PlanePoint, Ecef),
  within: f64,
  choice: Choice,
) -> Option<Foot> {
  let drawn = map.ecef(line);
  if drawn.len() < 2 {
    return Some(Foot {
      distance_um: plane_distance_um(here, frame.project(*drawn.first()?)),
      index: 0,
      along: 0,
      whole: 1,
    });
  }
  // A made line can grow between two questions.
  if choice == Choice::Closest && drawn.len() > BLOCK && line < crate::made::FIRST {
    let mut found = map.found.borrow_mut();
    if (found.frame, found.here) != (Some(frame), here) {
      *found = Found {
        frame: Some(frame),
        here,
        feet: Vec::new(),
      };
    }
    // After a search a rule asks how far it is, and then where.
    if let Some(&(_, foot)) = found.feet.iter().find(|one| one.0 == line) {
      return Some(foot);
    }
    if within.is_finite() {
      let foot = edge_in_space(map, &frame, line, (here, from), within).filter(|foot| foot.distance_um <= within);
      found.feet.extend(foot.map(|foot| (line, foot)));
      return foot;
    }
  }
  let project = || {
    let mut points: Vec<_> = drawn
      .iter()
      .enumerate()
      .map(|(index, &point)| frame.project_drawn(point, || map.vertex(line, index)))
      .collect();
    if map.is_area(line) {
      points.extend(points.first().copied());
    }
    points
  };
  // A made line can grow between two questions.
  if drawn.len() < 2 * BLOCK || line >= crate::made::FIRST {
    let points = project();
    let closest = points
      .windows(2)
      .enumerate()
      .map(|(index, edge)| Foot::on(here, index, edge))
      .min_by(|a, b| a.distance_um.total_cmp(&b.distance_um))?;
    return Some(choose(here, closest, choice, &points, &[]));
  }
  let mut saved = map.projected.borrow_mut();
  saved.take_if(|old| old.line != line || old.frame != frame);
  let projected = saved.get_or_insert_with(|| Projected::new(line, frame, project()));
  let closest = projected.nearest(here);
  Some(choose(here, closest, choice, &projected.points, &projected.boxes))
}

// Anchor the second pass at the strict minimum. Even if the last search
// started there, an earlier box outside the strict radius can win the pin.
fn choose(here: PlanePoint, closest: Foot, choice: Choice, points: &[PlanePoint], boxes: &[[PlanePoint; 2]]) -> Foot {
  if choice == Choice::Closest {
    return closest;
  }
  let limit = closest.distance_um + PIN_TIE_UM;
  for start in (0..closest.index).step_by(BLOCK) {
    if let Some([low, high]) = boxes.get(start / BLOCK)
      && (0..2).any(|axis| (low[axis] - here[axis]).max(here[axis] - high[axis]) as f64 > limit.ceil() + 1.)
    {
      continue;
    }
    for i in start..closest.index.min(start + BLOCK) {
      let foot = Foot::on(here, i, &points[i..]);
      if foot.distance_um <= limit {
        return foot;
      }
    }
  }
  closest
}

/// Each box covers this many edges, including both ends.
const BLOCK: usize = 8;

/// One long line in one plane. A rule often asks about the same line
/// from each position of another one.
#[derive(Debug)]
pub(crate) struct Projected {
  line: Thing,
  frame: LocalFrame,
  points: Vec<PlanePoint>,
  boxes: Vec<[PlanePoint; 2]>,
  last: usize,
}

/// What the last search from one point in one plane found on longer lines.
#[derive(Debug, Default)]
pub(crate) struct Found {
  frame: Option<LocalFrame>,
  here: PlanePoint,
  feet: Vec<(Thing, Foot)>,
}

impl Projected {
  fn new(line: Thing, frame: LocalFrame, points: Vec<PlanePoint>) -> Self {
    let last = points.len() - 1;
    let around = |start: usize| {
      let mut low = points[start];
      let mut high = low;
      for point in &points[start + 1..=(start + BLOCK).min(last)] {
        for axis in 0..2 {
          low[axis] = low[axis].min(point[axis]);
          high[axis] = high[axis].max(point[axis]);
        }
      }
      [low, high]
    };
    let boxes = (0..last).step_by(BLOCK).map(around).collect();
    Self {
      line,
      frame,
      points,
      boxes,
      last: 0,
    }
  }

  fn nearest(&mut self, point: PlanePoint) -> Foot {
    // Begin where the last search ended, but break ties in drawing order.
    let near = |index: usize| Foot::on(point, index, &self.points[index..]);
    let previous = self.last;
    let mut best = near(previous);
    for (block, [low, high]) in self.boxes.iter().enumerate() {
      // On either axis the gap to the box bounds every distance inside it.
      if (0..2).any(|axis| (low[axis] - point[axis]).max(point[axis] - high[axis]) as f64 > best.distance_um) {
        continue;
      }
      let start = block * BLOCK;
      // A block can straddle the search square while most of its edges
      // are wholly outside it. Only skip endpoints on the same side.
      // Round outwards to keep ties, including a rounded altitude.
      let radius = best.distance_um.ceil() as i64 + 1;
      let [x, y] = point;
      let outside = |[a, b]: PlanePoint| {
        u8::from(a < x - radius)
          | (u8::from(a > x + radius) << 1)
          | (u8::from(b < y - radius) << 2)
          | (u8::from(b > y + radius) << 3)
      };
      let mut side = outside(self.points[start]);
      for index in start..(start + BLOCK).min(self.points.len() - 1) {
        let next = outside(self.points[index + 1]);
        let skip = side & next != 0;
        side = next;
        if skip || index == previous {
          continue;
        }
        let candidate = near(index);
        if (candidate.distance_um, index) < (best.distance_um, best.index) {
          best = candidate;
        }
      }
    }
    self.last = best.index;
    best
  }
}

#[cfg(test)]
mod tests {
  use super::*;
  use crate::tests::{draw, open};

  #[test]
  fn a_line_that_grows_has_a_new_nearest_place() {
    let mut map = open();
    let place = |x| drawn_at(10.0, 20.0, 0.0, [x, 0.0]).unwrap();
    let line = map.make_line();
    let from = place(100.0);
    let home = Home::at(&from);
    for i in 0..40 {
      let next = place(f64::from(i));
      map.lengthen(line, &next).unwrap().unwrap();
      assert_eq!(nearest(&map, &home, line, &from).unwrap().position, next.position);
    }
  }

  #[test]
  fn a_crossing_with_both_ends_outside_can_win_a_tie() {
    let frame = LocalFrame::at(GridPosition {
      lat_ndeg: 0,
      lon_ndeg: 0,
    });
    let points = vec![[-80, 0], [80, 0], [80, 20], [80, 20], [-80, 20]];
    let mut line = Projected::new(0, frame, points);
    assert_eq!(line.nearest([0, 20]).index, 3);
    // The last edge is now checked first. The first edge has the same
    // distance, with neither endpoint in the search square.
    let foot = line.nearest([0, 10]);
    assert_eq!((foot.index, foot.distance_um), (0, 10.0));
    assert_eq!(foot.along * 2, foot.whole);
  }

  #[test]
  fn a_repeated_edge_counts_just_inside_the_band() {
    let frame = LocalFrame::at(GridPosition {
      lat_ndeg: 0,
      lon_ndeg: 0,
    });
    let first = [0, 995488];
    let points = vec![first, first, [20000, 995169], [-20000, 995169]];
    let mut line = Projected::new(0, frame, points);
    let closest = line.nearest([0, 0]);
    assert_eq!(closest.distance_um, 995169.);
    let pin = choose([0, 0], closest, Choice::FirstInBand, &line.points, &line.boxes);
    assert_eq!((pin.index, pin.along, pin.distance_um), (0, 0, 995488.));
  }

  #[test]
  fn distance_chains_cannot_move_the_pin_past_the_band() {
    let frame = LocalFrame::at(GridPosition {
      lat_ndeg: 0,
      lon_ndeg: 0,
    });
    // Four horizontal runs, each within the allowance of the next.
    // The first is just outside the band, the second just inside it.
    let mut points = Vec::new();
    for (i, y) in [1321, 1319, 1160, 1000].into_iter().enumerate() {
      let x = if i % 2 == 0 { 5000 } else { -5000 };
      points.extend(std::iter::repeat_n([-x, y], BLOCK));
      points.push([x, y]);
    }
    let mut line = Projected::new(0, frame, points);
    for first in 0..line.points.len() - 1 {
      line.last = first;
      for boxes in [false, true] {
        let closest = line.nearest([0, 0]);
        assert_eq!(closest.distance_um, 1000.);
        let pin = choose(
          [0, 0],
          closest,
          Choice::FirstInBand,
          &line.points,
          if boxes { &line.boxes } else { &[] },
        );
        assert_eq!((pin.index, pin.distance_um), (2 * BLOCK, 1319.));
        assert_eq!(pin.along * 2, pin.whole);
      }
    }
  }

  #[test]
  fn boxes_choose_the_same_place_as_all_edges() {
    let mut map = open();
    let mut points: Vec<_> = (0..66).map(|i| [f64::from(i), f64::from(i * 17 % 19)]).collect();
    points[8] = points[7];
    points[63] = points[0];
    points.push([-20.0, -10.0]);
    let at = |xy| drawn_at(10.0, 20.0, 0.0, xy).unwrap();
    let far = drawn_at(50.0, 20.0, 0.0, [0.0; 2]).unwrap();
    for kind in ["line", "ring"] {
      // The same id, with other positions after an edit.
      draw(&mut map, kind, "a", &points);
      for origin in [at([0.0; 2]), at([13_000.0, 0.0]), far, at([0.0; 2])] {
        let home = Home::at(&origin);
        for i in -22..80 {
          let from = at([f64::from(i), f64::from(i * 5 % 17)]);
          let frame = home.plane_from(&from);
          let mut all = frame.project_all(map.ecef(0));
          if kind == "ring" {
            all.push(all[0]);
          }
          let here = frame.project(from.ecef);
          let (index, (_, along, whole)) = all
            .windows(2)
            .enumerate()
            .map(|(i, edge)| (i, nearest_on_segment(here, edge)))
            .min_by(|a, b| a.1.0.total_cmp(&b.1.0))
            .unwrap();
          let distance = nearest_edge(&map, frame, 0, from.ecef, f64::INFINITY)
            .unwrap()
            .distance_um;
          // A search skips parts of the line and must not miss a tie.
          for within in [0.0, distance.next_down(), distance, distance + 1e6, 40e6] {
            map.found.take();
            let foot = nearest_edge(&map, frame, 0, from.ecef, within);
            let foot = foot.map(|foot| (foot.index, foot.distance_um, foot.along, foot.whole));
            assert_eq!(foot, (distance <= within).then_some((index, distance, along, whole)));
          }
          let expected = Place::between(&map, 0, index, along, whole);
          let found = nearest(&map, &home, 0, &from).unwrap();
          let exact = |p: Place| (p.index, p.part.to_bits(), p.position);
          assert_eq!(exact(found), exact(expected));
          let (first, (_, n, d)) = all
            .windows(2)
            .enumerate()
            .map(|(i, edge)| (i, nearest_on_segment(here, edge)))
            .find(|(_, (gap, _, _))| *gap <= distance + PIN_TIE_UM)
            .unwrap();
          let pin = nearest_pin(&map, &home, 0, &from).unwrap();
          assert_eq!(exact(pin), exact(Place::between(&map, 0, first, n, d)));
          let scanned = crate::nearby::apart_um(&(vec![here], false), &(all, false), f64::INFINITY);
          assert_eq!(Some(distance), scanned);
        }
      }
      points.reverse();
    }
  }
}

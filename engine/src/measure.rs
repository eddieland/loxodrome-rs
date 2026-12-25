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
  pub thing: Thing,
  pub index: usize,
  pub part: f64,
  pub position: GridPosition,
  pub ecef: Ecef,
}

impl Place {
  /// A position as drawn.
  ///
  /// # Panics
  /// If the thing does not have so many.
  pub fn drawn(map: &Map, thing: Thing, index: usize) -> Self {
    Self {
      thing,
      index,
      part: 0.0,
      position: map.position(thing, index),
      ecef: map.ecef(thing)[index],
    }
  }

  /// Such a part of the way from one position to the next. After the last one
  /// comes the first again, as in the border of an area.
  pub(crate) fn between(map: &Map, thing: Thing, index: usize, along: i128, whole: i128) -> Self {
    let after = (index + 1) % map.ecef(thing).len();
    if along == whole {
      return Self::drawn(map, thing, after);
    }
    let drawn = Self::drawn(map, thing, index);
    if along == 0 {
      return drawn;
    }
    let next = map.position(thing, after);
    let position = along_segment(drawn.position, next, along, whole);
    Self {
      part: along as f64 / whole as f64,
      position,
      ecef: ecef(position.lat_ndeg, position.lon_ndeg),
      ..drawn
    }
  }

  /// Height above zero in micrometers, in proportion between two positions.
  pub fn height_um(&self, map: &Map) -> Option<f64> {
    let um = |index: usize| Some(f64::from(map.height_mm(self.thing, index)?) * 1e3);
    let here = um(self.index)?;
    let climbed = if self.part > 0.0 {
      (um((self.index + 1) % map.ecef(self.thing).len())? - here) * self.part
    } else {
      0.0
    };
    Some(here + climbed)
  }
}

/// A place on nothing: so many meters east and north of a position, in the
/// plane that touches the Earth there, turned to the left. `None` beyond
/// [`NEAR_POLE_DEG`], and where that plane does not hold.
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
  /// The plane at a place.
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
  /// Distance seen from above, in micrometers.
  pub fn distance_um(&self, one: &Place, other: &Place) -> f64 {
    let direct_m = chord_m(one.ecef, other.ecef);
    if direct_m > MAX_EXTENT_M {
      return direct_m * 1e6;
    }
    let frame = self.plane_from(one);
    plane_distance_um(frame.project(one.ecef), frame.project(other.ecef))
  }
  /// The ring of an area, seen from a place.
  fn ring(&self, map: &Map, area: Thing, from: &Place) -> (PlanePoint, Vec<PlanePoint>) {
    let frame = self.plane_from(from);
    (frame.project(from.ecef), frame.project_all(map.ecef(area)))
  }
}

/// Whether an area holds a place. Its border belongs to it.
pub fn holds(map: &Map, home: &Home, area: Thing, place: &Place) -> bool {
  // No position of an area is farther from its first one. What is lies outside,
  // or even on the other side of the Earth, which a plane does not show.
  if map
    .ecef(area)
    .first()
    .is_none_or(|&first| chord_m(first, place.ecef) > MAX_EXTENT_M)
  {
    return false;
  }
  let (point, ring) = home.ring(map, area, place);
  in_ring(&ring, point)
}

/// Whether a closed ring holds a point. Its border belongs to it.
pub(crate) fn in_ring(ring: &[PlanePoint], [x, y]: PlanePoint) -> bool {
  let mut inside = false;
  for (index, &[ax, ay]) in ring.iter().enumerate() {
    let [bx, by] = ring[(index + 1) % ring.len()];
    let side = i128::from(bx - ax) * i128::from(y - ay) - i128::from(by - ay) * i128::from(x - ax);
    let between = |a: i64, b: i64, c: i64| a.min(b) <= c && c <= a.max(b);
    if side == 0 && between(ax, bx, x) && between(ay, by, y) {
      return true;
    }
    if (ay > y) != (by > y) && (side > 0) == (by > ay) {
      inside = !inside;
    }
  }
  inside
}

/// Size of an area in square meters. `None` if it has no positions.
pub fn size_m2(map: &Map, area: Thing) -> Option<f64> {
  if map.ecef(area).is_empty() {
    return None;
  }
  let first = Place::drawn(map, area, 0);
  let (_, ring) = Home::at(&first).ring(map, area, &first);
  let mut twice = 0_i128;
  for (index, &[ax, ay]) in ring.iter().enumerate() {
    let [bx, by] = ring[(index + 1) % ring.len()];
    twice += i128::from(ax) * i128::from(by) - i128::from(bx) * i128::from(ay);
  }
  Some((twice as f64 / 2e12).abs())
}

/// Length of a line in micrometers. `None` if it has no positions.
pub fn length_um(map: &Map, line: Thing) -> Option<f64> {
  let drawn = map.ecef(line);
  // Edges are chords, so their lengths add up in space without a plane.
  let meters: f64 = drawn.windows(2).map(|edge| chord_m(edge[0], edge[1])).sum();
  (!drawn.is_empty()).then_some(meters * 1e6)
}

/// The nearest place of a line or of the border of an area, seen from above. Of
/// equally near ones, the first. `None` if it has no positions, or lies too far
/// away for a plane.
pub fn nearest(map: &Map, home: &Home, line: Thing, from: &Place) -> Option<Place> {
  let drawn = map.ecef(line);
  if drawn
    .first()
    .is_none_or(|&first| chord_m(first, from.ecef) > MAX_EXTENT_M)
  {
    return None;
  }
  let frame = home.plane_from(from);
  let (here, mut points) = (frame.project(from.ecef), frame.project_all(drawn));
  if map.is_area(line) {
    points.extend(points.first().copied());
  }
  let near = |index: usize| (index, nearest_on_segment(here, &points[index..index + 2]));
  let best = (0..points.len() - 1).map(near).min_by(|a, b| a.1.0.total_cmp(&b.1.0));
  Some(match best {
    Some((index, (_, along, whole))) => Place::between(map, line, index, along, whole),
    None => Place::drawn(map, line, 0),
  })
}

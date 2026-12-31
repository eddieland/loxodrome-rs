//! Recover endpoints only for an observed call. The value still comes from
//! the rule, before either endpoint was put on the map grid.
use crate::frame::{LocalFrame, plane_distance_um};
use crate::geometry::crossings;
use crate::grid::GridPosition;
use crate::map::{Map, Thing};
use crate::measure::{Home, Place, in_ring, nearest_edge};
use crate::session::Session;

pub(super) fn segment(
  s: &Session,
  first: i32,
  target: i32,
  whole: bool,
  value: f64,
) -> Option<(GridPosition, GridPosition, f64)> {
  let map = s.map()?;
  let home = s.call.home?;
  let other = target as Thing;
  let from = if whole {
    Place::drawn(map, first as Thing, 0).ok()?
  } else {
    s.peek_place(first)?
  };
  let frame = home.plane_from(&from);
  if value == 0. {
    let at = if whole {
      contact(map, &home, frame, from, other)?
    } else {
      from
    };
    return Some((at.position, at.position, 0.));
  }

  // For disjoint drawings at least one closest point is a vertex. Try
  // both directions, keeping the endpoints in the order of the call.
  let mut best = None;
  let mut try_from = |at: Place, line, reverse| {
    let foot = nearest_edge(map, frame, line, at.ecef, f64::INFINITY)?;
    if best.as_ref().is_none_or(|(d, _, _)| foot.distance_um < *d) {
      let to = foot.place(map, line);
      let (a, b) = if reverse { (to, at) } else { (at, to) };
      best = Some((foot.distance_um, a, b));
    }
    Some(())
  };
  if !whole || map.ecef(from.thing).len() == 1 {
    try_from(from, other, false)?;
  } else {
    for i in 0..map.ecef(other).len() {
      try_from(Place::drawn(map, other, i).ok()?, from.thing, true)?;
    }
    if map.ecef(other).len() > 1 {
      for i in 0..map.ecef(from.thing).len() {
        try_from(Place::drawn(map, from.thing, i).ok()?, other, false)?;
      }
    }
  }
  let (_, a, b) = best?;
  let drawn = plane_distance_um(frame.project(a.ecef), frame.project(b.ecef));
  Some((a.position, b.position, drawn))
}

fn contact(map: &Map, home: &Home, frame: LocalFrame, from: Place, other: Thing) -> Option<Place> {
  let inside = |area, p: Place| map.is_area(area) && in_ring(&frame.project_all(map.ecef(area)), frame.project(p.ecef));
  if from.thing == other || map.ecef(from.thing).len() == 1 || inside(other, from) {
    return Some(from);
  }
  let second = Place::drawn(map, other, 0).ok()?;
  if map.ecef(other).len() == 1 || inside(from.thing, second) {
    return Some(second);
  }
  crossings(map, home, from.thing, other).ok()?.first().copied()
}

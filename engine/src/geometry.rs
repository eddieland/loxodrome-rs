#![doc = "What `engine.toml` declares: measured on lines, areas and places.\n"]
//! [`Known`] says what is missing, because a rule shows that as its reason.

use crate::frame::{PlanePoint, chord_m};
use crate::map::{Map, Thing};
use crate::measure::{Home, Place, nearest, nearest_edge};
use crate::meet::{At, meet, meet_itself_within, side};
use crate::nearby::{candidate, to_thing_um};
use crate::space::Space;

/// A thing that has no extent, or lies too far away for a plane.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct TooShort(
  /// The drawing that prevented the measurement.
  pub Thing,
);

/// An unavailable measurement carries the offending thing. For
/// `Known<Option<T>>`, `Ok(None)` means the absence itself is known.
pub type Known<T> = Result<T, TooShort>;

/// Parts of the way between two positions.
const PARTS: i128 = 1 << 40;

#[doc = "Lengths of the edges of a line in meters. They are chords, as in\n[`length_um`](crate::measure::length_um)."]
fn lengths_m(map: &Map, line: Thing) -> impl Iterator<Item = f64> {
  map.ecef(line).windows(2).map(|edge| chord_m(edge[0], edge[1]))
}

/// Neumaier's sum. Its error does not grow with the number of edges.
fn exact_m(lengths: impl Iterator<Item = f64>) -> f64 {
  let (sum, lost) = lengths.fold((0.0_f64, 0.0), |(sum, lost), one| {
    let next = sum + one;
    (next, lost + (sum.max(one) - next + sum.min(one)))
  });
  sum + lost
}

#[doc = include_str!("docs/geometry-place_along.md")]
pub fn place_along(map: &Map, line: Thing, after_um: f64) -> Known<Option<Place>> {
  let last = map.ecef(line).len().checked_sub(1).ok_or(TooShort(line))?;
  if after_um < -Space::ROUNDING_UM {
    return Ok(None);
  }
  // Sum the same prefixes as length_before and length_um. Subtracting
  // the edges from the total can miss even the last drawn position.
  let mut before_m = 0.0;
  let mut snapped = None;
  for (index, length) in lengths_m(map, line).enumerate() {
    let left_um = after_um - before_m * 1e6;
    if left_um == 0.0 {
      return Ok(Some(Place::vertex(map, line, index)));
    }
    if left_um.abs() <= Space::ROUNDING_UM {
      snapped.get_or_insert(index);
    }
    before_m += length;
    if before_m * 1e6 - after_um > Space::ROUNDING_UM {
      if let Some(index) = snapped {
        return Ok(Some(Place::vertex(map, line, index)));
      }
      let along = (left_um / (length * 1e6) * PARTS as f64).round() as i128;
      return Ok(Some(Place::between(map, line, index, along, PARTS)));
    }
  }
  let left_um = after_um - before_m * 1e6;
  if left_um == 0.0 {
    return Ok(Some(Place::vertex(map, line, last)));
  }
  // The plain sum of many edges can end before the line does. Keep it, since
  // length_um gives the same, and take the rest of the line for its end.
  let is_beyond = |end_m: f64| after_um - end_m * 1e6 > Space::ROUNDING_UM;
  let is_end = || !is_beyond(before_m) || !is_beyond(exact_m(lengths_m(map, line)));
  let index = snapped.or_else(|| is_end().then_some(last));
  Ok(index.map(|index| Place::vertex(map, line, index)))
}

/// The place itself if it lies on the line, or the nearest one of the line.
fn on_line(map: &Map, home: &Home, line: Thing, place: &Place) -> Known<Place> {
  if place.thing == line {
    return Ok(*place);
  }
  nearest(map, home, line, place).ok_or(TooShort(line))
}

#[doc = include_str!("docs/geometry-length_before.md")]
pub fn length_before(map: &Map, home: &Home, line: Thing, place: &Place) -> Known<f64> {
  let place = on_line(map, home, line, place)?;
  let before: f64 = lengths_m(map, line).take(place.index).sum();
  let own = lengths_m(map, line).nth(place.index).unwrap_or(0.0) * place.part;
  Ok((before + own) * 1e6)
}

/// Clockwise from north, from 0 up to 360. `None` if there is no way.
fn degrees([from, to]: [PlanePoint; 2]) -> Option<f64> {
  let [east, north] = [to[0] - from[0], to[1] - from[1]];
  let degrees = libm::atan2(east as f64, north as f64).to_degrees();
  let degrees = if degrees < 0.0 { degrees + 360.0 } else { degrees };
  ([east, north] != [0, 0]).then_some(if degrees < 360.0 { degrees } else { 0.0 })
}

#[doc = include_str!("docs/geometry-direction_deg.md")]
pub fn direction_deg(place: &Place, towards: &Place) -> Known<Option<f64>> {
  if place.space.is_beyond(place.ecef, towards.ecef, Space::MAX_EXTENT_M) {
    return Err(TooShort(towards.thing));
  }
  let north = place.space.plane(place.position);
  Ok(degrees([place, towards].map(|one| north.project(one.ecef))))
}

// Only the first copy of a vertex looks ahead. Over a complete walk each
// repeated position is visited at most twice. Never infer a repeat from a
// missing bearing: different nanodegrees can project to the same micrometre.
pub(crate) fn vertex_turn_deg(map: &Map, line: Thing, at: &Place) -> Known<Option<f64>> {
  let short = TooShort(map.owner(at).unwrap_or(line));
  let i = at.index;
  let count = map.ecef(line).len();
  if at.thing != line || at.part != 0.0 || i >= count {
    return Err(short);
  }
  if i > 0 && map.vertex(line, i - 1) == at.position {
    return Ok(None);
  }
  let Some(next) = (i + 1..count).find(|&j| map.vertex(line, j) != at.position) else {
    return if i == 0 { Err(short) } else { Ok(None) };
  };
  let frame = at.space.plane(at.position);
  let origin = frame.project(at.ecef);
  let bearing = |j: usize| {
    let other = map.ecef(line)[j];
    if at.space.is_beyond(at.ecef, other, Space::MAX_EXTENT_M) {
      return Err(short);
    }
    degrees([origin, frame.project(other)]).ok_or(short)
  };
  // Check the first leg even on a line with no interior vertex.
  let forward = bearing(next)?;
  if i == 0 {
    return Ok(None);
  }
  // Both rays use north at the vertex. Shift their difference by half
  // a turn so even an oblique exact reversal gives precisely +180.
  let back = bearing(i - 1)?;
  Ok(Some(turn_deg(180., turn_deg(back, forward))))
}

#[doc = include_str!("docs/geometry-line_direction_deg.md")]
pub fn line_direction_deg(map: &Map, home: &Home, line: Thing, place: &Place) -> Known<f64> {
  let place = on_line(map, home, line, place)?;
  let points = place.space.plane(place.position).project_all(map.ecef(line));
  let mut before = points[..=place.index].windows(2).rev();
  let mut after = points[place.index..].windows(2);
  // Two positions can lie on each other.
  let direction = after.find_map(|two| degrees([two[0], two[1]]));
  direction
    .or_else(|| before.find_map(|two| degrees([two[0], two[1]])))
    .ok_or(TooShort(line))
}

/// Signed change in degrees in (−180, 180] for finite bearings.
/// Right is positive. Either half turn gives +180°. Equal bearings give zero.
pub fn turn_deg(before: f64, after: f64) -> f64 {
  let turn = (after - before).rem_euclid(360.0);
  if turn > 180.0 { turn - 360.0 } else { turn }
}

#[doc = include_str!("docs/geometry-left_of.md")]
pub fn left_of(home: &Home, begin: &Place, end: &Place, place: &Place) -> Known<Option<f64>> {
  if begin.position == end.position {
    return Ok(None);
  }
  for one in [end, place] {
    if begin.space.is_beyond(begin.ecef, one.ecef, Space::MAX_EXTENT_M) {
      return Err(TooShort(one.thing));
    }
  }
  let frame = home.plane_from(begin);
  let [from, to, at] = [begin, end, place].map(|one| frame.project(one.ecef));
  let way = [to[0] - from[0], to[1] - from[1]].map(|along| along as f64);
  let length = (way[0] * way[0] + way[1] * way[1]).sqrt();
  Ok((length > 0.0).then(|| side(from, to, at) as f64 / length))
}

enum Distance {
  FromPlace,
  ToBorder,
  BetweenThings,
}

/// As in near, rule out the far side of the Earth before projecting. First
/// vertices can be more than 20 km apart even when two long lines touch.
fn distance(map: &Map, home: &Home, from: &Place, other: Thing, what: Distance) -> Known<f64> {
  let whole = matches!(what, Distance::BetweenThings);
  let positions = if whole {
    map.ecef(from.thing)
  } else {
    std::slice::from_ref(&from.ecef)
  };
  let target = map.ecef(other);
  let first = *target.first().ok_or(TooShort(other))?;
  if from.thing == other {
    // Even an interpolated place a fraction of a grid step off its line belongs
    // to it.
    return Ok(0.);
  }
  let far = map.space().is_beyond(from.ecef, first, Space::MAX_EXTENT_M);
  if far && !candidate(positions, target, Space::MAX_EXTENT_M) {
    return Err(TooShort(other));
  }
  let frame = home.plane_from(from);
  // Keep the same half-micrometer allowance as a search at maximum reach.
  let limit = if far {
    Space::MAX_EXTENT_M * 1e6 + 0.5
  } else {
    f64::INFINITY
  };
  if matches!(what, Distance::ToBorder) {
    return nearest_edge(map, frame, other, frame.project(from.ecef))
      .map(|foot| foot.distance_um)
      .filter(|&d| d <= limit)
      .ok_or(TooShort(other));
  }
  let own = (frame.project_all(positions), whole && map.is_area(from.thing));
  to_thing_um(map, &frame, &own, other, limit).ok_or(TooShort(other))
}

#[doc = include_str!("docs/geometry-distance_to_thing.md")]
pub fn distance_to_thing(map: &Map, home: &Home, thing: Thing, place: &Place) -> Known<f64> {
  distance(map, home, place, thing, Distance::FromPlace)
}

/// Minimum distance in micrometers to the outline, including its closing edge.
#[doc = "Inside is generally positive. A place on the area itself gives zero.\n\n# Errors"]
/// No edge or no usable local comparison. See [`thing_distance`].
pub fn border_distance(map: &Map, home: &Home, area: Thing, place: &Place) -> Known<f64> {
  distance(map, home, place, area, Distance::ToBorder)
}

#[doc = include_str!("docs/geometry-thing_distance.md")]
pub fn thing_distance(map: &Map, home: &Home, one: Thing, other: Thing) -> Known<f64> {
  if map.ecef(one).is_empty() {
    return Err(TooShort(one));
  }
  distance(map, home, &Place::vertex(map, one, 0), other, Distance::BetweenThings)
}

#[doc = include_str!("docs/geometry-border_nearest.md")]
pub fn border_nearest(map: &Map, home: &Home, area: Thing, place: &Place) -> Known<Place> {
  nearest(map, home, area, place).ok_or(TooShort(area))
}

#[doc = include_str!("docs/geometry-crossings.md")]
pub fn crossings(map: &Map, home: &Home, one: Thing, other: Thing) -> Known<Vec<Place>> {
  let first = map.ecef(one).first().ok_or(TooShort(one))?;
  let second = map.ecef(other).first().ok_or(TooShort(other))?;
  // Neither reaches farther than this from its first position.
  if map.space().is_beyond(*first, *second, 2.0 * Space::MAX_EXTENT_M) {
    return Ok(Vec::new());
  }
  let frame = home.plane_from(&Place::vertex(map, one, 0));
  let [on_one, on_other] = [one, other].map(|thing| (frame.project_all(map.ecef(thing)), map.is_area(thing)));
  let mut found = meet((&on_one.0, on_one.1), (&on_other.0, on_other.1));
  for at in &mut found {
    *at = first_of(&on_one, *at);
  }
  // Two different stations (and heights) can round to the same pin.
  // Compare fractions before rounding. Cross multiplication can overflow
  // i128 on long edges, so use Ratio's continued-fraction comparison.
  let station = |&(index, n, d): &At| (index, num_rational::Ratio::new_raw(n, d));
  found.sort_by_key(station);
  found.dedup_by(|a, b| station(a) == station(b));
  // Label coincident pins in exact walking order before returning them.
  // A rule can emit in any order, or call crossings again.
  let mut seen = std::collections::BTreeMap::new();
  Ok(
    found
      .into_iter()
      .map(|(i, n, d)| {
        let mut place = Place::between(map, one, i, n, d);
        if n != 0 {
          let next = seen.entry((i, place.position)).or_insert(0);
          place.occurrence = *next;
          *next += 1;
        }
        place
      })
      .collect(),
  )
}

/// Positions in a row can lie on each other, and the last one of a border on
/// the first. They are one place: the first of them.
fn first_of((points, is_closed): &(Vec<PlanePoint>, bool), (index, along, whole): At) -> At {
  let mut index = match along {
    0 => index,
    _ if along == whole => (index + 1) % points.len(),
    _ => return (index, along, whole),
  };
  while index > 0 && points[index] == points[index - 1] {
    index -= 1;
  }
  let is_first = *is_closed && points[index..].iter().all(|one| *one == points[0]);
  (if is_first { 0 } else { index }, 0, 1)
}

/// Return self contacts in walking order, keeping the first occurrence
/// at each rounded grid position. An ordinary bend is no crossing. See
/// [`crate::meet::meet_itself`] for reversals. Worst case quadratic in edges.
///
/// # Errors
/// If there are no positions.
pub fn own_crossings(map: &Map, home: &Home, thing: Thing) -> Known<Vec<Place>> {
  if map.ecef(thing).is_empty() {
    return Err(TooShort(thing));
  }
  let points = home
    .plane_from(&Place::vertex(map, thing, 0))
    .project_all(map.ecef(thing));
  let mut there = std::collections::BTreeSet::new();
  let mut places = in_order(
    map,
    thing,
    meet_itself_within(&points, map.is_area(thing), map.space().retrace_um()),
  );
  places.retain(|place| there.insert(place.position));
  Ok(places)
}

fn in_order(map: &Map, thing: Thing, found: Vec<At>) -> Vec<Place> {
  // Two different fractions can be the same float, so compare them exactly
  // as in crossings. The end of an edge is the start of the next one.
  let mut places: Vec<_> = found
    .into_iter()
    .map(|(index, along, whole)| {
      let station = num_rational::Ratio::new_raw(along % whole, whole);
      (Place::between(map, thing, index, along, whole), station)
    })
    .collect();
  places.sort_by(|(one, a), (other, b)| one.index.cmp(&other.index).then_with(|| a.cmp(b)));
  places.into_iter().map(|(place, _)| place).collect()
}

//! The words of `engine.toml`. In `contract.md` stands what a number means, as
//! for a measurement that a schema adds: if nobody can know, the reason waits
//! for [`why`](super::why).

use super::{Session, handle, number, with};
use crate::frame::{Ecef, LocalFrame, chord_m};
use crate::geometry::{self, Known};
use crate::grid::MAX_EXTENT_M;
use crate::judge::{A_THING, BEYOND_REACH, TOO_SHORT};
use crate::made;
use crate::map::{Map, Thing};
use crate::measure::{Home, Place};
use crate::nearby::{Shape, apart_um, is_within, shape, to_thing_um};

/// There is none, and that is known.
const NONE: i32 = -2;

/// A place on a thing lies on the grid of the map, so it can be so far beside
/// the thing, and another one that touches it there too.
const GRID_UM: f64 = 200.0;

struct Neighbours {
  found: Vec<(f64, Thing)>,
  missing: Option<(f64, Thing)>,
}

impl Session {
  /// What is known, or nothing and a reason.
  pub(super) fn known<T>(&mut self, answer: Known<T>) -> Option<T> {
    self.why = None;
    answer.map_err(|short| self.not_known(TOO_SHORT, short.0)).ok()
  }

  /// Say why nobody can know what was asked, by a thing.
  pub(super) fn not_known(&mut self, reason: i32, thing: Thing) {
    self.why = Some(self.reasons.put(super::Unknown {
      reason,
      about: A_THING,
      subject: thing as i32,
      property: 0,
    }));
  }

  /// Whether all of a shape is so near to what is judged, or to the first end
  /// of a link: then whatever lies around it is there too, on a part of a map.
  /// What has no place itself says yes, since a rule looks from each thing that
  /// it leads to.
  fn is_by_judged(&self, map: &Map, frame: &LocalFrame, (place, shape_of): (&Place, &Shape), most: f64) -> bool {
    let Some(&judged) = self.call.named.first() else {
      return true;
    };
    let own = map.ecef(judged);
    if own.is_empty() {
      return true;
    }
    // From the other side of the Earth a plane shows it as if it were here.
    let is_here = |at: &Ecef| own.iter().any(|own| chord_m(*at, *own) <= MAX_EXTENT_M);
    let drawn = if shape_of.0.len() > 1 {
      map.ecef(place.thing)
    } else {
      &[]
    };
    judged == place.thing
      || is_here(&place.ecef) && drawn.iter().all(is_here) && is_within(shape_of, &shape(map, frame, judged), most)
  }

  /// Measure something on a thing at a place.
  fn at<T>(&mut self, thing: i32, place: i32, what: fn(&Map, &Home, Thing, &Place) -> Known<T>) -> Option<T> {
    let (thing, place) = (self.touch(thing)?, self.place(place)?);
    let home = self.home(&place);
    let answer = what(self.map()?, &home, thing, &place);
    self.known(answer)
  }

  fn hold_all(&mut self, places: Vec<Place>) -> i32 {
    let numbers = places.into_iter().map(|one| f64::from(self.places.put(one))).collect();
    self.lists.put(numbers)
  }

  /// The plane for what is measured on things alone.
  fn home_of(&mut self, thing: Thing) -> Option<Home> {
    let map = self.map()?;
    let first = (!map.ecef(thing).is_empty()).then(|| Place::drawn(map, thing, 0));
    let first = self.known(first.ok_or(geometry::TooShort(thing)))?;
    Some(self.home(&first))
  }
}

/// `None` as a number that is none.
fn or_none(answer: Option<Option<f64>>) -> f64 {
  number(answer.map(|one| one.unwrap_or(f64::INFINITY)))
}

pub fn place_along(line: i32, after: f64) -> i32 {
  handle(with(|session| {
    let line = session.touch(line).filter(|_| after.is_finite())?;
    let answer = geometry::place_along(session.map()?, line, after);
    let place = session.known(answer)?;
    Some(place.map_or(NONE, |place| session.places.put(place)))
  }))
}

/// In micrometers.
pub fn length_before(line: i32, place: i32) -> f64 {
  number(with(|session| session.at(line, place, geometry::length_before)))
}

pub fn direction_deg(place: i32, towards: i32) -> f64 {
  or_none(with(|session| {
    let answer = geometry::direction_deg(&session.place(place)?, &session.place(towards)?);
    session.known(answer)
  }))
}

pub fn line_direction_deg(line: i32, place: i32) -> f64 {
  number(with(|session| session.at(line, place, geometry::line_direction_deg)))
}

pub fn turn_deg(before: f64, after: f64) -> f64 {
  geometry::turn_deg(before, after)
}

/// In micrometers.
pub fn left_of(begin: i32, end: i32, place: i32) -> f64 {
  or_none(with(|session| {
    let (begin, end) = (session.place(begin)?, session.place(end)?);
    let (place, home) = (session.place(place)?, session.home(&begin));
    session.known(geometry::left_of(&home, &begin, &end, &place))
  }))
}

/// In micrometers, without making a place on the map grid.
pub fn distance_to_thing(place: i32, thing: i32) -> f64 {
  number(with(|s| s.at(thing, place, geometry::distance_to_thing)))
}

/// Distance to the outline, also from inside an area.
pub fn border_distance(area: i32, spot: i32) -> f64 {
  number(with(|s| s.at(area, spot, geometry::border_distance)))
}

/// As for a search around the first thing. Both drawings count as reads.
pub fn thing_distance(one: i32, other: i32) -> f64 {
  number(with(|s| {
    let (one, other) = (s.touch(one)?, s.touch(other)?);
    let home = s.home_of(one)?;
    let answer = geometry::thing_distance(s.map()?, &home, one, other);
    s.known(answer)
  }))
}

pub fn border_nearest(area: i32, place: i32) -> i32 {
  handle(with(|session| {
    let near = session.at(area, place, geometry::border_nearest)?;
    Some(session.places.put(near))
  }))
}

/// The number of a list with those of the places.
pub fn crossings(one: i32, other: i32) -> i32 {
  handle(with(|session| {
    let (one, other) = (session.touch(one)?, session.touch(other)?);
    let home = session.home_of(one)?;
    let answer = geometry::crossings(session.map()?, &home, one, other);
    let places = session.known(answer)?;
    Some(session.hold_all(places))
  }))
}

pub fn own_crossings(one: i32) -> i32 {
  handle(with(|session| {
    let one = session.touch(one)?;
    let home = session.home_of(one)?;
    let answer = geometry::own_crossings(session.map()?, &home, one);
    let places = session.known(answer)?;
    Some(session.hold_all(places))
  }))
}

impl Session {
  /// The things of some kinds that are so near to a shape, the nearest first,
  /// and the lower id first if they are as near. -1 if the rule may not look so
  /// far. If it could from what is judged, and only not from here, the reason
  /// is `beyond_reach`: that can be the map's doing, by a link that leads far
  /// away.
  fn near(
    &mut self,
    from: &Place,
    all: impl FnOnce(&Map, &Home) -> (Shape, i32),
    kinds: i32,
    within: f64,
  ) -> Option<i32> {
    let kinds = self.full_list(kinds)?.clone();
    let Neighbours { found, missing } = self.neighbours(from, all, &kinds, within)?;
    let list = self.lists.put(found.into_iter().map(|one| one.1.into()).collect());
    if let Some((_, thing)) = missing {
      self.prefixes.push((list, thing));
    }
    Some(list)
  }

  fn neighbours(
    &mut self,
    from: &Place,
    all: impl FnOnce(&Map, &Home) -> (Shape, i32),
    kinds: &[f64],
    within: f64,
  ) -> Option<Neighbours> {
    // A `reach` is whole micrometers, so a third of a meter is not above
    // itself.
    let distance = within / 1000.;
    let Some(reach) = self.call.reach else {
      self.call.near_error = Some(format!(
        "near asks for {distance} mm but the rule declares no reach. Declare reach for the farthest search"
      ));
      return None;
    };
    let left = reach + 0.5 - within;
    if !within.is_finite() || left < 0. {
      self.call.near_error = Some(format!(
        "near asks for {distance} mm but reach is {} mm. Increase reach or shorten the search",
        reach / 1000.
      ));
      return None;
    }
    // Parts of such a line lie where the map has nothing. After an edit there,
    // nobody could tell that this has to be judged again.
    if from.thing >= made::FIRST && from.thing != Thing::MAX {
      self.call.near_error = Some(format!(
        "near asks for {distance} mm around a line that is not on the map. Use a place on the map from this judgement (reach {} mm)",
        reach / 1000.
      ));
      return None;
    }
    let home = self.home(from);
    let map = self.map()?;
    if within < 0.0 {
      return Some(Neighbours {
        found: Vec::new(),
        missing: None,
      });
    }
    let (own, but) = all(map, &home);
    let frame = home.plane_from(from);
    // Whoever judges a part of a map brings what lies within reach of what is
    // judged, and no more.
    if !self.is_by_judged(map, &frame, (from, &own), left + GRID_UM) {
      self.not_known(BEYOND_REACH, from.thing);
      return None;
    }
    let requested = kinds.iter().map(|&k| k as u8);
    if let Some(name) = requested.clone().find_map(|k| map.missing_table(k)) {
      self.block_read("missing_table", name.to_owned());
      self.not_known(crate::judge::MISSING_THING_CODE, from.thing);
      return None;
    }
    if let Some(window) = &map.window
      && let Some(kind) = window.outside(requested, from.ecef, &frame, &own, within)
    {
      self.block_read("outside_coverage", map.schema.table(kind).to_owned());
      self.not_known(crate::judge::MISSING_THING_CODE, from.thing);
      return None;
    }
    let positions = Thing::try_from(but).map_or(vec![from.ecef], |but| map.ecef(but).to_vec());
    // A usable outline can rule out a distant omission. An unlocated
    // member of a requested kind can change even an empty answer.
    let uncertain = map
      .omitted
      .iter()
      .filter(|o| kinds.contains(&o.kind.into()))
      .filter_map(|o| {
        let distance = if o.plan.is_empty() {
          // Even the first item could be wrong, including a tie at zero.
          f64::NEG_INFINITY
        } else {
          let other: Vec<_> = o.plan.iter().map(|&[lon, lat]| crate::frame::ecef(lat, lon)).collect();
          if !crate::nearby::candidate(&positions, &other, within / 1e6) {
            return None;
          }
          apart_um(&own, &(frame.project_all(&other), map.area_kind(o.kind)), within)?
        };
        Some((distance, map.ids.find(&o.id)?))
      });
    let order = |one: &(f64, Thing), other: &(f64, Thing)| {
      one
        .0
        .total_cmp(&other.0)
        .then_with(|| map.id(one.1).cmp(map.id(other.1)))
    };
    let first_missing = uncertain.min_by(order);
    let is_wanted = |thing: Thing| kinds.contains(&map.kind(thing).into());
    // Between two positions a place lies on the grid of the map, which can be
    // beside the thing that it is on.
    let on = (but == super::NOTHING && is_wanted(from.thing)).then_some(from.thing);
    let mut found: Vec<(f64, Thing)> = on.map(|thing| (0.0, thing)).into_iter().collect();
    for thing in map.tree().around(&positions, within / 1e6) {
      if thing as i32 != but
        && on != Some(thing)
        && is_wanted(thing)
        && let Some(apart) = to_thing_um(map, &frame, &own, thing, within)
      {
        found.push((apart, thing));
      }
    }
    found.sort_by(order);
    // A caller may stop at any earlier neighbour. Reading the size or
    // stepping off this prefix asks about an item we cannot supply.
    if let Some(missing) = first_missing {
      found.truncate(found.partition_point(|item| order(item, &missing).is_lt()));
      if found.is_empty() {
        self.block("missing_thing", missing.1);
        self.not_known(crate::judge::MISSING_THING_CODE, missing.1);
        return None;
      }
    }
    self.call.touched.extend(found.iter().map(|one| one.1));
    Some(Neighbours {
      found,
      missing: first_missing,
    })
  }
}

/// A minimum distance from a point to lines whose forward list excludes it.
/// Keep the written minimum and the reason it could change together. The
/// judge applies the actual limit, including on a later profile replay.
pub fn nearest_unlinked(thing: i32, within: f64, property: i32) -> i32 {
  handle(with(|s| {
    let point = s.touch(thing)?;
    let map = s.map()?;
    let p = map.schema.properties.get(property as usize)?;
    let Some(unit) = s.call.minimum_unit else {
      s.call.wrong_look = Some(super::BadAnswer::Invalid(
        "nearest_unlinked needs a minimum length limit",
      ));
      return None;
    };
    let sources = map.schema.below(&p.of).ok()?;
    if p.link != "several"
      || sources
        .iter()
        .any(|&k| !map.schema.of(k).any(|c| c.geometry() && c.holds.starts_with("line")))
      || p.reverse_of.is_some()
      || !p.to.contains(&map.kind(point))
      || map.ecef(point).len() != 1
      || s.call.bound.is_some()
    {
      s.call.wrong_look = Some(super::BadAnswer::Invalid(
        "nearest_unlinked needs a point, a forward list and a minimum length limit",
      ));
      return None;
    }
    let count = |distance: f64| crate::rows::whole(distance / unit);
    let minimum = p.at_least as usize;
    let kinds: Vec<f64> = sources.into_iter().map(f64::from).collect();
    let from = Place::drawn(map, point, 0);
    let own = |map: &Map, home: &Home| (shape(map, &home.plane_from(&from), point), thing);
    let Neighbours { found, missing } = s.neighbours(&from, own, &kinds, within)?;
    let map = s.map()?;

    // The first possible winner assumes every unknown list excludes the
    // point. The first certain winner assumes every unknown includes it.
    let mut unknown = Vec::new();
    let mut certain = None;
    for &(distance, row) in &found {
      match map
        .recorded_links(row, property as usize)
        .filter(|ids| ids.len() >= minimum)
      {
        Some(ids) if ids.contains(&point) => continue,
        Some(_) => {
          certain = Some((distance, row));
          break;
        }
        None => unknown.push((distance, row)),
      }
    }
    // A rejected row inside the required prefix still blocks the search.
    if let Some((distance, row)) = missing
      && certain.is_none_or(|(best, _)| count(distance) <= count(best))
    {
      s.block("missing_thing", row);
      s.not_known(crate::judge::MISSING_THING_CODE, row);
      return None;
    }
    if let Some(&(low, first)) = unknown.first()
      && certain.is_none_or(|(best, _)| count(low) < count(best))
    {
      if let Some((best, _)) = certain {
        unknown.retain(|&(distance, _)| count(distance) < count(best));
      }
      s.call.bound = Some(super::Bound {
        direction: 1,
        at_horizon: false,
        gap: ("missing_link".into(), map.id(first).to_owned()),
        candidates: unknown,
      });
      let at = s.places.put(from);
      return Some(s.lists.put(vec![low, f64::from(at)]));
    }
    let Some((best, winner)) = certain else {
      return Some(s.lists.put(Vec::new()));
    };
    // Membership cannot move the pin. Count all rows in this written
    // distance, even ones currently known to be linked.
    let tied = found.iter().any(|&(d, row)| row != winner && count(d) == count(best));
    let pin = if tied {
      from
    } else {
      let home = s.home(&from);
      let pin = crate::measure::nearest(s.map()?, &home, winner, &from).unwrap_or(from);
      if s.call.names.insert(winner) {
        s.call.named.push(winner);
      }
      pin
    };
    let at = s.places.put(pin);
    Some(s.lists.put(vec![best, f64::from(at)]))
  }))
}

/// The number of a list with things that are so near to a place, in
/// micrometers, seen from above. `kinds` is a list with numbers of kinds.
pub fn near_place(place: i32, kinds: i32, within: f64) -> i32 {
  handle(with(|session| {
    let Some(place) = session.place(place) else {
      let reach = session
        .call
        .reach
        .map_or_else(|| "no reach declared".to_owned(), |v| format!("reach {} mm", v / 1000.));
      session.call.near_error = Some(format!(
        "near asks for {} mm from a place outside this judgement ({reach}). Get the place again in this call",
        within / 1000.
      ));
      return None;
    };
    let own = |_: &Map, home: &Home| {
      (
        (vec![home.plane_from(&place).project(place.ecef)], false),
        super::NOTHING,
      )
    };
    session.near(&place, own, kinds, within)
  }))
}

/// The same around a thing, without the thing itself.
pub fn near_thing(thing: i32, kinds: i32, within: f64) -> i32 {
  handle(with(|session| {
    let thing = session.touch(thing)?;
    let map = session.map()?;
    let first = (!map.ecef(thing).is_empty()).then(|| Place::drawn(map, thing, 0));
    let first = session.known(first.ok_or(geometry::TooShort(thing)))?;
    let own = |map: &Map, home: &Home| (shape(map, &home.plane_from(&first), thing), thing as i32);
    session.near(&first, own, kinds, within)
  }))
}

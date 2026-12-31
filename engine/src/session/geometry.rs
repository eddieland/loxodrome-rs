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

enum Search {
  All,
  IfCovered,
  Drawn,
  Pair,
}

// A tangent plane rounds each coordinate to a micrometre. Either end
// can see the shorter distance. Take the minimum before applying the
// radius, just as for the nearest edges in one plane.
fn shorter(a: Option<f64>, b: Option<f64>) -> Option<f64> {
  match (a, b) {
    (Some(x), Some(y)) => Some(x.min(y)),
    _ => a.or(b),
  }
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
    if judged == place.thing {
      return true;
    }
    if !is_here(&place.ecef) || !drawn.iter().all(is_here) {
      return false;
    }
    let mut target = shape(map, frame, judged);
    if is_within(shape_of, &target, most) {
      return true;
    }
    // A crossing can move off the judged line when pinned. An arbitrary
    // spot on a linked line does not earn the same extra reach. Check
    // that its station *before* pinning was within the original budget.
    if place.part == 0. || most < 0.002 || !is_within(shape_of, &target, most + GRID_UM) {
      return false;
    }
    let line = map.ecef(place.thing);
    let a = frame.project(line[place.index]);
    let b = frame.project(line[(place.index + 1) % line.len()]);
    // Reuse the point containment test in nanometres. On a 40 km
    // edge, rounding the fraction and product costs <0.02 nm per
    // coordinate. Reserve 2 nm for that and both integer roundings.
    let station = [0, 1].map(|i| a[i] * 1000 + ((b[i] - a[i]) as f64 * place.part * 1000.).round() as i64);
    for point in &mut target.0 {
      *point = point.map(|v| v * 1000);
    }
    is_within(&(vec![station], false), &target, most * 1000. - 2.)
  }

  /// Measure something on a thing at a place.
  fn at<T>(&mut self, thing: i32, place: i32, what: fn(&Map, &Home, Thing, &Place) -> Known<T>) -> Option<T> {
    let (thing, place) = (self.drawn(thing)?, self.place(place)?);
    let home = self.home(&place);
    let answer = what(self.map()?, &home, thing, &place);
    self.known(answer)
  }

  fn hold_all(&mut self, places: Vec<Place>) -> i32 {
    let numbers = places
      .into_iter()
      .map(|one| f64::from(self.places.put(Ok(one))))
      .collect();
    self.lists.put(numbers)
  }

  /// The plane for what is measured on things alone.
  fn home_of(&mut self, thing: Thing) -> Option<Home> {
    let map = self.map()?;
    let first = (!map.ecef(thing).is_empty()).then(|| Place::vertex(map, thing, 0));
    let first = self.known(first.ok_or(geometry::TooShort(thing)))?;
    Some(self.home(&first))
  }
}

/// `None` as a number that is none.
fn or_none(answer: Option<Option<f64>>) -> f64 {
  number(answer.map(|one| one.unwrap_or(f64::INFINITY)))
}

/// Follow plan chords by a finite count in micrometres. −2 means
/// outside the path, −1 unavailable. See [`crate::geometry::place_along`]
/// for the 1 µm snap to drawn vertices.
pub fn place_along(line: i32, after: f64) -> i32 {
  handle(with(|session| {
    let line = session.drawn(line).filter(|_| after.is_finite())?;
    let answer = geometry::place_along(session.map()?, line, after);
    let place = session.known(answer)?;
    Some(place.map_or(NONE, |place| session.places.put(Ok(place))))
  }))
}

/// Horizontal micrometres to the place or its nearest point on the
/// line. NaN if the measurement is unavailable.
pub fn length_before(line: i32, place: i32) -> f64 {
  number(with(|session| session.at(line, place, geometry::length_before)))
}

/// Clockwise degrees in [0, 360) from north at the first place.
/// Positive infinity for equal projections. NaN for invalid places or
/// a chord over 20 km.
pub fn direction_deg(place: i32, towards: i32) -> f64 {
  or_none(with(|session| {
    let answer = geometry::direction_deg(&session.place(place)?, &session.place(towards)?);
    session.known(answer)
  }))
}

/// Signed turn at a drawn vertex of this line. Positive infinity for an
/// endpoint or repeated copy. Distinct positions without a bearing give
/// a `too_short` gap, including on a line with only one leg.
pub fn vertex_turn_deg(line: i32, spot: i32) -> f64 {
  or_none(with(|session| {
    let (line, at) = (session.touch(line)?, session.place(spot)?);
    let answer = geometry::vertex_turn_deg(session.map()?, line, &at);
    session.known(answer)
  }))
}

/// Clockwise degrees in [0, 360) on the outgoing edge, or the last
/// distinct edge at the end. NaN if no direction can be read.
pub fn line_direction_deg(line: i32, place: i32) -> f64 {
  number(with(|session| session.at(line, place, geometry::line_direction_deg)))
}

/// Signed degrees in (−180, 180]. Right is positive. A reversal gives +180°.
pub fn turn_deg(before: f64, after: f64) -> f64 {
  geometry::turn_deg(before, after)
}

/// Signed micrometres from the infinite directed line. Left is positive.
/// Equal projected endpoints give positive infinity. NaN if unavailable.
pub fn left_of(begin: i32, end: i32, place: i32) -> f64 {
  or_none(with(|session| {
    let (begin, end) = (session.place(begin)?, session.place(end)?);
    let (place, home) = (session.place(place)?, session.home(&begin));
    session.known(geometry::left_of(&home, &begin, &end, &place))
  }))
}

/// In micrometers, without making a place on the map grid.
/// Inside a filled area gives zero. NaN when unavailable.
pub fn distance_to_thing(place: i32, thing: i32) -> f64 {
  number(with(|s| s.at(thing, place, geometry::distance_to_thing)))
}

/// Distance to the outline, also from inside an area.
/// Micrometres before pin rounding. NaN when unavailable.
pub fn border_distance(area: i32, spot: i32) -> f64 {
  number(with(|s| s.at(area, spot, geometry::border_distance)))
}

/// As for a search around the first thing. Both drawings count as reads.
/// Horizontal micrometres. Touching or overlapping drawings give zero.
/// NaN when unavailable. See [`crate::geometry::thing_distance`].
pub fn thing_distance(one: i32, other: i32) -> f64 {
  number(with(|s| {
    let (one, other) = (s.drawn(one)?, s.drawn(other)?);
    if let Some(&owner) = s.call.named.first()
      && (owner == one || owner == other)
      && let Some(&distance) = s.call.pair_distances.get(if owner == one { &other } else { &one })
    {
      return s.known(Ok(distance));
    }
    let home = s.home_of(one)?;
    let answer = geometry::thing_distance(s.map()?, &home, one, other);
    s.known(answer)
  }))
}

/// For the pin, not for measuring. Prefer the first edge within about a third
/// of a millimetre of the minimum. Rounding can tip the choice either way at
/// the cutoff. All languages agree on the native host and the page.
/// Returns −1 if unavailable. See [`crate::measure::nearest_pin`].
pub fn nearest_pin(drawing: i32, spot: i32) -> i32 {
  handle(with(|session| {
    let pin = session.at(drawing, spot, |map, home, line, place| {
      crate::measure::nearest_pin(map, home, line, place).ok_or(geometry::TooShort(line))
    })?;
    Some(session.places.put(Ok(pin)))
  }))
}

/// Nearest place on the closed border. Ties favour the first edge.
/// Returns −1 when no projection is available.
pub fn border_nearest(area: i32, place: i32) -> i32 {
  handle(with(|session| {
    let near = session.at(area, place, geometry::border_nearest)?;
    Some(session.places.put(Ok(near)))
  }))
}

/// List of place handles in the first drawing's order, empty for no
/// contact or −1 for an unavailable drawing. See
/// [`crate::geometry::crossings`].
pub fn crossings(one: i32, other: i32) -> i32 {
  handle(with(|session| {
    let (one, other) = (session.drawn(one)?, session.drawn(other)?);
    let home = session.home_of(one)?;
    let answer = geometry::crossings(session.map()?, &home, one, other);
    let places = session.known(answer)?;
    Some(session.hold_all(places))
  }))
}

/// List of self contacts in walking order, once per rounded pin. Empty
/// for a simple path or −1 when unavailable.
pub fn own_crossings(one: i32) -> i32 {
  handle(with(|session| {
    let one = session.drawn(one)?;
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
    mode: Search,
  ) -> Option<i32> {
    let kinds = self.full_list(kinds)?.clone();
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
      return Some(self.lists.put(Vec::new()));
    }
    let (own, but) = all(map, &home);
    let frame = home.plane_from(from);
    // Whoever judges a part of a map brings what lies within reach of what is
    // judged, and no more.
    if !self.is_by_judged(map, &frame, (from, &own), left) {
      self.not_known(BEYOND_REACH, from.thing);
      return None;
    }
    let unordered = matches!(mode, Search::Pair) && kinds.contains(&f64::from(map.kind(from.thing)));
    let requested = kinds.iter().map(|&k| k as u8);
    if let Some(name) = requested.clone().find_map(|k| map.missing_table(k)) {
      self.block_read("missing_table", name.to_owned());
      self.not_known(crate::judge::MISSING_THING_CODE, from.thing);
      return None;
    }
    if let Some(window) = &map.window
      && let Some(kind) = window.outside(requested, from.ecef, &frame, &own, within)
    {
      let table = map.schema.table(kind).to_owned();
      if matches!(mode, Search::IfCovered) {
        self.unfinished(super::Unfinished::Search, table);
        return Some(NONE);
      }
      self.block_read("outside_coverage", table);
      self.not_known(crate::judge::MISSING_THING_CODE, from.thing);
      return None;
    }
    // Cache just one id per table. Real matches can prove a breach,
    // but a search cannot prove a pass without the unlocated rows.
    let tree = map.tree();
    let needs_all = !self.call.legacy_example && !matches!(mode, Search::Drawn);
    let mut unlocated = if tree.unknown.is_empty() || !needs_all {
      None
    } else {
      tree
        .unknown
        .iter()
        .find_map(|(&kind, &thing)| kinds.contains(&f64::from(kind)).then_some((kind, map.id(thing), thing)))
    };
    let positions = Thing::try_from(but).map_or(vec![from.ecef], |but| map.ecef(but).to_vec());
    // A usable outline can rule out a distant omission. An unlocated
    // member of a requested kind can change even an empty answer.
    let uncertain = map
      .omitted
      .iter()
      .filter(|o| kinds.contains(&o.kind.into()))
      .filter_map(|o| {
        // A missing link rejects the owner. Its absent optional drawing
        // affects a neighbour's search just like any other undrawn row.
        if o.plan.is_empty()
          && o.finding["rule"] == "schema.required_link"
          && map.schema.of(o.kind).any(|p| p.geometry() && !p.required)
        {
          if needs_all {
            let witness = (o.kind, o.id.as_str(), map.ids.find(&o.id)?);
            unlocated = Some(unlocated.map_or(witness, |old| old.min(witness)));
          }
          return None;
        }
        let distance = if o.plan.is_empty() {
          // Even the first item could be wrong, including a tie at zero.
          f64::NEG_INFINITY
        } else {
          let other: Vec<_> = o.plan.iter().map(|&[lon, lat]| crate::frame::ecef(lat, lon)).collect();
          if !crate::nearby::candidate(&positions, &other, within / 1e6) {
            return None;
          }
          let area = map.area_kind(o.kind);
          let distance = apart_um(&own, &(frame.project_all(&other), area), within);
          if unordered {
            let [lon_ndeg, lat_ndeg] = o.plan[0];
            let back = LocalFrame::at(crate::grid::GridPosition { lon_ndeg, lat_ndeg });
            shorter(
              distance,
              apart_um(
                &(back.project_all(&other), area),
                &(back.project_all(&positions), own.1),
                within,
              ),
            )?
          } else {
            distance?
          }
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
    // The index already widens the candidate box by 0.1% and 1 cm.
    // Do not discard a candidate on the owner's projection alone.
    for thing in tree.around(&positions, within / 1e6) {
      if thing as i32 == but || on == Some(thing) || !is_wanted(thing) {
        continue;
      }
      let mut distance = to_thing_um(map, &frame, (&own, &positions), thing, within);
      if unordered {
        let back = LocalFrame::at(Place::vertex(map, thing, 0).position);
        let reverse = to_thing_um(
          map,
          &back,
          (&shape(map, &back, thing), map.ecef(thing)),
          from.thing,
          within,
        );
        distance = shorter(distance, reverse);
      }
      if let Some(apart) = distance {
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
    if let Some((_, _, missing)) = unlocated {
      self.touch(missing as i32);
      if self.call.scope.is_some() {
        self.call.local_search.get_or_insert(missing);
      } else {
        self.call.unlocated.get_or_insert(missing);
      }
    }
    if unordered {
      self
        .call
        .pair_distances
        .extend(found.iter().map(|&(distance, thing)| (thing, distance)));
    }
    self.call.touched.extend(found.iter().map(|one| one.1));
    let numbers = found.into_iter().map(|one| one.1.into()).collect();
    let list = self.lists.put(numbers);
    if let Some((_, thing)) = first_missing {
      self.prefixes.push((list, thing));
    }
    Some(list)
  }
}

/// The number of a list with things that are so near to a place, in
/// micrometers, seen from above. `kinds` is a list with numbers of kinds.
/// Results come nearest first. A permitted negative radius gives an
/// empty list. −1 signals failure. Check [`super::near_error`] and
/// [`super::why`]. The requested radius must fit the rule's reach, allowing 0.5
/// µm.
pub fn near_place(place: i32, kinds: i32, within: f64) -> i32 {
  around_place(place, kinds, within, Search::All)
}

/// As for [near_place], with −2 and a pending gap outside the survey.
pub fn near_place_if_covered(place: i32, kinds: i32, within: f64) -> i32 {
  around_place(place, kinds, within, Search::IfCovered)
}

/// As for [near_place], restricted to drawn neighbours.
pub fn near_place_drawn(place: i32, kinds: i32, within: f64) -> i32 {
  around_place(place, kinds, within, Search::Drawn)
}

fn around_place(place: i32, kinds: i32, within: f64, mode: Search) -> i32 {
  handle(with(|session| {
    if place == super::NOTHING
      && let Some(owner) = session.legacy_place
    {
      session.need_place(place, owner);
      return None;
    }
    let Some(&point) = session.places.get(place) else {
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
    // Callers clear why() before searching, so resolve the place here.
    let place = point.map_err(|owner| session.need_place(place, owner)).ok()?;
    let own = |_: &Map, home: &Home| {
      (
        (vec![home.plane_from(&place).project(place.ecef)], false),
        super::NOTHING,
      )
    };
    session.near(&place, own, kinds, within, mode)
  }))
}

/// As [`near_place`] around the entire drawing, excluding the thing itself.
/// Use a radius in micrometres. Returns −1 on failure.
pub fn near_thing(thing: i32, kinds: i32, within: f64) -> i32 {
  around_thing(thing, kinds, within, Search::All)
}

/// Partner search for a rule on the first thing. Same-kind pairs use
/// the shorter of the two local projections for the search and reading.
/// The usual reach, incomplete search and coverage checks still apply.
pub fn near_pair(thing: i32, kinds: i32, within: f64) -> i32 {
  around_thing(thing, kinds, within, Search::Pair)
}

/// As for [near_thing], with −2 and a pending gap outside the survey.
pub fn near_thing_if_covered(thing: i32, kinds: i32, within: f64) -> i32 {
  around_thing(thing, kinds, within, Search::IfCovered)
}

/// As for [near_thing], restricted to drawn neighbours.
pub fn near_thing_drawn(thing: i32, kinds: i32, within: f64) -> i32 {
  around_thing(thing, kinds, within, Search::Drawn)
}

fn around_thing(thing: i32, kinds: i32, within: f64, mode: Search) -> i32 {
  handle(with(|session| {
    let thing = session.drawn(thing)?;
    let map = session.map()?;
    let first = (!map.ecef(thing).is_empty()).then(|| Place::vertex(map, thing, 0));
    let first = session.known(first.ok_or(geometry::TooShort(thing)))?;
    let own = |map: &Map, home: &Home| (shape(map, &home.plane_from(&first), thing), thing as i32);
    session.near(&first, own, kinds, within, mode)
  }))
}

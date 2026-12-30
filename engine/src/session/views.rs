//! A rule can only use a view issued by this session during this call.
//! Negative tickets cannot alias thing, made-line, place or list numbers.
//! Never wrap the generation counter, even when a map is dropped.
use super::{NOTHING, Session, with};
use crate::map::{Shape, Thing};
use crate::measure::{Place, holds, size_m2};

#[derive(Clone, Copy)]
struct View {
  owner: Thing,
  column: usize,
  survey: i32,
  shape: Shape,
}

#[derive(Default)]
pub(super) struct Views {
  issued: Vec<View>,
  before: usize,
  // Only original vertices can be read as exact observations.
  vertices: std::collections::HashMap<i32, View>,
}

impl Views {
  pub(super) fn clear(&mut self) {
    self.before += self.issued.len();
    self.issued.clear();
    self.vertices.clear();
  }
}

impl Session {
  pub(crate) fn read_status(&self) -> i32 {
    if self.call.invalid {
      2
    } else {
      i32::from(self.call.scope.is_none() && self.call.blocked.is_some() && self.call.unfinished.is_none())
    }
  }

  // All operations on a shape need a drawing, even counting its vertices.
  // Made lines and things without a drawing property keep their own rules.
  pub(super) fn drawn(&mut self, thing: i32) -> Option<Thing> {
    let owner = self.touch(thing)?;
    let map = self.map()?;
    if self.call.optional_drawings
      && map.ecef(owner).is_empty()
      && let Some(column) = map.drawing_property(owner)
    {
      self.missing_drawing(owner, column);
      return None;
    }
    Some(owner)
  }

  pub(super) fn missing_about(&self, owner: Thing, column: usize) -> String {
    let map = self.map().expect("selected map");
    if self.call.named.first() == Some(&owner) {
      map.schema.properties[column].name.clone()
    } else {
      map.id(owner).to_owned()
    }
  }

  pub(super) fn missing_drawing(&mut self, owner: Thing, column: usize) {
    self.block_read("missing_value", self.missing_about(owner, column));
    self.not_known(0, owner);
  }

  fn issue(&mut self, thing: i32, property: i32, survey: i32) -> Option<i32> {
    let owner = self.touch(thing)?;
    let column = usize::try_from(property).ok()?;
    let map = self.map()?;
    let p = map.schema.properties.get(column)?;
    let tag = match p.holds.as_str() {
      "point" => 3,
      "polygon" => 4,
      _ => p.survey(),
    };
    if !p.geometry() || tag != survey || !map.schema.of(map.kind(owner)).any(|one| one.number == column) {
      return None;
    }
    if map.geometry(owner, column).is_none() {
      if p.required {
        return None;
      }
      if self.call.optional_drawings && !map.null_plan(owner) {
        self.missing_drawing(owner, column);
      }
      return Some(NOTHING);
    }
    let shape = match p.holds.as_str() {
      "point" => Shape::Point,
      "polygon" => Shape::Area,
      _ => Shape::Line,
    };
    let ticket = i32::try_from(self.views.before + self.views.issued.len() + 2).ok()?;
    self.views.issued.push(View {
      owner,
      column,
      survey,
      shape,
    });
    Some(-ticket)
  }

  fn view(&self, ticket: i32) -> Option<View> {
    let index = usize::try_from(ticket.checked_neg()?)
      .ok()?
      .checked_sub(self.views.before + 2)?;
    let v = *self.views.issued.get(index)?;
    self.map()?.geometry(v.owner, v.column)?;
    Some(v)
  }

  pub(super) fn check_survey(&mut self, t: Thing) -> Option<()> {
    if let Some(source) = self.map()?.broken_survey(t) {
      self.check_promise(source, self.map()?.geometry_property(source)?)?;
    }
    Some(())
  }

  pub(super) fn check_promise(&mut self, t: Thing, p: usize) -> Option<()> {
    let Some(key) = self.map()?.failure(t, p).map(str::to_owned) else {
      return Some(());
    };
    self.call.cause.get_or_insert(key);
    self.block("schema", t);
    None
  }
}

// A malformed ticket always stops the rule, including after a missing
// sample in the same callback. Survey failures use the NaN marker and
// leave their reason with the judgement or the open emission.
fn checked<T>(failed: T, f: impl FnOnce(&mut Session) -> Option<T>) -> T {
  with(|s| match f(s) {
    Some(value) => value,
    None => {
      s.call.invalid = true;
      failed
    }
  })
}

/// After a read, 0 continues, 1 stops this judgement and 2 stops the rule.
/// Check even after a NaN. A broken ticket takes precedence over a gap.
pub fn read_status() -> i32 {
  with(|s| s.read_status())
}

/// Probe a drawing without requiring it. Use its property number, or −1
/// for the owner's drawing. Returns 1 for drawn, 0 for explicit null and
/// −1 for unknown. A foreign property invalidates the call.
pub fn drawing_state(thing: i32, property: i32) -> i32 {
  checked(NOTHING, |s| {
    let owner = s.touch(thing)?;
    let map = s.map()?;
    if property != NOTHING && map.drawing_property(owner)? != usize::try_from(property).ok()? {
      return None;
    }
    Some(if !map.ecef(owner).is_empty() {
      1
    } else if map.null_plan(owner) {
      0
    } else {
      NOTHING
    })
  })
}

/// Request a view by global property number. Use tag 0 for a line,
/// 1 for surveyed, 2 for optional heights, 3 for a point and 4 for an
/// area. A live ticket is ≤ −2. Absent optional geometry or a bad request
/// gives −1. An omission blocks the read, explicit null does not. Check
/// [`read_status`]. Tickets expire after this call to the rule.
pub fn geometry_of(thing: i32, property: i32, survey: i32) -> i32 {
  checked(NOTHING, |s| s.issue(thing, property, survey))
}

/// Cached plan chords in micrometres. A stale ticket or a shape other
/// than a line gives NaN and marks the call invalid.
pub fn geometry_length(ticket: i32) -> f64 {
  checked(f64::NAN, |s| {
    let v = s.view(ticket)?;
    (v.shape == Shape::Line).then_some(())?;
    Some(s.map()?.geometry(v.owner, v.column)?.length_um())
  })
}

/// Place handle at a zero-based vertex. −1 selects the last vertex of
/// a line. A point only takes index 0. An area, expired ticket or invalid
/// index returns −1 and marks the call invalid.
pub fn geometry_vertex(ticket: i32, position: i32) -> i32 {
  checked(NOTHING, |s| {
    let v = s.view(ticket)?;
    let map = s.map()?;
    if v.shape == Shape::Area || (v.shape == Shape::Point && position != 0) {
      return None;
    }
    let n = map.ecef(v.owner).len();
    let index = if position == -1 {
      n.checked_sub(1)?
    } else {
      usize::try_from(position).ok()?
    };
    if index >= n {
      return None;
    }
    let point = Place::vertex(map, v.owner, index);
    let handle = s.hold_place(Some(point));
    s.views.vertices.insert(handle, v);
    Some(handle)
  })
}

/// Exact observation in micrometres at a vertex from [`geometry_vertex`].
/// Repeat tag 1 or 2. A missing optional sample gives NaN. Check
/// [`read_status`] for a survey failure, tag mismatch or invalid place.
pub fn vertex_height(place: i32, survey: i32) -> f64 {
  checked(f64::NAN, |s| {
    let v = *s.views.vertices.get(&place)?;
    let point = s.place(place)?;
    if point.thing != v.owner || !matches!(survey, 1 | 2) || survey != v.survey {
      return None;
    }
    if s.check_promise(v.owner, v.column).is_none() {
      return Some(f64::NAN);
    }
    let h = s.map()?.geometry(v.owner, v.column)?.height(point.index);
    h.map(|n| n as f64).or_else(|| (survey == 2).then_some(f64::NAN))
  })
}

/// Micrometres at a place on this survey. Interior places need both
/// neighbours. Missing evidence gives NaN. Read [`read_status`] to detect
/// a rejected survey or an unrelated place.
pub fn geometry_height(ticket: i32, place: i32) -> f64 {
  survey_height(ticket, place, true)
}

/// Probe the same survey without consuming a missing or rejected sample.
/// One for a finite result, zero otherwise. A wrong ticket still stops the
/// rule.
pub fn knows_height(ticket: i32, place: i32) -> i32 {
  i32::from(survey_height(ticket, place, false).is_finite())
}

fn survey_height(ticket: i32, place: i32, require: bool) -> f64 {
  checked(f64::NAN, |s| {
    let v = s.view(ticket)?;
    if s.missing_place(place) {
      return Some(f64::NAN);
    }
    let point = s.peek_place(place)?;
    if point.thing != v.owner || !matches!(v.survey, 1 | 2) {
      return None;
    }
    if !require && s.map()?.failure(v.owner, v.column).is_some() {
      return Some(f64::NAN);
    }
    if s.check_promise(v.owner, v.column).is_none() {
      return Some(f64::NAN);
    }
    point
      .height_um(s.map()?)
      .or_else(|| (v.survey == 2).then_some(f64::NAN))
  })
}

/// Filled square metres in the first vertex's plane. An invalid or
/// non-area ticket gives NaN and stops the rule.
pub fn geometry_size(ticket: i32) -> f64 {
  checked(f64::NAN, |s| {
    let v = s.view(ticket)?;
    (v.shape == Shape::Area).then_some(())?;
    size_m2(s.map()?, v.owner)
  })
}

/// One inside the area or on its border, zero outside. A wrong ticket
/// or place gives −1 and stops the rule.
pub fn geometry_holds(ticket: i32, place: i32) -> i32 {
  checked(NOTHING, |s| {
    let v = s.view(ticket)?;
    (v.shape == Shape::Area).then_some(())?;
    if s.missing_place(place) {
      return Some(NOTHING);
    }
    let place = s.peek_place(place)?;
    Some(i32::from(holds(s.map()?, v.owner, &place)))
  })
}

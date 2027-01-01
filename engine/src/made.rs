//! Lines that are not on the map: whoever measures puts places together, such
//! as several lines as one. They are there until the next judgement.

use crate::frame::Ecef;
use crate::geometry::{Known, TooShort};
use crate::grid::GridPosition;
use crate::map::{Map, Thing};
use crate::measure::Place;
use crate::space::Space;
/// From here on a number is such a line, and no thing on the map.
pub const FIRST: Thing = 1 << 30;
/// Scratch path assembled in order from places. It can still be empty.
#[derive(Debug, Default)]
pub struct Line {
  // Only line_extend opts a line into route and missing-sample evidence.
  pub(crate) extended: bool,
  /// Angular vertices in nanodegrees, parallel to [`Self::ecef`].
  pub positions: Vec<GridPosition>,
  /// Cartesian metres on the ellipsoid. Survey height stays separate.
  pub ecef: Vec<Ecef>,
  // Keep the source of a missing height, even when a vertex comes from
  // the middle of a join whose first end has a known height.
  heights_um: Vec<Result<i64, Thing>>,
  broken_surveys: Vec<Option<Thing>>,
  /// For each position the thing that it lay on.
  things: Vec<Thing>,
}

impl Line {
  /// Whole micrometres, or `None` for a missing sample or index.
  pub fn height_um(&self, index: usize) -> Option<i64> {
    self.heights_um.get(index)?.ok()
  }

  pub(crate) fn missing_height(&self, index: usize) -> Option<Thing> {
    self.heights_um.get(index)?.err()
  }
}
/// Scratch storage for the current judgement. Keep handles only for that
/// call. The counter can wrap after many clears.
#[derive(Debug, Default)]
pub struct Made {
  before: Thing,
  lines: Vec<Line>,
}

impl Made {
  #[doc = "Borrow a live temporary line. Ordinary thing numbers and unallocated\nslots give `None`."]
  pub fn get(&self, number: Thing) -> Option<&Line> {
    self.lines.get(number.checked_sub(FIRST + self.before)? as usize)
  }
  pub(crate) fn extended(&self, number: Thing) -> Option<&Line> {
    self.get(number).filter(|line| line.extended)
  }
  pub(crate) fn get_mut(&mut self, number: Thing) -> Option<&mut Line> {
    self.lines.get_mut(number.checked_sub(FIRST + self.before)? as usize)
  }
  fn add(&mut self) -> Thing {
    self.lines.push(Line::default());
    FIRST + self.before + self.lines.len() as Thing - 1
  }
  /// Gives how many numbers are used up: those `before`, and its own.
  fn clear(&mut self, before: Thing) -> Thing {
    self.before = before + self.lines.len() as Thing;
    if self.before > FIRST / 2 {
      self.before = 0;
    }
    self.lines.clear();
    self.before
  }
}
impl Map {
  pub(crate) fn broken_survey(&self, thing: Thing) -> Option<Thing> {
    if let Some(line) = self.made.get(thing) {
      return line.broken_surveys.iter().copied().flatten().next();
    }
    self.failure(thing, self.geometry_property(thing)?)?;
    Some(thing)
  }

  fn broken_sample(&self, place: &Place) -> Option<Thing> {
    let Some(line) = self.made.get(place.thing) else {
      return self.broken_survey(place.thing);
    };
    line.broken_surveys[place.index].or_else(|| {
      if place.part > 0.0 {
        line.broken_surveys[(place.index + 1) % line.positions.len()]
      } else {
        None
      }
    })
  }

  /// Allocate an empty temporary path. Add vertices with [`Self::lengthen`].
  pub fn make_line(&mut self) -> Thing {
    self.made.add()
  }

  /// Append a vertex and return the new count, or `None` for an unknown
  /// line. A missing height stays missing. Fractional micrometres round
  /// to the nearest integer, halves away from zero.
  ///
  /// # Errors
  /// [`TooShort`] if the chord from the first vertex exceeds 20 km.
  /// The line stays unchanged. The total path can be longer.
  ///
  /// # Panics
  /// If a forged or stale place indexes beyond a live temporary line.
  pub fn lengthen(&mut self, line: Thing, place: &Place) -> Option<Known<usize>> {
    let height = place.height_um(self).map(|um| um.round() as i64).ok_or_else(|| {
      let Some(source) = self.made.get(place.thing) else {
        return place.thing;
      };
      source
        .missing_height(place.index)
        .or_else(|| source.missing_height((place.index + 1) % source.positions.len()))
        .unwrap_or(place.thing)
    });
    let broken = self.broken_sample(place);
    let thing = self.owner(place).unwrap_or(place.thing);
    let space = self.space();
    let line = self.made.get_mut(line)?;
    if line
      .ecef
      .first()
      .is_some_and(|&first| space.is_beyond(first, place.ecef, Space::MAX_EXTENT_M))
    {
      return Some(Err(TooShort(thing)));
    }
    line.heights_um.push(height);
    line.broken_surveys.push(broken);
    line.positions.push(place.position);
    line.ecef.push(place.ecef);
    line.things.push(thing);
    Some(Ok(line.positions.len()))
  }

  /// The thing on which a place of such a line lay: that of the position before
  /// it. `None` if the place is on no such line.
  pub fn owner(&self, place: &Place) -> Option<Thing> {
    self.made.get(place.thing)?.things.get(place.index).copied()
  }

  /// Id of a thing. A made line has none, so it is that of the first thing on
  /// it.
  /// An unknown number or empty temporary line gives the empty string.
  pub fn id(&self, thing: Thing) -> &str {
    self.known_id(thing).unwrap_or_default()
  }

  pub(crate) fn known_id(&self, thing: Thing) -> Option<&str> {
    let made = self.made.get(thing).and_then(|line| line.things.first());
    self.ids.get(made.copied().unwrap_or(thing))
  }

  /// Forget these lines. So many numbers were used before, and it gives how
  /// many are used now.
  /// The count resets above half of [`FIRST`]. Pass the previous count.
  ///
  /// # Panics
  /// An arbitrary `before` can overflow the counter in checked builds.
  pub fn forget_made(&mut self, before: Thing) -> Thing {
    self.made.clear(before)
  }
}

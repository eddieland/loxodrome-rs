//! A value all along a chain of lines. A piece ends at a turn
//! or where the nearest feature on the other side changes.
//! Keep the original edges so a finding still points at the right things.

mod change;
mod curve;
mod nearest;

use std::cell::OnceCell;
use std::rc::Rc;

use self::curve::{Curve, between, minus};
use crate::frame::chord_m;
use crate::map::{Map, Thing};
use crate::measure::Place;
use crate::space::Space;

#[derive(Debug, Clone, Copy, PartialEq)]
pub(crate) enum Error {
  Short(Thing),
  Height(Thing, usize),
  Limit,
}
type Answer<T> = Result<T, Error>;

pub(crate) struct Work {
  limit: i32,
  used: i32,
}

impl Work {
  // Leave one count to signal exhaustion without overflowing the ABI.
  pub fn new(limit: i32) -> Self {
    Self {
      limit: limit.clamp(0, i32::MAX - 1),
      used: 0,
    }
  }

  pub fn steps(&self) -> i32 {
    self.used
  }

  pub fn charge(&mut self, steps: i32) -> Answer<()> {
    if steps > self.limit - self.used {
      self.used = self.limit + 1;
      Err(Error::Limit)
    } else {
      self.used += steps;
      Ok(())
    }
  }
}

impl Default for Work {
  fn default() -> Self {
    Self::new(i32::MAX)
  }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum Field {
  Paired,
  Nearest,
  Above,
  Height,
}

// An edge in walking order. The indices are in drawing order.
struct Edge {
  line: Thing,
  index: usize,
  backwards: bool,
  start: f64,
  end: f64,
  a: [f64; 2],
  b: [f64; 2],
  known: [bool; 2],
}

impl Edge {
  fn fraction(&self, after: f64) -> f64 {
    ((after - self.start) / (self.end - self.start)).clamp(0., 1.)
  }

  fn value(&self, after: f64) -> Answer<[f64; 2]> {
    if !self.known[0] && after != self.end {
      return Err(Error::Height(self.line, self.index + usize::from(self.backwards)));
    }
    if !self.known[1] && after != self.start {
      return Err(Error::Height(self.line, self.index + usize::from(!self.backwards)));
    }
    Ok(between(self.a, self.b, self.fraction(after)))
  }

  fn place(&self, map: &Map, t: f64) -> Place {
    const PARTS: i128 = 1 << 48;
    let part = if self.backwards { 1. - t } else { t };
    Place::between(map, self.line, self.index, (part * PARTS as f64).round() as i128, PARTS)
  }
}

// Consecutive lines must meet. Try both directions of the first, so that
// even a pair drawn towards each other has a well-defined start.
fn chain(map: &Map, lines: &[Thing]) -> Answer<Vec<(Thing, bool)>> {
  let ends = |line| [map.vertex(line, 0), map.vertex(line, map.ecef(line).len() - 1)];
  let mut result = Vec::with_capacity(lines.len());
  for first in [false, true] {
    let mut last = None;
    result.clear();
    for &line in lines {
      let [a, b] = ends(line);
      let backwards = match last {
        None => first,
        Some(p) if p == a => false,
        Some(p) if p == b => true,
        _ if !first => break,
        _ => return Err(Error::Short(line)),
      };
      last = Some(if backwards { a } else { b });
      result.push((line, backwards));
    }
    if result.len() == lines.len() {
      break;
    }
  }
  Ok(result)
}

fn ends(map: &Map, side: &[(Thing, bool)]) -> [Place; 2] {
  let endpoint = |(line, backwards), at_end| {
    Place::vertex(
      map,
      line,
      if backwards == at_end {
        0
      } else {
        map.ecef(line).len() - 1
      },
    )
  };
  [endpoint(side[0], false), endpoint(side[side.len() - 1], true)]
}

fn edges(map: &Map, side: &[(Thing, bool)], origin: Place, signed: bool) -> Answer<Vec<Edge>> {
  let frame = origin.space.plane(origin.position);
  let home = origin.ecef;
  let is_beyond = |point| origin.space.is_beyond(home, point, Space::MAX_EXTENT_M);
  let mut result = Vec::with_capacity(side.iter().map(|&(line, _)| map.ecef(line).len() - 1).sum());
  let mut before = 0.;
  let mut last_height = None;
  for &(line, backwards) in side {
    let points = map.ecef(line);
    let at = |i| {
      if signed {
        map.height_um(line, i).map(|um| [um as f64, 0.])
      } else {
        Some(frame.project(points[i]).map(|x| x as f64))
      }
    };
    let index = |i| if backwards { points.len() - 1 - i } else { i };
    let mut previous = at(index(0));
    // A vertical jump has no single height at its station. This applies
    // across a join just as it does within a line.
    if signed
      && let (Some(a), Some(b)) = (last_height, previous)
      && a != b
    {
      return Err(Error::Short(line));
    }
    for i in 1..points.len() {
      let (a, b) = (index(i - 1), index(i));
      if is_beyond(points[b]) || (i == 1 && is_beyond(points[a])) {
        return Err(Error::Short(line));
      }
      let next = at(b);
      let length = chord_m(points[a], points[b]);
      if length > 0. {
        result.push(Edge {
          line,
          index: a.min(b),
          backwards,
          start: before,
          end: before + length,
          a: previous.unwrap_or_default(),
          b: next.unwrap_or_default(),
          known: [previous.is_some(), next.is_some()],
        });
        before += length;
      } else if signed && previous != next {
        return Err(if previous.is_none() || next.is_none() {
          Error::Height(line, if previous.is_none() { a } else { b })
        } else {
          Error::Short(line)
        });
      }
      previous = next;
    }
    last_height = previous;
  }
  if result.is_empty() {
    return Err(Error::Short(side[0].0));
  }
  Ok(result)
}

struct Piece {
  start: f64,
  end: f64,
  left: usize,
  right: usize,
  curve: Answer<Curve>,
}

impl Piece {
  fn fraction(&self, after: f64) -> f64 {
    (after - self.start) / (self.end - self.start)
  }

  fn clip(&self, curve: Curve, lo: f64, hi: f64) -> Curve {
    if lo == self.start && hi == self.end {
      curve
    } else {
      curve.clip(self.fraction(lo), self.fraction(hi))
    }
  }

  fn rate(&self, curve: Curve, after: f64, incoming: bool) -> f64 {
    curve.change(self.fraction(after), incoming) / (self.end - self.start)
  }
}

struct Track {
  nearest: bool,
  left: Rc<Vec<Edge>>,
  change: Option<change::Window>,
  right: Vec<Edge>,
  pieces: Vec<Piece>,
}

#[derive(Clone, Copy)]
pub(crate) struct Reading {
  pub value: f64,
  pub after: f64,
  piece: usize,
}

struct Summary {
  min: Reading,
  max: Reading,
  mean: f64,
  rate: f64,
}

pub(crate) struct Profile {
  track: Rc<Track>,
  start: f64,
  end: f64,
  summary: OnceCell<Answer<Summary>>,
}

impl Profile {
  // Both lists have been checked for missing lines by the session.
  pub fn new(
    map: &Map,
    field: Field,
    left: &[Thing],
    right: &[Thing],
    work: &mut Work,
    remaining: usize,
  ) -> Answer<Self> {
    let a = chain(map, left)?;
    let [origin, end] = ends(map, &a);
    let signed = matches!(field, Field::Above | Field::Height);
    let mut left = edges(map, &a, origin, signed)?;
    let mut right = if field == Field::Height {
      Vec::new()
    } else {
      let mut b = chain(map, right)?;
      let [start, finish] = ends(map, &b);
      let [p, q, r, s] = [origin, end, start, finish].map(|p| p.position);
      let space = map.space();
      let forward = space.end_chord_m(p, r) + space.end_chord_m(q, s);
      let reverse = space.end_chord_m(p, s) + space.end_chord_m(q, r);
      // At a tie pair the smaller ends, independent of drawing direction.
      let opposed = (origin.position < end.position) != (start.position < finish.position);
      if reverse < forward || (reverse == forward && opposed) {
        b.reverse();
        for (_, backwards) in &mut b {
          *backwards = !*backwards;
        }
      }
      edges(map, &b, origin, signed)?
    };
    let length = left[left.len() - 1].end * 1e6;
    for edge in &mut left {
      edge.start *= 1e6;
      edge.end *= 1e6;
    }
    if field == Field::Nearest {
      let pieces = nearest::pieces(&left, &right, work, remaining)?;
      return Ok(Self::whole(left, right, pieces, true, length));
    }
    if let Some(last) = right.last() {
      let total = last.end;
      for edge in &mut right {
        edge.start = edge.start / total * length;
        edge.end = edge.end / total * length;
      }
    }
    // Merge the two ordered sets of breakpoints in linear time. Each pair
    // gives a single affine displacement, even if the banks cross.
    let mut pieces = Vec::with_capacity(left.len() + right.len());
    let (mut i, mut j, mut start) = (0, 0, 0.);
    while i < left.len() {
      let a = &left[i];
      let b = right.get(j);
      let end = b.map_or(a.end, |b| b.end.min(a.end));
      let value = |s| {
        let from = a.value(s)?;
        Ok(if let Some(b) = b {
          minus(from, b.value(s)?)
        } else {
          from
        })
      };
      if end > start {
        let curve = value(start).and_then(|a| {
          Ok(Curve {
            a,
            b: value(end)?,
            signed,
          })
        });
        pieces.push(Piece {
          start,
          end,
          left: i,
          right: j,
          curve,
        });
      }
      if a.end == end {
        i += 1;
      }
      if b.is_some_and(|b| b.end == end) {
        j += 1;
      }
      start = end;
    }
    Ok(Self::whole(left, right, pieces, false, length))
  }

  fn whole(left: Vec<Edge>, right: Vec<Edge>, pieces: Vec<Piece>, nearest: bool, end: f64) -> Self {
    Self {
      track: Rc::new(Track {
        left: Rc::new(left),
        change: None,
        right,
        pieces,
        nearest,
      }),
      start: 0.,
      end,
      summary: OnceCell::new(),
    }
  }

  fn short(&self) -> Error {
    Error::Short(self.track.left[0].line)
  }

  pub fn length(&self) -> f64 {
    self.end - self.start
  }

  // One µm as for place_along. A shorter line does not stand in for the
  // requested distance.
  fn station(&self, offset: f64) -> Answer<f64> {
    if !(0.0..=self.length() + 1.).contains(&offset) {
      return Err(self.short());
    }
    Ok((self.start + offset).min(self.end))
  }

  pub fn section(&self, from: f64, to: f64) -> Answer<Self> {
    let (start, end) = (self.station(from)?, self.station(to)?);
    if start >= end {
      return Err(self.short());
    }
    Ok(Self {
      track: self.track.clone(),
      start,
      end,
      summary: OnceCell::new(),
    })
  }

  fn range(&self) -> std::ops::Range<usize> {
    let all = &self.track.pieces;
    if self.start == self.end {
      return 0..1;
    }
    all.partition_point(|p| p.end <= self.start)..all.partition_point(|p| p.start < self.end)
  }

  pub fn count(&self) -> usize {
    self.range().len()
  }

  pub fn summarized(&self) -> bool {
    self.summary.get().is_some()
  }

  pub fn at(&self, offset: f64) -> Answer<Reading> {
    let after = self.station(offset)?;
    let all = &self.track.pieces;
    let piece = all.partition_point(|p| p.end < after || (p.end == after && after < self.end));
    let value = self.value(piece, after)?;
    Ok(Reading { value, after, piece })
  }

  fn value(&self, piece: usize, after: f64) -> Answer<f64> {
    let p = &self.track.pieces[piece];
    Ok(match p.curve {
      Ok(curve) if p.start == p.end => curve.a[0],
      Ok(curve) => curve.value(p.fraction(after)),
      // A missing observation can block the curve without blocking a
      // spot at its measured end. Rates still require the entire piece.
      Err(e @ Error::Height(..)) => {
        if let Some(window) = &self.track.change {
          return window.spot(piece, p, after, e);
        }
        let left = self.track.left[p.left].value(after)?[0];
        match self.track.right.get(p.right) {
          Some(right) => left - right.value(after)?[0],
          None => left,
        }
      }
      Err(error) => return Err(error),
    })
  }

  pub fn rate_at(&self, offset: f64) -> Answer<f64> {
    if self.start == self.end {
      return Err(self.short());
    }
    let reading = self.at(offset)?;
    let p = &self.track.pieces[reading.piece];
    let curve = p.curve?;
    if let Some(window) = &self.track.change {
      return Ok(window.slopes[reading.piece]);
    }
    Ok(p.rate(curve, reading.after, reading.after == self.end))
  }

  pub fn place(&self, map: &Map, reading: Reading, other: bool) -> Place {
    if other && let Some(window) = &self.track.change {
      let edge = &self.track.left[self.track.pieces[reading.piece].right];
      return edge.place(map, edge.fraction(reading.after + window.over));
    }
    let p = &self.track.pieces[reading.piece];
    let left = &self.track.left[p.left];
    let t = left.fraction(reading.after);
    if !other || self.track.right.is_empty() {
      return left.place(map, t);
    }
    // At a switch both targets are valid. Show the incoming one for
    // both an extremum and a spot at precisely the same station.
    let target = if self.track.nearest && reading.piece > 0 && reading.after == p.start {
      self.track.pieces[reading.piece - 1].right
    } else {
      p.right
    };
    let right = &self.track.right[target];
    let u = if self.track.nearest {
      nearest::projection(between(left.a, left.b, t), right)
    } else {
      right.fraction(reading.after)
    };
    right.place(map, u)
  }

  fn each(&self, mut visit: impl FnMut(usize, f64, f64, Curve)) -> Answer<()> {
    for i in self.range() {
      let p = &self.track.pieces[i];
      let (lo, hi) = (self.start.max(p.start), self.end.min(p.end));
      visit(i, lo, hi, p.curve?);
    }
    Ok(())
  }

  fn summarize(&self) -> Answer<Summary> {
    if self.start == self.end {
      let one = self.at(0.)?;
      return Ok(Summary {
        min: one,
        max: one,
        mean: one.value,
        rate: 0.,
      });
    }
    let mut min = Reading {
      value: f64::INFINITY,
      after: 0.,
      piece: 0,
    };
    let mut max = Reading {
      value: f64::NEG_INFINITY,
      ..min
    };
    let (mut mean, mut rate) = (0., 0_f64);
    self.each(|piece, lo, hi, curve| {
      let p = &self.track.pieces[piece];
      let c = p.clip(curve, lo, hi);
      let mut see = |after, value| {
        if value < min.value {
          min = Reading { value, after, piece };
        }
        if value > max.value {
          max = Reading { value, after, piece };
        }
      };
      see(lo, c.value(0.));
      if let Some((t, value)) = c.foot() {
        see(lo + (hi - lo) * t, value);
      }
      see(hi, c.value(1.));
      // Weight the change in mean. This keeps a single ramp (or
      // several equal means) exactly on a comparison boundary. Taking
      // an area and dividing it back by the length can lose that tie.
      mean += (c.mean() - mean) * ((hi - lo) / (hi - self.start));
      // A norm of an affine function is convex. Its one-sided slopes
      // increase, so the greatest magnitude occurs at an end.
      // Differentiate the original curve so a short clip cannot erase
      // a small change by rounding its two endpoint values together.
      rate = rate.max(if let Some(window) = &self.track.change {
        window.slopes[piece].abs()
      } else {
        p.rate(curve, lo, false).abs().max(p.rate(curve, hi, true).abs())
      });
    })?;
    Ok(Summary { min, max, mean, rate })
  }

  fn stats(&self) -> Answer<&Summary> {
    self.summary.get_or_init(|| self.summarize()).as_ref().map_err(|e| *e)
  }

  pub fn min(&self) -> Answer<Reading> {
    Ok(self.stats()?.min)
  }
  pub fn max(&self) -> Answer<Reading> {
    Ok(self.stats()?.max)
  }
  pub fn mean(&self) -> Answer<f64> {
    Ok(self.stats()?.mean)
  }
  pub fn max_rate(&self) -> Answer<f64> {
    if self.start == self.end {
      return Err(self.short());
    }
    Ok(self.stats()?.rate)
  }

  pub fn share_below(&self, limit: f64) -> Answer<f64> {
    if self.start == self.end {
      return Ok(f64::from(self.at(0.)?.value < limit));
    }
    let mut length = 0.;
    self.each(|piece, lo, hi, curve| {
      length += (hi - lo) * self.track.pieces[piece].clip(curve, lo, hi).share_below(limit);
    })?;
    Ok((length / self.length()).clamp(0., 1.))
  }

  pub fn readings(&self) -> Answer<Vec<Reading>> {
    if self.start == self.end {
      return Ok(vec![self.at(0.)?]);
    }
    let mut result = Vec::with_capacity(self.count() + 1);
    self.each(|piece, lo, hi, curve| {
      let c = self.track.pieces[piece].clip(curve, lo, hi);
      if result.is_empty() {
        result.push(Reading {
          value: c.value(0.),
          after: lo,
          piece,
        });
      }
      if let Some((t, value)) = c.foot() {
        result.push(Reading {
          value,
          after: lo + (hi - lo) * t,
          piece,
        });
      }
      result.push(Reading {
        value: c.value(1.),
        after: hi,
        piece,
      });
    })?;
    Ok(result)
  }
}

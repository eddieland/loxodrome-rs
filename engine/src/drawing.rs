//! The experimental geometry column. Offsets separate rings and parts, never
//! edges between them. A drawing belongs to a row but has no id of its own.

use serde_json::Value;

use crate::frame::{Ecef, LocalFrame, PlanePoint, chord_m, ecef};
use crate::grid::GridPosition;
use crate::map::{Map, Shape, Thing, check_shape};
use crate::measure::in_ring;
use crate::meet::{meet, meet_itself};
use crate::schema::Property;

// Beyond made lines. The sketch recycles neither drawings nor handles on edits.
pub(crate) const FIRST: Thing = 0x7000_0000;

#[derive(Debug, Default)]
pub struct Drawing {
  pub(crate) positions: Vec<GridPosition>,
  pub(crate) space: Vec<Ecef>,
  pub(crate) heights_um: Vec<Option<i64>>,
  ends: Vec<usize>,
  pub(crate) bad_height: Option<usize>,
  pub(crate) invalid_heights: usize,
}

impl Map {
  pub(crate) fn drawing(&self, handle: Thing) -> Option<&Drawing> {
    Some(&self.drawings.get(handle.checked_sub(FIRST)? as usize)?.1)
  }

  pub(crate) fn primary(&self, thing: Thing) -> Thing {
    if self.schema.format == crate::schema::SKETCH && thing < crate::made::FIRST {
      let mut all = self.schema.of(self.kind(thing)).filter(|p| p.geometry());
      if let Some(first) = all.next() {
        let property = all.find(|p| p.primary).unwrap_or(first);
        return self.number(thing, property.number) as Thing;
      }
    }
    thing
  }
}

impl Drawing {
  pub(crate) fn read(property: &Property, value: &Value) -> Result<Self, String> {
    let mut drawing = Self::default();
    let scale = match property.unit.as_deref() {
      None => None,
      Some("um") => Some(1),
      Some("mm") => Some(1000),
      Some("m") => Some(1_000_000),
      _ => return Err("unknown height unit".into()),
    };
    match property.holds.as_str() {
      "point" | "point_z" => drawing.part(std::slice::from_ref(value), scale, 1)?,
      "line" | "line_z" | "line_maybe_z" => drawing.part(array(value)?, scale, 2)?,
      "multi_line" => {
        let parts = array(value)?;
        if parts.is_empty() {
          return Err("needs at least one line".into());
        }
        for (i, line) in parts.iter().enumerate() {
          drawing
            .part(array(line)?, scale, 2)
            .map_err(|e| format!("part {i}, {e}"))?;
        }
      }
      "polygon" => {
        if !value
          .as_object()
          .is_some_and(|v| v.len() == 2 && v.contains_key("shell") && v.contains_key("holes"))
        {
          return Err("give shell and holes".into());
        }
        drawing
          .part(array(&value["shell"])?, scale, 3)
          .map_err(|e| format!("shell, {e}"))?;
        for (i, hole) in array(&value["holes"])?.iter().enumerate() {
          drawing
            .part(array(hole)?, scale, 3)
            .map_err(|e| format!("hole {i}, {e}"))?;
        }
      }
      _ => return Err("unknown geometry".into()),
    }
    drawing.checked(property.holds == "polygon")
  }

  /// XY rings or lines from the binary readers. External rings repeat their
  /// first position. Compare this in source precision before quantizing.
  ///
  /// # Errors
  /// Rejects empty parts, open rings, bad coordinates and invalid topology.
  pub fn from_xy(parts: &[Vec<[f64; 2]>], polygon: bool) -> Result<Self, String> {
    let mut drawing = Self::default();
    if parts.is_empty() {
      return Err("empty geometry".into());
    }
    for part in parts {
      if part.len() < if polygon { 4 } else { 2 } {
        return Err("short part".into());
      }
      if polygon && part.first() != part.last() {
        return Err("unclosed ring".into());
      }
      for &[x, y] in &part[..part.len() - usize::from(polygon)] {
        if !(-180.0..=180.0).contains(&x) || !(-90.0..=90.0).contains(&y) {
          return Err("expected WGS84 longitude and latitude".into());
        }
        let lat_ndeg = (y * 1e9).round() as i64;
        let mut lon_ndeg = (x * 1e9).round() as i64;
        if lat_ndeg.abs() == 90_000_000_000 {
          lon_ndeg = 0;
        } else if lon_ndeg == 180_000_000_000 {
          lon_ndeg = -180_000_000_000;
        }
        drawing.positions.push(GridPosition { lat_ndeg, lon_ndeg });
        drawing.space.push(ecef(lat_ndeg, lon_ndeg));
      }
      drawing.ends.push(drawing.positions.len());
    }
    drawing.checked(polygon)
  }

  fn checked(self, polygon: bool) -> Result<Self, String> {
    let drawing = self;
    let lat: Vec<_> = drawing.positions.iter().map(|p| p.lat_ndeg).collect();
    let lon: Vec<_> = drawing.positions.iter().map(|p| p.lon_ndeg).collect();
    let shape = if lat.len() == 1 { Shape::Point } else { Shape::Line };
    check_shape(shape, (&lat, &lon), &drawing.space)?;
    if polygon {
      drawing.validate_rings()?;
    }
    Ok(drawing)
  }

  fn part(&mut self, part: &[Value], scale: Option<i64>, minimum: usize) -> Result<(), String> {
    if part.len() < minimum {
      return Err(format!("needs at least {minimum} positions"));
    }
    for (i, vertex) in part.iter().enumerate() {
      let axis = |n: usize| {
        vertex[n]
          .as_i64()
          .ok_or_else(|| format!("vertex {i} needs whole nanodegrees"))
      };
      let (lon_ndeg, lat_ndeg) = (axis(0)?, axis(1)?);
      if lat_ndeg.unsigned_abs() > 90_000_000_000
        && lon_ndeg.unsigned_abs() <= 90_000_000_000
        && lat_ndeg.unsigned_abs() <= 180_000_000_000
      {
        return Err(format!(
          "vertex {i} [{lon_ndeg},{lat_ndeg}] needs longitude then latitude in nanodegrees. Are the axes swapped?"
        ));
      }
      let width = vertex.as_array().map(Vec::len);
      if let Some(scale) = scale {
        let z = vertex[2]
          .as_i64()
          .and_then(|n| n.checked_mul(scale))
          .filter(|z| (-2_147_483_648_000..=2_147_483_647_000).contains(z));
        if z.is_none() && !vertex[2].is_null() {
          self.bad_height.get_or_insert(self.positions.len());
          self.invalid_heights += 1;
        }
        self.heights_um.push(z);
      }
      if width != Some(2) && !(scale.is_some() && width == Some(3)) {
        return Err(format!("vertex {i} has extra coordinates"));
      }
      self.positions.push(GridPosition { lat_ndeg, lon_ndeg });
      self.space.push(ecef(lat_ndeg, lon_ndeg));
    }
    self.ends.push(self.positions.len());
    Ok(())
  }

  fn parts(&self) -> impl Iterator<Item = &[Ecef]> {
    let mut start = 0;
    self.ends.iter().map(move |&end| {
      let part = &self.space[start..end];
      start = end;
      part
    })
  }

  pub(crate) fn length_um(&self) -> f64 {
    self
      .parts()
      .flat_map(|line| line.windows(2))
      .map(|pair| chord_m(pair[0], pair[1]))
      .sum::<f64>()
      * 1e6
  }

  fn rings(&self) -> impl Iterator<Item = Vec<PlanePoint>> {
    let frame = LocalFrame::at(self.positions[0]);
    self.parts().map(move |part| frame.project_all(part))
  }

  fn validate_rings(&self) -> Result<(), String> {
    let mut seen: Vec<Vec<PlanePoint>> = Vec::new();
    for (i, ring) in self.rings().enumerate() {
      if ring.first() == ring.last() || ring.windows(2).any(|p| p[0] == p[1]) || !meet_itself(&ring, true).is_empty() {
        return Err(format!("ring {i} repeats a corner or crosses itself"));
      }
      for (j, other) in seen.iter().enumerate() {
        if !meet((&ring, true), (other, true)).is_empty()
          || in_ring(other, ring[0]) != (j == 0)
          || in_ring(&ring, other[0])
        {
          return Err(format!(
            "hole {} must lie inside the shell and apart from other holes",
            i - 1
          ));
        }
      }
      seen.push(ring);
    }
    Ok(())
  }

  pub(crate) fn size_m2(&self) -> f64 {
    self
      .rings()
      .enumerate()
      .map(|(i, ring)| {
        let size = crate::fill::size_m2(&ring);
        if i == 0 { size } else { -size }
      })
      .sum()
  }

  pub(crate) fn holds(&self, at: Ecef) -> bool {
    if chord_m(self.space[0], at) > crate::grid::MAX_EXTENT_M {
      return false;
    }
    let point = LocalFrame::at(self.positions[0]).project(at);
    self.rings().enumerate().all(|(i, ring)| {
      i == 0 && in_ring(&ring, point)
        || i > 0
          && (!in_ring(&ring, point)
            || ring.iter().zip(ring.iter().cycle().skip(1)).any(|(&a, &b)| {
              crate::meet::side(a, b, point) == 0
                && (0..2).all(|k| a[k].min(b[k]) <= point[k] && point[k] <= a[k].max(b[k]))
            }))
    })
  }
}

fn array(value: &Value) -> Result<&[Value], String> {
  value
    .as_array()
    .map(Vec::as_slice)
    .ok_or_else(|| "expected a list".into())
}

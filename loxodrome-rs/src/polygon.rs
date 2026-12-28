//! Polygon ring validation and boundary densification.
//!
//! Rings enforce closure, orientation (CCW exterior, CW holes), and bounds.
//! Boundary sampling uses the polyline densifier; interior coverage grids are
//! deferred.

use crate::polyline::{DensificationOptions, FlattenedPolyline, collapse_duplicates, densify_multiline};
use crate::{GeodistError, Point, RingOrientation, VertexValidationError, geodesic_distance, hausdorff};

const RING_CLOSURE_TOLERANCE_DEG: f64 = 1e-9;

/// One exterior and zero or more holes. The comparison uses all the
/// outlines, with no samples in the filled interior. The constructor
/// checks ring order and one point per hole. Check topology separately.
#[derive(Debug, Clone, PartialEq)]
pub struct Polygon {
  pub(crate) exterior: Vec<Point>,
  pub(crate) holes: Vec<Vec<Point>>,
}

impl Polygon {
  /// Supply latitude, longitude in degrees. Repeat the first position.
  /// After removing consecutive repeats each ring needs at least four
  /// entries. The last coordinate may differ from the first by at most
  /// 10⁻⁹ degrees per axis. The code keeps this difference.
  ///
  /// Draw the exterior counterclockwise and holes clockwise on a flat
  /// longitude, latitude plot. The test does not unwrap the date line.
  /// A zero signed area counts as clockwise. Only a hole's first vertex
  /// is tested against the exterior. Edges may still cross and holes
  /// may overlap. Each hole adds a scan of the exterior.
  ///
  /// ```
  /// use loxodrome_rs::{Point, Polygon, hausdorff_boundary};
  /// let gate = Point::new(0.0, 0.0)?;
  /// let pond = Polygon::new(
  ///   vec![gate, Point::new(0.0, 0.001)?, Point::new(0.001, 0.0)?, gate],
  ///   vec![],
  /// )?;
  /// let same = hausdorff_boundary(&pond, &pond, Default::default())?;
  /// assert_eq!(same.distance().meters(), 0.0);
  /// # Ok::<(), loxodrome_rs::GeodistError>(())
  /// ```
  ///
  /// # Errors
  /// An invalid vertex, short or open ring, wrong orientation or failed
  /// first-point test. The last case gives [`GeodistError::InvalidBoundingBox`]
  /// with all four fields zero.
  pub fn new(exterior: Vec<Point>, holes: Vec<Vec<Point>>) -> Result<Self, GeodistError> {
    let exterior = normalize_ring(exterior, RingOrientation::CounterClockwise, None)?;
    let mut normalized_holes = Vec::with_capacity(holes.len());

    for (idx, hole) in holes.into_iter().enumerate() {
      let normalized = normalize_ring(hole, RingOrientation::Clockwise, Some(idx + 1))?;
      ensure_hole_inside_exterior(&normalized, &exterior)?;
      normalized_holes.push(normalized);
    }

    Ok(Self {
      exterior,
      holes: normalized_holes,
    })
  }

  /// Part zero is the exterior. Holes follow in input order. The cap
  /// covers all rings together, including repeated closing positions.
  ///
  /// # Errors
  /// As for [`densify_multiline`](crate::densify_multiline).
  ///
  /// # Panics
  /// Extreme steps can overflow counts as in [`densify_multiline`](crate::densify_multiline).
  pub fn densify_boundaries(&self, options: DensificationOptions) -> Result<FlattenedPolyline, GeodistError> {
    let mut parts = Vec::with_capacity(1 + self.holes.len());
    parts.push(self.exterior.clone());
    parts.extend(self.holes.iter().cloned());
    densify_multiline(&parts, options)
  }
}

/// Farthest source sample and its nearest target across all rings.
/// Each index is local to the sampled ring, starting at zero.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct BoundaryDirectedWitness {
  distance: crate::Distance,
  source_part: usize,
  source_index: usize,
  target_part: usize,
  target_index: usize,
  source_coord: Point,
  target_coord: Point,
}

impl BoundaryDirectedWitness {
  /// Largest nearest-neighbour distance from the source in metres.
  pub const fn distance(&self) -> crate::Distance {
    self.distance
  }

  /// Zero-based ring (0 exterior, then holes) of the farthest sample.
  pub const fn source_part(&self) -> usize {
    self.source_part
  }

  /// Zero-based farthest sample within its part after sampling.
  pub const fn source_index(&self) -> usize {
    self.source_index
  }

  /// Zero-based ring (0 exterior, then holes) of the nearest sample.
  pub const fn target_part(&self) -> usize {
    self.target_part
  }

  /// Zero-based nearest sample within its part after sampling.
  pub const fn target_index(&self) -> usize {
    self.target_index
  }

  /// Latitude and longitude in degrees of the farthest sample, possibly between
  /// vertices.
  pub const fn source_coord(&self) -> Point {
    self.source_coord
  }

  /// Latitude and longitude in degrees of the nearest sample, possibly between
  /// vertices.
  pub const fn target_coord(&self) -> Point {
    self.target_coord
  }
}

/// Keep both directions. Different holes can account for each maximum.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct BoundaryHausdorffWitness {
  distance: crate::Distance,
  a_to_b: BoundaryDirectedWitness,
  b_to_a: BoundaryDirectedWitness,
}

impl BoundaryHausdorffWitness {
  /// Greater of the two directed maxima in metres. Both witnesses survive a
  /// tie.
  pub const fn distance(&self) -> crate::Distance {
    self.distance
  }

  /// Use a source index in the first input and a target index in the second.
  pub const fn a_to_b(&self) -> BoundaryDirectedWitness {
    self.a_to_b
  }

  /// Reverse the roles. The source belongs to the second input.
  pub const fn b_to_a(&self) -> BoundaryDirectedWitness {
    self.b_to_a
  }
}

/// Larger of the two [`hausdorff_boundary_directed`] distances in metres.
/// Both passes resample both polygons. The cap applies per polygon.
///
/// # Errors
/// Either directed comparison fails.
///
/// # Panics
/// As for [`Polygon::densify_boundaries`].
pub fn hausdorff_boundary(
  a: &Polygon,
  b: &Polygon,
  options: DensificationOptions,
) -> Result<BoundaryHausdorffWitness, GeodistError> {
  let directed = hausdorff_boundary_directed(a, b, options)?;
  let reverse = hausdorff_boundary_directed(b, a, options)?;
  let distance = crate::Distance::from_meters(directed.distance().meters().max(reverse.distance().meters()))?;

  Ok(BoundaryHausdorffWitness {
    distance,
    a_to_b: directed,
    b_to_a: reverse,
  })
}

/// For each outline sample of `a` take the nearest outline sample of
/// `b` on the default sphere. Return the largest distance. All rings
/// compete equally. See [`crate::hausdorff`] for ties and search costs.
///
/// # Errors
/// A sampling failure or invalid distance.
///
/// # Panics
/// As for [`Polygon::densify_boundaries`].
pub fn hausdorff_boundary_directed(
  a: &Polygon,
  b: &Polygon,
  options: DensificationOptions,
) -> Result<BoundaryDirectedWitness, GeodistError> {
  let samples_a = a.densify_boundaries(options)?;
  let samples_b = b.densify_boundaries(options)?;

  let witness = hausdorff::hausdorff_directed(samples_a.samples(), samples_b.samples())?;
  let (source_part, source_index) = samples_a.part_and_index(witness.origin_index())?;
  let (target_part, target_index) = samples_b.part_and_index(witness.candidate_index())?;

  let source_coord = samples_a.samples()[witness.origin_index()];
  let target_coord = samples_b.samples()[witness.candidate_index()];

  let distance = geodesic_distance(source_coord, target_coord)?;

  Ok(BoundaryDirectedWitness {
    distance,
    source_part,
    source_index,
    target_part,
    target_index,
    source_coord,
    target_coord,
  })
}

fn normalize_ring(
  ring: Vec<Point>,
  expected_orientation: RingOrientation,
  part_index: Option<usize>,
) -> Result<Vec<Point>, GeodistError> {
  validate_vertices(&ring, part_index)?;
  let deduped = collapse_duplicates(&ring);
  if deduped.len() < 4 {
    return Err(GeodistError::DegeneratePolyline { part_index });
  }

  ensure_closed(&deduped, part_index)?;
  ensure_orientation(&deduped, expected_orientation, part_index)?;
  Ok(deduped)
}

fn validate_vertices(vertices: &[Point], part_index: Option<usize>) -> Result<(), GeodistError> {
  for (index, vertex) in vertices.iter().enumerate() {
    if !vertex.lat.is_finite()
      || vertex.lat < crate::constants::MIN_LAT_DEGREES
      || vertex.lat > crate::constants::MAX_LAT_DEGREES
    {
      return Err(GeodistError::InvalidVertex {
        part_index,
        vertex_index: index,
        error: VertexValidationError::Latitude(vertex.lat),
      });
    }

    if !vertex.lon.is_finite()
      || vertex.lon < crate::constants::MIN_LON_DEGREES
      || vertex.lon > crate::constants::MAX_LON_DEGREES
    {
      return Err(GeodistError::InvalidVertex {
        part_index,
        vertex_index: index,
        error: VertexValidationError::Longitude(vertex.lon),
      });
    }
  }
  Ok(())
}

fn ensure_closed(vertices: &[Point], part_index: Option<usize>) -> Result<(), GeodistError> {
  let first = vertices
    .first()
    .ok_or(GeodistError::DegeneratePolyline { part_index })?;
  let last = vertices.last().expect("non-empty after check");
  let lat_delta = (first.lat - last.lat).abs();
  let lon_delta = (first.lon - last.lon).abs();
  if lat_delta > RING_CLOSURE_TOLERANCE_DEG || lon_delta > RING_CLOSURE_TOLERANCE_DEG {
    return Err(GeodistError::DegeneratePolyline { part_index });
  }
  Ok(())
}

fn ensure_orientation(
  vertices: &[Point],
  expected: RingOrientation,
  part_index: Option<usize>,
) -> Result<(), GeodistError> {
  let area2 = signed_area(vertices);
  let is_ccw = area2 > 0.0;
  match expected {
    RingOrientation::CounterClockwise if !is_ccw => Err(GeodistError::InvalidRingOrientation {
      part_index,
      expected: RingOrientation::CounterClockwise,
      got: RingOrientation::Clockwise,
    }),
    RingOrientation::Clockwise if is_ccw => Err(GeodistError::InvalidRingOrientation {
      part_index,
      expected: RingOrientation::Clockwise,
      got: RingOrientation::CounterClockwise,
    }),
    _ => Ok(()),
  }
}

fn ensure_hole_inside_exterior(hole: &[Point], exterior: &[Point]) -> Result<(), GeodistError> {
  // Use first vertex as a witness; rings are simple in this increment.
  let witness = hole
    .first()
    .ok_or(GeodistError::DegeneratePolyline { part_index: None })?;
  if point_in_ring(witness, exterior) {
    Ok(())
  } else {
    Err(GeodistError::InvalidBoundingBox {
      min_lat: 0.0,
      max_lat: 0.0,
      min_lon: 0.0,
      max_lon: 0.0,
    })
  }
}

fn point_in_ring(point: &Point, ring: &[Point]) -> bool {
  let mut intersects = false;
  for edge in ring.windows(2) {
    let (p1, p2) = (edge[0], edge[1]);
    let intersects_edge = ((p1.lat > point.lat) != (p2.lat > point.lat))
      && (point.lon < (p2.lon - p1.lon) * (point.lat - p1.lat) / (p2.lat - p1.lat + f64::EPSILON) + p1.lon);
    if intersects_edge {
      intersects = !intersects;
    }
  }
  intersects
}

fn signed_area(vertices: &[Point]) -> f64 {
  let mut sum = 0.0;
  for window in vertices.windows(2) {
    let (x1, y1) = (window[0].lon, window[0].lat);
    let (x2, y2) = (window[1].lon, window[1].lat);
    sum += x1 * y2 - x2 * y1;
  }
  sum
}

#[cfg(test)]
mod tests {
  use super::*;

  fn ccw_square() -> Vec<Point> {
    vec![
      Point::new(0.0, 0.0).unwrap(),
      Point::new(0.0, 1.0).unwrap(),
      Point::new(1.0, 1.0).unwrap(),
      Point::new(1.0, 0.0).unwrap(),
      Point::new(0.0, 0.0).unwrap(),
    ]
  }

  fn cw_square() -> Vec<Point> {
    vec![
      Point::new(0.0, 0.0).unwrap(),
      Point::new(1.0, 0.0).unwrap(),
      Point::new(1.0, 1.0).unwrap(),
      Point::new(0.0, 1.0).unwrap(),
      Point::new(0.0, 0.0).unwrap(),
    ]
  }

  #[test]
  fn rejects_unclosed_ring() {
    let mut ring = ccw_square();
    ring.pop();
    let result = Polygon::new(ring, vec![]);
    assert!(matches!(result, Err(GeodistError::DegeneratePolyline { .. })));
  }

  #[test]
  fn rejects_wrong_orientation() {
    let exterior = cw_square();
    let result = Polygon::new(exterior, vec![]);
    assert!(matches!(result, Err(GeodistError::InvalidRingOrientation { .. })));
  }

  #[test]
  fn rejects_hole_outside_exterior() {
    let exterior = ccw_square();
    let mut hole = cw_square();
    hole.iter_mut().for_each(|p| p.lat += 5.0);
    let result = Polygon::new(exterior, vec![hole]);
    assert!(matches!(result, Err(GeodistError::InvalidBoundingBox { .. })));
  }

  #[test]
  fn accepts_ccw_exterior_and_cw_hole() {
    let exterior = ccw_square();
    let hole = cw_square();
    let polygon = Polygon::new(exterior.clone(), vec![hole.clone()]).unwrap();
    let samples = polygon
      .densify_boundaries(DensificationOptions {
        max_segment_length_m: Some(1_000.0),
        max_segment_angle_deg: None,
        sample_cap: 10_000,
      })
      .unwrap();
    assert_eq!(samples.part_offsets().len(), 3);
  }

  #[test]
  fn boundary_hausdorff_maps_part_indices() {
    let exterior = ccw_square();
    let hole = cw_square();
    let polygon = Polygon::new(exterior.clone(), vec![hole.clone()]).unwrap();
    let shifted = Polygon::new(
      exterior
        .iter()
        .map(|p| Point::new(p.lat, p.lon + 2.0).unwrap())
        .collect(),
      vec![hole.iter().map(|p| Point::new(p.lat, p.lon + 2.0).unwrap()).collect()],
    )
    .unwrap();

    let witness = hausdorff_boundary(
      &polygon,
      &shifted,
      DensificationOptions {
        max_segment_length_m: Some(1_000_000.0),
        max_segment_angle_deg: None,
        sample_cap: 50_000,
      },
    )
    .unwrap();

    assert_eq!(witness.a_to_b().source_part(), 0);
    assert_eq!(witness.b_to_a().source_part(), 0);
  }
}

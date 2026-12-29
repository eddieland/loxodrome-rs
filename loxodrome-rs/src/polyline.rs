//! Polyline and MultiLineString sampling helpers.
//!
//! Callers supply at least one spacing knob and a sample cap, vertices are
//! validated in order, and consecutive duplicates collapse before sampling to
//! keep indices deterministic.

use std::alloc::Layout;
use std::f64::consts::PI;

use crate::constants::EARTH_RADIUS_METERS;
use crate::distance::{great_circle_angle_rad, initial_direction};
use crate::{GeodistError, Point, VertexValidationError};

/// Split each nonzero spherical arc into equal angles. For each positive
/// step take the ceiling of length divided by step in matching units.
/// Use the larger subdivision count, at least one. Defaults are 100 m,
/// 0.1° and 50,000 samples. The metre step always uses the default
/// sphere, even for an ellipsoidal comparison.
///
/// Supply at least one step. Each supplied step must be finite and
/// positive. Use `None` to disable one. The minimum per part is one
/// sample for the start and one for each nonzero arc's end. Comparisons
/// check both inputs before sampling and report the larger count for
/// the requested spacing and the larger minimum. A count within the cap
/// can still exceed available storage.
///
/// ```
/// use loxodrome_rs::{DensificationOptions, Point, densify_polyline};
/// let path = [Point::new(0.0, 0.0)?, Point::new(0.0, 0.001)?];
/// let opts = DensificationOptions {
///   max_segment_length_m: Some(50.0),
///   max_segment_angle_deg: None,
///   sample_cap: 4,
/// };
/// assert_eq!(densify_polyline(&path, opts)?.len(), 4);
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct DensificationOptions {
  /// Arc spacing in metres. `None` leaves only the angle constraint.
  pub max_segment_length_m: Option<f64>,
  /// Central angle in degrees. `None` leaves only the metre constraint.
  pub max_segment_angle_deg: Option<f64>,
  /// Budget for all parts of one input, including endpoints.
  /// Clipping happens later. Leave room for one plus the sum of the
  /// subdivision counts per part.
  pub sample_cap: usize,
}

trait SegmentGeometry {
  type SegmentData: Copy;

  fn describe_segment(
    &self,
    start: Point,
    end: Point,
    options: &DensificationOptions,
    start_index: usize,
  ) -> Result<Option<SegmentDescriptor<Self::SegmentData>>, GeodistError>;

  fn interpolate_segment(
    &self,
    start: Point,
    end: Point,
    descriptor: &SegmentDescriptor<Self::SegmentData>,
    samples: &mut Vec<Point>,
  );
}

impl Default for DensificationOptions {
  fn default() -> Self {
    Self {
      max_segment_length_m: Some(100.0),
      max_segment_angle_deg: Some(0.1),
      sample_cap: 50_000,
    }
  }
}

impl DensificationOptions {
  pub(crate) fn validate(&self) -> Result<(), GeodistError> {
    let cap = self.sample_cap;
    if self.max_segment_length_m.is_none() && self.max_segment_angle_deg.is_none() {
      return Err(GeodistError::MissingDensificationKnob { cap });
    }
    let invalid = |step: Option<f64>| step.is_some_and(|value| !value.is_finite() || value <= 0.0);
    let fields = match (invalid(self.max_segment_length_m), invalid(self.max_segment_angle_deg)) {
      (true, true) => "max_segment_length_m and max_segment_angle_deg",
      (true, false) => "max_segment_length_m",
      (false, true) => "max_segment_angle_deg",
      (false, false) => return Ok(()),
    };
    Err(GeodistError::InvalidDensificationStep { fields, cap })
  }
}

/// Samples in part order, with offsets into one contiguous allocation.
/// Clipping retains the part numbers but renumbers samples within them.
#[derive(Debug, Clone, PartialEq)]
pub struct FlattenedPolyline {
  samples: Vec<Point>,
  part_offsets: Vec<usize>,
}

impl FlattenedPolyline {
  /// Borrow the generated positions in order, including inserted points.
  pub fn samples(&self) -> &[Point] {
    &self.samples
  }

  /// Total sample count across parts after any clipping.
  pub const fn len(&self) -> usize {
    self.samples.len()
  }

  /// True only when no samples remain across all parts. Public clipping
  /// returns an error before handing back such a result.
  pub const fn is_empty(&self) -> bool {
    self.samples.is_empty()
  }

  /// Count original parts including those left empty by a clip.
  pub const fn part_count(&self) -> usize {
    self.part_offsets.len().saturating_sub(1)
  }

  /// Half-open bounds for each part. The last entry equals [`Self::len`].
  /// Adjacent equal entries mean no surviving samples in that part.
  pub fn part_offsets(&self) -> &[usize] {
    &self.part_offsets
  }

  /// Scan the offsets for the zero-based part and index within that part.
  /// Both refer to the current samples.
  ///
  /// # Errors
  /// [`GeodistError::InvalidDistance`] carries the index as `f64`
  /// when it is at least [`Self::len`].
  pub fn part_and_index(&self, flat_index: usize) -> Result<(usize, usize), GeodistError> {
    if flat_index >= self.samples.len() {
      return Err(GeodistError::InvalidDistance(flat_index as f64));
    }

    for window in self.part_offsets.windows(2).enumerate() {
      let part = window.0;
      let start = window.1[0];
      let end = window.1[1];

      if flat_index < end {
        return Ok((part, flat_index - start));
      }
    }

    Err(GeodistError::InvalidDistance(flat_index as f64))
  }

  /// Copy the samples inside or on the box in linear time. Keep the
  /// part order. No crossing points are added at the box edges, so
  /// a segment can cross the entire box without leaving a sample.
  ///
  /// # Errors
  /// [`GeodistError::EmptyPointSet`] if nothing survives.
  pub fn clip(&self, bounding_box: &crate::BoundingBox) -> Result<Self, GeodistError> {
    let mut filtered = Vec::new();
    let mut offsets = Vec::with_capacity(self.part_offsets.len());
    offsets.push(0);
    let mut running_total = 0usize;

    for window in self.part_offsets.windows(2) {
      let start = window[0];
      let end = window[1];
      let part_slice = &self.samples[start..end];
      let mut kept: Vec<Point> = part_slice
        .iter()
        .copied()
        .filter(|point| bounding_box.contains(point))
        .collect();
      running_total += kept.len();
      offsets.push(running_total);
      filtered.append(&mut kept);
    }

    if filtered.is_empty() {
      return Err(GeodistError::EmptyPointSet);
    }

    Ok(Self {
      samples: filtered,
      part_offsets: offsets,
    })
  }
}

/// Sample successive short great-circle arcs, retaining the ends of
/// nonzero arcs. Exact consecutive duplicate coordinates collapse.
/// Distinct coordinates for one physical point can leave just one
/// sample. At a vanishing antipodal tangent the calculation starts
/// north. Work and storage scale with input and output combined.
/// See [`DensificationOptions`] for rounding and limits.
///
/// # Errors
/// Missing or invalid spacing, an invalid vertex, fewer than two
/// coordinates after deduplication, or more samples than the cap or
/// vector can hold. The cap includes the first sample.
pub fn densify_polyline(vertices: &[Point], options: DensificationOptions) -> Result<Vec<Point>, GeodistError> {
  options.validate()?;
  let vertices = validate_polyline(vertices, None)?;
  let segments = build_segments(&vertices, &options, &GreatCircleGeometry)?;
  let count = SampleCount::for_part(&segments);
  let minimum = count.check(options.sample_cap)?;
  let mut samples = sample_buffer(count.expected, minimum)?;
  append_samples(&mut samples, &segments, &vertices, &GreatCircleGeometry);
  Ok(samples)
}

/// Sample each path separately as in [`densify_polyline`].
/// No edge joins two parts. Count all parts before allocating the
/// samples. A cap error gives the total and the first part over budget.
///
/// ```
/// use loxodrome_rs::{BoundingBox, Point, densify_multiline};
/// let a = vec![Point::new(0.0, 2.0)?, Point::new(0.0, 2.0001)?];
/// let b = vec![Point::new(0.0, 0.0)?, Point::new(0.0, 0.0001)?];
/// let walk = densify_multiline(&[a, b], Default::default())?;
/// let kept = walk.clip(&BoundingBox::new(-1.0, 1.0, -1.0, 1.0)?)?;
/// assert_eq!(kept.part_offsets(), &[0, 0, 2]);
/// assert_eq!(kept.part_and_index(0)?, (1, 0));
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
///
/// # Errors
/// An empty list or a bad part as in [`densify_polyline`].
/// The cap covers the whole list, even for zero-length arcs.
pub fn densify_multiline(
  parts: &[Vec<Point>],
  options: DensificationOptions,
) -> Result<FlattenedPolyline, GeodistError> {
  densify_parts(parts, options)
}

pub fn densify_parts<'a>(
  parts: impl IntoIterator<Item = &'a Vec<Point>>,
  options: DensificationOptions,
) -> Result<FlattenedPolyline, GeodistError> {
  let plan = SamplingPlan::new(parts, options)?;
  let minimum = plan.count.check(options.sample_cap)?;
  plan.sample(minimum, None)
}

pub fn densify_pair<'a>(
  a: impl IntoIterator<Item = &'a Vec<Point>>,
  b: impl IntoIterator<Item = &'a Vec<Point>>,
  options: DensificationOptions,
  bounding_box: Option<&crate::BoundingBox>,
) -> Result<(FlattenedPolyline, FlattenedPolyline), GeodistError> {
  let a = SamplingPlan::new(a, options)?;
  let b = SamplingPlan::new(b, options)?;
  // Each input gets the same budget. Check both before allocating either.
  let mut count = if a.count.expected >= b.count.expected {
    a.count
  } else {
    b.count
  };
  count.minimum = a.count.minimum.max(b.count.minimum);
  let minimum = count.check(options.sample_cap)?;
  Ok((a.sample(minimum, bounding_box)?, b.sample(minimum, bounding_box)?))
}

struct SamplingPlan {
  parts: Vec<(Vec<Point>, Vec<SegmentDescriptor<f64>>)>,
  offsets: Vec<usize>,
  count: SampleCount,
}

impl SamplingPlan {
  fn new<'a>(
    parts: impl IntoIterator<Item = &'a Vec<Point>>,
    options: DensificationOptions,
  ) -> Result<Self, GeodistError> {
    options.validate()?;
    let parts = parts.into_iter();
    let mut prepared = Vec::with_capacity(parts.size_hint().0);
    let mut offsets = Vec::with_capacity(parts.size_hint().0 + 1);
    offsets.push(0);
    let mut count = SampleCount::default();
    for (part_index, part) in parts.enumerate() {
      let vertices = validate_polyline(part, Some(part_index))?;
      let segments = build_segments(&vertices, &options, &GreatCircleGeometry)?;
      let part_count = SampleCount::for_part(&segments);
      count.expected = count.expected.saturating_add(part_count.expected);
      count.minimum += part_count.minimum;
      if count.expected > options.sample_cap && count.part_index.is_none() {
        count.part_index = Some(part_index);
      }
      offsets.push(count.expected);
      prepared.push((vertices, segments));
    }
    if prepared.is_empty() {
      return Err(GeodistError::DegeneratePolyline { part_index: None });
    }
    Ok(Self {
      parts: prepared,
      offsets,
      count,
    })
  }

  fn sample(
    self,
    minimum: usize,
    bounding_box: Option<&crate::BoundingBox>,
  ) -> Result<FlattenedPolyline, GeodistError> {
    let mut samples = sample_buffer(self.count.expected, minimum)?;
    for (vertices, segments) in self.parts {
      append_samples(&mut samples, &segments, &vertices, &GreatCircleGeometry);
    }
    let path = FlattenedPolyline {
      samples,
      part_offsets: self.offsets,
    };
    match bounding_box {
      Some(bbox) => path.clip(bbox),
      None => Ok(path),
    }
  }
}

#[derive(Debug, Clone, Copy)]
struct SegmentDescriptor<G> {
  start_index: usize,
  end_index: usize,
  split_count: usize,
  geometry: G,
}

fn build_segments<G: SegmentGeometry>(
  vertices: &[Point],
  options: &DensificationOptions,
  geometry: &G,
) -> Result<Vec<SegmentDescriptor<G::SegmentData>>, GeodistError> {
  let mut segments = Vec::with_capacity(vertices.len().saturating_sub(1));

  for (index, window) in vertices.windows(2).enumerate() {
    let start = window[0];
    let end = window[1];

    if let Some(descriptor) = geometry.describe_segment(start, end, options, index)? {
      segments.push(descriptor);
    }
  }

  Ok(segments)
}

#[derive(Clone, Copy, Default)]
struct SampleCount {
  expected: usize,
  minimum: usize,
  part_index: Option<usize>,
}

impl SampleCount {
  fn for_part<T>(segments: &[SegmentDescriptor<T>]) -> Self {
    // The first point and each nonzero arc's end survive any spacing.
    // A single split count can already have saturated at usize::MAX.
    Self {
      expected: segments
        .iter()
        .fold(1usize, |n, segment| n.saturating_add(segment.split_count)),
      minimum: 1 + segments.len(),
      part_index: None,
    }
  }

  const fn check(self, cap: usize) -> Result<usize, GeodistError> {
    let Self {
      expected,
      minimum,
      part_index,
    } = self;
    if Layout::array::<Point>(expected).is_err() {
      return Err(GeodistError::SampleStorageExceeded { minimum });
    }
    if expected > cap {
      return Err(GeodistError::SampleCapExceeded {
        expected,
        minimum,
        cap,
        part_index,
      });
    }
    Ok(minimum)
  }
}

fn sample_buffer(expected: usize, minimum: usize) -> Result<Vec<Point>, GeodistError> {
  let mut samples = Vec::new();
  samples
    .try_reserve_exact(expected)
    .map_err(|_allocation| GeodistError::SampleStorageExceeded { minimum })?;
  Ok(samples)
}

fn append_samples<G: SegmentGeometry>(
  samples: &mut Vec<Point>,
  segments: &[SegmentDescriptor<G::SegmentData>],
  vertices: &[Point],
  geometry: &G,
) {
  let first = segments.first().map_or(0, |segment| segment.start_index);
  samples.push(vertices[first]);
  for segment in segments {
    let start = vertices[segment.start_index];
    let end = vertices[segment.end_index];
    geometry.interpolate_segment(start, end, segment, samples);
  }
}

#[derive(Debug, Clone, Copy)]
struct GreatCircleGeometry;

impl GreatCircleGeometry {
  fn segment_split_count(distance_m: f64, central_angle_rad: f64, options: &DensificationOptions) -> usize {
    let mut splits = 1usize;

    if let Some(max_length) = options.max_segment_length_m {
      let parts = (distance_m / max_length).ceil() as usize;
      splits = splits.max(parts);
    }

    if let Some(max_angle) = options.max_segment_angle_deg {
      let central_angle_deg = central_angle_rad * (180.0 / PI);
      let parts = (central_angle_deg / max_angle).ceil() as usize;
      splits = splits.max(parts);
    }

    splits
  }

  fn interpolate_segment(
    start: Point,
    end: Point,
    central_angle_rad: f64,
    split_count: usize,
    points: &mut Vec<Point>,
  ) {
    if split_count == 1 {
      points.push(end);
      return;
    }

    // Rotate from the start along the initial tangent. Weighting the
    // endpoints by 1 / sin(angle) is unstable near a half turn.
    let (sin_lat, cos_lat) = start.lat.to_radians().sin_cos();
    let (east, north) = initial_direction(start, end, central_angle_rad);
    let norm = east.hypot(north);
    let (east, north) = (east / norm, north / norm);
    for step in 1..split_count {
      let fraction = step as f64 / split_count as f64;
      let (sin_arc, cos_arc) = (fraction * central_angle_rad).sin_cos();
      let x = cos_lat * cos_arc - sin_lat * north * sin_arc;
      let y = east * sin_arc;
      let z = sin_lat * cos_arc + cos_lat * north * sin_arc;
      let lat = z.atan2(x.hypot(y)).to_degrees();
      let mut lon = start.lon + y.atan2(x).to_degrees();
      if lon.abs() > 180.0 {
        lon -= 360_f64.copysign(lon);
      }
      points.push(Point::new_unchecked(lat, lon));
    }
    points.push(end);
  }
}

impl SegmentGeometry for GreatCircleGeometry {
  type SegmentData = f64;

  fn describe_segment(
    &self,
    start: Point,
    end: Point,
    options: &DensificationOptions,
    start_index: usize,
  ) -> Result<Option<SegmentDescriptor<Self::SegmentData>>, GeodistError> {
    let central_angle_rad = great_circle_angle_rad(start, end);
    let distance = EARTH_RADIUS_METERS * central_angle_rad;

    // Skip zero-length segments while preserving ordering.
    if distance == 0.0 {
      return Ok(None);
    }

    let split_count = Self::segment_split_count(distance, central_angle_rad, options);

    Ok(Some(SegmentDescriptor {
      start_index,
      end_index: start_index + 1,
      split_count,
      geometry: central_angle_rad,
    }))
  }

  fn interpolate_segment(
    &self,
    start: Point,
    end: Point,
    descriptor: &SegmentDescriptor<Self::SegmentData>,
    samples: &mut Vec<Point>,
  ) {
    Self::interpolate_segment(start, end, descriptor.geometry, descriptor.split_count, samples);
  }
}

/// Collapse consecutive duplicate vertices while preserving order.
///
/// Intended as a preprocessing step before sampling so zero-length segments do
/// not inflate counts or produce ambiguous offsets.
pub fn collapse_duplicates(vertices: &[Point]) -> Vec<Point> {
  let mut deduped = Vec::with_capacity(vertices.len());
  let mut last: Option<Point> = None;

  for &vertex in vertices {
    if last != Some(vertex) {
      deduped.push(vertex);
      last = Some(vertex);
    }
  }

  deduped
}

/// Validate polyline vertices and collapse consecutive duplicates.
///
/// Ensures all vertices fall within valid latitude/longitude ranges and that
/// the resulting polyline retains at least two distinct vertices. Returns the
/// deduplicated vertices for downstream sampling.
pub fn validate_polyline(vertices: &[Point], part_index: Option<usize>) -> Result<Vec<Point>, GeodistError> {
  let validator = VertexValidator::new(part_index);
  validator.check_vertices(vertices)?;
  let deduped = collapse_duplicates(vertices);

  if deduped.len() < 2 {
    return Err(GeodistError::DegeneratePolyline { part_index });
  }

  Ok(deduped)
}

struct VertexValidator {
  part_index: Option<usize>,
}

impl VertexValidator {
  const fn new(part_index: Option<usize>) -> Self {
    Self { part_index }
  }

  fn check_vertices(&self, vertices: &[Point]) -> Result<(), GeodistError> {
    for (index, vertex) in vertices.iter().enumerate() {
      if !vertex.lat.is_finite()
        || vertex.lat < crate::constants::MIN_LAT_DEGREES
        || vertex.lat > crate::constants::MAX_LAT_DEGREES
      {
        return Err(GeodistError::InvalidVertex {
          part_index: self.part_index,
          vertex_index: index,
          error: VertexValidationError::Latitude(vertex.lat),
        });
      }

      if !vertex.lon.is_finite()
        || vertex.lon < crate::constants::MIN_LON_DEGREES
        || vertex.lon > crate::constants::MAX_LON_DEGREES
      {
        return Err(GeodistError::InvalidVertex {
          part_index: self.part_index,
          vertex_index: index,
          error: VertexValidationError::Longitude(vertex.lon),
        });
      }
    }
    Ok(())
  }
}

#[cfg(test)]
mod tests {
  use super::*;
  use crate::{Point, geodesic_distance};

  #[test]
  fn samples_the_shorter_arc_near_the_antipode() {
    let options = DensificationOptions {
      max_segment_length_m: None,
      max_segment_angle_deg: Some(61.0),
      sample_cap: 10,
    };
    let origin = Point::new(0.0, 0.0).unwrap();
    for lon in [179.999_999, -179.999_999] {
      let end = Point::new(0.0, lon).unwrap();
      let samples = densify_polyline(&[origin, end], options).unwrap();
      assert_eq!(samples.len(), 4);
      for (i, p) in samples.iter().enumerate() {
        assert!(
          p.lat.abs() < 1e-10 && (p.lon - lon * i as f64 / 3.0).abs() < 1e-10,
          "{samples:?}"
        );
      }
    }
    // Just short of the antipode along a meridian, and exactly opposite.
    for end in [Point::new(1e-10, 180.0).unwrap(), Point::new(0.0, 180.0).unwrap()] {
      let samples = densify_polyline(&[origin, end], options).unwrap();
      assert_eq!(samples.len(), 4);
      for pair in samples.windows(2) {
        let gap_m = geodesic_distance(pair[0], pair[1]).unwrap().meters();
        assert!(gap_m <= EARTH_RADIUS_METERS * 61_f64.to_radians(), "{samples:?}");
      }
      assert!((samples[1].lat - 60.0).abs() < 1e-9);
    }
  }

  #[test]
  fn every_enabled_step_must_be_finite_and_positive() {
    let line = [Point::new(0., 0.).unwrap(), Point::new(0., 1.).unwrap()];
    for step in [0., -1., f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
      for (field, length, angle) in [
        ("max_segment_length_m", Some(step), None),
        ("max_segment_angle_deg", Some(100.), Some(step)),
        ("max_segment_length_m and max_segment_angle_deg", Some(step), Some(step)),
      ] {
        let opts = DensificationOptions {
          max_segment_length_m: length,
          max_segment_angle_deg: angle,
          ..Default::default()
        };
        let err = densify_polyline(&line, opts).unwrap_err();
        assert_eq!(
          err.to_string(),
          format!("invalid {field}. Each step must be finite and positive. Samples must fit sample_cap=50000")
        );
        assert_eq!(densify_multiline(&[line.to_vec()], opts), Err(err));
        let corrected = DensificationOptions {
          max_segment_length_m: length.map(|_| 100.),
          max_segment_angle_deg: angle.map(|_| 1.),
          ..opts
        };
        assert!(densify_polyline(&line, corrected).is_ok());
      }
    }
  }

  #[test]
  fn a_collapsed_arc_still_needs_one_sample() {
    let line = [Point::new(90., 0.).unwrap(), Point::new(90., 10.).unwrap()];
    let mut opts = DensificationOptions {
      sample_cap: 0,
      ..Default::default()
    };
    let err = densify_polyline(&line, opts).unwrap_err();
    assert_eq!(
      err,
      GeodistError::SampleCapExceeded {
        expected: 1,
        minimum: 1,
        cap: 0,
        part_index: None
      }
    );
    assert_eq!(err.to_string(), "sample_cap=0 cannot hold the minimum of 1 sample");
    opts.sample_cap = 1;
    assert_eq!(densify_polyline(&line, opts).unwrap(), [line[0]]);
    assert_eq!(
      densify_multiline(&[line.to_vec(), line.to_vec()], opts).unwrap_err(),
      GeodistError::SampleCapExceeded {
        expected: 2,
        minimum: 2,
        cap: 1,
        part_index: Some(1)
      }
    );
  }

  #[test]
  fn cap_counts_all_parts_even_when_arcs_collapse() {
    let pole = vec![Point::new(90., 0.).unwrap(), Point::new(90., 10.).unwrap()];
    let parts = vec![pole; 3];
    let mut opts = DensificationOptions {
      sample_cap: 1,
      ..Default::default()
    };
    let error = densify_multiline(&parts, opts).unwrap_err();
    assert_eq!(
      error,
      GeodistError::SampleCapExceeded {
        expected: 3,
        minimum: 3,
        cap: 1,
        part_index: Some(1)
      }
    );
    assert_eq!(
      error.to_string(),
      "sample_cap=1 cannot hold the minimum of 3 samples (part 1 exceeds the cap first)"
    );
    opts.sample_cap = 3;
    assert_eq!(densify_multiline(&parts, opts).unwrap().len(), 3);
  }

  #[test]
  fn cap_errors_report_the_count_without_recommending_an_allocation() {
    let line = [Point::new(0., 0.).unwrap(), Point::new(0., 1.).unwrap()];
    let mut opts = DensificationOptions {
      max_segment_length_m: Some(100.),
      max_segment_angle_deg: None,
      sample_cap: 2,
    };
    let error = densify_polyline(&line, opts).unwrap_err();
    assert_eq!(
      error.to_string(),
      "sample_cap=2 cannot hold 1113 samples at this spacing. Any spacing needs at least 2 samples"
    );
    opts.sample_cap = 1113;
    assert_eq!(densify_polyline(&line, opts).unwrap().len(), 1113);

    // This count fits a 64-bit vector layout. Never try to allocate it.
    if usize::BITS == 64 {
      opts.sample_cap = 2;
      opts.max_segment_length_m = Some(1e-12);
      let large = densify_polyline(&line, opts).unwrap_err();
      let expected = (geodesic_distance(line[0], line[1]).unwrap().meters() / 1e-12).ceil() as usize + 1;
      assert_eq!(
        large.to_string(),
        format!("sample_cap=2 cannot hold {expected} samples at this spacing. Any spacing needs at least 2 samples")
      );
    }
  }

  #[test]
  fn impossible_sample_counts_fail_before_allocation() {
    let a = Point::new(0., 0.).unwrap();
    let b = Point::new(0., 1.).unwrap();
    for (length, angle, cap) in [
      (1e-14, None, 1),
      (1e-14, None, 2),
      (2e-14, None, 2),
      (1e-14, Some(f64::MAX), 2),
      (1e-300, None, 2),
      (1e-300, None, usize::MAX),
    ] {
      let opts = DensificationOptions {
        max_segment_length_m: Some(length),
        max_segment_angle_deg: angle,
        sample_cap: cap,
      };
      let err = densify_polyline(&[a, b], opts).unwrap_err();
      assert_eq!(
        err.to_string(),
        "too many samples to store at this spacing. Any spacing needs at least 2 samples"
      );
      let multi = densify_multiline(&[vec![a, b, a]], opts).unwrap_err();
      assert_eq!(
        multi.to_string(),
        "too many samples to store at this spacing. Any spacing needs at least 3 samples"
      );
    }
    let mut opts = DensificationOptions {
      max_segment_length_m: None,
      max_segment_angle_deg: Some(4. / usize::MAX as f64),
      sample_cap: usize::MAX,
    };
    assert!(matches!(
      densify_polyline(&[a, b], opts),
      Err(GeodistError::SampleStorageExceeded { .. })
    ));
    opts.max_segment_length_m = Some(f64::MAX);
    opts.max_segment_angle_deg = Some(f64::MAX);
    opts.sample_cap = 1;
    let err = densify_polyline(&[a, b], opts).unwrap_err();
    assert_eq!(err.to_string(), "sample_cap=1 cannot hold the minimum of 2 samples");
    opts.sample_cap = 2;
    assert_eq!(densify_polyline(&[a, b], opts).unwrap(), [a, b]);
    opts.max_segment_length_m = Some(120_000.);
    assert_eq!(densify_polyline(&[a, b], opts).unwrap(), [a, b]);
  }

  #[test]
  fn missing_steps_do_not_suggest_defaults_that_exceed_the_cap() {
    let mut options = DensificationOptions {
      max_segment_length_m: None,
      max_segment_angle_deg: None,
      sample_cap: 2,
    };
    let line = [Point::new(0., 0.).unwrap(), Point::new(0., 1.).unwrap()];
    let err = densify_polyline(&line, options).unwrap_err();
    assert!(matches!(err, GeodistError::MissingDensificationKnob { .. }));
    assert_eq!(
      err.to_string(),
      "at least one finite positive step is required (max_segment_length_m or max_segment_angle_deg). Samples must fit sample_cap=2"
    );
    options.max_segment_angle_deg = Some(180.);
    assert_eq!(densify_polyline(&line, options).unwrap(), line);
  }

  #[test]
  fn comparisons_count_both_inputs_before_sampling() {
    use crate::{ChamferReduction, chamfer_polyline, hausdorff_polyline};
    let pole = vec![Point::new(90., 0.).unwrap(), Point::new(90., 10.).unwrap()];
    let parts = vec![pole; 3];
    let mut opts = DensificationOptions {
      sample_cap: 1,
      ..Default::default()
    };
    for (a, b) in [(&parts[..2], &parts[..]), (&parts[..], &parts[..2])] {
      opts.sample_cap = 1;
      let err = chamfer_polyline(a, b, opts, ChamferReduction::Max).unwrap_err();
      assert_eq!(
        err.to_string(),
        "sample_cap=1 cannot hold the minimum of 3 samples (part 1 exceeds the cap first)"
      );
      assert_eq!(hausdorff_polyline(a, b, opts).unwrap_err(), err);
      opts.sample_cap = 3;
      assert!(chamfer_polyline(a, b, opts, ChamferReduction::Max).is_ok());
      assert!(hausdorff_polyline(a, b, opts).is_ok());
    }

    // The larger count and the larger minimum can come from different sides.
    let line = [vec![Point::new(0., 0.).unwrap(), Point::new(0., 1.).unwrap()]];
    opts.sample_cap = 1;
    let err = chamfer_polyline(&parts, &line, opts, ChamferReduction::Max).unwrap_err();
    assert_eq!(
      err.to_string(),
      "sample_cap=1 cannot hold 1113 samples at this spacing (part 0 exceeds the cap first). Any spacing needs at least 3 samples"
    );
    opts.sample_cap = 1113;
    assert!(chamfer_polyline(&parts, &line, opts, ChamferReduction::Max).is_ok());
  }

  #[test]
  fn rejects_degenerate_parts_even_after_dedup() {
    let options = DensificationOptions::default();
    let vertices = vec![Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 0.0).unwrap()];

    let result = densify_polyline(&vertices, options);
    assert!(matches!(
      result,
      Err(GeodistError::DegeneratePolyline { part_index: None })
    ));
  }

  #[test]
  fn rejects_invalid_vertex_with_context() {
    let options = DensificationOptions::default();
    let valid = Point::new(0.0, 0.0).unwrap();
    let near = Point::new(0.0, 0.001).unwrap();
    let invalid = Point::new_unchecked(95.0, 0.1);

    let result = densify_multiline(&[vec![valid, near], vec![valid, invalid]], options);
    assert!(matches!(
      result,
      Err(GeodistError::InvalidVertex {
        part_index: Some(1),
        vertex_index: 1,
        error: VertexValidationError::Latitude(value)
      }) if (value - 95.0).abs() < f64::EPSILON
    ));
  }

  #[test]
  fn rejects_invalid_longitude() {
    let options = DensificationOptions::default();
    let valid = Point::new(0.0, 0.0).unwrap();
    let invalid = Point::new_unchecked(0.0, 200.0);

    let result = densify_polyline(&[valid, invalid], options);
    assert!(matches!(
      result,
      Err(GeodistError::InvalidVertex {
        part_index: None,
        vertex_index: 1,
        error: VertexValidationError::Longitude(value)
      }) if (value - 200.0).abs() < f64::EPSILON
    ));
  }

  #[test]
  fn densifies_to_expected_count() {
    // Approximately 10 km along the equator; defaults produce 100 m spacing.
    let start = Point::new(0.0, 0.0).unwrap();
    let end = Point::new(0.0, 0.089_9).unwrap();
    let vertices = vec![start, end];

    let samples = densify_polyline(&vertices, DensificationOptions::default()).unwrap();
    assert_eq!(samples.len(), 101);
    assert_eq!(samples.first().copied().unwrap(), start);
    let last = samples.last().copied().unwrap();
    assert!((last.lat - end.lat).abs() < 1e-12);
    assert!((last.lon - end.lon).abs() < 1e-8);
  }

  #[test]
  fn errors_when_sample_cap_exceeded_with_part_context() {
    let start = Point::new(0.0, 0.0).unwrap();
    let far_end = Point::new(0.0, 60.0).unwrap(); // ~6_672 km along equator.
    let vertices = vec![start, far_end];

    let options = DensificationOptions {
      max_segment_length_m: Some(100.0),
      max_segment_angle_deg: None,
      sample_cap: 50_000,
    };

    let result = densify_multiline(&[vertices], options);

    assert!(matches!(
      result,
      Err(GeodistError::SampleCapExceeded {
        part_index: Some(0),
        ..
      })
    ));
  }

  #[test]
  fn flattens_multiline_offsets() {
    let part_a = vec![Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 0.001).unwrap()];
    let part_b = vec![Point::new(1.0, 0.0).unwrap(), Point::new(1.0, 0.001).unwrap()];

    let options = DensificationOptions {
      max_segment_length_m: Some(500.0),
      max_segment_angle_deg: None,
      sample_cap: 50_000,
    };

    let flattened = densify_multiline(&[part_a, part_b], options).unwrap();
    assert_eq!(flattened.part_offsets(), &[0, 2, 4]);
    assert_eq!(flattened.samples().len(), 4);
  }

  #[test]
  fn maps_flat_indices_with_offsets() {
    let part_a = vec![Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 0.001).unwrap()];
    let part_b = vec![Point::new(1.0, 0.0).unwrap(), Point::new(1.0, 0.001).unwrap()];

    let options = DensificationOptions {
      max_segment_length_m: Some(500.0),
      max_segment_angle_deg: None,
      sample_cap: 50_000,
    };

    let flattened = densify_multiline(&[part_a, part_b], options).unwrap();
    assert_eq!(flattened.part_count(), 2);
    assert_eq!(flattened.len(), flattened.samples().len());
    assert_eq!(flattened.part_and_index(0).unwrap(), (0, 0));
    assert_eq!(flattened.part_and_index(1).unwrap(), (0, 1));
    assert_eq!(flattened.part_and_index(2).unwrap(), (1, 0));
    assert!(matches!(
      flattened.part_and_index(flattened.len()),
      Err(GeodistError::InvalidDistance(_))
    ));
  }

  #[test]
  fn clipped_multiline_preserves_offsets_and_empties_error() {
    let part_a = vec![
      Point::new(0.0, 0.0).unwrap(),
      Point::new(0.0, 0.001).unwrap(),
      Point::new(0.0, 0.002).unwrap(),
    ];
    let part_b = vec![Point::new(10.0, 0.0).unwrap(), Point::new(10.0, 0.001).unwrap()];

    let options = DensificationOptions {
      max_segment_length_m: Some(1_000.0),
      max_segment_angle_deg: None,
      sample_cap: 50_000,
    };
    let flattened = densify_multiline(&[part_a, part_b], options).unwrap();
    let bbox = crate::BoundingBox::new(-1.0, 1.0, -1.0, 1.0).unwrap();
    let clipped = flattened.clip(&bbox).unwrap();

    assert_eq!(clipped.part_offsets(), &[0, 3, 3]);
    assert_eq!(clipped.samples().len(), 3);

    let empty_box = crate::BoundingBox::new(-1.0, 1.0, 50.0, 60.0).unwrap();
    let result = clipped.clip(&empty_box);
    assert!(matches!(result, Err(GeodistError::EmptyPointSet)));
  }

  #[test]
  fn respects_stricter_angle_knob() {
    // ~250 m along the equator: angle knob drives split count higher than
    // length knob.
    let start = Point::new(0.0, 0.0).unwrap();
    let end = Point::new(0.0, 0.002_25).unwrap();

    let options = DensificationOptions {
      max_segment_length_m: Some(200.0),
      max_segment_angle_deg: Some(0.0005),
      sample_cap: 50_000,
    };

    let samples = densify_polyline(&[start, end], options).unwrap();
    assert_eq!(samples.len(), 6);
    assert_eq!(samples.first().copied().unwrap(), start);
    let last = samples.last().copied().unwrap();
    assert!((last.lat - end.lat).abs() < 1e-12);
    assert!((last.lon - end.lon).abs() < 1e-8);
  }

  #[test]
  fn collapses_consecutive_duplicates_before_sampling() {
    let a = Point::new(0.0, 0.0).unwrap();
    let b = Point::new(0.0, 0.01).unwrap();
    let c = Point::new(0.0, 0.02).unwrap();

    let options = DensificationOptions {
      max_segment_length_m: Some(500.0),
      max_segment_angle_deg: None,
      sample_cap: 50_000,
    };

    let with_duplicates = densify_polyline(&[a, b, b, b, c], options).unwrap();
    let deduped = densify_polyline(&[a, b, c], options).unwrap();
    assert_eq!(with_duplicates, deduped);
  }

  #[test]
  fn rejects_empty_multiline() {
    let options = DensificationOptions::default();
    let result = densify_multiline(&[], options);
    assert!(matches!(
      result,
      Err(GeodistError::DegeneratePolyline { part_index: None })
    ));
  }

  #[test]
  fn rejects_degenerate_part_even_if_others_valid() {
    let options = DensificationOptions::default();
    let degenerate = vec![Point::new(0.0, 0.0).unwrap()];
    let valid = vec![Point::new(1.0, 0.0).unwrap(), Point::new(1.0, 0.01).unwrap()];

    let result = densify_multiline(&[degenerate, valid], options);
    assert!(matches!(
      result,
      Err(GeodistError::DegeneratePolyline { part_index: Some(0) })
    ));
  }

  #[test]
  fn sample_cap_counts_across_parts() {
    let part_a = vec![Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 0.001_1).unwrap()];
    let part_b = vec![Point::new(1.0, 0.0).unwrap(), Point::new(1.0, 0.001_1).unwrap()];

    let options = DensificationOptions {
      max_segment_length_m: Some(100.0),
      max_segment_angle_deg: None,
      sample_cap: 5,
    };

    let result = densify_multiline(&[part_a, part_b], options);
    let Err(GeodistError::SampleCapExceeded {
      expected,
      minimum,
      cap,
      part_index,
    }) = result
    else {
      assert!(matches!(result, Err(GeodistError::SampleCapExceeded { .. })));
      return;
    };

    assert_eq!(cap, 5);
    assert_eq!(expected, 6);
    assert_eq!(minimum, 4);
    assert_eq!(part_index, Some(1));
  }
}

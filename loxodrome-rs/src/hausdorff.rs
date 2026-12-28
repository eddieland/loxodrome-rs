//! Hausdorff distance between point sets using the geodesic kernel.
//!
//! Inputs are degrees; output is meters.

use rstar::{AABB, PointDistance, RTree, RTreeObject};

use crate::algorithms::{GeodesicAlgorithm, Spherical};
use crate::distance::{EcefPoint, geodetic_to_ecef};
use crate::polyline::{DensificationOptions, FlattenedPolyline, densify_multiline};
use crate::{BoundingBox, Distance, Ellipsoid, GeodistError, Point, Point3D};

// Keep the O(n*m) fallback for small collections where index build overhead
// outweighs nearest-neighbor savings.
const MIN_INDEX_CANDIDATE_SIZE: usize = 32;
const MAX_NAIVE_CROSS_PRODUCT: usize = 4_000;

/// One source and its nearest candidate. Both indices are zero-based
/// in the original inputs, even after a bounding-box filter.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct HausdorffDirectedWitness {
  distance: Distance,
  origin_index: usize,
  candidate_index: usize,
}

impl HausdorffDirectedWitness {
  /// Largest nearest-neighbour distance from the source in metres.
  pub const fn distance(&self) -> Distance {
    self.distance
  }

  /// Index of the origin point in the source iterable.
  ///
  /// The index refers to the caller-supplied order prior to any clipping.
  pub const fn origin_index(&self) -> usize {
    self.origin_index
  }

  /// Index of the nearest neighbor in the candidate iterable.
  ///
  /// The index refers to the caller-supplied order prior to any clipping.
  pub const fn candidate_index(&self) -> usize {
    self.candidate_index
  }

  fn from_raw(raw: DirectedHausdorffMeters) -> Result<Self, GeodistError> {
    let distance = Distance::from_meters(raw.meters)?;
    Ok(Self {
      distance,
      origin_index: raw.origin_index,
      candidate_index: raw.candidate_index,
    })
  }
}

/// Both directed maxima. Use [`Self::a_to_b`] to find an observation
/// in the first survey poorly represented in the second.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct HausdorffWitness {
  distance: Distance,
  a_to_b: HausdorffDirectedWitness,
  b_to_a: HausdorffDirectedWitness,
}

impl HausdorffWitness {
  /// Greater of the two directed maxima in metres. Both witnesses survive a
  /// tie.
  pub const fn distance(&self) -> Distance {
    self.distance
  }

  /// Use a source index in the first input and a target index in the second.
  pub const fn a_to_b(&self) -> HausdorffDirectedWitness {
    self.a_to_b
  }

  /// Reverse the roles. The source belongs to the second input.
  pub const fn b_to_a(&self) -> HausdorffDirectedWitness {
    self.b_to_a
  }

  fn new(a_to_b: HausdorffDirectedWitness, b_to_a: HausdorffDirectedWitness) -> Result<Self, GeodistError> {
    let meters = a_to_b.distance().meters().max(b_to_a.distance().meters());
    let distance = Distance::from_meters(meters)?;

    Ok(Self {
      distance,
      a_to_b,
      b_to_a,
    })
  }
}

/// The worst source sample and its closest match. Indices refer to
/// the resulting samples. Use the coordinates to draw the actual pair.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct PolylineDirectedWitness {
  distance: Distance,
  source_part: usize,
  source_index: usize,
  target_part: usize,
  target_index: usize,
  source_coord: Point,
  target_coord: Point,
}

impl PolylineDirectedWitness {
  /// Largest nearest-neighbour distance between retained samples in metres.
  pub const fn distance(&self) -> Distance {
    self.distance
  }

  /// Zero-based input part, counting even parts emptied by clipping of the
  /// farthest sample.
  pub const fn source_part(&self) -> usize {
    self.source_part
  }

  /// Zero-based farthest sample within its part after sampling and clipping.
  pub const fn source_index(&self) -> usize {
    self.source_index
  }

  /// Zero-based input part, counting even parts emptied by clipping of the
  /// nearest sample.
  pub const fn target_part(&self) -> usize {
    self.target_part
  }

  /// Zero-based nearest sample within its part after sampling and clipping.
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

  pub(crate) fn from_indices(
    origins: &FlattenedPolyline,
    candidates: &FlattenedPolyline,
    distance: Distance,
    origin_index: usize,
    candidate_index: usize,
  ) -> Result<Self, GeodistError> {
    let (source_part, source_index) = origins.part_and_index(origin_index)?;
    let (target_part, target_index) = candidates.part_and_index(candidate_index)?;

    Ok(Self {
      distance,
      source_part,
      source_index,
      target_part,
      target_index,
      source_coord: origins.samples()[origin_index],
      target_coord: candidates.samples()[candidate_index],
    })
  }
}

/// Keep both one-way results even when they give the same number.
/// The nearest neighbours need not be mutual.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct PolylineHausdorffWitness {
  distance: Distance,
  a_to_b: PolylineDirectedWitness,
  b_to_a: PolylineDirectedWitness,
}

impl PolylineHausdorffWitness {
  /// Greater of the two directed maxima in metres. Both witnesses survive a
  /// tie.
  pub const fn distance(&self) -> Distance {
    self.distance
  }

  /// Use a source index in the first input and a target index in the second.
  pub const fn a_to_b(&self) -> PolylineDirectedWitness {
    self.a_to_b
  }

  /// Reverse the roles. The source belongs to the second input.
  pub const fn b_to_a(&self) -> PolylineDirectedWitness {
    self.b_to_a
  }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum HausdorffStrategy {
  Naive,
  Indexed,
}

#[derive(Clone, Copy)]
struct Positioned<T> {
  point: T,
  index: usize,
}

#[derive(Clone, Copy)]
struct DirectedHausdorffMeters {
  meters: f64,
  origin_index: usize,
  candidate_index: usize,
}

/// For each point of `a` measure to the nearest point of `b` on the
/// default sphere. Keep the largest distance. An exact tie keeps the
/// first origin and the first candidate. See [`hausdorff`] for costs.
///
/// ```
/// use loxodrome_rs::{Point, hausdorff_directed};
/// let gate = Point::new(0.0, 0.0)?;
/// let post = Point::new(0.0, 0.001)?;
/// let forward = hausdorff_directed(&[gate, post], &[gate])?;
/// assert_eq!((forward.origin_index(), forward.candidate_index()), (1, 0));
/// assert_eq!(
///   hausdorff_directed(&[gate], &[gate, post])?
///     .distance()
///     .meters(),
///   0.0
/// );
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
///
/// # Errors
/// [`GeodistError::EmptyPointSet`] for either empty side, otherwise a
/// coordinate or distance error as for [`crate::geodesic_distance`].
pub fn hausdorff_directed(a: &[Point], b: &[Point]) -> Result<HausdorffDirectedWitness, GeodistError> {
  hausdorff_directed_with(&Spherical::default(), a, b)
}

/// Directed Hausdorff distance using a custom geodesic algorithm.
///
/// Chooses between a naive O(n*m) search for small inputs and an R-tree based
/// nearest-neighbor lookup for larger sets to bound runtime while keeping
/// allocations modest.
///
/// # Errors
/// Propagates the same validation and empty-set errors as
/// [`hausdorff_directed`].
pub fn hausdorff_directed_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Point],
  b: &[Point],
) -> Result<HausdorffDirectedWitness, GeodistError> {
  ensure_non_empty(a)?;
  ensure_non_empty(b)?;
  validate_points(a)?;
  validate_points(b)?;

  let origins = position_points(a);
  let candidates = position_points(b);
  hausdorff_directed_positioned_with(algorithm, &origins, &candidates)
}

/// Compare both directions on the default sphere and return the
/// larger maximum in metres. Equal sets give zero regardless of
/// order or repeated points. An exact tie picks the earliest source,
/// then earliest candidate in that direction.
///
/// Each pass scans all pairs if either set has fewer than 32 points
/// or there are at most 4,000 pairs. Otherwise an R-tree orders
/// candidates by chord distance. Storage grows linearly with input.
/// The search may still measure every pair. See [the bound and
/// tests](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/surface.rs).
///
/// ```
/// use loxodrome_rs::{Point, hausdorff};
/// let gate = Point::new(0.0, 180.0)?;
/// let copy = Point::new(0.0, -180.0)?;
/// let both = hausdorff(&[gate, gate], &[copy])?;
/// assert_eq!(both.distance().meters(), 0.0);
/// assert_eq!(both.a_to_b().origin_index(), 0);
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
///
/// # Errors
/// As for [`hausdorff_directed`] in either direction.
pub fn hausdorff(a: &[Point], b: &[Point]) -> Result<HausdorffWitness, GeodistError> {
  hausdorff_with(&Spherical::default(), a, b)
}

/// Symmetric Hausdorff distance using a custom geodesic algorithm.
///
/// Executes [`hausdorff_directed_with`] in both directions and returns the
/// dominant leg so asymmetric paths are respected.
///
/// # Errors
/// Propagates the same validation and empty-set errors as [`hausdorff`].
pub fn hausdorff_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Point],
  b: &[Point],
) -> Result<HausdorffWitness, GeodistError> {
  let forward = hausdorff_directed_with(algorithm, a, b)?;
  let reverse = hausdorff_directed_with(algorithm, b, a)?;
  HausdorffWitness::new(forward, reverse)
}

/// Take the worst nearest match from `a` to `b` in metres. Use straight Earth
/// chords on WGS84. Both heights must be known. See
/// [`crate::geodesic_distance_3d`] for rounding. See [`hausdorff`] for costs
/// and exact ties.
///
/// # Errors
/// An empty side, invalid height, coordinates or distance.
pub fn hausdorff_directed_3d(a: &[Point3D], b: &[Point3D]) -> Result<HausdorffDirectedWitness, GeodistError> {
  hausdorff_directed_3d_on_ellipsoid(Ellipsoid::wgs84(), a, b)
}

/// Take the worst nearest match from `a` to `b` in metres. Use straight Earth
/// chords on the supplied ellipsoid. Both heights must be known. See
/// [`crate::geodesic_distance_3d`] for rounding. See [`hausdorff`] for costs
/// and exact ties.
///
/// # Errors
/// An empty side, invalid axes, height, coordinates or distance.
pub fn hausdorff_directed_3d_on_ellipsoid(
  ellipsoid: Ellipsoid,
  a: &[Point3D],
  b: &[Point3D],
) -> Result<HausdorffDirectedWitness, GeodistError> {
  ensure_non_empty(a)?;
  ensure_non_empty(b)?;
  validate_points_3d(a)?;
  validate_points_3d(b)?;
  ellipsoid.validate()?;

  let positioned_a = position_points_3d(a);
  let positioned_b = position_points_3d(b);
  let ecef_a = to_ecef_points(&positioned_a, &ellipsoid)?;
  let ecef_b = to_ecef_points(&positioned_b, &ellipsoid)?;

  hausdorff_directed_3d_from_ecef(&ecef_a, &ecef_b)
}

/// Take the larger worst nearest match over both directions in metres. Use
/// straight Earth chords on WGS84. Both heights must be known. See
/// [`crate::geodesic_distance_3d`] for rounding. See [`hausdorff`] for costs
/// and exact ties.
///
/// # Errors
/// An empty side, invalid height, coordinates or distance.
pub fn hausdorff_3d(a: &[Point3D], b: &[Point3D]) -> Result<HausdorffWitness, GeodistError> {
  hausdorff_3d_on_ellipsoid(Ellipsoid::wgs84(), a, b)
}

/// Take the larger worst nearest match over both directions in metres. Use
/// straight Earth chords on the supplied ellipsoid. Both heights must be known.
/// See [`crate::geodesic_distance_3d`] for rounding. See [`hausdorff`] for
/// costs and exact ties.
///
/// # Errors
/// An empty side, invalid axes, height, coordinates or distance.
pub fn hausdorff_3d_on_ellipsoid(
  ellipsoid: Ellipsoid,
  a: &[Point3D],
  b: &[Point3D],
) -> Result<HausdorffWitness, GeodistError> {
  let forward = hausdorff_directed_3d_on_ellipsoid(ellipsoid, a, b)?;
  let reverse = hausdorff_directed_3d_on_ellipsoid(ellipsoid, b, a)?;
  HausdorffWitness::new(forward, reverse)
}

/// Take the largest nearest distance from `a` to `b` in metres. Both sampling
/// and distance use the default sphere. Each side has its own sample cap.
/// Inserted points count in the witness indices. See [`crate::hausdorff`] for
/// search costs.
///
/// # Errors
/// A [sampling error](crate::densify_multiline), an invalid distance.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn hausdorff_directed_polyline(
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
) -> Result<PolylineDirectedWitness, GeodistError> {
  hausdorff_directed_polyline_with(&Spherical::default(), a, b, options)
}

/// Take the largest nearest distance from `a` to `b` in metres. Only distances
/// between samples use the supplied algorithm. The samples still follow the
/// default sphere. Each side has its own sample cap. Inserted points count in
/// the witness indices. See [`crate::hausdorff`] for search costs.
///
/// # Errors
/// A [sampling error](crate::densify_multiline), a solver error or an invalid distance.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn hausdorff_directed_polyline_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
) -> Result<PolylineDirectedWitness, GeodistError> {
  hausdorff_directed_polyline_internal(algorithm, a, b, options, None)
}

/// Compare both directions and take the larger nearest-distance maximum in
/// metres. Both sampling and distance use the default sphere. Each side has its
/// own sample cap. Inserted points count in the witness indices. See
/// [`crate::hausdorff`] for search costs.
///
/// ```
/// use loxodrome_rs::{Point, hausdorff_polyline};
/// let path = [vec![Point::new(0.0, 0.0)?, Point::new(0.0, 0.001)?]];
/// let same = hausdorff_polyline(&path, &path, Default::default())?;
/// assert_eq!(same.distance().meters(), 0.0);
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
///
/// # Errors
/// A [sampling error](crate::densify_multiline), an invalid distance.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn hausdorff_polyline(
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
) -> Result<PolylineHausdorffWitness, GeodistError> {
  hausdorff_polyline_with(&Spherical::default(), a, b, options)
}

/// Compare both directions and take the larger nearest-distance maximum in
/// metres. Only distances between samples use the supplied algorithm. The
/// samples still follow the default sphere. Each side has its own sample cap.
/// Inserted points count in the witness indices. See [`crate::hausdorff`] for
/// search costs.
///
/// # Errors
/// A [sampling error](crate::densify_multiline), a solver error or an invalid distance.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn hausdorff_polyline_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
) -> Result<PolylineHausdorffWitness, GeodistError> {
  hausdorff_polyline_internal(algorithm, a, b, options, None)
}

/// Take the worst nearest match from `a` to `b` in metres. Use the default
/// sphere. Filter both sides by inclusive latitude and longitude before
/// validation. Indices keep their original values. See [`hausdorff`] for costs
/// and exact ties.
///
/// # Errors
/// An empty side after filtering, invalid coordinates or distance.
pub fn hausdorff_directed_clipped(
  a: &[Point],
  b: &[Point],
  bounding_box: BoundingBox,
) -> Result<HausdorffDirectedWitness, GeodistError> {
  hausdorff_directed_clipped_with(&Spherical::default(), a, b, bounding_box)
}

/// Directed Hausdorff distance with custom algorithm after bounding box filter.
///
/// Applies the same clipping semantics as [`hausdorff_directed_clipped`] and
/// delegates distance measurements to a supplied geodesic algorithm.
///
/// # Errors
/// Propagates the same validation and empty-set errors as
/// [`hausdorff_directed_clipped`].
pub fn hausdorff_directed_clipped_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Point],
  b: &[Point],
  bounding_box: BoundingBox,
) -> Result<HausdorffDirectedWitness, GeodistError> {
  let filtered_a = filter_points(a, &bounding_box);
  let filtered_b = filter_points(b, &bounding_box);
  ensure_non_empty(&filtered_a)?;
  ensure_non_empty(&filtered_b)?;
  validate_positioned_points(&filtered_a)?;
  validate_positioned_points(&filtered_b)?;

  hausdorff_directed_positioned_with(algorithm, &filtered_a, &filtered_b)
}

/// Take the larger worst nearest match over both directions in metres. Use the
/// default sphere. Filter both sides by inclusive latitude and longitude before
/// validation. Indices keep their original values. See [`hausdorff`] for costs
/// and exact ties.
///
/// ```
/// use loxodrome_rs::{BoundingBox, Point, hausdorff_clipped};
/// let gate = Point::new(0.0, 0.0)?;
/// let remote = Point::new(2.0, 1.0)?;
/// let park = BoundingBox::new(-1.0, 1.0, -1.0, 1.0)?;
/// let pair = hausdorff_clipped(&[remote, gate], &[gate], park)?;
/// assert_eq!(pair.a_to_b().origin_index(), 1);
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
///
/// # Errors
/// An empty side after filtering, invalid coordinates or distance.
pub fn hausdorff_clipped(
  a: &[Point],
  b: &[Point],
  bounding_box: BoundingBox,
) -> Result<HausdorffWitness, GeodistError> {
  hausdorff_clipped_with(&Spherical::default(), a, b, bounding_box)
}

/// Symmetric Hausdorff distance with custom algorithm after bounding box
/// filter.
///
/// Applies the same clipping semantics as [`hausdorff_clipped`] while allowing
/// custom geodesic strategies (e.g., different radii or ellipsoid handling).
///
/// # Errors
/// Propagates the same validation and empty-set errors as
/// [`hausdorff_clipped`].
pub fn hausdorff_clipped_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Point],
  b: &[Point],
  bounding_box: BoundingBox,
) -> Result<HausdorffWitness, GeodistError> {
  let filtered_a = filter_points(a, &bounding_box);
  let filtered_b = filter_points(b, &bounding_box);
  ensure_non_empty(&filtered_a)?;
  ensure_non_empty(&filtered_b)?;
  validate_positioned_points(&filtered_a)?;
  validate_positioned_points(&filtered_b)?;

  hausdorff_positioned(algorithm, &filtered_a, &filtered_b)
}

/// Take the largest nearest distance from `a` to `b` in metres. Both sampling
/// and distance use the default sphere. Filter samples after applying the cap.
/// A crossing can disappear if no sample lies inside or on the box. Indices
/// count retained samples. See [`crate::hausdorff`] for search costs.
///
/// # Errors
/// A [sampling error](crate::densify_multiline), an empty side after filtering, an invalid distance.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn hausdorff_directed_polyline_clipped(
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  bounding_box: BoundingBox,
) -> Result<PolylineDirectedWitness, GeodistError> {
  hausdorff_directed_polyline_clipped_with(&Spherical::default(), a, b, options, bounding_box)
}

/// Take the largest nearest distance from `a` to `b` in metres. Only distances
/// between samples use the supplied algorithm. The samples still follow the
/// default sphere. Filter samples after applying the cap. A crossing can
/// disappear if no sample lies inside or on the box. Indices count retained
/// samples. See [`crate::hausdorff`] for search costs.
///
/// # Errors
/// A [sampling error](crate::densify_multiline), an empty side after filtering, a solver error or an invalid distance.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn hausdorff_directed_polyline_clipped_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  bounding_box: BoundingBox,
) -> Result<PolylineDirectedWitness, GeodistError> {
  hausdorff_directed_polyline_internal(algorithm, a, b, options, Some(bounding_box))
}

/// Compare both directions and take the larger nearest-distance maximum in
/// metres. Both sampling and distance use the default sphere. Filter samples
/// after applying the cap. A crossing can disappear if no sample lies inside or
/// on the box. Indices count retained samples. See [`crate::hausdorff`] for
/// search costs.
///
/// # Errors
/// A [sampling error](crate::densify_multiline), an empty side after filtering, an invalid distance.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn hausdorff_polyline_clipped(
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  bounding_box: BoundingBox,
) -> Result<PolylineHausdorffWitness, GeodistError> {
  hausdorff_polyline_clipped_with(&Spherical::default(), a, b, options, bounding_box)
}

/// Compare both directions and take the larger nearest-distance maximum in
/// metres. Only distances between samples use the supplied algorithm. The
/// samples still follow the default sphere. Filter samples after applying the
/// cap. A crossing can disappear if no sample lies inside or on the box.
/// Indices count retained samples. See [`crate::hausdorff`] for search costs.
///
/// # Errors
/// A [sampling error](crate::densify_multiline), an empty side after filtering, a solver error or an invalid distance.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn hausdorff_polyline_clipped_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  bounding_box: BoundingBox,
) -> Result<PolylineHausdorffWitness, GeodistError> {
  hausdorff_polyline_internal(algorithm, a, b, options, Some(bounding_box))
}

/// Take the worst nearest match from `a` to `b` in metres. Use straight Earth
/// chords on WGS84. Both heights must be known. See
/// [`crate::geodesic_distance_3d`] for rounding. Filter both sides by inclusive
/// latitude and longitude before validation. Indices keep their original
/// values. See [`hausdorff`] for costs and exact ties.
///
/// # Errors
/// An empty side after filtering, invalid height, coordinates or distance.
pub fn hausdorff_directed_clipped_3d(
  a: &[Point3D],
  b: &[Point3D],
  bounding_box: BoundingBox,
) -> Result<HausdorffDirectedWitness, GeodistError> {
  hausdorff_directed_clipped_3d_on_ellipsoid(Ellipsoid::wgs84(), a, b, bounding_box)
}

/// Take the worst nearest match from `a` to `b` in metres. Use straight Earth
/// chords on the supplied ellipsoid. Both heights must be known. See
/// [`crate::geodesic_distance_3d`] for rounding. Filter both sides by inclusive
/// latitude and longitude before validation. Indices keep their original
/// values. See [`hausdorff`] for costs and exact ties.
///
/// # Errors
/// An empty side after filtering, invalid axes, height, coordinates or
/// distance.
pub fn hausdorff_directed_clipped_3d_on_ellipsoid(
  ellipsoid: Ellipsoid,
  a: &[Point3D],
  b: &[Point3D],
  bounding_box: BoundingBox,
) -> Result<HausdorffDirectedWitness, GeodistError> {
  let filtered_a = filter_points_3d(a, &bounding_box);
  let filtered_b = filter_points_3d(b, &bounding_box);
  ensure_non_empty(&filtered_a)?;
  ensure_non_empty(&filtered_b)?;
  validate_positioned_points_3d(&filtered_a)?;
  validate_positioned_points_3d(&filtered_b)?;
  ellipsoid.validate()?;

  let ecef_a = to_ecef_points(&filtered_a, &ellipsoid)?;
  let ecef_b = to_ecef_points(&filtered_b, &ellipsoid)?;
  hausdorff_directed_3d_from_ecef(&ecef_a, &ecef_b)
}

/// Take the larger worst nearest match over both directions in metres. Use
/// straight Earth chords on WGS84. Both heights must be known. See
/// [`crate::geodesic_distance_3d`] for rounding. Filter both sides by inclusive
/// latitude and longitude before validation. Indices keep their original
/// values. See [`hausdorff`] for costs and exact ties.
///
/// # Errors
/// An empty side after filtering, invalid height, coordinates or distance.
pub fn hausdorff_clipped_3d(
  a: &[Point3D],
  b: &[Point3D],
  bounding_box: BoundingBox,
) -> Result<HausdorffWitness, GeodistError> {
  hausdorff_clipped_3d_on_ellipsoid(Ellipsoid::wgs84(), a, b, bounding_box)
}

/// Take the larger worst nearest match over both directions in metres. Use
/// straight Earth chords on the supplied ellipsoid. Both heights must be known.
/// See [`crate::geodesic_distance_3d`] for rounding. Filter both sides by
/// inclusive latitude and longitude before validation. Indices keep their
/// original values. See [`hausdorff`] for costs and exact ties.
///
/// # Errors
/// An empty side after filtering, invalid axes, height, coordinates or
/// distance.
pub fn hausdorff_clipped_3d_on_ellipsoid(
  ellipsoid: Ellipsoid,
  a: &[Point3D],
  b: &[Point3D],
  bounding_box: BoundingBox,
) -> Result<HausdorffWitness, GeodistError> {
  let filtered_a = filter_points_3d(a, &bounding_box);
  let filtered_b = filter_points_3d(b, &bounding_box);
  ensure_non_empty(&filtered_a)?;
  ensure_non_empty(&filtered_b)?;
  validate_positioned_points_3d(&filtered_a)?;
  validate_positioned_points_3d(&filtered_b)?;
  ellipsoid.validate()?;

  let ecef_a = to_ecef_points(&filtered_a, &ellipsoid)?;
  let ecef_b = to_ecef_points(&filtered_b, &ellipsoid)?;

  let forward = hausdorff_directed_3d_from_ecef(&ecef_a, &ecef_b)?;
  let reverse = hausdorff_directed_3d_from_ecef(&ecef_b, &ecef_a)?;
  HausdorffWitness::new(forward, reverse)
}

fn hausdorff_directed_polyline_internal<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  bounding_box: Option<BoundingBox>,
) -> Result<PolylineDirectedWitness, GeodistError> {
  let samples_a = densify_and_clip(a, options, bounding_box.as_ref())?;
  let samples_b = densify_and_clip(b, options, bounding_box.as_ref())?;
  hausdorff_directed_polyline_from_samples(algorithm, &samples_a, &samples_b)
}

fn hausdorff_polyline_internal<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  bounding_box: Option<BoundingBox>,
) -> Result<PolylineHausdorffWitness, GeodistError> {
  let samples_a = densify_and_clip(a, options, bounding_box.as_ref())?;
  let samples_b = densify_and_clip(b, options, bounding_box.as_ref())?;
  hausdorff_polyline_from_samples(algorithm, &samples_a, &samples_b)
}

const fn ensure_non_empty<T>(points: &[T]) -> Result<(), GeodistError> {
  if points.is_empty() {
    return Err(GeodistError::EmptyPointSet);
  }
  Ok(())
}

fn validate_points(points: &[Point]) -> Result<(), GeodistError> {
  for point in points {
    point.validate()?;
  }
  Ok(())
}

fn validate_points_3d(points: &[Point3D]) -> Result<(), GeodistError> {
  for point in points {
    point.validate()?;
  }
  Ok(())
}

fn validate_positioned_points(points: &[Positioned<Point>]) -> Result<(), GeodistError> {
  for positioned in points {
    positioned.point.validate()?;
  }
  Ok(())
}

fn validate_positioned_points_3d(points: &[Positioned<Point3D>]) -> Result<(), GeodistError> {
  for positioned in points {
    positioned.point.validate()?;
  }
  Ok(())
}

fn position_points(points: &[Point]) -> Vec<Positioned<Point>> {
  points
    .iter()
    .copied()
    .enumerate()
    .map(|(index, point)| Positioned { point, index })
    .collect()
}

fn position_points_3d(points: &[Point3D]) -> Vec<Positioned<Point3D>> {
  points
    .iter()
    .copied()
    .enumerate()
    .map(|(index, point)| Positioned { point, index })
    .collect()
}

fn filter_points(points: &[Point], bounding_box: &BoundingBox) -> Vec<Positioned<Point>> {
  points
    .iter()
    .copied()
    .enumerate()
    .filter(|(_, point)| bounding_box.contains(point))
    .map(|(index, point)| Positioned { point, index })
    .collect()
}

fn filter_points_3d(points: &[Point3D], bounding_box: &BoundingBox) -> Vec<Positioned<Point3D>> {
  points
    .iter()
    .copied()
    .enumerate()
    .filter(|(_, point)| bounding_box.contains_3d(point))
    .map(|(index, point)| Positioned { point, index })
    .collect()
}

fn densify_and_clip(
  parts: &[Vec<Point>],
  options: DensificationOptions,
  bounding_box: Option<&BoundingBox>,
) -> Result<FlattenedPolyline, GeodistError> {
  let densified = densify_multiline(parts, options)?;

  match bounding_box {
    Some(bbox) => densified.clip(bbox),
    None => Ok(densified),
  }
}

fn to_ecef_points(
  points: &[Positioned<Point3D>],
  ellipsoid: &Ellipsoid,
) -> Result<Vec<Positioned<EcefPoint>>, GeodistError> {
  points
    .iter()
    .map(|positioned| {
      geodetic_to_ecef(positioned.point, ellipsoid).map(|ecef| Positioned {
        point: ecef,
        index: positioned.index,
      })
    })
    .collect()
}

fn hausdorff_directed_polyline_from_samples<A: GeodesicAlgorithm>(
  algorithm: &A,
  origins: &FlattenedPolyline,
  candidates: &FlattenedPolyline,
) -> Result<PolylineDirectedWitness, GeodistError> {
  let witness = hausdorff_directed_with(algorithm, origins.samples(), candidates.samples())?;
  let (source_part, source_index) = origins.part_and_index(witness.origin_index())?;
  let (target_part, target_index) = candidates.part_and_index(witness.candidate_index())?;

  Ok(PolylineDirectedWitness {
    distance: witness.distance(),
    source_part,
    source_index,
    target_part,
    target_index,
    source_coord: origins.samples()[witness.origin_index()],
    target_coord: candidates.samples()[witness.candidate_index()],
  })
}

fn hausdorff_polyline_from_samples<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &FlattenedPolyline,
  b: &FlattenedPolyline,
) -> Result<PolylineHausdorffWitness, GeodistError> {
  let forward = hausdorff_directed_polyline_from_samples(algorithm, a, b)?;
  let reverse = hausdorff_directed_polyline_from_samples(algorithm, b, a)?;
  let meters = forward.distance().meters().max(reverse.distance().meters());
  let distance = Distance::from_meters(meters)?;

  Ok(PolylineHausdorffWitness {
    distance,
    a_to_b: forward,
    b_to_a: reverse,
  })
}

fn choose_strategy(a_len: usize, b_len: usize) -> HausdorffStrategy {
  if should_use_naive(a_len, b_len) {
    HausdorffStrategy::Naive
  } else {
    HausdorffStrategy::Indexed
  }
}

fn should_use_naive(a_len: usize, b_len: usize) -> bool {
  let min_size = a_len.min(b_len);
  let cross_product = a_len.saturating_mul(b_len);
  min_size < MIN_INDEX_CANDIDATE_SIZE || cross_product <= MAX_NAIVE_CROSS_PRODUCT
}

fn prefer_candidate(current: &Option<DirectedHausdorffMeters>, witness: &DirectedHausdorffMeters) -> bool {
  match current {
    None => true,
    Some(existing) => {
      witness.meters < existing.meters
        || ((witness.meters - existing.meters).abs() <= f64::EPSILON
          && witness.candidate_index < existing.candidate_index)
    }
  }
}

fn should_break_search(current: &DirectedHausdorffMeters, candidate_distance: f64) -> bool {
  candidate_distance - current.meters > f64::EPSILON
}

fn hausdorff_directed_positioned_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  origins: &[Positioned<Point>],
  candidates: &[Positioned<Point>],
) -> Result<HausdorffDirectedWitness, GeodistError> {
  ensure_non_empty(origins)?;
  ensure_non_empty(candidates)?;

  let strategy = choose_strategy(origins.len(), candidates.len());
  let raw = match strategy {
    HausdorffStrategy::Naive => hausdorff_directed_naive(algorithm, origins, candidates)?,
    HausdorffStrategy::Indexed => hausdorff_directed_indexed(algorithm, origins, candidates)?,
  };

  HausdorffDirectedWitness::from_raw(raw)
}

fn hausdorff_positioned<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Positioned<Point>],
  b: &[Positioned<Point>],
) -> Result<HausdorffWitness, GeodistError> {
  let forward = hausdorff_directed_positioned_with(algorithm, a, b)?;
  let reverse = hausdorff_directed_positioned_with(algorithm, b, a)?;
  HausdorffWitness::new(forward, reverse)
}

fn hausdorff_directed_3d_from_ecef(
  origins: &[Positioned<EcefPoint>],
  candidates: &[Positioned<EcefPoint>],
) -> Result<HausdorffDirectedWitness, GeodistError> {
  ensure_non_empty(origins)?;
  ensure_non_empty(candidates)?;

  let strategy = choose_strategy(origins.len(), candidates.len());
  let raw = match strategy {
    HausdorffStrategy::Naive => hausdorff_directed_3d_naive(origins, candidates),
    HausdorffStrategy::Indexed => hausdorff_directed_3d_indexed(origins, candidates),
  };

  HausdorffDirectedWitness::from_raw(raw)
}

fn hausdorff_directed_naive<A: GeodesicAlgorithm>(
  algorithm: &A,
  origins: &[Positioned<Point>],
  candidates: &[Positioned<Point>],
) -> Result<DirectedHausdorffMeters, GeodistError> {
  let mut best: Option<DirectedHausdorffMeters> = None;

  for origin in origins {
    let mut nearest: Option<(f64, usize)> = None;
    for candidate in candidates {
      let meters = algorithm.geodesic_distance(origin.point, candidate.point)?.meters();
      if nearest.is_none_or(|(current, _)| meters < current) {
        nearest = Some((meters, candidate.index));
      }
    }

    let (min_distance, nearest_index) = nearest.expect("candidate set validated as non-empty");
    let witness = DirectedHausdorffMeters {
      meters: min_distance,
      origin_index: origin.index,
      candidate_index: nearest_index,
    };

    if best.is_none_or(|current| witness.meters > current.meters) {
      best = Some(witness);
    }
  }

  best.ok_or(GeodistError::EmptyPointSet)
}

fn hausdorff_directed_indexed<A: GeodesicAlgorithm>(
  algorithm: &A,
  origins: &[Positioned<Point>],
  candidates: &[Positioned<Point>],
) -> Result<DirectedHausdorffMeters, GeodistError> {
  let index = crate::surface::SurfaceIndex::new(candidates.iter().map(|p| (p.point, p.index)));
  let mut best: Option<DirectedHausdorffMeters> = None;

  for origin in origins {
    let (meters, candidate_index) = index.nearest(algorithm, origin.point)?;
    let origin_witness = DirectedHausdorffMeters {
      meters,
      origin_index: origin.index,
      candidate_index,
    };

    if best.is_none_or(|current| origin_witness.meters > current.meters) {
      best = Some(origin_witness);
    }
  }

  best.ok_or(GeodistError::EmptyPointSet)
}

/// Directed 3D Hausdorff distance using a naive O(n*m) search.
///
/// Iterates over every origin/candidate pair and returns the maximum of the
/// per-origin nearest-neighbor distances measured in ECEF meters.
fn hausdorff_directed_3d_naive(
  origins: &[Positioned<EcefPoint>],
  candidates: &[Positioned<EcefPoint>],
) -> DirectedHausdorffMeters {
  let mut best: Option<DirectedHausdorffMeters> = None;

  for origin in origins {
    let mut nearest: Option<(f64, usize)> = None;
    for candidate in candidates {
      let meters = origin.point.distance_to(candidate.point);
      if nearest.is_none_or(|(current, _)| meters < current) {
        nearest = Some((meters, candidate.index));
      }
    }

    let (min_distance, nearest_index) = nearest.expect("candidate set validated as non-empty");
    let witness = DirectedHausdorffMeters {
      meters: min_distance,
      origin_index: origin.index,
      candidate_index: nearest_index,
    };

    if best.is_none_or(|current| witness.meters > current.meters) {
      best = Some(witness);
    }
  }

  best.expect("origin set validated as non-empty")
}

/// Directed 3D Hausdorff distance using an R-tree for nearest-neighbor lookup.
///
/// Builds an index over the candidate set and queries the closest point for
/// each origin, computing distances in ECEF meters.
fn hausdorff_directed_3d_indexed(
  origins: &[Positioned<EcefPoint>],
  candidates: &[Positioned<EcefPoint>],
) -> DirectedHausdorffMeters {
  let index = RTree::bulk_load(index_ecef_points(candidates));
  let mut best: Option<DirectedHausdorffMeters> = None;

  for origin in origins {
    let query = [origin.point.x, origin.point.y, origin.point.z];
    let mut nearest: Option<DirectedHausdorffMeters> = None;

    for candidate in index.nearest_neighbor_iter(query) {
      let meters = origin.point.distance_to(candidate.point);
      let witness = DirectedHausdorffMeters {
        meters,
        origin_index: origin.index,
        candidate_index: candidate.source_index,
      };

      if prefer_candidate(&nearest, &witness) {
        nearest = Some(witness);
      }

      if let Some(current) = nearest
        && should_break_search(&current, meters)
      {
        break;
      }
    }

    let origin_witness = nearest.expect("candidate set validated as non-empty");

    if best.is_none_or(|current| origin_witness.meters > current.meters) {
      best = Some(origin_witness);
    }
  }

  best.expect("origin set validated as non-empty")
}

fn index_ecef_points(points: &[Positioned<EcefPoint>]) -> Vec<IndexedEcefPoint> {
  points
    .iter()
    .copied()
    .map(|positioned| IndexedEcefPoint {
      point: positioned.point,
      source_index: positioned.index,
    })
    .collect()
}

#[derive(Clone, Copy)]
struct IndexedEcefPoint {
  point: EcefPoint,
  source_index: usize,
}

impl RTreeObject for IndexedEcefPoint {
  type Envelope = AABB<[f64; 3]>;

  fn envelope(&self) -> Self::Envelope {
    AABB::from_point([self.point.x, self.point.y, self.point.z])
  }
}

impl PointDistance for IndexedEcefPoint {
  fn distance_2(&self, point: &[f64; 3]) -> f64 {
    let query = EcefPoint::new(point[0], point[1], point[2]);
    self.point.squared_distance_to(query)
  }
}

#[cfg(test)]
mod tests {
  use super::*;
  use crate::{geodesic_distance, geodesic_distance_3d};

  #[test]
  fn identical_sets_have_zero_distance() {
    let a = [Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 1.0).unwrap()];
    let b = a;

    let d = hausdorff(&a, &b).unwrap();
    assert_eq!(d.distance().meters(), 0.0);
  }

  #[test]
  fn asymmetric_directed_distance() {
    let a = [Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 2.0).unwrap()];
    let b = [Point::new(0.0, 0.0).unwrap()];

    let directed = hausdorff_directed(&a, &b).unwrap().distance().meters();
    let expected = geodesic_distance(a[1], b[0]).unwrap().meters();
    assert!((directed - expected).abs() < 1e-9);

    let symmetric = hausdorff(&a, &b).unwrap().distance().meters();
    assert_eq!(symmetric, directed);
  }

  #[test]
  fn directed_witness_reports_indices() {
    let far = Point::new(0.0, 2.0).unwrap();
    let near = Point::new(0.0, 0.5).unwrap();
    let candidate = Point::new(0.0, 0.0).unwrap();

    let witness = hausdorff_directed(&[far, near], &[candidate]).unwrap();
    assert_eq!(witness.origin_index(), 0);
    assert_eq!(witness.candidate_index(), 0);
  }

  #[test]
  fn symmetric_witness_captures_both_directions() {
    let a = [Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 1.0).unwrap()];
    let b = [Point::new(0.0, 0.0).unwrap()];

    let witness = hausdorff(&a, &b).unwrap();
    assert_eq!(witness.a_to_b().origin_index(), 1);
    assert_eq!(witness.a_to_b().candidate_index(), 0);
    assert_eq!(witness.b_to_a().origin_index(), 0);
    assert_eq!(witness.b_to_a().candidate_index(), 0);
    assert_eq!(witness.distance().meters(), witness.a_to_b().distance().meters());
  }

  #[test]
  fn rejects_empty_inputs() {
    let point = Point::new(0.0, 0.0).unwrap();
    assert!(matches!(
      hausdorff_directed(&[], &[point]),
      Err(GeodistError::EmptyPointSet)
    ));
    assert!(matches!(hausdorff(&[point], &[]), Err(GeodistError::EmptyPointSet)));
  }

  #[test]
  fn propagates_validation_error() {
    let bad_point = Point { lat: 95.0, lon: 0.0 };
    let good_point = Point::new(0.0, 0.0).unwrap();

    let result = hausdorff_directed(&[bad_point], &[good_point]);
    assert!(matches!(result, Err(GeodistError::InvalidLatitude(95.0))));
  }

  #[test]
  fn accepts_custom_algorithm_strategy() {
    struct ZeroAlgorithm;

    impl GeodesicAlgorithm for ZeroAlgorithm {
      fn geodesic_distance(&self, _p1: Point, _p2: Point) -> Result<Distance, GeodistError> {
        Distance::from_meters(0.0)
      }
    }

    let a = [Point::new(0.0, 0.0).unwrap()];
    let b = [Point::new(10.0, 10.0).unwrap()];

    let distance = hausdorff_with(&ZeroAlgorithm, &a, &b).unwrap();
    assert_eq!(distance.distance().meters(), 0.0);
  }

  #[test]
  fn uses_index_for_large_sets() {
    let a: Vec<Point> = (0..70).map(|i| Point::new(0.0, i as f64 * 0.1).unwrap()).collect();
    let b: Vec<Point> = (0..70)
      .map(|i| Point::new(0.0, i as f64 * 0.1 + 0.05).unwrap())
      .collect();

    let distance = hausdorff_directed(&a, &b).unwrap().distance().meters();
    let expected = geodesic_distance(a[0], b[0]).unwrap().meters();

    assert!((distance - expected).abs() < 1e-6);
  }

  #[test]
  fn strategy_prefers_naive_for_small_inputs() {
    assert!(should_use_naive(10, 100));
    assert!(should_use_naive(60, 60));
    assert!(!should_use_naive(70, 70));
  }

  #[test]
  fn clips_points_before_distance() {
    let inside = Point::new(0.0, 0.0).unwrap();
    let outside = Point::new(50.0, 50.0).unwrap();
    let bounding_box = BoundingBox::new(-1.0, 1.0, -1.0, 1.0).unwrap();

    let distance = hausdorff_clipped(&[inside, outside], &[inside], bounding_box).unwrap();
    assert_eq!(distance.distance().meters(), 0.0);
  }

  #[test]
  fn clipped_variants_error_when_filter_removes_all_points() {
    let point = Point::new(10.0, 10.0).unwrap();
    let bounding_box = BoundingBox::new(-1.0, 1.0, -1.0, 1.0).unwrap();

    let result = hausdorff_clipped(&[point], &[point], bounding_box);
    assert!(matches!(result, Err(GeodistError::EmptyPointSet)));
  }

  #[test]
  fn clipped_directed_preserves_original_indices() {
    let inside = Point::new(0.0, 0.0).unwrap(); // index 0
    let outside = Point::new(10.0, 10.0).unwrap(); // index 1
    let bounding_box = BoundingBox::new(-1.0, 1.0, -1.0, 1.0).unwrap();

    let witness = hausdorff_directed_clipped(&[inside, outside], &[inside], bounding_box).unwrap();
    assert_eq!(witness.origin_index(), 0);
    assert_eq!(witness.candidate_index(), 0);
  }

  #[test]
  fn identical_3d_sets_have_zero_distance() {
    let a = [
      Point3D::new(0.0, 0.0, 0.0).unwrap(),
      Point3D::new(0.0, 1.0, 10.0).unwrap(),
    ];
    let b = a;

    let distance = hausdorff_3d(&a, &b).unwrap();
    assert_eq!(distance.distance().meters(), 0.0);
  }

  #[test]
  fn directed_3d_distance_reflects_altitude_delta() {
    let ground = Point3D::new(0.0, 0.0, 0.0).unwrap();
    let elevated = Point3D::new(0.0, 0.0, 500.0).unwrap();

    let directed = hausdorff_directed_3d(&[ground], &[elevated]).unwrap();
    assert!((directed.distance().meters() - 500.0).abs() < 1e-9);
  }

  #[test]
  fn clipped_variants_filter_3d_points() {
    let inside = Point3D::new(0.0, 0.0, 100.0).unwrap();
    let outside = Point3D::new(10.0, 0.0, 0.0).unwrap();
    let bounding_box = BoundingBox::new(-1.0, 1.0, -1.0, 1.0).unwrap();

    let distance = hausdorff_clipped_3d(&[inside, outside], &[inside], bounding_box).unwrap();
    assert_eq!(distance.distance().meters(), 0.0);
  }

  #[test]
  fn uses_index_for_large_sets_3d() {
    let a: Vec<Point3D> = (0..70)
      .map(|i| Point3D::new(0.0, i as f64 * 0.1, 0.0).unwrap())
      .collect();
    let b: Vec<Point3D> = (0..70)
      .map(|i| Point3D::new(0.0, i as f64 * 0.1 + 0.05, 0.0).unwrap())
      .collect();

    let distance = hausdorff_directed_3d(&a, &b).unwrap().distance().meters();
    let expected = geodesic_distance_3d(a[0], b[0]).unwrap().meters();

    assert!((distance - expected).abs() < 1e-6);
  }

  #[test]
  fn directed_3d_witness_reports_indices() {
    let far = Point3D::new(0.0, 0.0, 100.0).unwrap();
    let near = Point3D::new(0.0, 0.0, 10.0).unwrap();
    let candidate = Point3D::new(0.0, 0.0, 0.0).unwrap();

    let witness = hausdorff_directed_3d(&[far, near], &[candidate]).unwrap();
    assert_eq!(witness.origin_index(), 0);
    assert_eq!(witness.candidate_index(), 0);
    assert!((witness.distance().meters() - 100.0).abs() < 1e-9);
  }

  #[test]
  fn indexed_search_finds_the_nearer_point_across_the_antimeridian() {
    let origin = Point::new(0.0, 179.99999).unwrap();
    let mut candidates = vec![
      Point::new(0.0, -179.99999).unwrap(),
      Point::new(0.0, 179.99989).unwrap(),
      Point::new(0.0, 179.99999 - 290.0 / 111_195.0).unwrap(),
    ];
    // Spread the points so the nearest lies in another branch.
    candidates.extend((3..32).map(|i| Point::new(5.0, f64::from(i) * 360.0 / 32.0 - 180.0).unwrap()));
    let expected = hausdorff_directed(&[origin], &candidates).unwrap();
    assert_eq!(expected.candidate_index(), 0);
    assert_eq!(hausdorff_directed(&[origin; 128], &candidates).unwrap(), expected);
  }

  #[test]
  fn indexed_search_breaks_ties_by_candidate_order() {
    let origins: Vec<Point> = (0..35).map(|_| Point::new(0.0, 0.0).unwrap()).collect();
    let mut candidates = vec![Point::new(0.0, 1.0).unwrap(), Point::new(0.0, -1.0).unwrap()];
    candidates.extend(
      (0..198)
        .map(|i| Point::new(10.0, i as f64 * 0.1).unwrap())
        .collect::<Vec<Point>>(),
    );

    let witness = hausdorff_directed(&origins, &candidates).unwrap();
    assert_eq!(witness.candidate_index(), 0);
    assert_eq!(witness.origin_index(), 0);
  }

  #[test]
  fn polyline_directed_maps_parts_and_indices() {
    let options = DensificationOptions {
      max_segment_length_m: Some(5_000_000.0),
      max_segment_angle_deg: None,
      sample_cap: 100,
    };

    let a = vec![
      vec![Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 10.0).unwrap()],
      vec![Point::new(5.0, 0.0).unwrap(), Point::new(5.0, 10.0).unwrap()],
    ];
    let b = vec![vec![Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 10.0).unwrap()]];

    let witness = hausdorff_directed_polyline(&a, &b, options).unwrap();

    assert_eq!(witness.source_part(), 1);
    assert_eq!(witness.source_index(), 0);
    assert_eq!(witness.target_part(), 0);
    assert_eq!(witness.target_index(), 0);
    assert_eq!(witness.source_coord(), Point::new(5.0, 0.0).unwrap());
    assert_eq!(witness.target_coord(), Point::new(0.0, 0.0).unwrap());
  }

  #[test]
  fn polyline_clipped_errors_when_no_samples_survive() {
    let options = DensificationOptions::default();
    let a = vec![vec![Point::new(10.0, 10.0).unwrap(), Point::new(10.0, 10.5).unwrap()]];
    let bbox = BoundingBox::new(-1.0, 1.0, -1.0, 1.0).unwrap();

    let result = hausdorff_polyline_clipped(&a, &a, options, bbox);
    assert!(matches!(result, Err(GeodistError::EmptyPointSet)));
  }

  #[test]
  fn strategy_cutover_respects_cross_product_threshold() {
    assert!(should_use_naive(32, 125));
    assert!(!should_use_naive(32, 126));
  }
}

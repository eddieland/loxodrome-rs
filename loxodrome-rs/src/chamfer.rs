//! Chamfer distance between densified polylines using nearest-neighbor search.
//!
//! Inputs are degrees; outputs are meters.

use crate::algorithms::{GeodesicAlgorithm, Spherical};
use crate::hausdorff::PolylineDirectedWitness;
use crate::polyline::{DensificationOptions, FlattenedPolyline, densify_multiline};
use crate::{BoundingBox, Distance, GeodistError, Point};

// Keep the O(n*m) fallback for small collections where index build overhead
// outweighs nearest-neighbor savings.
const MIN_INDEX_CANDIDATE_SIZE: usize = 32;
const MAX_NAIVE_CROSS_PRODUCT: usize = 4_000;
const WITNESS_TOLERANCE_M: f64 = 1e-12;

/// Reduce nearest distances over **samples**. More samples on one
/// stretch give it more weight. The result stays in metres.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum ChamferReduction {
  /// Average the source distances. For two directions, average the
  /// two means with equal weight even for unequal sample counts.
  #[default]
  Mean,
  /// Add distances in sample order. The symmetric result halves the
  /// sum of the two directional totals.
  Sum,
  /// Keep a worst pair. Maxima within 10⁻¹² m use the earlier
  /// sample indices. The larger directional result wins.
  Max,
}

/// One comparison from source samples to their nearest targets.
/// Only a maximum has a single pair that explains it.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct ChamferDirectedResult {
  distance: Distance,
  witness: Option<PolylineDirectedWitness>,
}

impl ChamferDirectedResult {
  /// Metres after reducing the source samples in order.
  pub const fn distance(&self) -> Distance {
    self.distance
  }

  /// Present only for [`ChamferReduction::Max`]. The indices refer to
  /// samples after any clipping.
  pub const fn witness(&self) -> Option<PolylineDirectedWitness> {
    self.witness
  }
}

/// Both directions with equal weight for mean and sum. See
/// [`ChamferReduction`] for how to combine them.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct ChamferResult {
  distance: Distance,
  a_to_b: ChamferDirectedResult,
  b_to_a: ChamferDirectedResult,
}

impl ChamferResult {
  /// Metres after combining both directions. A sum is halved too.
  pub const fn distance(&self) -> Distance {
    self.distance
  }

  /// First path as source. Only its retained samples contribute terms.
  pub const fn a_to_b(&self) -> ChamferDirectedResult {
    self.a_to_b
  }

  /// Second path as source. Its sample count can differ.
  pub const fn b_to_a(&self) -> ChamferDirectedResult {
    self.b_to_a
  }
}

/// Reduce nearest distances from `a` to `b` in metres. Both sampling and
/// distance use the default sphere. Each side has its own sample cap. Inserted
/// points count in the witness indices. See [`crate::hausdorff`] for search
/// costs.
///
/// # Errors
/// A [sampling error](crate::densify_multiline), an invalid distance or overflowing total.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn chamfer_directed_polyline(
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  reduction: ChamferReduction,
) -> Result<ChamferDirectedResult, GeodistError> {
  chamfer_directed_polyline_with(&Spherical::default(), a, b, options, reduction)
}

/// Reduce nearest distances from `a` to `b` in metres. Only distances between
/// samples use the supplied algorithm. The samples still follow the default
/// sphere. Each side has its own sample cap. Inserted points count in the
/// witness indices. See [`crate::hausdorff`] for search costs.
///
/// # Errors
/// A [sampling error](crate::densify_multiline), a solver error or an invalid distance or overflowing total.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn chamfer_directed_polyline_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  reduction: ChamferReduction,
) -> Result<ChamferDirectedResult, GeodistError> {
  chamfer_directed_polyline_internal(algorithm, a, b, options, reduction, None)
}

/// Combine both directions as in [`ChamferReduction`] in metres. Both sampling
/// and distance use the default sphere. Each side has its own sample cap.
/// Inserted points count in the witness indices. See [`crate::hausdorff`] for
/// search costs.
///
/// ```
/// use loxodrome_rs::{ChamferReduction, Point, chamfer_polyline};
/// let path = [vec![Point::new(0.0, 0.0)?, Point::new(0.0, 0.001)?]];
/// let same = chamfer_polyline(&path, &path, Default::default(), ChamferReduction::Mean)?;
/// assert_eq!(same.distance().meters(), 0.0);
/// # Ok::<(), loxodrome_rs::GeodistError>(())
/// ```
///
/// # Errors
/// A [sampling error](crate::densify_multiline), an invalid distance or overflowing total.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn chamfer_polyline(
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  reduction: ChamferReduction,
) -> Result<ChamferResult, GeodistError> {
  chamfer_polyline_with(&Spherical::default(), a, b, options, reduction)
}

/// Combine both directions as in [`ChamferReduction`] in metres. Only distances
/// between samples use the supplied algorithm. The samples still follow the
/// default sphere. Each side has its own sample cap. Inserted points count in
/// the witness indices. See [`crate::hausdorff`] for search costs.
///
/// # Errors
/// A [sampling error](crate::densify_multiline), a solver error or an invalid distance or overflowing total.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn chamfer_polyline_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  reduction: ChamferReduction,
) -> Result<ChamferResult, GeodistError> {
  chamfer_polyline_internal(algorithm, a, b, options, reduction, None)
}

/// Reduce nearest distances from `a` to `b` in metres. Both sampling and
/// distance use the default sphere. Filter samples after applying the cap. A
/// crossing can disappear if no sample lies inside or on the box. Indices count
/// retained samples. See [`crate::hausdorff`] for search costs.
///
/// # Errors
/// A [sampling error](crate::densify_multiline), an empty side after filtering, an invalid distance or overflowing total.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn chamfer_directed_polyline_clipped(
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  reduction: ChamferReduction,
  bounding_box: BoundingBox,
) -> Result<ChamferDirectedResult, GeodistError> {
  chamfer_directed_polyline_internal(&Spherical::default(), a, b, options, reduction, Some(bounding_box))
}

/// Reduce nearest distances from `a` to `b` in metres. Only distances between
/// samples use the supplied algorithm. The samples still follow the default
/// sphere. Filter samples after applying the cap. A crossing can disappear if
/// no sample lies inside or on the box. Indices count retained samples. See
/// [`crate::hausdorff`] for search costs.
///
/// # Errors
/// A [sampling error](crate::densify_multiline), an empty side after filtering, a solver error or an invalid distance or overflowing total.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn chamfer_directed_polyline_clipped_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  reduction: ChamferReduction,
  bounding_box: BoundingBox,
) -> Result<ChamferDirectedResult, GeodistError> {
  chamfer_directed_polyline_internal(algorithm, a, b, options, reduction, Some(bounding_box))
}

/// Combine both directions as in [`ChamferReduction`] in metres. Both sampling
/// and distance use the default sphere. Filter samples after applying the cap.
/// A crossing can disappear if no sample lies inside or on the box. Indices
/// count retained samples. See [`crate::hausdorff`] for search costs.
///
/// # Errors
/// A [sampling error](crate::densify_multiline), an empty side after filtering, an invalid distance or overflowing total.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn chamfer_polyline_clipped(
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  reduction: ChamferReduction,
  bounding_box: BoundingBox,
) -> Result<ChamferResult, GeodistError> {
  chamfer_polyline_internal(&Spherical::default(), a, b, options, reduction, Some(bounding_box))
}

/// Combine both directions as in [`ChamferReduction`] in metres. Only distances
/// between samples use the supplied algorithm. The samples still follow the
/// default sphere. Filter samples after applying the cap. A crossing can
/// disappear if no sample lies inside or on the box. Indices count retained
/// samples. See [`crate::hausdorff`] for search costs.
///
/// # Errors
/// A [sampling error](crate::densify_multiline), an empty side after filtering, a solver error or an invalid distance or overflowing total.
///
/// # Panics
/// Extreme subdivision counts can overflow as in [`crate::densify_multiline`].
pub fn chamfer_polyline_clipped_with<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  reduction: ChamferReduction,
  bounding_box: BoundingBox,
) -> Result<ChamferResult, GeodistError> {
  chamfer_polyline_internal(algorithm, a, b, options, reduction, Some(bounding_box))
}

fn chamfer_directed_polyline_internal<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  reduction: ChamferReduction,
  bounding_box: Option<BoundingBox>,
) -> Result<ChamferDirectedResult, GeodistError> {
  let samples_a = densify_and_clip(a, options, bounding_box.as_ref())?;
  let samples_b = densify_and_clip(b, options, bounding_box.as_ref())?;
  chamfer_directed_from_samples(algorithm, &samples_a, &samples_b, reduction)
}

fn chamfer_polyline_internal<A: GeodesicAlgorithm>(
  algorithm: &A,
  a: &[Vec<Point>],
  b: &[Vec<Point>],
  options: DensificationOptions,
  reduction: ChamferReduction,
  bounding_box: Option<BoundingBox>,
) -> Result<ChamferResult, GeodistError> {
  let samples_a = densify_and_clip(a, options, bounding_box.as_ref())?;
  let samples_b = densify_and_clip(b, options, bounding_box.as_ref())?;

  let forward = chamfer_directed_from_samples(algorithm, &samples_a, &samples_b, reduction)?;
  let reverse = chamfer_directed_from_samples(algorithm, &samples_b, &samples_a, reduction)?;

  let meters = match reduction {
    ChamferReduction::Max => forward.distance().meters().max(reverse.distance().meters()),
    ChamferReduction::Mean | ChamferReduction::Sum => (forward.distance().meters() + reverse.distance().meters()) / 2.0,
  };
  let distance = Distance::from_meters(meters)?;

  Ok(ChamferResult {
    distance,
    a_to_b: forward,
    b_to_a: reverse,
  })
}

fn chamfer_directed_from_samples<A: GeodesicAlgorithm>(
  algorithm: &A,
  origins: &FlattenedPolyline,
  candidates: &FlattenedPolyline,
  reduction: ChamferReduction,
) -> Result<ChamferDirectedResult, GeodistError> {
  ensure_non_empty(origins)?;
  ensure_non_empty(candidates)?;

  let strategy = choose_strategy(origins.len(), candidates.len());
  match strategy {
    ChamferStrategy::Naive => chamfer_directed_naive(algorithm, origins, candidates, reduction),
    ChamferStrategy::Indexed => chamfer_directed_indexed(algorithm, origins, candidates, reduction),
  }
}

fn chamfer_directed_naive<A: GeodesicAlgorithm>(
  algorithm: &A,
  origins: &FlattenedPolyline,
  candidates: &FlattenedPolyline,
  reduction: ChamferReduction,
) -> Result<ChamferDirectedResult, GeodistError> {
  let mut sum = 0.0;
  let mut worst: Option<WitnessCandidate> = None;

  for (origin_index, origin) in origins.samples().iter().copied().enumerate() {
    let mut nearest: Option<(f64, usize)> = None;

    for (candidate_index, candidate) in candidates.samples().iter().copied().enumerate() {
      let meters = algorithm.geodesic_distance(origin, candidate)?.meters();

      if nearest.is_none_or(|(current, _)| meters < current)
        || (nearest.is_some_and(|(current, _)| (meters - current).abs() <= f64::EPSILON)
          && candidate_index < nearest.map(|(_, index)| index).unwrap_or(usize::MAX))
      {
        nearest = Some((meters, candidate_index));
      }
    }

    let (min_distance, candidate_index) = nearest.expect("candidate set validated as non-empty");
    sum += min_distance;

    if matches!(reduction, ChamferReduction::Max) {
      let candidate = WitnessCandidate {
        distance: min_distance,
        origin_index,
        candidate_index,
      };

      if prefer_witness(origins, candidates, worst.as_ref(), &candidate) {
        worst = Some(candidate);
      }
    }
  }

  finalize_directed_result(origins, candidates, reduction, sum, worst)
}

fn chamfer_directed_indexed<A: GeodesicAlgorithm>(
  algorithm: &A,
  origins: &FlattenedPolyline,
  candidates: &FlattenedPolyline,
  reduction: ChamferReduction,
) -> Result<ChamferDirectedResult, GeodistError> {
  let index = crate::surface::SurfaceIndex::new(candidates.samples().iter().enumerate().map(|(i, &p)| (p, i)));
  let mut sum = 0.0;
  let mut worst: Option<WitnessCandidate> = None;

  for (origin_index, origin) in origins.samples().iter().copied().enumerate() {
    let (min_distance, candidate_index) = index.nearest(algorithm, origin)?;
    sum += min_distance;

    if matches!(reduction, ChamferReduction::Max) {
      let candidate = WitnessCandidate {
        distance: min_distance,
        origin_index,
        candidate_index,
      };

      if prefer_witness(origins, candidates, worst.as_ref(), &candidate) {
        worst = Some(candidate);
      }
    }
  }

  finalize_directed_result(origins, candidates, reduction, sum, worst)
}

fn finalize_directed_result(
  origins: &FlattenedPolyline,
  candidates: &FlattenedPolyline,
  reduction: ChamferReduction,
  sum: f64,
  worst: Option<WitnessCandidate>,
) -> Result<ChamferDirectedResult, GeodistError> {
  let sample_count = origins.len() as f64;
  let (distance, witness) = match reduction {
    ChamferReduction::Mean => (Distance::from_meters(sum / sample_count)?, None),
    ChamferReduction::Sum => (Distance::from_meters(sum)?, None),
    ChamferReduction::Max => {
      let realizing = worst.expect("worst candidate recorded for max reduction");
      let witness = build_witness(origins, candidates, realizing)?;
      let distance = witness.distance();
      (distance, Some(witness))
    }
  };

  Ok(ChamferDirectedResult { distance, witness })
}

fn build_witness(
  origins: &FlattenedPolyline,
  candidates: &FlattenedPolyline,
  realizing: WitnessCandidate,
) -> Result<PolylineDirectedWitness, GeodistError> {
  let distance = Distance::from_meters(realizing.distance)?;
  PolylineDirectedWitness::from_indices(
    origins,
    candidates,
    distance,
    realizing.origin_index,
    realizing.candidate_index,
  )
}

fn witness_key(
  origins: &FlattenedPolyline,
  candidates: &FlattenedPolyline,
  candidate: &WitnessCandidate,
) -> (usize, usize, usize, usize) {
  let (source_part, source_index) = origins
    .part_and_index(candidate.origin_index)
    .expect("origin index generated from samples");
  let (target_part, target_index) = candidates
    .part_and_index(candidate.candidate_index)
    .expect("candidate index generated from samples");

  (source_part, source_index, target_part, target_index)
}

fn prefer_witness(
  origins: &FlattenedPolyline,
  candidates: &FlattenedPolyline,
  current: Option<&WitnessCandidate>,
  candidate: &WitnessCandidate,
) -> bool {
  match current {
    None => true,
    Some(existing) => {
      if candidate.distance - existing.distance > WITNESS_TOLERANCE_M {
        return true;
      }

      if (candidate.distance - existing.distance).abs() <= WITNESS_TOLERANCE_M {
        let existing_key = witness_key(origins, candidates, existing);
        let candidate_key = witness_key(origins, candidates, candidate);
        return candidate_key < existing_key;
      }

      false
    }
  }
}

fn choose_strategy(a_len: usize, b_len: usize) -> ChamferStrategy {
  if should_use_naive(a_len, b_len) {
    ChamferStrategy::Naive
  } else {
    ChamferStrategy::Indexed
  }
}

fn should_use_naive(a_len: usize, b_len: usize) -> bool {
  let min_size = a_len.min(b_len);
  let cross_product = a_len.saturating_mul(b_len);
  min_size < MIN_INDEX_CANDIDATE_SIZE || cross_product <= MAX_NAIVE_CROSS_PRODUCT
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

const fn ensure_non_empty(polyline: &FlattenedPolyline) -> Result<(), GeodistError> {
  if polyline.is_empty() {
    return Err(GeodistError::EmptyPointSet);
  }
  Ok(())
}

#[derive(Debug, Clone, Copy)]
struct WitnessCandidate {
  distance: f64,
  origin_index: usize,
  candidate_index: usize,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum ChamferStrategy {
  Naive,
  Indexed,
}

#[cfg(test)]
mod tests {
  use super::*;
  use crate::geodesic_distance;

  #[test]
  fn indexed_crossings_match_all_pairs() {
    let options = DensificationOptions {
      max_segment_length_m: Some(500_000.0),
      max_segment_angle_deg: None,
      sample_cap: 1024,
    };
    for sign in [-1.0, 1.0] {
      let origins = (0..256)
        .map(|i| Point::new(f64::from(i) * 0.01, sign * 179.99999).unwrap())
        .collect();
      let candidates = (0..1024)
        .map(|i| {
          let lon = if i % 2 == 0 { -179.99998 } else { 179.99996 };
          Point::new(f64::from(i) * 0.0025, sign * lon).unwrap()
        })
        .collect();
      let a = densify_multiline(&[origins], options).unwrap();
      let b = densify_multiline(&[candidates], options).unwrap();
      let sphere = Spherical::default();
      for reduction in [ChamferReduction::Mean, ChamferReduction::Sum, ChamferReduction::Max] {
        let expected = chamfer_directed_naive(&sphere, &a, &b, reduction).unwrap();
        assert_eq!(chamfer_directed_indexed(&sphere, &a, &b, reduction).unwrap(), expected);
      }
    }
  }

  #[test]
  fn chamfer_mean_matches_expected_average() {
    let line_a = vec![vec![Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 1.0).unwrap()]];
    let line_b = vec![vec![Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 2.0).unwrap()]];
    let options = DensificationOptions {
      max_segment_length_m: Some(500_000.0),
      max_segment_angle_deg: None,
      sample_cap: 10_000,
    };

    let directed = chamfer_directed_polyline(&line_a, &line_b, options, ChamferReduction::Mean).unwrap();
    let expected =
      Distance::from_meters(geodesic_distance(line_a[0][1], line_b[0][0]).unwrap().meters() / 2.0).unwrap();

    assert!((directed.distance().meters() - expected.meters()).abs() < 1.0);
    assert!(directed.witness().is_none());
  }

  #[test]
  fn chamfer_sum_averages_directions() {
    let line_a = vec![vec![Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 1.0).unwrap()]];
    let line_b = vec![vec![Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 2.0).unwrap()]];
    let options = DensificationOptions {
      max_segment_length_m: Some(500_000.0),
      max_segment_angle_deg: None,
      sample_cap: 10_000,
    };

    let symmetric = chamfer_polyline(&line_a, &line_b, options, ChamferReduction::Sum).unwrap();
    assert!(symmetric.distance().meters() > 0.0);
    assert!(symmetric.a_to_b().witness().is_none());
    assert!(symmetric.b_to_a().witness().is_none());
    assert!(symmetric.distance().meters() >= symmetric.a_to_b().distance().meters());
  }

  #[test]
  fn chamfer_max_emits_witness_with_tie_breaks() {
    let line_a = vec![vec![
      Point::new(0.0, 0.0).unwrap(),
      Point::new(0.0, 0.5).unwrap(),
      Point::new(0.0, 1.0).unwrap(),
    ]];
    let line_b = vec![vec![Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 0.1).unwrap()]];
    let options = DensificationOptions {
      max_segment_length_m: Some(1_000_000.0),
      max_segment_angle_deg: None,
      sample_cap: 10_000,
    };

    let directed = chamfer_directed_polyline(&line_a, &line_b, options, ChamferReduction::Max).unwrap();
    let witness = directed.witness().expect("witness emitted for max reduction");
    assert_eq!(witness.source_part(), 0);
    assert_eq!(witness.source_index(), 2);
    assert_eq!(witness.target_index(), 1);
    assert_eq!(directed.distance(), witness.distance());
  }

  #[test]
  fn chamfer_clipped_errors_when_empty() {
    let line_a = vec![vec![Point::new(0.0, 0.0).unwrap(), Point::new(0.0, 1.0).unwrap()]];
    let line_b = vec![vec![Point::new(10.0, 0.0).unwrap(), Point::new(10.0, 1.0).unwrap()]];
    let options = DensificationOptions::default();
    let bbox = BoundingBox::new(-1.0, 1.0, -1.0, 1.0).unwrap();

    let result = chamfer_directed_polyline_clipped(&line_a, &line_b, options, ChamferReduction::Mean, bbox);
    assert!(matches!(result, Err(GeodistError::EmptyPointSet)));
  }
}

//! Shared nearest-point search for Hausdorff and Chamfer distances.

use rstar::RTree;
use rstar::primitives::GeomWithData;

use crate::{GeodesicAlgorithm, GeodistError, Point};

pub struct SurfaceIndex {
  tree: RTree<GeomWithData<[f64; 3], (Point, usize)>>,
}

fn unit_vector(point: Point) -> [f64; 3] {
  let (sin_lat, cos_lat) = point.lat.to_radians().sin_cos();
  let (sin_lon, cos_lon) = point.lon.to_radians().sin_cos();
  [cos_lat * cos_lon, cos_lat * sin_lon, sin_lat]
}

impl SurfaceIndex {
  pub fn new(points: impl Iterator<Item = (Point, usize)>) -> Self {
    let entries = points.map(|(point, index)| GeomWithData::new(unit_vector(point), (point, index)));
    Self {
      tree: RTree::bulk_load(entries.collect()),
    }
  }

  pub fn nearest(&self, algorithm: &impl GeodesicAlgorithm, origin: Point) -> Result<(f64, usize), GeodistError> {
    let radius = algorithm.minimum_radius_m();
    let mut best = None;
    for (entry, chord_squared) in self.tree.nearest_neighbor_iter_with_distance_2(unit_vector(origin)) {
      // A chord is shorter than its arc. Allow for rounding in both unit
      // vectors, especially where +180 and -180 represent the same meridian.
      let lower_m = (chord_squared.sqrt() - 32.0 * f64::EPSILON) * radius;
      if best.is_some_and(|(meters, _)| lower_m > meters) {
        break;
      }
      let (point, index) = entry.data;
      let candidate = (algorithm.geodesic_distance(origin, point)?.meters(), index);
      if best.is_none_or(|current| candidate < current) {
        best = Some(candidate);
      }
    }
    best.ok_or(GeodistError::EmptyPointSet)
  }
}

#[cfg(test)]
mod tests {
  use super::*;
  use crate::{Ellipsoid, Geographiclib, Spherical};

  fn check(algorithm: &impl GeodesicAlgorithm, origin: Point, candidates: &[Point]) {
    let tree = SurfaceIndex::new(candidates.iter().copied().enumerate().map(|(i, point)| (point, i)));
    let expected = candidates
      .iter()
      .enumerate()
      .map(|(i, &point)| (algorithm.geodesic_distance(origin, point).unwrap().meters(), i))
      .min_by(|a, b| a.partial_cmp(b).unwrap())
      .unwrap();
    assert_eq!(tree.nearest(algorithm, origin).unwrap(), expected);
  }

  #[test]
  fn chord_order_can_differ_from_ellipsoid_order() {
    let origin = Point::new(0.0, 0.0).unwrap();
    let candidates = [Point::new(0.0, 1.0).unwrap(), Point::new(1.003, 0.0).unwrap()];
    check(&Spherical::default(), origin, &candidates);
    check(
      &Geographiclib::from_ellipsoid(Ellipsoid::wgs84()).unwrap(),
      origin,
      &candidates,
    );
  }

  #[test]
  fn first_candidate_wins_even_across_the_date_line() {
    for lon in [-180.0, 0.0, 180.0] {
      let origin = Point::new(0.0, lon).unwrap();
      let offset = if lon == 0.0 { 0.001 } else { 179.999 };
      let mut candidates = vec![Point::new(0.0, offset).unwrap(), Point::new(0.0, -offset).unwrap()];
      candidates.extend((0..128).map(|i| Point::new(5.0, f64::from(i) * 2.0 - 128.0).unwrap()));
      for _ in 0..2 {
        check(&Spherical::default(), origin, &candidates);
        check(
          &Geographiclib::from_ellipsoid(Ellipsoid::wgs84()).unwrap(),
          origin,
          &candidates,
        );
        candidates.swap(0, 1);
      }
    }
  }
}

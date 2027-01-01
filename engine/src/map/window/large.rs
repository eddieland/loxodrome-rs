//! Draw rectangles on planes tangent at the antimeridian and both poles.
//! Intersect each ray from the geocenter with WGS84. This gives us known
//! straight borders, including exact midpoints many km from the corners.

use serde_json::json;

use super::Outline;
use crate::frame::{LocalFrame, ecef};
use crate::grid::GridPosition;
use crate::rows::edit;
use crate::space::Space;
use crate::tests::open;

fn at(pole: i32, x: f64, y: f64) -> [i64; 2] {
  let a = 6_378_137.0;
  let b = 6_356_752.314_245;
  let (x, y, z) = if pole == 0 {
    (-a, -x, y)
  } else {
    (x, y, f64::from(pole) * b)
  };
  let ndeg = |rad: f64| (rad.to_degrees() * 1e9).round() as i64;
  let lon = ndeg(y.atan2(x));
  let lat = ndeg(z.atan2(x.hypot(y) * (b / a) * (b / a)));
  [if lon == 180_000_000_000 { -lon } else { lon }, lat]
}

fn fits(outline: &Outline, path: &[[i64; 2]], radius_m: f64) -> bool {
  let [lon_ndeg, lat_ndeg] = path[0];
  let frame = LocalFrame::at(GridPosition { lon_ndeg, lat_ndeg });
  let positions: Vec<_> = path.iter().map(|&[x, y]| ecef(y, x)).collect();
  outline.contains(
    positions[0],
    &frame,
    &(frame.project_all(&positions), false),
    radius_m * 1e6,
  )
}

#[test]
fn town_and_county_across_the_date_line_and_around_each_pole() {
  for pole in [-1, 0, 1] {
    let p = |x, y| at(pole, x, y);
    for (w, h) in [(30_000., 20_000.), (150_000., 100_000.)] {
      let corners = vec![p(-w, -h), p(w, -h), p(w, h), p(-w, h)];
      let outline = Outline::read(Space::WGS84, corners).unwrap();
      for (x, y) in [(0., 0.), (w - 500., h - 500.), (-w + 500., 0.), (0., -h + 500.)] {
        assert!(fits(&outline, &[p(x, y)], 400.));
      }
      for sign in [-1., 1.] {
        for margin in [-5., 1., 3.] {
          assert_eq!(fits(&outline, &[p(sign * (w - margin), 0.)], 2.), margin > 2.);
          assert_eq!(fits(&outline, &[p(0., sign * (h - margin))], 2.), margin > 2.);
        }
      }
      let line = [p(w - 300., -5_000.), p(w - 15., 4_000.)];
      assert!(fits(&outline, &line, 10.));
      assert!(!fits(&outline, &line, 20.));
      // Both endpoints and the first disk fit. The path crosses a dent.
      let dent = Outline::read(
        Space::WGS84,
        vec![
          p(-w, -h),
          p(w, -h),
          p(w, h),
          p(100., h),
          p(0., -500.),
          p(-100., h),
          p(-w, h),
        ],
      )
      .unwrap();
      let line = [p(-500., 0.), p(500., 0.)];
      for end in line {
        assert!(fits(&dent, &[end], 5.));
      }
      assert!(!fits(&dent, &line, 5.));
    }
  }
}

#[test]
fn an_unsplit_chord_would_let_a_disk_escape() {
  // The central section of this 315 km edge reaches farther north
  // than the parallel. In the search plane the projected chord lies
  // another 6 m north of the arc, enough for a false pass.
  let east = 2_000_000_000_i64;
  let top = 45_000_000_000_i64;
  let middle = ((1. / 2_f64.to_radians().cos()).atan().to_degrees() * 1e9).round() as i64;
  let south = Outline::read(
    Space::WGS84,
    vec![
      [-east, top],
      [east, top],
      [east, top - 2 * east / 3],
      [-east, top - 2 * east / 3],
    ],
  )
  .unwrap();
  let north = Outline::read(
    Space::WGS84,
    vec![[-east, top], [east, top], [east, top + east], [-east, top + east]],
  )
  .unwrap();
  for (survey, sign) in [(&south, -1), (&north, 1)] {
    assert!(!fits(survey, &[[0, middle - sign * 9_000]], 0.));
    assert!(!fits(survey, &[[0, middle + sign * 9_000]], 2.));
    assert!(fits(survey, &[[0, middle + sign * 27_000]], 2.));
    // A link can put the center of a search 18 km from the plane origin.
    let frame = LocalFrame::at(GridPosition {
      lon_ndeg: 0,
      lat_ndeg: middle + sign * 162_000_000,
    });
    for distance in [1, 3] {
      let start = ecef(middle + sign * distance * 9_000, 0);
      let disk = (vec![frame.project(start)], false);
      assert_eq!(survey.contains(start, &frame, &disk, 2e6), distance == 3);
    }
  }
}

#[test]
fn only_survey_corners_get_the_larger_limit() {
  let mut map = open();
  let w = 5_000_000_000_i64;
  let shell = json!([[0, 0], [w, 0], [w, 10000], [0, 10000]]);
  let rows = json!({"crs":"OGC:CRS84","covers":{"shell":shell},"left":[]});
  edit(&mut map, &rows.to_string()).unwrap();
  let drawing = json!({"crs":"OGC:CRS84","ring":[{"id":"long","plan":{"shell":shell}}]});
  edit(&mut map, &drawing.to_string()).unwrap();
  assert_eq!(map.omitted.len(), 1);
  assert_eq!(
    map.omitted[0].finding["expected"],
    "every position within 20000 m of the first"
  );
  let too_far = vec![[0, 0], [6_000_000_000_i64, 0], [0, 10000]];
  assert!(Outline::read(Space::WGS84, too_far).unwrap_err().contains("600000 m"));
}

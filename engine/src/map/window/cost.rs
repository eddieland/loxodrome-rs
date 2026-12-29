//! Compare the very same nearby searches with and without the outline.
//! Run in release mode on an otherwise quiet machine.
use std::hint::black_box;
use std::time::Instant;

use serde_json::json;

use super::Window;
use crate::measure::{Home, Place};
use crate::rows::edit;
use crate::session::{self, with};
use crate::tests::open;

const N: i32 = 100_000;
const RADIUS_UM: f64 = 50e6;

fn position(turns: f64, fraction: f64) -> [i64; 2] {
  let angle = turns * std::f64::consts::TAU;
  let r = fraction * (1.0 + 0.03 * (angle * 11.0).sin());
  [(r * angle.cos() * 270e6) as i64, (r * angle.sin() * 181e6) as i64]
}

fn searches() -> f64 {
  session::begin(-1, -1);
  with(|s| s.look(Some(RADIUS_UM)));
  let kinds = session::list_new();
  session::list_add(kinds, 3.0);
  let start = Instant::now();
  for thing in 0..N {
    assert!(black_box(session::near_thing(thing, kinds, RADIUS_UM)) >= 0);
  }
  start.elapsed().as_secs_f64() * 1e3
}

fn median(mut times: Vec<f64>) -> f64 {
  times.sort_by(f64::total_cmp);
  times[times.len() / 2]
}

#[test]
#[ignore = "100,000 searches over a 2,000-corner survey"]
fn survey_cost() {
  let shell: Vec<_> = (0..2000).map(|i| position(f64::from(i) / 2000., 1.)).collect();
  let mut state = 173_u32;
  let mut draw = || {
    state = state.wrapping_mul(1664525).wrapping_add(1013904223);
    f64::from(state) / f64::from(u32::MAX)
  };
  // One in ten lies in a narrow strip near the border. Keep every
  // disk inside so that a gap can never save the cost of a search.
  let rows: Vec<_> = (0..N)
    .map(|i| {
      let r = if i % 10 == 0 { 0.995 } else { 0.995 * draw().sqrt() };
      json!({"id":i.to_string(),"plan":position(draw(),r)})
    })
    .collect();
  let mut map = open();
  edit(&mut map, &json!({"crs":"OGC:CRS84","left":rows}).to_string()).unwrap();
  let header = json!({"shell":shell});
  let start = Instant::now();
  let mut window = Window::read(&map, &header).unwrap();
  let prepare = start.elapsed();
  let home = Home::at(&Place::drawn(&map, 0, 0).unwrap());
  let probes: Vec<_> = (0..N)
    .map(|t| {
      let p = Place::drawn(&map, t as _, 0).unwrap();
      let frame = home.plane_from(&p);
      (p.ecef, frame, frame.project(p.ecef))
    })
    .collect();
  let handle = with(|s| s.hold_map(map));
  let (mut plain, mut covered, mut alone) = (vec![], vec![], vec![]);
  searches(); // Build and warm the nearby tree once.
  for n in 0..21 {
    if n % 2 == 0 {
      plain.push(searches());
    }
    with(|s| s.map_mut().unwrap().window = Some(window));
    covered.push(searches());
    window = with(|s| s.map_mut().unwrap().window.take().unwrap());
    if n % 2 == 1 {
      plain.push(searches());
    }
    let mut shape = (vec![[0, 0]], false);
    let start = Instant::now();
    for &(p, frame, q) in &probes {
      shape.0[0] = q;
      assert!(black_box(window.outside([3].into_iter(), p, &frame, &shape, RADIUS_UM)).is_none());
    }
    alone.push(start.elapsed().as_secs_f64() * 1e3);
  }
  session::drop_map(handle);
  let (a, b, c) = (median(plain), median(covered), median(alone));
  eprintln!(
    "Prepare {prepare:?}. {N} searches, ms: plain {a:.2}, covered {b:.2} ({:.2}% extra), coverage alone {c:.2} ({:.2}% of plain)",
    100. * (b / a - 1.),
    100. * c / a
  );
}

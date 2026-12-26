//! Kernel costs behind a proposed park exit rule. No bindings or new engine
//! words.
use std::hint::black_box;
use std::time::Instant;

use loxodrome_engine::frame::{Ecef, LocalFrame, sin_cos_deg};
use loxodrome_engine::geometry::{direction_deg, left_of};
use loxodrome_engine::measure::{Home, Place, drawn_at};

fn time<T>(what: &str, mut operation: impl FnMut() -> T) {
  const N: usize = 200_000;
  let mut samples = [0.0; 11];
  for sample in &mut samples {
    let start = Instant::now();
    for _ in 0..N {
      black_box(operation());
    }
    *sample = start.elapsed().as_secs_f64() * 1e9 / N as f64;
  }
  samples.sort_by(f64::total_cmp);
  println!("{what:20} {:6.2} ns", samples[5]);
}

fn normal(p: &Place) -> Ecef {
  let (s, c) = sin_cos_deg(p.position.lat_ndeg as f64 / 1e9);
  let (y, x) = sin_cos_deg(p.position.lon_ndeg as f64 / 1e9);
  [c * x, c * y, s]
}

fn elevated(p: &Place, height_m: f64) -> Ecef {
  let n = normal(p);
  [0, 1, 2].map(|i| p.ecef[i] + height_m * n[i])
}

fn along(frame: &LocalFrame, start: &Place) -> [f64; 2] {
  let [e, n] = frame.project(start.ecef).map(|u| -(u as f64));
  let run = (e * e + n * n).sqrt();
  [e / run, n / run]
}

fn local(frame: &LocalFrame, [a, b]: [f64; 2], q: Ecef) -> [i64; 2] {
  let [e, n] = frame.project(q).map(|u| u as f64);
  [a * e + b * n, -b * e + a * n].map(|u| u.round() as i64)
}

fn up(origin: Ecef, vertical: Ecef, q: Ecef) -> i64 {
  let d = [0, 1, 2].map(|i| q[i] - origin[i]);
  ((d[0] * vertical[0] + d[1] * vertical[1] + d[2] * vertical[2]) * 1e6).round() as i64
}

fn main() {
  let point = |east, north| drawn_at(45., 3., 0., [east, north]).unwrap();
  let (start, exit, lamp) = (point(-3., -4.), point(0., 0.), point(0.8, 1.4));
  let home = Home::at(&exit);
  let frame = LocalFrame::at(exit.position);
  let axis = along(&frame, &start);
  let vertical = normal(&exit);
  let origin = elevated(&exit, 10.);
  let light = elevated(&lamp, 12.);
  let [x, y] = local(&frame, axis, lamp.ecef);
  assert!((x - 1_600_000).abs() < 200 && (y - 200_000).abs() < 200);
  assert!((up(origin, vertical, light) - 2_000_000).abs() < 2);
  time("distance", || home.distance_um(black_box(&exit), black_box(&lamp)));
  time("direction", || direction_deg(black_box(&exit), black_box(&lamp)));
  time("left_of", || {
    left_of(&home, black_box(&start), black_box(&exit), black_box(&lamp))
  });
  time("new horizontal frame", || LocalFrame::at(black_box(exit.position)));
  time("last edge axis", || along(&frame, black_box(&start)));
  time("cached XY", || frame.project(black_box(lamp.ecef)));
  time("ahead and left", || local(&frame, axis, black_box(lamp.ecef)));
  time("elevate WGS84", || elevated(black_box(&lamp), 12.));
  time("up cached XYZ", || up(origin, vertical, black_box(light)));
  time("exit check cached", || {
    let [ahead, left] = local(&frame, axis, black_box(lamp.ecef));
    let lift = up(origin, vertical, black_box(light));
    (0..=2_000_000).contains(&ahead) && left.abs() <= 600_000 && lift < 2_200_000
  });
  time("plan pin", || point(black_box(0.96), black_box(1.28)));
}

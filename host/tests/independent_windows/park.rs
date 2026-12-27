//! Geometry and expectations use only the generated rows. No call to a
//! spatial index, coverage test, piece planner or judge.
use serde_json::json;

type Position = [i64; 2];
type Point = [f64; 2];

pub struct Park {
  pub complete: String,
  pub window: String,
  pub cuts: [Vec<i64>; 2],
  pub jobs: Vec<Job>,
}

pub struct Job {
  pub rule: &'static str,
  pub key: String,
  pub at: Position,
  pub measured: usize,
  pub limit: usize,
  pub retained: bool,
  pub margin_m: f64,
  pub cropped: usize,
  pub deep: bool,
}

// SplitMix64. Give each park its own stream for a one-index replay.
struct Draw(u64);

impl Draw {
  fn below(&mut self, n: u64) -> u64 {
    self.0 = self.0.wrapping_add(0x9e37_79b9_7f4a_7c15);
    let mut z = self.0;
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
    (z ^ (z >> 31)) % n
  }

  fn around(&mut self, p: Point, half_width_m: u64) -> Point {
    p.map(|v| v + self.below(200 * half_width_m + 1) as f64 / 100. - half_width_m as f64)
  }
}

// WGS84 in meridian coordinates. Project directly using the difference of
// longitudes. Stay in metres without rounding to the engine's grid.
fn meridian([lon, lat]: Position) -> [f64; 4] {
  let phi = (lat as f64 / 1e9).to_radians();
  let e2 = 0.006_694_379_990_141_316_5;
  let n = 6_378_137. / (1. - e2 * phi.sin().powi(2)).sqrt();
  [
    (lon as f64 / 1e9).to_radians(),
    phi,
    n * phi.cos(),
    n * (1. - e2) * phi.sin(),
  ]
}

fn project(origin: Position, p: Position) -> Point {
  let [west, phi, r0, z0] = meridian(origin);
  let [lon, _, r, z] = meridian(p);
  let (sin, cos) = (lon - west).sin_cos();
  [r * sin, (z - z0) * phi.cos() - (r * cos - r0) * phi.sin()]
}

// The central sections are straight in the plane reached by following
// rays from the centre of the ellipsoid out to the tangent plane.
fn central(origin: Position, p: Position) -> Point {
  let [west, phi, r0, z0] = meridian(origin);
  let [lon, _, r, z] = meridian(p);
  let (sin, cos) = (lon - west).sin_cos();
  let scale = (r0 * phi.cos() + z0 * phi.sin()) / (r * cos * phi.cos() + z * phi.sin());
  [
    scale * r * sin,
    (scale * z - z0) * phi.cos() - (scale * r * cos - r0) * phi.sin(),
  ]
}

// At 160 m (the farthest path end plus its buffer), depth below the
// tangent plane is < 2.1 mm. Scaling out by that amount changes plan
// positions by < 0.01 mm even allowing 22 km for geodetic tilt.
// Leave 2 mm uncertainty for the two charts and snapped coordinates.
pub const GUARD_M: f64 = 0.002;
const DEEP_M: f64 = 10. + GUARD_M;

fn minus([x, y]: Point, [u, v]: Point) -> Point {
  [x - u, y - v]
}

fn norm([x, y]: Point) -> f64 {
  x.hypot(y)
}

fn side(p: Point, a: Point, b: Point) -> f64 {
  let [x, y] = minus(p, a);
  let [u, v] = minus(b, a);
  (u * y - v * x) / u.hypot(v)
}

struct View {
  origin: Position,
  corners: Vec<Point>,
}

impl View {
  fn new(origin: Position, shell: &[Position]) -> Self {
    let corners: Vec<_> = shell.iter().map(|&p| central(origin, p)).collect();
    let n = corners.len();
    for i in 0..n {
      assert!(side(corners[(i + 2) % n], corners[i], corners[(i + 1) % n]) > 0.);
    }
    Self { origin, corners }
  }

  // In a convex window the least signed clearance of an entire segment
  // is attained at one of its ends. This tests the full tube by half-planes.
  fn clearance(&self, p: Position) -> f64 {
    let point = central(self.origin, p);
    let n = self.corners.len();
    (0..n)
      .map(|i| side(point, self.corners[i], self.corners[(i + 1) % n]))
      .fold(f64::INFINITY, f64::min)
  }

  fn trees(&self, trees: &[Position], path: &[Position]) -> usize {
    let path: Vec<_> = path.iter().map(|&p| project(self.origin, p)).collect();
    assert!(path.iter().all(|&p| norm(p) + 6. < 160.));
    trees
      .iter()
      .filter(|&&p| {
        let q = project(self.origin, p);
        let mut best = norm(minus(q, path[0]));
        for pair in path.windows(2) {
          let [x, y] = minus(q, pair[0]);
          let [u, v] = minus(pair[1], pair[0]);
          let t = ((x * u + y * v) / (u * u + v * v)).clamp(0., 1.);
          best = best.min((x - t * u).hypot(y - t * v));
        }
        assert!((best - 6.).abs() > 0.000_01, "ambiguous tree distance {best}");
        best < 6.
      })
      .count()
  }
}

pub fn generate(index: usize) -> Park {
  let mut draw = Draw(0x5a7c_430d_1257_0000 + index as u64);
  let lat = draw.below(146_001) as f64 / 1000. - 73.;
  let lon = if index.is_multiple_of(7) {
    180.
  } else {
    draw.below(356_001) as f64 / 1000. - 178.
  };
  let (s, c) = (draw.below(360) as f64).to_radians().sin_cos();
  // Draw in a central chart of the auxiliary sphere. Convert reduced
  // latitude back to geodetic latitude, round and wrap. Recompute every
  // expectation from those integer positions.
  let ratio = 1. - 1. / 298.257_223_563;
  let (sb, cb) = (ratio * lat.to_radians().tan()).atan().sin_cos();
  let position = |[x, y]: Point| {
    let east = (c * x - s * y) / 6_378_137.;
    let north = (s * x + c * y) / 6_378_137.;
    let front = cb - sb * north;
    let lon = ((lon + east.atan2(front).to_degrees()) * 1e9).round() as i64;
    let lat = (sb + cb * north).atan2(ratio * front.hypot(east)).to_degrees();
    [
      (lon + 180_000_000_000).rem_euclid(360_000_000_000) - 180_000_000_000,
      (lat * 1e9).round() as i64,
    ]
  };
  let wide = index.is_multiple_of(5);
  let (w, h) = if index.is_multiple_of(20) {
    (
      150_000. + draw.below(130_000) as f64,
      65_000. + draw.below(60_000) as f64,
    )
  } else if wide {
    (13_000. + draw.below(3500) as f64, 3100. + draw.below(1600) as f64)
  } else {
    (65. + draw.below(90) as f64, 60. + draw.below(85) as f64)
  };
  let n = if index.is_multiple_of(3) { 24 } else { 4 };
  let vertex = |i: usize| {
    let (sin, cos) = (std::f64::consts::TAU * i as f64 / n as f64).sin_cos();
    [w * sin, -h * cos]
  };
  let shell: Vec<_> = (0..n).map(vertex).map(position).collect();
  assert_eq!(norm(project(shell[n / 4], shell[3 * n / 4])) > 20_000., wide);
  let edge = 3 * n / 8;
  let shift = (index % 9) as f64 * 2. - 4.;
  let by_edge = [0, 1].map(|i| (vertex(edge)[i] + vertex(edge + 1)[i]) / 2. - shift);
  let mut kiosks = Vec::new();
  let mut seats = Vec::new();
  let mut trails = Vec::new();
  let mut trees = Vec::new();
  let anchors = [
    [0., 0.],
    if wide {
      [0.76 * w, -0.09 * h]
    } else {
      [0.2 * w, -0.14 * h]
    },
    by_edge,
    [w, 0.],
    [-w, 0.],
    [0., -h - 65.],
  ];
  for (i, anchor) in anchors.into_iter().enumerate() {
    let center = draw.around(anchor, 5);
    let marker = draw.around(center, 10);
    kiosks.push((position(center), position(marker), draw.below(2) == 0));
    for _ in 0..(draw.below(4) + u64::from(i == 0 || i == 5)) {
      let seat = position(draw.around(center, 8));
      assert!(norm(project(position(center), seat)) < 12.);
      seats.push((seat, i));
    }
    for p in [center, marker] {
      for _ in 0..draw.below(7) {
        trees.push(position(draw.around(p, 8)));
      }
    }
    if i < 4 {
      let a = draw.around(center, 16);
      let b = draw.around(center, 16);
      trails.push([a, center, b].map(position));
    }
  }
  // Keep a crossing with both ends out of the window, and force at
  // least one omitted tree near a searched corner.
  trails.push([[-w, -70.], [-w + 15., 0.], [-w, 70.]].map(position));
  trees.push(position([w + 4., 0.]));

  // Crop trees and seats with a 1 cm fringe. Keep the kiosks, markers
  // and crossing lines, including when a sign points to a cropped tree.
  let chart = View::new(shell[0], &shell);
  let keep = |p| chart.clearance(p) >= -0.01;
  assert!(!keep(*trees.last().unwrap()));
  let visible: Vec<_> = trees.iter().copied().filter(|&p| keep(p)).collect();
  let [a, b, c] = *trails.last().unwrap();
  assert!(!keep(a) && keep(b) && !keep(c));
  let mut data = json!({"crs":"OGC:CRS84","tree":[],"trail":[],"kiosk":[],"marker":[],"seat":[]});
  let mut jobs = Vec::new();
  for (i, &point) in trees.iter().enumerate() {
    data["tree"]
      .as_array_mut()
      .unwrap()
      .push(json!({"id":format!("t{i}"),"geometry":point}));
  }
  for (i, &(at, marker, quiet)) in kiosks.iter().enumerate() {
    let zone = if quiet { "quiet" } else { "open" };
    // The last tree is outside. Its repeated entries still count.
    let signs = vec![format!("t{}", trees.len() - 1); (index + i) % 4];
    jobs.push(Job {
      rule: "kiosk.signs",
      key: format!("kiosk.signs/K%2F{i}"),
      at,
      limit: 1,
      measured: signs.len(),
      cropped: signs.len(),
      retained: true,
      margin_m: f64::INFINITY,
      deep: chart.clearance(at) >= DEEP_M,
    });
    data["kiosk"]
      .as_array_mut()
      .unwrap()
      .push(json!({"id":format!("K/{i}"),"geometry":at,"marker":format!("M{i}"),"zone":zone,"signs":signs}));
    data["marker"]
      .as_array_mut()
      .unwrap()
      .push(json!({"id":format!("M{i}"),"geometry":marker}));
    let margin = View::new(at, &shell).clearance(at) - 12.;
    jobs.push(Job {
      rule: "kiosk.load",
      key: format!("kiosk.load/K%2F{i}"),
      at,
      limit: 0,
      measured: seats.iter().filter(|s| s.1 == i).count(),
      cropped: seats.iter().filter(|s| s.1 == i && keep(s.0)).count(),
      retained: true,
      margin_m: margin,
      deep: margin >= DEEP_M,
    });
  }
  for (i, &(at, k)) in seats.iter().enumerate() {
    data["seat"]
      .as_array_mut()
      .unwrap()
      .push(json!({"id":format!("B@{i}"),"geometry":at,"kiosk":format!("K/{k}")}));
    let view = View::new(at, &shell);
    let (kiosk, marker, quiet) = kiosks[k];
    for (rule, center) in [
      ("seat.place", at),
      ("seat.kiosk", kiosk),
      ("seat.partner", kiosk),
      ("seat.marker", marker),
      ("seat.capacity", kiosk),
    ] {
      let pair = rule == "seat.capacity";
      let suffix = match rule {
        "seat.capacity" => format!("/K%2F{k}"),
        "seat.partner" => format!("@K%2F{k}"),
        _ => String::new(),
      };
      let margin = view.clearance(center) - 6.;
      let via = rule != "seat.marker" || view.clearance(kiosk) >= DEEP_M;
      jobs.push(Job {
        rule,
        key: format!("{rule}/B%40{i}{suffix}"),
        at,
        limit: if pair && !quiet { 3 } else { 1 },
        measured: view.trees(&trees, &[center]),
        cropped: view.trees(&visible, &[center]),
        retained: keep(at),
        margin_m: margin,
        deep: via && view.clearance(at) >= DEEP_M && margin >= DEEP_M,
      });
    }
  }
  for (i, path) in trails.iter().enumerate() {
    let at = path[0];
    data["trail"]
      .as_array_mut()
      .unwrap()
      .push(json!({"id":format!("L{i}"),"geometry":path}));
    let view = View::new(at, &shell);
    let margin = path.iter().map(|&p| view.clearance(p)).fold(f64::INFINITY, f64::min) - 6.;
    jobs.push(Job {
      rule: "trail.side",
      key: format!("trail.side/L{i}"),
      at,
      limit: 1,
      measured: view.trees(&trees, path),
      cropped: view.trees(&visible, path),
      retained: true,
      margin_m: margin,
      deep: margin >= DEEP_M,
    });
  }
  let complete = data.to_string();
  data["covers"] = json!({"shell":shell,"incoming_m":{"seat.kiosk":12}});
  for kind in ["tree", "seat"] {
    let rows = data[kind].as_array_mut().unwrap();
    let n = rows.len();
    rows.retain(|row| keep(serde_json::from_value::<Position>(row["geometry"].clone()).unwrap()));
    assert!(rows.len() < n);
  }
  let [x, y] = seats[0].0;
  Park {
    complete,
    window: data.to_string(),
    cuts: [vec![x], vec![y]],
    jobs,
  }
}

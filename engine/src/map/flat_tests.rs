use serde_json::json;

use super::{Batch, Map, Space, Thing};
use crate::along::{Field, Profile, Work};
use crate::geometry::{length_before, place_along};
use crate::measure::{Home, Place, length_um};
use crate::schema::Schema;
use crate::tests::{schema, signed};

const EDGE: i64 = 500_000_000_000;

fn mower(resolution_um: u64) -> Map {
  let mut layout = schema();
  layout["crs"] = json!({"flat":"mower", "resolution_um":resolution_um});
  // Until E2 the row reader cannot set the plane. Supply the batch in µm.
  let mut map = Map::new(Schema::read(&signed(layout).to_string()).unwrap()).unwrap();
  map.space = Space::Flat { resolution_um };
  map
}

fn line(map: &mut Map, id: &str, points: &[[i64; 2]]) -> Thing {
  let batch = Batch {
    ids: vec![id],
    starts: vec![0, points.len() as u32],
    lon_ndeg: points.iter().map(|p| p[0]).collect(),
    lat_ndeg: points.iter().map(|p| p[1]).collect(),
    ..Batch::default()
  };
  map.add(&batch).unwrap()[0]
}

#[test]
fn a_mown_strip_keeps_its_exact_length_and_end() {
  for n in [1, 123, 20_000_000_000] {
    for x in [0, 2, 262_143_999_996, EDGE - n, -EDGE] {
      let mut map = mower(1);
      let lane = line(&mut map, "lane", &[[x, x], [x + n, x]]);
      let start = Place::vertex(&map, lane, 0);
      let end = Place::vertex(&map, lane, 1);
      let home = Home::at(&start);
      assert_eq!(length_um(&map, lane), Some(n as f64));
      assert_eq!(map.geometry(lane, 7).unwrap().length_um(), n as f64);
      assert_eq!(length_before(&map, &home, lane, &end), Ok(n as f64));
      assert_eq!(place_along(&map, lane, n as f64).unwrap().unwrap().index, 1);
      let profile = Profile::new(&map, Field::Paired, &[lane], &[lane], &mut Work::default(), 100).unwrap();
      assert_eq!(profile.length(), n as f64);
    }
  }
}

#[test]
fn a_slanted_path_of_whole_micrometres_is_exact() {
  // Both are whole: 643,877,520² + 6,468,343,342² = 6,500,311,058².
  let (x, y, rest) = (643_877_520, 6_468_343_342, 20_000_000_000 - 6_500_311_058);
  for o in [0, 7, -EDGE, EDGE - 30_000_000_000] {
    let mut map = mower(1);
    let path = line(&mut map, "path", &[[o, o], [o + x, o + y], [o + x + rest, o + y]]);
    assert_eq!(length_um(&map, path), Some(2e10));
    // On its own, since the second edge can hide an error of the first.
    let edge = line(&mut map, "edge", &[[o, o], [o + x, o + y]]);
    assert_eq!(length_um(&map, edge), Some(6_500_311_058.0));
    assert_eq!(map.geometry(path, 7).unwrap().length_um(), 2e10);
  }
}

#[test]
fn a_walk_round_the_shed_keeps_every_bit() {
  for r in [1, 1_000_000] {
    let measure = |x: i64| {
      let mut map = mower(r as u64);
      let at = |a, b| [x + a * r, x + b * r];
      let walk = line(&mut map, "walk", &[at(0, 0), at(4, 0), at(4, 5), at(6, 6)]);
      let shed = line(&mut map, "shed", &[at(1, 1), at(3, 3)]);
      let far = line(
        &mut map,
        "lane",
        &[
          at(0, 0).map(|v| v + 30_001_000_000),
          at(1, 0).map(|v| v + 30_001_000_000),
        ],
      );
      let from = Place::vertex(&map, shed, 0);
      let home = Home::at(&from);
      let before = |i| length_before(&map, &home, walk, &Place::vertex(&map, shed, i)).unwrap();
      assert_eq!(before(1) - before(0), (6 * r) as f64);
      let profile = Profile::new(&map, Field::Paired, &[walk], &[shed], &mut Work::default(), 100).unwrap();
      let total = length_um(&map, walk).unwrap();
      assert_eq!(map.geometry(walk, 7).unwrap().length_um(), total);
      assert_eq!(profile.length(), total);
      let station = place_along(&map, walk, 9.5 * r as f64).unwrap().unwrap();
      let gap = profile.min().unwrap();
      [
        total,
        before(0),
        station.index as f64,
        station.part,
        gap.after,
        gap.value,
        home.distance_um(&Place::vertex(&map, walk, 0), &Place::vertex(&map, far, 0)),
      ]
      .map(f64::to_bits)
    };
    for x in [-EDGE, 123_456 * r, EDGE - 30_002_000_000] {
      assert_eq!(measure(x), measure(0));
    }
  }
}

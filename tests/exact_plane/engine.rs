// Loaded as a child test module of map in a disposable copy of the workspace.
use std::io::BufRead;

use serde_json::{Value, json};

use crate::geometry as g;
use crate::grid::GridPosition;
use crate::map::{Map, Thing};
use crate::measure::{self, Home, Place};
use crate::space::Space;

fn point(space: Space, p: &Value) -> Place {
  let mut here = measure::drawn_at(0., 0., 0., [0., 0.]).unwrap();
  here.space = space;
  here.position = GridPosition {
    lon_ndeg: p[0].as_i64().unwrap(),
    lat_ndeg: p[1].as_i64().unwrap(),
  };
  space.check(here.position).unwrap();
  here.ecef = space.place(here.position);
  here
}

fn line(map: &mut Map, points: &Value) -> Thing {
  let path = map.make_line();
  for p in points.as_array().unwrap() {
    let spot = point(map.space(), p);
    map.lengthen(path, &spot).unwrap().unwrap();
  }
  path
}

fn pin(p: Place) -> [i64; 2] {
  [p.position.lon_ndeg, p.position.lat_ndeg]
}
fn station(p: Place) -> Value {
  json!([p.index, p.part.to_bits(), pin(p)])
}

fn read(row: Value) -> Value {
  let mut map = crate::tests::open();
  let space = Space::Flat {
    resolution_um: row["resolution"].as_u64().unwrap(),
  };
  map.space = space;
  let mut out = json!({"id":row["id"],"room":space.retrace_um(),"tie":space.pin_tie_um() as i64});
  if let Some(rings) = row["rings"].as_array() {
    // Walk the connector twice. It lies in the filled part of this shed.
    let mut outline = rings[0].as_array().unwrap().clone();
    outline.extend_from_slice(rings[1].as_array().unwrap());
    let area = line(&mut map, &Value::Array(outline));
    out["inside"] = json!(measure::holds(&map, area, &point(space, &row["p"])));
    return out;
  }
  let a = line(&mut map, &row["line"]);
  let vertex = |i| Place::vertex(&map, a, i);
  let start = vertex(0);
  let home = Home::at(&start);
  out["length"] = json!(measure::length_um(&map, a).unwrap().to_bits());
  out["own"] = json!(
    g::own_crossings(&map, &home, a)
      .unwrap()
      .into_iter()
      .map(pin)
      .collect::<Vec<_>>()
  );
  out["turns"] = json!(
    (0..map.ecef(a).len())
      .filter_map(|i| g::vertex_turn_deg(&map, a, &vertex(i))
        .unwrap()
        .map(|v| (pin(vertex(i)), v.to_bits())))
      .collect::<Vec<_>>()
  );
  if !row["p"].is_null() {
    let p = point(space, &row["p"]);
    out["distance"] = json!(home.distance_um(&start, &p).to_bits());
    out["left"] = json!(
      g::left_of(&home, &start, &vertex(1), &p)
        .ok()
        .flatten()
        .map(f64::to_bits)
    );
    out["foot"] = json!(measure::nearest(&map, &home, a, &p).map(station));
    out["pin"] = json!(measure::nearest_pin(&map, &home, a, &p).map(pin));
    out["gap"] = json!(g::distance_to_thing(&map, &home, a, &p).ok().map(f64::to_bits));
    out["before"] = json!(g::length_before(&map, &home, a, &p).ok().map(f64::to_bits));
    if let Some(at) = row["at"].as_i64() {
      let q = point(space, &row["q"]);
      let prefix = |x| g::length_before(&map, &home, a, x).unwrap();
      out["stretch"] = json!((prefix(&q) - prefix(&p)).abs().to_bits());
      out["at"] = json!(g::place_along(&map, a, at as f64).unwrap().map(pin));
    }
  }
  if !row["other"].is_null() {
    let b = line(&mut map, &row["other"]);
    out["crossings"] = json!(
      g::crossings(&map, &home, a, b)
        .unwrap()
        .into_iter()
        .map(station)
        .collect::<Vec<_>>()
    );
  }
  out
}

#[test]
fn exact_plane() {
  let file = std::fs::File::open(std::env::var("DRAWINGS").unwrap()).unwrap();
  for row in std::io::BufReader::new(file).lines() {
    println!("ANSWER {}", read(serde_json::from_str(&row.unwrap()).unwrap()));
  }
}

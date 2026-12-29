//! Reproduce the drawing errors in docs/exact-limits.md.

use serde_json::json;

use super::{Example, HOMES};
use crate::along::{Field, Profile, Work};
use crate::geometry::{direction_deg, turn_deg};
use crate::map::Map;
use crate::measure::{Home, Place, drawn_at, length_um, size_m2};
use crate::rows::edit;
use crate::schema::Schema;

#[test]
#[ignore = "print a survey of drawing errors"]
fn drawing_errors() {
  let schema = Schema::read(&crate::tests::schema().to_string()).unwrap();
  for x in [0., 100., 15_000.] {
    let example: Example = serde_json::from_value(json!({
      "name":"Gap", "expect":[], "things":[
        {"kind":"line","id":"A","values":{"plan":[[x,0,0],[x+10.,0,2000]]}},
        {"kind":"line","id":"B","values":{"plan":[[x,2,null],[x+10.,5,null]]}},
        {"kind":"ring","id":"C","values":{"plan":{"shell":[[x,0],[x+10.,0],[x+10.,2],[x,2]]}}}
      ]
    }))
    .unwrap();
    let mut worst = [0_f64; 12];
    for [lon, lat, turn] in HOMES {
      for degree in 0..360 {
        let angle = turn + f64::from(degree);
        let rows = example.draw(&schema, [lon, lat, angle]).unwrap();
        let mut map = Map::new(schema.clone()).unwrap();
        edit(&mut map, &rows.to_string()).unwrap();
        let a = Place::vertex(&map, 0, 0);
        let b = Place::vertex(&map, 1, 0);
        let origin = drawn_at(lat, lon, angle, [0., 0.]).unwrap();
        let profile = |field| Profile::new(&map, field, &[0], &[1], &mut Work::default(), 100).unwrap();
        let height = profile(Field::Height);
        let gap = profile(Field::Nearest).min().unwrap().value;
        if degree == 0 && x == 0. {
          println!("{lon} {lat} {turn}: {gap} um");
        }
        // The same 10 km baseline in the drawing plane and the plane
        // of its first vertex, well inside the 20 km radius.
        let [start, end] = [5000., 15000.].map(|east| drawn_at(lat, lon, angle, [east, 0.]).unwrap());
        let across = direction_deg(&a, &b).unwrap().unwrap();
        let along = direction_deg(&a, &Place::vertex(&map, 0, 1)).unwrap().unwrap();
        let errors = [
          Home::at(&origin).distance_um(&a, &b) - 2e6,
          Home::at(&a).distance_um(&a, &b) - 2e6,
          length_um(&map, 0).unwrap() - 10e6,
          height.max().unwrap().value - 2e6,
          height.at(5e6).unwrap().value - 1e6,
          profile(Field::Paired).min().unwrap().value - 2e6,
          gap - 2e6,
          size_m2(&map, 2).unwrap() - 20.,
          turn_deg(-angle, across),
          turn_deg(across, along) - 90.,
          Home::at(&origin).distance_um(&start, &end) - 1e10,
          Home::at(&start).distance_um(&start, &end) - 1e10,
        ];
        for (max, error) in worst.iter_mut().zip(errors) {
          *max = max.max(error.abs());
        }
      }
    }
    println!("Offset {x} m. Maximum absolute errors in µm, m² or degrees:");
    for (name, error) in [
      "gap in drawing plane",
      "gap at A",
      "chord",
      "height",
      "height at 5 m",
      "paired",
      "nearest",
      "area",
      "bearing",
      "right angle",
      "10 km in drawing plane",
      "10 km at start",
    ]
    .into_iter()
    .zip(worst)
    {
      println!("{name}: {error}");
    }
  }
}

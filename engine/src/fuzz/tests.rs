//! Check the quantities a rule would see after loading the generated rows.

use serde_json::{Value, json};

use super::Generator;
use crate::map::Map;
use crate::measure::{length_um, size_m2};
use crate::rows;
use crate::schema::Schema;

fn schema() -> Schema {
  Schema::read(&crate::tests::schema().to_string()).unwrap()
}

fn generator(kind: u8, section: Value) -> Generator {
  let inputs = serde_json::from_value(json!({
    "id":"park.probe", "version":1, "kinds":[kind], "links":[], "limits_by":[],
    "trial":false, "schema":"", "edition":"", "texts":[]
  }))
  .unwrap();
  Generator::new(schema(), &[(&section, &inputs)]).unwrap()
}

fn map(g: &Generator, index: u32) -> Map {
  let data = g.map(1, index, false);
  let map = rows::open(schema(), &data.to_string(), || || {}).unwrap();
  assert!(map.validation("").unwrap().findings.is_empty(), "{data}");
  map
}

fn literal(count: f64, of: &str, unit: &str, factor: f64) -> Value {
  json!({"file":"park.py","line":1,"column":1,"site":[0,1],"of":of,"unit":unit,"factor":factor,"count":count})
}

#[test]
fn area_uses_both_square_units_in_limits_and_source() {
  for (unit, factor) in [("m2", 100.), ("dm2", 1.)] {
    let count = 3000. / factor;
    let g = generator(
      1,
      json!({
        "rule":{"limit":{"name":format!("min_room_{unit}"),"value":{"of":"AreaSize","count":count}}},
        "literals":[literal(count,"AreaSize",unit,factor)]
      }),
    );
    for (i, delta) in [0., -1., 1., 0.5, -0.5, 1., -1., 0.].into_iter().enumerate() {
      let area = size_m2(&map(&g, i as u32), 0).unwrap();
      let expected = (count + delta) * factor / 100.;
      assert!((area - expected).abs() < 0.004, "{unit} case {i}: {area} vs {expected}");
    }
  }
}

#[test]
fn three_differences_need_four_surveyed_vertices() {
  let g = generator(
    0,
    json!({
      "rule":{"limit":{"name":"max_hits","value":0}},
      "measures":{"drops":"edition"},
      "literals":[literal(3.,"count","",1.),literal(460.,"Length","mm",1000.)]
    }),
  );
  for (i, step) in [(5, 461_000), (6, 459_000), (7, 460_000)] {
    let m = map(&g, i);
    assert!(m.things(0).any(|id| m.ecef(id).len() == 4
      && (0..3).all(|j| m.height_um(id, j).unwrap() - m.height_um(id, j + 1).unwrap() == step)));
  }
  for (i, n) in [(13, 4), (14, 2), (15, 3)] {
    let m = map(&g, i);
    assert!(m.things(0).any(|id| m.ecef(id).len() == n + 1));
  }
}

#[test]
fn a_grid_step_is_wider_than_the_micrometre_we_need() {
  for count in [700_000., 880_000., 1_245_343.] {
    let g = generator(
      0,
      json!({
        "rule":{"limit":{"name":"max_hits","value":0}},
        "literals":[literal(count,"Length","um",1.)]
      }),
    );
    for (i, offset) in super::OFFSETS.into_iter().enumerate() {
      let m = map(&g, 3 + i as u32);
      let length = length_um(&m, 0).unwrap();
      assert!(
        (length - count - offset).abs() < 0.5,
        "{count} + {offset} gave {length}"
      );
    }
  }
}

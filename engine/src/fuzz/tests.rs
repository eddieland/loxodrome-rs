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

#[test]
fn work_back_from_the_limit_without_moving_its_literal_site() {
  let mut site = literal(80., "count", "", 1.);
  site["target"] = json!({"of":"Length","unit":"mm","count":800.,"step":10.});
  let g = generator(
    0,
    json!({
      "rule":{"limit":{"name":"max_hits","value":0}},
      "literals":[literal(10.,"count","",1.),site]
    }),
  );
  assert_eq!(g.first_case(&site), Some(3));
  for (i, mm) in [805., 795., 810., 790., 800.].into_iter().enumerate() {
    let m = map(&g, 3 + i as u32);
    assert_eq!(m.height_um(0, 0), Some((mm * 1000.) as i64));
    assert!((length_um(&m, 0).unwrap() - mm * 1000.).abs() < 60.);
  }
}

#[test]
fn pair_one_count_with_a_length_in_the_same_row() {
  let mut site = literal(800., "count", "", 1.);
  site["target"] = json!({"of":"Length","unit":"mm","count":800.,"step":1.,"product":true});
  let g = generator(
    2,
    json!({
      "rule":{"limit":{"name":"max_hits","value":0}},
      "literals":[site]
    }),
  );
  for i in 5..=7 {
    let row = &g.map(1, i, false)["thing"][0];
    assert_eq!(row["count"], 1);
    assert_eq!(row["likes"].as_array().unwrap().len(), 1);
    assert_eq!(row["width"], [801., 799., 800.][i as usize - 5]);
  }
}

#[test]
fn a_native_target_has_no_patch_site_and_shares_the_settings_schedule() {
  let mut site = literal(80., "count", "", 1.);
  site.as_object_mut().unwrap().remove("site");
  site["file"] = "rules/chute.rs".into();
  site["target"] = json!({"of":"Length","unit":"mm","count":800.,"step":10.});
  let g = generator(
    0,
    json!({
      "rule":{"limit":{"name":"max_hits","value":0},"exceptions":[{"where":{"staffed":true},"limit":1}]},
      "targets":[site]
    }),
  );
  assert_eq!(g.first_case(&site), Some(3));
  assert_eq!(g.exception_cases(), vec![8]);
  assert_eq!(map(&g, 7).height_um(0, 0), Some(800_000));
}

#[test]
fn discrete_probes_cross_a_limit_even_when_one_step_rounds_away() {
  let mut site = literal(270., "count", "", 1.);
  site["target"] = json!({"of":"count","unit":"","count":90.,"step":1./3.});
  let g = generator(2, json!({"rule":{"limit":{"value":0}},"literals":[site]}));
  for (i, n) in [(5, 91), (6, 89), (7, 90)] {
    assert_eq!(g.map(1, i, false)["thing"][0]["count"], n);
  }
  let g = generator(
    0,
    json!({"rule":{"limit":{"value":0}},
    "literals":[literal(700_000.,"Length","um",1.)]}),
  );
  for (i, h) in [(5, 701_000), (6, 699_000), (7, 700_000)] {
    assert_eq!(map(&g, i).height_um(0, 0), Some(h));
  }
}

#[test]
fn a_product_tries_more_than_one_multiplier() {
  let mut site = literal(800., "count", "", 1.);
  site["target"] = json!({"of":"Length","unit":"mm","count":800.,"step":1.,"product":true});
  let g = generator(2, json!({"rule":{"limit":{"value":0}},"literals":[site]}));
  let data = g.map(1, 7, false);
  let row = &data["thing"][1];
  assert_eq!(row["likes"].as_array().unwrap().len(), 2);
  assert_eq!(row["count"], 2);
  assert_eq!(row["width"], 400.);
}

#[test]
fn a_flat_layout_cannot_supply_geographic_fuzz_drawings() {
  let mut layout = schema();
  layout.crs = crate::schema::Crs::Flat {
    flat: "mower".into(),
    resolution_um: 1000,
  };
  assert!(Generator::new(layout, &[]).is_err_and(|why| why.contains(crate::schema::Crs::NOT_BUILT)));
}

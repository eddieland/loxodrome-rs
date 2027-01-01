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
  assert_eq!(g.first_case(&site), Some(11));
  for (i, mm) in [805., 795., 810., 790., 800.].into_iter().enumerate() {
    let m = map(&g, 11 + i as u32);
    assert!((length_um(&m, 0).unwrap() - mm * 100.).abs() < 60.);
    assert!((length_um(&m, 1).unwrap() - mm * 1000.).abs() < 60.);
    for end in [0, 1] {
      assert_eq!(m.height_um(1, end), Some((mm * 1000.) as i64));
    }
  }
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

#[test]
fn targets_leave_the_settings_and_literal_schedule_in_place() {
  let build = |sites| generator(0, json!({"rule":{"limit":{"value":0}},"literals":sites}));
  let raw: Vec<_> = (20..30).map(|n| literal(f64::from(n), "count", "", 1.)).collect();
  let mut sites = raw.clone();
  for site in &mut sites {
    site["target"] = json!({"of":"Length","unit":"mm","count":800.,"step":10.});
  }
  let (old, new) = (build(raw), build(sites.clone()));
  for site in &sites {
    assert_eq!(old.first_case(site), new.first_case(site));
  }
  let changed = (0..64)
    .filter(|&i| old.map(1, i, false) != new.map(1, i, false))
    .count();
  assert_eq!(changed, 5);
}

#[test]
fn invalid_source_numbers_say_to_rebuild() {
  let mut site = literal(80., "count", "", 1.);
  site["target"] = json!({"of":"Length","unit":"s","count":800.,"step":10.});
  let inputs = serde_json::from_value(
    json!({"id":"park.probe","version":1,"kinds":[0],"links":[],"limits_by":[],
    "trial":false,"schema":"","edition":"","texts":[]}),
  )
  .unwrap();
  let section = json!({"rule":{"limit":{"value":0}},"literals":[site]});
  assert!(Generator::new(schema(), &[(&section, &inputs)]).is_err_and(|e| e.contains("rebuild")));
}

use jsonschema::draft202012;
use serde_json::json;

use crate::{Layout, read};

const PARK: &str = include_str!("../../../tests/park/schema.toml");

fn park() -> Layout {
  read("schema.toml", PARK).unwrap()
}

#[test]
fn standalone_rows_have_inherited_fields_and_only_written_links() {
  let rows = park().row_schemas();
  assert!(!rows.contains_key("frame"));
  let net = &rows["net"];
  assert_eq!(net["$schema"], "https://json-schema.org/draft/2020-12/schema");
  assert_eq!(net["title"], "Net");
  assert!(net["description"].as_str().unwrap().contains("A net to climb."));
  let fields = &net["properties"];
  assert!(fields["tested_with"]["description"].as_str().unwrap().contains("kg"));
  assert!(fields["posts"]["description"].as_str().unwrap().contains("Post"));
  assert!(rows["post"]["properties"].get("carries").is_none());

  let validator = draft202012::new(net).unwrap();
  let mut row = json!({"id":"N", "geometry":[[0,0],[1,0]], "age_group":null});
  assert!(validator.is_valid(&row));
  for posts in [json!(null), json!([]), json!("P"), json!(["P", "P"])] {
    row["posts"] = posts;
    assert!(validator.is_valid(&row), "{row}");
  }
  row["age_group"] = json!("adults");
  assert!(!validator.is_valid(&row));
}

#[test]
fn a_survey_uses_the_named_field_and_whole_heights_in_its_own_unit() {
  let toml = r#"
    name = "park"
    version = 1
    crs = "OGC:CRS84"
    [kind.Mower]
    about = "A mower."
    [kind.Mower.track]
    about = "The last cut."
    holds = "line_z"
    unit = "m"
    datum = "park-bench-1"
  "#;
  let rows = read("schema.toml", toml).unwrap().row_schemas();
  let mower = draft202012::new(&rows["mower"]).unwrap();
  assert!(mower.is_valid(&json!({"id":"M"})));
  let mut row = json!({"id":"M","track":null});
  assert!(mower.is_valid(&row));
  for z in [json!(0.0), json!(-2147483), json!(2147483)] {
    row["track"] = json!([[0, 0, z], [1, 0, 0]]);
    assert!(mower.is_valid(&row), "{row}");
  }
  for z in [json!(null), json!(0.5), json!(-2147484), json!(2147484)] {
    row["track"] = json!([[0, 0, z], [1, 0, 0]]);
    assert!(!mower.is_valid(&row), "{row}");
  }
}

use jsonschema::draft202012;
use loxodrome_engine::rows;
use loxodrome_engine::schema::Schema;
use serde_json::{Value, json};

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

#[test]
fn the_map_printer_reads_just_the_toml_and_references_the_concrete_rows() {
  let path = concat!(env!("CARGO_MANIFEST_DIR"), "/../tests/park/schema.toml");
  let text = crate::print("json-schema", path).unwrap();
  let schema: Value = serde_json::from_str(&text).unwrap();
  assert_eq!(schema, park().json_schema());
  assert_eq!(schema["$schema"], "https://json-schema.org/draft/2020-12/schema");
  draft202012::meta::validate(&schema).unwrap();
  assert_eq!(schema["properties"]["post"]["items"]["$ref"], "#/$defs/post");
  assert_eq!(schema["$defs"]["post"]["title"], "Post");
  let validator = draft202012::new(&schema).unwrap();
  let engine = Schema::read(&park().json()).unwrap();
  for good in [
    json!({"crs":"OGC:CRS84"}),
    json!({"crs":"OGC:CRS84","post":[],"covers":null,"removed":["P"]}),
    json!({"crs":"OGC:CRS84","covers":{
      "shell":[[0,0],[1,0],[1,1]],"kinds":{"slide":"world"},"incoming_m":{"frame.posts":3}
    }}),
  ] {
    assert!(findings(&engine, &good.to_string()).is_empty(), "{good}");
    validator.validate(&good).unwrap();
  }
  for bad in [
    json!({}),
    json!({"crs":"CRS84"}),
    json!({"crs":"OGC:CRS84","frame":[]}),
    json!({"crs":"OGC:CRS84","post":null}),
    json!({"crs":"OGC:CRS84","post":[{"id":"P"}]}),
    json!({"crs":"OGC:CRS84","units":{"chute":{"geometry":"m"}}}),
    json!({"crs":"OGC:CRS84","covers":{"shell":[[0,0]]}}),
  ] {
    assert!(!validator.is_valid(&bad), "{bad}");
  }
}

#[test]
fn only_a_supplied_quantity_needs_a_valid_unit() {
  let layout = park();
  let engine = Schema::read(&layout.json()).unwrap();
  let validator = draft202012::new(&layout.json_schema()).unwrap();
  let agrees = |map: &Value, expected| {
    assert_eq!(findings(&engine, &map.to_string()).is_empty(), expected, "{map}");
    assert_eq!(validator.is_valid(map), expected, "{map}");
  };
  let mut map = json!({"crs":"OGC:CRS84","net":[{"id":"N","geometry":[[0,0],[1,0]]}]});
  agrees(&map, true);
  map["units"] = json!({"net":{"tested_with":"mm"}});
  agrees(&map, true);
  map["net"][0]["tested_with"] = json!(0.5);
  agrees(&map, false);
  for unit in ["g", "kg"] {
    map["units"]["net"]["tested_with"] = json!(unit);
    agrees(&map, true);
  }
  map.as_object_mut().unwrap().remove("units");
  agrees(&map, false);
}

fn findings(schema: &Schema, text: &str) -> Vec<Value> {
  // Opening a snapshot can succeed with rejected rows or unreadable cells.
  let map = rows::open(schema.clone(), text, || || ()).unwrap();
  map.validation("").unwrap().findings
}

#[test]
fn every_park_map_and_each_of_its_rows_passes_including_the_upright_chute() {
  let layout = park();
  let engine = Schema::read(&layout.json()).unwrap();
  let document = layout.json_schema();
  let validator = draft202012::new(&document).unwrap();
  // This folder can also contain a local .lox-find.json index.
  let folder = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../tests/park");
  for name in [
    "bends", "chutes", "empty", "permits", "results", "rides", "say-more", "single", "strip", "tethers", "three",
    "walks",
  ] {
    let path = folder.join(format!("{name}.json"));
    let text = std::fs::read_to_string(&path).unwrap();
    let map: Value = serde_json::from_str(&text).unwrap();
    let problems = findings(&engine, &text);
    if name == "results" {
      assert_eq!(problems.len(), 1, "{problems:?}");
      assert_eq!(problems[0]["rule"], "schema.geometry");
      assert_eq!(problems[0]["subjects"], json!(["upright"]));
    } else {
      assert!(problems.is_empty(), "{path:?} {problems:?}");
    }
    validator.validate(&map).unwrap_or_else(|e| panic!("{path:?} {e}"));
    for table in engine.tables() {
      if let Some(rows) = map[&table.name].as_array() {
        let row = draft202012::new(&document["$defs"][&table.name]).unwrap();
        for value in rows {
          row.validate(value).unwrap();
        }
      }
    }
  }
}

#[test]
fn resolving_ids_and_measuring_extent_still_need_the_loader() {
  let layout = park();
  let engine = Schema::read(&layout.json()).unwrap();
  let schema = layout.json_schema();
  let notes = schema["description"].as_str().unwrap();
  for check in ["repeated ids", "links", "extent"] {
    assert!(notes.contains(check), "{notes}");
  }
  let validator = draft202012::new(&schema).unwrap();
  for (rule, map) in [
    (
      "schema.duplicate_id",
      json!({"crs":"OGC:CRS84","corner":[{"id":"A"}],"permit":[{"id":"A"}]}),
    ),
    (
      "schema.missing_target",
      json!({"crs":"OGC:CRS84","corner":[{"id":"A","part_of":"B"}]}),
    ),
    (
      "schema.geometry",
      json!({"crs":"OGC:CRS84","slide":[{"id":"S","geometry":[[0,0],[1000000000,0]]}]}),
    ),
  ] {
    validator.validate(&map).unwrap();
    let problems = findings(&engine, &map.to_string());
    assert!(problems.iter().any(|p| p["rule"] == rule), "{map} {problems:?}");
  }
}

const MOWER: &str = r#"
[kind.Mower]
about = "A park mower."
[kind.Mower.track]
about = "The last cut."
holds = "line_z"
unit = "um"
datum = "park-bench-1"
[kind.Mower.shed]
about = "Where it stays."
link = "Shed"
required = true
[kind.Mower.blades]
about = "Number of blades."
holds = "whole number"
required = true
[kind.Mower.model]
about = "Model on the plate."
holds = "text"
[kind.Mower.charge]
about = "Battery reading."
holds = "number"
[kind.Shed]
about = "A shed for mowers."
[kind.Shed.door]
about = "Surveyed entrance."
holds = "point"
"#;

#[test]
fn generated_rows_agree_on_structural_errors_and_accept_every_clean_load() {
  let layout = read("schema.toml", &format!("{PARK}{MOWER}")).unwrap();
  let engine = Schema::read(&layout.json()).unwrap();
  let document = layout.json_schema();
  let validator = draft202012::new(&document).unwrap();
  // Vary one field at a time. Use a coverage window so that target
  // resolution cannot introduce a finding unrelated to the row's shape.
  let samples = [
    ("mower", json!({"id":"M","shed":"S","blades":2})),
    ("shed", json!({"id":"S"})),
    ("post", json!({"id":"P","geometry":[0,0]})),
    ("net", json!({"id":"N","geometry":[[0,0],[1,1]]})),
    ("walk", json!({"id":"W","geometry":[[0,0],[1,1]],"kerb":["K"]})),
    ("chute", json!({"id":"C","geometry":[[0,0,null],[1,1,0]]})),
    ("pit", json!({"id":"P","geometry":{"shell":[[0,0],[1,0],[1,1]]}})),
  ];
  let values = json!([
    null, false, true, 0, 0.5, -1, 2.0, 9007199254740991_i64, -9007199254740991_i64,
    9007199254740992_i64, -9007199254740992_i64, "", " ", "P", "P@/%", "all", "toddlers", "0",
    "P".repeat(64), "P".repeat(65), [], ["P"], ["P","P"], [null], [2], {}, {"id":"P"},
    [0,0], [0.0,1.0], [0,1,2], [1,0.1], [-180000000000_i64,0], [180000000000_i64,0],
    [0,90000000000_i64], [1,90000000000_i64], [0,-90000000001_i64],
    [[0,0]], [[0,0],[1,0]], [[0,0,null],[1,0,0]], [[0,0,0],[1,0]], [[0,0,0.5],[1,0,0]],
    [[0,0,-2147483648_i64],[1,0,2147483647]], [[0,0,2147483648_i64],[1,0,null]],
    [[0,0,-2147483648000_i64],[1,0,2147483647000_i64]], [[0,0,0],[1,0,2147483647001_i64]],
    {"shell":[[0,0],[1,0],[1,1]]}, {"shell":[[0,0],[1,0]]}, {"shell":[[0,0],[1,0],[1,1]], "holes":[]}
  ]);
  let (mut clean, mut refused) = (0, 0);
  for (table, seed) in samples {
    let row_schema = draft202012::new(&document["$defs"][table]).unwrap();
    let fields = layout.kinds[table].properties.keys().map(String::as_str);
    for field in fields.chain(["id", "typo"]) {
      for candidate in std::iter::once(None).chain(values.as_array().unwrap().iter().map(Some)) {
        let mut row = seed.clone();
        if let Some(value) = candidate {
          row[field] = value.clone();
        } else {
          row.as_object_mut().unwrap().remove(field);
        }
        let map = json!({
          "crs":"OGC:CRS84", "covers":{"shell":[[0,0],[10000,0],[0,10000]]},
          "units":{"net":{"tested_with":"g"},"pit":{"depth":"um"}}, (table):[row]
        });
        let problems = findings(&engine, &map.to_string());
        let accepted = problems.is_empty();
        assert_eq!(row_schema.is_valid(&row), accepted, "{table} {row} {problems:?}");
        assert_eq!(validator.is_valid(&map), accepted, "{map} {problems:?}");
        if accepted {
          clean += 1;
        } else {
          refused += 1;
        }
      }
    }
  }
  assert!(clean > 100 && refused > 1000, "{clean} clean, {refused} refused");
}

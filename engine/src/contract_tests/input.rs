//! Whole numbers on input, and the header of a map.

use super::*;
use crate::map::Shape;

/// The findings about one swing with these seats, written as they stand.
fn seats(written: &str) -> Result<f64, String> {
  let text = format!(
    r#"{{"crs": "OGC:CRS84", "post": [], "swing": [{{"id": "S", "geometry": [[0, 0], [9, 0]], "seats": {written}}}]}}"#
  );
  let mut map = Map::new(Schema::read(LAYOUT)?)?;
  edit(&mut map, &text)?;
  let findings = map.validation("")?.findings;
  if let Some(one) = findings.first() {
    return Err(one["key"].to_string());
  }
  with(|session| session.hold_map(map));
  Ok(number_of(thing("S"), SEATS))
}

#[test]
fn a_whole_number_is_the_same_with_a_point_or_an_exponent() {
  for (written, wanted) in [
    ("2000", 2000.0),
    ("2000.0", 2000.0),
    ("2e3", 2000.0),
    ("0.0", 0.0),
    ("-3.0", -3.0),
    ("9007199254740991", 9_007_199_254_740_991.0),
    ("9007199254740991.0", 9_007_199_254_740_991.0),
    ("-9007199254740991", -9_007_199_254_740_991.0),
  ] {
    assert_eq!(seats(written), Ok(wanted), "{written}");
  }
}

#[test]
fn a_whole_number_stays_below_two_to_the_53() {
  for written in [
    "9007199254740992",
    "9007199254740992.0",
    "9007199254740993",
    "-9007199254740992",
    "9.1e15",
    "2000.5",
    "1e-9",
    "\"2000\"",
    "true",
    "[2]",
  ] {
    assert!(seats(written).is_err(), "{written}");
  }
}

#[test]
fn a_position_is_whole_nanodegrees_in_any_way_to_write_them() {
  let place = |written: &str| {
    let text = format!(r#"{{"crs": "OGC:CRS84", "post": [{{"id": "P", "geometry": {written}}}]}}"#);
    let mut map = Map::new(Schema::read(LAYOUT).unwrap()).unwrap();
    edit(&mut map, &text)?;
    let findings = map.validation("").unwrap().findings;
    if !findings.is_empty() {
      return Err(findings[0]["key"].to_string());
    }
    let point = map.position(0, 0).unwrap();
    Ok((point.lon_ndeg, point.lat_ndeg))
  };
  for written in ["[2000, -5]", "[2000.0, -5.0]", "[2e3, -5e0]"] {
    assert_eq!(place(written), Ok((2000, -5)), "{written}");
  }
  for written in ["[2000.5, 0]", "[\"2000\", 0]", "[0, 90000000001]", "[1e300, 0]", "[0]"] {
    assert!(place(written).is_err(), "{written}");
  }
}

#[test]
fn an_id_and_a_link_are_text() {
  for (id, link) in [("1", "\"P\""), ("\"S\"", "1"), ("\"S\"", "null")] {
    let text = format!(
      r#"{{"crs": "OGC:CRS84", "post": [{{"id": "P", "geometry": [0, 0]}}],
        "swing": [{{"id": {id}, "geometry": [[0, 0], [9, 0]], "posts": [{link}]}}]}}"#
    );
    let mut map = Map::new(Schema::read(LAYOUT).unwrap()).unwrap();
    let is_refused = edit(&mut map, &text).is_err() || !map.validation("").unwrap().findings.is_empty();
    assert!(is_refused, "{id} {link}");
  }
}

#[test]
fn an_edit_keeps_what_it_leaves_out_and_withdraws_a_table_with_null() {
  let mut map = Map::new(Schema::read(LAYOUT).unwrap()).unwrap();
  let mut after = |tables: Value| {
    let mut rows = tables;
    rows["crs"] = json!("OGC:CRS84");
    edit(&mut map, &rows.to_string()).unwrap();
    let tables = read(&map.snapshot().unwrap())["rows"].clone();
    tables
      .as_object()
      .unwrap()
      .iter()
      .map(|(name, rows)| format!("{name} {}", rows.as_array().unwrap().len()))
      .collect::<Vec<_>>()
  };
  assert_eq!(after(json!({"post": [{"id": "P", "geometry": [0, 0]}]})), ["post 1"]);
  assert_eq!(after(json!({"swing": []})), ["post 1", "swing 0"]);
  assert_eq!(after(json!({"post": []})), ["post 1", "swing 0"]);
  assert_eq!(after(json!({"removed": ["P"]})), ["post 0", "swing 0"]);
  assert_eq!(after(json!({"post": null})), ["swing 0"]);
}

#[test]
fn a_claim_about_what_a_map_covers_is_whole_or_refused() {
  let shell = json!([
    [-200_000, -200_000],
    [200_000, -200_000],
    [200_000, 200_000],
    [-200_000, 200_000]
  ]);
  let claim = |covers: Value| map(&json!({"covers": covers, "post": [], "swing": []}));
  let with = |change: Value| {
    let mut covers = json!({"shell": shell, "kinds": {"swing": "world"}, "incoming_m": {"swing.posts": 3}});
    for (name, value) in change.as_object().unwrap() {
      covers[name] = value.clone();
    }
    covers
  };
  claim(with(json!({}))).unwrap();
  claim(with(json!({"incoming_m": {"swing.posts": 20_000}}))).unwrap();
  let far = json!([[0, 0], [9_000_000_000_i64, 0], [0, 9_000_000]]);
  for change in [
    json!({"colour": "red"}),
    json!({"kinds": {"slide": "world"}}),
    json!({"kinds": {"swing": "sea"}}),
    json!({"incoming_m": {"swing.posts": -1}}),
    json!({"incoming_m": {"swing.posts": 20_001}}),
    json!({"incoming_m": {"post.carries": 3}}),
    json!({"shell": [[0, 0], [9, 0]]}),
    json!({"shell": [[0, 0], [90_000, 0], [90_000, 90_000], [90_000, 0]]}),
    // More than 600 km from the first corner.
    json!({ "shell": far }),
  ] {
    assert!(claim(with(change.clone())).is_err(), "{change}");
  }
}

#[test]
fn a_shape_of_the_layout_is_one_that_the_engine_draws() {
  let schema = Schema::read(LAYOUT).unwrap();
  let shapes: Vec<_> = ["post", "swing"].map(|name| schema.kind(name).unwrap()).into();
  assert_eq!(shapes, [0, 1]);
  assert!(matches!(schema.kinds[0].shape, Shape::Point));
  assert!(matches!(schema.kinds[1].shape, Shape::Line));
}

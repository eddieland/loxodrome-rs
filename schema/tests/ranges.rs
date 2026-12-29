//! Compatibility probe for the format 3 reader, before adding property ranges.
use loxodrome_digest::of_layout;
use loxodrome_engine::rows;
use loxodrome_engine::schema::Schema;
use loxodrome_schema::read;
use serde_json::{Value, json};

const PLAY: &str = include_str!("../../example/playground/schema.toml");

#[test]
fn format_three_checks_the_digest_but_drops_the_bounds() {
  let original = read("playground", PLAY).unwrap();
  let mut layout: Value = serde_json::from_str(&original.json()).unwrap();
  assert_eq!(layout["format"], 3);
  let seats = &mut layout["kinds"][0]["properties"][1];
  assert_eq!(seats["name"], "seats");
  seats["range"] = json!({"at_least": 0, "at_most": 5});
  assert!(Schema::read(&layout.to_string()).unwrap_err().contains("digest"));

  // Simulate the output of a new writer. An old reader accepts even a
  // correctly paired layout and module but makes the count available.
  layout["digest"] = of_layout(&layout).into();
  assert_eq!(layout["digest"], "24895d7803c7e8cc"); // Also used by tests/ranges.py.
  let schema = Schema::read(&layout.to_string()).unwrap();
  let data = json!({"crs":"OGC:CRS84","swing":[{"id":"S","geometry":[[0,0],[90000,0]],"seats":-1}]});
  let map = rows::open(schema, &data.to_string(), || || ()).unwrap();
  assert!(map.validation("").unwrap().findings.is_empty());
  assert_eq!(map.number(0, 1), -1.0);

  // Only the format check protects a deployed reader from this new meaning.
  layout["format"] = 4.into();
  layout["digest"] = of_layout(&layout).into();
  assert!(
    Schema::read(&layout.to_string())
      .unwrap_err()
      .contains("cannot read format 4")
  );
}

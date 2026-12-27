use loxodrome_engine::schema::Schema;
use loxodrome_schema::read;

const PARK: &str = r#"
name = "park"
version = 1
crs = "OGC:CRS84"
[kind.Chute]
about = "A water slide."
[kind.Chute.run]
holds = "line_z"
datum = "park-bench-1"
unit = "mm"
required = true
severity = "warning"
height_severity = "info"
about = "From platform to pool."
"#;

#[test]
fn names_reserved_for_the_map_header() {
  for name in ["Crs", "Covers"] {
    let schema = format!("{PARK}\n[kind.{name}]\nabout = \"A kind with the map header's name.\"\n");
    assert!(
      read("park", &schema)
        .unwrap_err()
        .contains(&format!("{name} is {} in the data", name.to_lowercase()))
    );
  }
}

#[test]
fn the_layout_binds_the_survey() {
  let layout = read("park", PARK).unwrap();
  let printed = layout.json();
  let parsed = Schema::read(&printed).unwrap();
  assert_eq!(parsed.format, 3);
  for (was, now) in [
    ("park-bench-1", "pool"),
    ("mm", "um"),
    ("line_z", "line_maybe_z"),
    ("info", "error"),
    ("true", "false"),
  ] {
    let other = read("park", &PARK.replace(was, now)).unwrap();
    assert_ne!(layout.digest(), other.digest());
  }
  for (was, now) in [
    ("OGC:CRS84", "EPSG:4326"),
    ("park-bench-1", " "),
    ("mm", "cm"),
    ("line_z", "line"),
    ("info", "fatal"),
    ("required = true", "required = true\nmay_be_none = true"),
  ] {
    assert!(read("park", &PARK.replace(was, now)).is_err());
  }
  for name in ["geometry", "at", "heights_mm", "length"] {
    read("park", &PARK.replace("Chute.run", &format!("Chute.{name}"))).unwrap();
  }
  let flat = PARK.replace("\"OGC:CRS84\"", r#"{ flat = "park.shed" }"#);
  assert!(read("park", &flat).unwrap_err().contains("not built yet"));
}

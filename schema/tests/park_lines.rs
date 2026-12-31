use loxodrome_engine::schema::{Crs, Schema};
use loxodrome_schema::{Layout, read};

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
}

fn with_crs(crs: &str) -> Result<Layout, String> {
  read("park", &PARK.replace("crs = \"OGC:CRS84\"", crs))
}

/// Shared numbers are read by the engine, which refuses every flat schema.
#[test]
fn shared_numbers_do_not_keep_a_flat_schema_from_being_printed() {
  let crs = r#"crs = { flat = "mower", resolution = "1 mm" }"#;
  let room = "[shared]\nroom_mm = { of = \"Length\", value = 600, why = \"A mower fits\" }";
  let layout = with_crs(&format!("{crs}\n{room}")).unwrap();
  assert!(layout.json().contains("\"flat\": \"mower\""));
  let wrong = with_crs(&format!("{crs}\n{}", room.replace("Length", "Hedge"))).unwrap_err();
  assert_eq!(wrong, "park: the schema has no quantity Hedge");
}

#[test]
fn a_flat_frame_counts_whole_micrometres() {
  for (resolution, um) in [
    ("1 um", 1),
    ("1 mm", 1000),
    ("1000 um", 1000),
    ("1.0 mm", 1000),
    ("0.1 mm", 100),
    ("1 in", 25_400),
    ("0.1 in", 2540),
    ("20 km", 20_000_000_000),
  ] {
    let layout = with_crs(&format!("crs = {{ flat = \"mower\", resolution = \"{resolution}\" }}")).unwrap();
    let flat = Crs::Flat {
      flat: "mower".into(),
      resolution_um: um,
    };
    assert_eq!(layout.crs, flat, "{resolution}");
    let printed = format!("\"crs\": {{\n    \"flat\": \"mower\",\n    \"resolution_um\": {um}\n  }},");
    assert!(layout.json().contains(&printed), "{}", layout.json());
  }
}

#[test]
fn the_digest_binds_the_frame_and_its_resolution() {
  let digest = |crs: &str| with_crs(crs).unwrap().digest();
  let mower = digest(r#"crs = { flat = "mower", resolution = "1 mm" }"#);
  assert_eq!(mower, digest(r#"crs = { resolution = "1000 um", flat = "mower" }"#));
  for other in [
    r#"crs = "OGC:CRS84""#,
    r#"crs = { flat = "shed", resolution = "1 mm" }"#,
    r#"crs = { flat = "mower", resolution = "1 um" }"#,
  ] {
    assert_ne!(mower, digest(other), "{other}");
  }
}

#[test]
fn longitude_and_latitude_keep_their_layout_and_digest() {
  let layout = read("park", PARK).unwrap();
  assert!(
    layout
      .json()
      .starts_with("{\n  \"format\": 3,\n  \"crs\": \"OGC:CRS84\",\n  \"name\": \"park\",")
  );
  // From the commit before flat frames.
  assert_eq!(layout.digest(), "921fe3c8acdebdf2");
}

#[test]
fn a_wrong_crs_says_what_to_write() {
  let resolution = "resolution = \"1 mm\"";
  let flat = "flat = \"mower\"";
  let earth = "OGC:CRS84";
  let long = format!("crs = {{ flat = \"{}\", {resolution} }}", "m".repeat(65));
  for (crs, says) in [
    // No resolution, and one that is no size.
    (r#"crs = { flat = "mower" }"#, resolution),
    (r#"crs = { flat = "mower", resolution = 1 }"#, resolution),
    (r#"crs = { flat = "mower", resolution = "" }"#, resolution),
    (r#"crs = { flat = "mower", resolution = "1" }"#, resolution),
    (r#"crs = { flat = "mower", resolution = "mm" }"#, resolution),
    (r#"crs = { flat = "mower", resolution = "1mm" }"#, resolution),
    (r#"crs = { flat = "mower", resolution = "1  mm" }"#, resolution),
    (r#"crs = { flat = "mower", resolution = "1 deg" }"#, resolution),
    (r#"crs = { flat = "mower", resolution = "1 ell" }"#, resolution),
    (r#"crs = { flat = "mower", resolution = "one mm" }"#, resolution),
    (r#"crs = { flat = "mower", resolution = "1e3 um" }"#, resolution),
    // Not a whole number of micrometres that a map can count in.
    (r#"crs = { flat = "mower", resolution = "0 mm" }"#, resolution),
    (r#"crs = { flat = "mower", resolution = "0.0 mm" }"#, resolution),
    (r#"crs = { flat = "mower", resolution = "-1 mm" }"#, resolution),
    (r#"crs = { flat = "mower", resolution = "0.5 um" }"#, resolution),
    (r#"crs = { flat = "mower", resolution = "0.0625 in" }"#, resolution),
    (r#"crs = { flat = "mower", resolution = "20000000001 um" }"#, resolution),
    (
      r#"crs = { flat = "mower", resolution = "18446744073709551616 um" }"#,
      resolution,
    ),
    (
      r#"crs = { flat = "mower", resolution = "999999999999999999999999999999999999999 km" }"#,
      resolution,
    ),
    // No frame, or an odd one.
    (r#"crs = { resolution = "1 mm" }"#, flat),
    (r#"crs = { flat = 3, resolution = "1 mm" }"#, flat),
    (r#"crs = { flat = "", resolution = "1 mm" }"#, flat),
    (r#"crs = { flat = " ", resolution = "1 mm" }"#, flat),
    (r#"crs = { flat = "the mower", resolution = "1 mm" }"#, flat),
    (r#"crs = { flat = "mower\n", resolution = "1 mm" }"#, flat),
    (r#"crs = { flat = "-mower", resolution = "1 mm" }"#, flat),
    (r#"crs = { flat = "Mäher", resolution = "1 mm" }"#, flat),
    (&long, flat),
    // Both spellings mixed.
    (r#"crs = { flat = "OGC:CRS84", resolution = "1 mm" }"#, earth),
    (r#"crs = "mower""#, earth),
    ("crs = \"OGC:CRS84\"\n[crs]\nflat = \"mower\"", earth),
    (r#"crs = "EPSG:4326""#, earth),
    ("crs = 3", earth),
    ("crs = {}", flat),
    // Unknown keys.
    (
      r#"crs = { flat = "mower", resolution = "1 mm", origin = "A" }"#,
      "flat, resolution",
    ),
    (r#"crs = { flat = "mower", resolution_um = 1000 }"#, "flat, resolution"),
    (
      r#"crs = { "OGC:CRS84" = true, flat = "mower", resolution = "1 mm" }"#,
      "flat, resolution",
    ),
  ] {
    let said = with_crs(crs).expect_err(crs);
    assert!(said.contains(says), "{crs}: {said}");
    assert!(said.starts_with("park:"), "{crs}: {said}");
  }
}

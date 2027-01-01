use std::fmt::Write;
use std::path::Path;

pub fn write(dir: &Path) {
  let schema = r#"name = "walks"
version = 1
crs = "OGC:CRS84"
[kind.Path]
about = "One stage of a walk."
[kind.Path.geometry]
holds = "line"
required = true
about = "Walking direction."
[kind.Path.next]
link = "Path"
about = "The stage after it."
"#;
  let schema = loxodrome_schema::read("schema.toml", schema).unwrap();
  std::fs::write(dir.join("schema.json"), schema.json()).unwrap();
  let mut map = String::from(r#"{"crs":"OGC:CRS84","path":["#);
  for row in 0..30_000 {
    let comma = if row == 0 { "" } else { "," };
    write!(map, r#"{comma}{{"id":"W{row}","next":"W{}","geometry":["#, row + 1).unwrap();
    for x in 0..10 {
      let comma = if x == 0 { "" } else { "," };
      write!(map, "{comma}[{},{}]", 1_000_000 + x * 9, 2_000_000 + row * 9).unwrap();
    }
    map += "]}";
  }
  map += "]}";
  std::fs::write(dir.join("map.json"), &map).unwrap();
}

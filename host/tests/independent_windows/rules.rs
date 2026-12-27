//! Eight small rules that return one comparison per job. The capacity rule
//! asks the engine to apply the limit at both ends of the link.
use loxodrome_engine::schema::Schema;
use serde_json::{Value, json};

const LAYOUT: &str = r#"
name = "picnic"
version = 1
crs = "OGC:CRS84"
limits_by = ["zone"]

[kind.Seat]
about = "A seat."
[kind.Seat.geometry]
holds = "point"
required = true
about = "Location."
[kind.Seat.kiosk]
link = "Kiosk"
about = "Where to ask for a cushion."

[kind.Kiosk]
about = "A refreshment kiosk."
[kind.Kiosk.geometry]
holds = "point"
required = true
about = "Location."
[kind.Kiosk.zone]
choice = ["quiet", "open"]
about = "Use of the picnic site."
[kind.Kiosk.marker]
link = "Marker"
about = "Assembly point."
[kind.Kiosk.signs]
links = "Tree"
about = "Trees on the notice board, one entry per sign."
[kind.Kiosk.seats]
links = "Seat"
reverse = "kiosk"
about = "Seats served."

[kind.Marker]
about = "An assembly point."
[kind.Marker.geometry]
holds = "point"
required = true
about = "Location."

[kind.Trail]
about = "A walk."
[kind.Trail.geometry]
holds = "line"
required = true
about = "Path."

[kind.Tree]
about = "A tree."
[kind.Tree.geometry]
holds = "point"
required = true
about = "Trunk."
"#;

pub fn modules() -> (String, Vec<Vec<u8>>) {
  let layout = loxodrome_schema::read("picnic.toml", LAYOUT).unwrap().json();
  let schema = Schema::read(&layout).unwrap();
  let bytes = [
    "seat.place",
    "seat.kiosk",
    "seat.marker",
    "seat.capacity",
    "trail.side",
    "kiosk.load",
    "kiosk.signs",
    "seat.partner",
  ]
  .map(|id| module(&schema, id));
  (layout, bytes.into())
}

fn example(id: &str, n: usize, zone: &str) -> Value {
  let mut things = vec![
    json!({"kind":"kiosk","id":"K","values":{"geometry":[1,0],"zone":zone,"marker":"M"}}),
    json!({"kind":"marker","id":"M","values":{"geometry":[2,0]}}),
    json!({"kind":"trail","id":"T","values":{"geometry":[[0,0],[4,0]]}}),
  ];
  if id == "kiosk.signs" {
    things[0]["values"]["signs"] = json!(vec!["p0"; n]);
  }
  let load = id == "kiosk.load";
  if !load || n > 1 {
    things.push(json!({"kind":"seat","id":"B","values":{"geometry":[0,0],"kiosk":"K"}}));
  }
  for i in 0..n {
    things.push(json!({"kind":"tree","id":format!("p{i}"),"values":{"geometry":[1,i]}}));
  }
  let (on, at) = match id {
    "kiosk.load" | "kiosk.signs" => ("K", [1, 0]),
    "seat.partner" => ("B@K", [0, 0]),
    "trail.side" => ("T", [0, 0]),
    "seat.capacity" => ("B/K", [0, 0]),
    _ => ("B", [0, 0]),
  };
  let expect = if n == 1 || zone == "open" {
    json!([])
  } else {
    json!([{"on":on, "value":if load {1} else {2}, "at":at, "shown":{}}])
  };
  json!({"name":format!("{zone} with {n} trees"), "things":things, "expect":expect})
}

fn module(schema: &Schema, id: &str) -> Vec<u8> {
  let (kind, _) = id.split_once('.').unwrap();
  let mut rule = json!({
    "kind": kind, "id": id, "version": 1, "numbers": [],
    "text": "Count nearby trees or seats served.",
    "limit": {"name":"max_count", "value":1, "stricter":1, "why":"Keep space clear"}
  });
  let mut examples = vec![example(id, 1, "quiet"), example(id, 2, "quiet")];
  let mut properties = Vec::new();
  let mut imports = String::new();
  let mut property = |kind: &'static str, name: &'static str| {
    properties.push([kind, name]);
    schema
      .properties
      .iter()
      .find(|p| p.of == kind && p.name == name)
      .unwrap()
      .number
  };
  let mut partner = None;
  let count = if id == "kiosk.signs" {
    imports.push_str(r#"(import "core" "written" (func $written (param i32 i32) (result i32)))"#);
    format!(
      "(call $written (local.get $first) (i32.const {}))",
      property("kiosk", "signs")
    )
  } else if id == "kiosk.load" {
    rule["limit"]["value"] = json!(0);
    imports.push_str(r#"(import "core" "link_count" (func $count (param i32 i32) (result i32)))"#);
    format!(
      "(call $count (local.get $first) (i32.const {}))",
      property("kiosk", "seats")
    )
  } else {
    rule["reach"] = json!({"count":40,"unit":"m","of":"Length"});
    let (search, from) = match id {
      "seat.place" => {
        imports.push_str(r#"(import "core" "place_on" (func $point (param i32 i32) (result i32)))"#);
        (
          "near_place",
          "(call $point (local.get $first) (i32.const 0))".to_owned(),
        )
      }
      "seat.capacity" => {
        rule["link"] = json!("kiosk");
        rule["limit"]["value"] = json!(3);
        rule["exceptions"] = json!([{"where":{"zone":"quiet"}, "limit":1}]);
        examples.push(example(id, 2, "open"));
        ("near_thing", "(local.get $second)".to_owned())
      }
      "seat.partner" => {
        imports.push_str(
          r#"
          (import "core" "link_at" (func $at (param i32 i32 i32) (result i32)))
          (import "core" "emit_begin" (func $begin (param i32 i32) (result i32)))
          (import "core" "emit" (func $emit (param i32 f64 i32) (result i32)))"#,
        );
        partner = Some(property("seat", "kiosk"));
        ("near_thing", "(local.get $partner)".to_owned())
      }
      "seat.kiosk" | "seat.marker" => {
        imports.push_str(r#"(import "core" "link_at" (func $at (param i32 i32 i32) (result i32)))"#);
        let mut at = format!(
          "(call $at (local.get $first) (i32.const {}) (i32.const 0))",
          property("seat", "kiosk")
        );
        if id == "seat.marker" {
          at = format!(
            "(call $at {at} (i32.const {}) (i32.const 0))",
            property("kiosk", "marker")
          );
        }
        ("near_thing", at)
      }
      "trail.side" => ("near_thing", "(local.get $first)".to_owned()),
      _ => unreachable!(),
    };
    let tree = schema.kind("tree").unwrap();
    imports.push_str(&format!(
      r#"
      (import "core" "{search}" (func $find (param i32 i32 f64) (result i32)))
      (import "core" "list_new" (func $list (result i32)))
      (import "core" "list_add" (func $add (param i32 f64) (result i32)))
      (import "core" "list_count" (func $count (param i32) (result i32)))"#
    ));
    format!(
      r#"(block (result i32)
      (local.set $kinds (call $list))
      (drop (call $add (local.get $kinds) (f64.const {tree})))
      (call $count (call $find {from} (local.get $kinds) (f64.const 6000000))))"#
    )
  };
  let answer = if let Some(kiosk) = partner {
    format!(
      r#"
      (local $partner i32)
      (local.set $partner (call $at (local.get $first) (i32.const {kiosk}) (i32.const 0)))
      (drop (call $begin (local.get $partner) (i32.const -1)))
      (drop (call $emit (i32.const -1) (f64.convert_i32_s {count}) (i32.const -1)))
      (i32.const 1)"#
    )
  } else {
    format!(
      r#"
      (i32.store (i32.const 24) (i32.const -1))
      (i64.store (i32.const 16) (i64.extend_i32_s {count}))
      (i32.const 0)"#
    )
  };
  let data = json!({
    "format": loxodrome_engine::FORMAT, "words_of_core": loxodrome_engine::rule::WORDS, "schema": schema.digest,
    "properties": properties, "rule":rule, "examples":examples
  })
  .to_string()
  .replace('"', "\\\"");
  wat::parse_str(format!(
    r#"(module
    {imports}
    (memory (export "memory") 1)
    (func (export "judge") (param $first i32) (param $second i32) (result i32)
      (local $kinds i32)
      {answer})
    (@custom "rule" "{data}"))"#
  ))
  .unwrap()
}

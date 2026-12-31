//! Promises of `contract.md` that the engine keeps, on the yard in
//! `tests/contract`. Whoever writes a rule, a layout or a module of
//! measurements holds the same files in the tests of its own crate.

mod input;
mod report;
mod said;
mod words;

use serde_json::{Value, json};

use crate::judge::{judge_at, judge_begin, judge_measured, open_rule};
use crate::map::Map;
use crate::rows::edit;
use crate::schema::Schema;
use crate::session::{line_length, number_of, text_of, with};

const LAYOUT: &str = include_str!("../../tests/contract/layout.json");
/// To add another format, add its file here.
const RULES: &[(u32, &str)] = &[
  (3, include_str!("../../tests/contract/rule-3.json")),
  (4, include_str!("../../tests/contract/rule-4.json")),
  (4, include_str!("../../tests/contract/rule-4-units.json")),
];
const MEASURES: &str = include_str!("../../tests/contract/measures-3.json");

/// The numbers of the layout.
const POSTS: i32 = 3;
const AGE_GROUP: i32 = 4;
const SEATS: i32 = 5;
const LOAD: i32 = 6;

fn read(text: &str) -> Value {
  serde_json::from_str(text).unwrap()
}

fn rule() -> Value {
  read(RULES[0].1)
}

/// The rule of format 4.
fn load() -> Value {
  read(RULES[1].1)
}

fn open(section: &Value) -> Result<i32, String> {
  open_rule(LAYOUT, &section.to_string(), "", "")
}

/// Open a map with these tables beside `crs`.
fn map(tables: &Value) -> Result<(), String> {
  let mut map = Map::new(Schema::read(LAYOUT)?)?;
  let mut rows = tables.clone();
  if rows.get("crs").is_none() {
    rows["crs"] = json!("OGC:CRS84");
  }
  edit(&mut map, &rows.to_string())?;
  with(|session| session.hold_map(map));
  Ok(())
}

/// Two posts and what hangs between them: `S` and `T` 2 m long, `U` not
/// counted by anybody.
fn yard() {
  let bar = json!([[0, 0], [17_966, 0]]);
  map(&json!({
    "units": {"swing": {"load": "kg"}},
    "post": [{"id": "P", "geometry": [0, 0]}, {"id": "Q", "geometry": [17_966, 0]}],
    "swing": [
      {"id": "S", "geometry": bar, "posts": ["P", "Q", "P"], "age_group": "all", "seats": 2, "load": 150},
      {"id": "T", "geometry": bar, "posts": ["Q"], "age_group": "toddlers", "seats": 2, "load": null},
      {"id": "U", "geometry": bar},
    ],
  }))
  .unwrap();
}

fn thing(id: &str) -> i32 {
  with(|session| session.map().unwrap().ids.find(id)).unwrap() as i32
}

/// The rule of the example as a function: the length of the bar for each seat.
fn room(rule: i32, id: &str) -> i32 {
  let first = thing(id);
  assert_eq!((judge_begin(rule, first), judge_at(rule, first, 0)), (1, -1));
  judge_measured(rule, line_length(first) / number_of(first, SEATS), -1)
}

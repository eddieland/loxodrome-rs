//! The handle is within reach above the sill.

use loxodrome_rules::{AtMost, Example, Json, Judged, Rule, example, measured};

use crate::kinds::Door;

pub const RULE: Rule<i64> = Rule::new("door.height", 1, AtMost("max_height_um"));

pub fn judge(door: Door) -> Judged<i64> {
  let handle = door.handle().place();
  Ok(measured(handle.height_um() - door.sill_um()).at(handle))
}

pub fn examples() -> Vec<Example> {
  let door = |z: i64| {
    Door::draw("D", &[])
      .with(
        Door::OUTLINE,
        serde_json::json!({"shell":[[0,0],[2,0],[2,1]],"holes":[]}),
      )
      .with(Door::HANDLE, Json::from(vec![1, 0, z]))
      .with(Door::SILL_UM, 100_i64)
  };
  vec![
    example("At the limit", [door(900100)]),
    example("One micrometer higher", [door(900101)]).fails("D", 900001_i64, (1.0, 0.0)),
  ]
}

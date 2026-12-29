//! A private replay may substitute a measured value at one recorded visit.
//! Never substitute a guest pointer, map handle, return status or trap. The
//! guest still runs all subsequent operations and the judge decides the case.

use loxodrome_engine::session;
use serde_json::{Value, json};

pub(super) struct Exchange {
  edits: Vec<Value>,
  inputs: Value,
  applied: usize,
}

impl Exchange {
  pub fn new(request: &Value) -> Option<Self> {
    Some(Self {
      edits: request.as_array()?.clone(),
      inputs: json!({}),
      applied: 0,
    })
  }

  pub fn finish(self, out: &mut Value) {
    out["experiment"] = json!({"inputs":self.inputs, "applied":self.applied});
  }

  pub fn replace(&mut self, index: usize, event: &Value, actual: f64) -> Option<f64> {
    if !actual.is_finite() || event["known"] == false {
      return None;
    }
    let op = event["op"].as_str()?;
    let list = matches!(
      op,
      "near_place" | "near_place_if_covered" | "near_thing" | "near_thing_if_covered"
    );
    let input = if list { event["value"].clone() } else { json!(actual) };
    self.inputs[index.to_string()] = input.clone();
    let mut selected = None;
    for edit in &mut self.edits {
      if edit["site"].as_object()?.iter().all(|(k, v)| event[k] == *v) {
        let visit = edit["visit"].as_i64()?;
        edit["visit"] = visit.saturating_sub(1).into();
        if visit == 0 && edit["expected"] == input {
          selected = Some(&edit["give"]);
        }
      }
    }
    let give = selected?;
    let value = if list {
      let list = session::list_new();
      for id in give.as_array()? {
        let thing = session::with(|s| s.map()?.ids.find(id.as_str()?))?;
        if session::list_add(list, f64::from(thing)) < 0 {
          return None;
        }
      }
      f64::from(list)
    } else {
      give.as_f64().filter(|n| n.is_finite())?
    };
    self.applied += 1;
    Some(value)
  }
}

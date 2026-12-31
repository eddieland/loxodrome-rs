//! What a rule in Rust says about itself, on the example in `tests/contract`
//! that `lox-schema` completes and the engine reads.

use super::*;
use crate::{AtLeast, AtMost, Judged, Line, input, nothing};

// This rule uses few of the methods that a quantity gets.
#[allow(dead_code)]
mod kinds {
  crate::quantity!(Weight, &[("g", 1.0), ("kg", 1000.0)]);
}
use kinds::Weight;

#[derive(Clone, Copy)]
struct Swing(i32);

impl Thing for Swing {
  const TABLE: &'static str = "swing";
  const KINDS: &'static [i32] = &[1];
  const DRAWING: Option<(&'static str, &'static str)> = Some(("geometry", "line"));
  fn at(number: i32) -> Self {
    Self(number)
  }
  fn number(self) -> i32 {
    self.0
  }
}
impl Line for Swing {}

const SEATS: Property<i64> = Property::new("seats", 5);
const AGE_GROUP: Property<String> = Property::new("age_group", 4);
const LOAD: Property<Option<Weight>> = Property::new("load", 6);

const RULE: Rule<Length> = Rule::new("swing.load", 2, AtLeast("min_bar_mm").exact()).numbers(&[
  AtMost::<Weight>("max_load_kg").rounded().number(),
  input::<i64>("min_seats"),
]);

fn judge(_: Swing) -> Judged<Length> {
  nothing()
}

fn examples() -> Vec<Example> {
  let swing = |length: f64, seats: i64, load: Option<Weight>| {
    [Drawn::new::<Swing>("A", &[(0.0, 0.0), (length, 0.0)])
      .with(SEATS, seats)
      .with(AGE_GROUP, "all")
      .with(LOAD, load)]
  };
  let kg = |count: f64| Some(Weight::new(count, "kg"));
  vec![
    example("A bar half a millimeter too short", swing(1.4995, 1, kg(150.0)))
      .fails("A", Length::new(1_499_500.0, "um"), (0.0, 0.0))
      .within(Length::new(100.0, "um"))
      .breaking("min_bar_mm"),
    example("At both limits", swing(1.5005, 1, kg(200.0))),
    example("One step too heavy", swing(1.5005, 1, kg(202.5)))
      .fails("A", Weight::new(202.5, "kg"), (0.0, 0.0))
      .breaking("max_load_kg"),
    example("Nobody can sit", swing(1.0, 0, None)),
    example("Nobody tested it", swing(2.0, 1, None)).no_verdict("A", "cannot_measure"),
  ]
}

/// Whole numbers as they are, and each quantity in its smallest unit.
fn plainly(value: &mut Json) {
  if value["unit"] == "kg" && value["ties"].is_null() {
    *value = json!({"count": value["count"].as_f64().unwrap() * 1000.0, "unit": "g", "of": "Weight"});
  }
  match value {
    Json::Array(all) => all.iter_mut().for_each(plainly),
    Json::Object(all) => all.values_mut().for_each(plainly),
    Json::Number(one) => *value = json!(one.as_f64()),
    _ => {}
  }
}

#[test]
fn a_rule_says_about_itself_what_the_schema_completes() {
  let schema = ["03f8da6f56b12168", "7e7dfbe593b3c928"];
  let top = "//! The bar is long enough for what hung from it.\n";
  let native = Native::new("swing_load", top, schema, &[], &RULE, judge, examples);
  let mut said = (native.said)();
  let mut wanted: Json = serde_json::from_str(include_str!("../../../tests/contract/said-4.json")).unwrap();
  // Only a rule in Python has a step of its own and is compared with its
  // source.
  wanted["rule"]["numbers"][0]
    .as_object_mut()
    .unwrap()
    .remove("round_to")
    .unwrap();
  wanted.as_object_mut().unwrap().remove("plain_source").unwrap();
  // Only these come on top, for the module.
  for name in ["stamp", "labels", "files"] {
    assert!(said.as_object_mut().unwrap().remove(name).is_some(), "{name}");
  }
  plainly(&mut said);
  plainly(&mut wanted);
  assert_eq!(said, wanted);
}

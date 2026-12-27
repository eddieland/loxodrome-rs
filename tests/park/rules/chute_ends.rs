//! A chute ends low over the sand.
//!
//! Deep sand allows for more, and water for half as much. Where it does not end in the pit, or there is no sand, others
//! have to look.

use loxodrome_rules::{Area, AtMost, Drawn, Example, Judged, Length, Line, Rule, example, measured, meters, mm, nothing};

use crate::kinds::{Chute, Pit};

pub const RULE: Rule<Length> = Rule::new(
  "chute.ends",
  1,
  AtMost("max_fall_mm"),
);

pub fn judge(chute: Chute) -> Judged<Length> {
  let pit = chute.into()?;
  let end = chute.end();
  if !pit.holds(end) {
    return nothing();
  }
  let Some(depth) = pit.depth()? else {
    return nothing();
  };
  let mut height = chute.geometry().height_at(end)?;
  if chute.is_wet()? {
    height = height * 2.0;
  }
  Ok(measured((height - depth).max(mm(0.0))).at(end))
}

pub fn examples() -> Vec<Example> {
  let bare = || Chute::draw("C", &[(0.0, 0.0), (4.0, 0.0)]).with(Chute::INTO, "P");
  let dry = || bare().with(Chute::IS_WET, false);
  let chute = |height: f64| dry().heights(&[meters(2.0), meters(height)]);
  let bare_pit = |east: f64| {
    let around = [(east - 1.0, -1.0), (east + 1.0, -1.0), (east + 1.0, 1.0), (east - 1.0, 1.0)];
    Pit::draw("P", &around)
  };
  let pit = |east: f64| -> Drawn { bare_pit(east).with(Pit::DEPTH, mm(200.0)) };
  vec![
    example("Low enough", [chute(0.5), pit(4.0)]),
    example("Too high", [chute(0.6), pit(4.0)]).fails("C", mm(400.0), (4.0, 0.0)),
    example("Lower than the sand is deep", [chute(0.1), pit(4.0)]),
    example("Fast with water", [chute(0.3).with(Chute::IS_WET, true), pit(4.0)]).fails("C", mm(400.0), (4.0, 0.0)),
    example("Its top is over the pit", [chute(1.0), pit(0.0)]),
    example("There is no sand", [chute(1.0), bare_pit(4.0).with(Pit::DEPTH, None)]),
    example(
      "Nobody looked for sand",
      [chute(1.0), Pit::draw("P", &[(3.0, -1.0), (5.0, -1.0), (4.0, 1.0)])],
    )
    .no_verdict("C", "missing_value"),
    example("Nobody measured how high it is", [dry(), pit(4.0)]).no_verdict("C", "missing_height"),
    example("There is no such pit", [chute(1.0)]).no_verdict("C", "missing_thing"),
  ]
}

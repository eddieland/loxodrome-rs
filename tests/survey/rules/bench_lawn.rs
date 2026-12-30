//! Keep benches off lawns.
use loxodrome_rules::{
  Area, AtMost, Example, Json, Judged, NoVerdict, Point, Reason, Rule, Thing, example, measured, meters, near, nothing,
};

use crate::kinds::{Bench, Lawn};

pub const RULE: Rule<i64> = Rule::new("bench.lawn", 1, AtMost("max_lawns")).reach(meters(1.));

pub fn judge(bench: Bench) -> Judged<i64> {
  if !bench.knows(Bench::GEOMETRY) {
    return Err(NoVerdict::on(Reason::MissingValue, bench));
  }
  if bench.geometry().is_none() {
    return nothing();
  }
  let spot = bench.place();
  let mut count = 0;
  for lawn in near::<Lawn>(spot, meters(1.))? {
    if lawn.holds(spot) {
      count += 1;
    }
  }
  Ok(measured(count).at(spot))
}

pub fn examples() -> Vec<Example> {
  let lawn = || Lawn::draw("L", &[(-1., -1.), (1., -1.), (0., 1.)]);
  vec![
    example("Outside", [Bench::draw("B", &[(2., 0.)]), lawn()]),
    example("Inside", [Bench::draw("B", &[(0., 0.)]), lawn()]).fails("B", 1_i64, (0., 0.)),
    example("No survey", [Bench::draw("B", &[])]).no_verdict("B", "missing_value"),
    example("No location", [Bench::draw("B", &[]).with(Bench::GEOMETRY, Json::Null)]),
  ]
}

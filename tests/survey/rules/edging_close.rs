//! Leave room between strips of edging.
use loxodrome_rules::{
  AtLeast, Example, Judged, Length, Rule, Thing, example, measured, meters, mm, near, nearest_gap, nothing,
};

use crate::kinds::Edging;

pub const RULE: Rule<Length> = Rule::new("edging.close", 1, AtLeast("min_apart_mm"))
  .reach(meters(5.))
  .horizon(meters(5.));

pub fn judge(edging: Edging) -> Judged<Length> {
  for other in near::<Edging>(edging, meters(5.))? {
    if edging.precedes(other) {
      let gap = nearest_gap(edging, other)?.min()?;
      RULE.emit(other, measured(gap.value).at(gap.at));
    }
  }
  nothing()
}

pub fn examples() -> Vec<Example> {
  let a = || Edging::draw("A", &[(0., 0.), (10., 0.)]);
  let b = |y, z| Edging::draw("B", &[(0., y), (10., z)]);
  vec![
    example("Parallel", [a(), b(3., 3.)]),
    example("Just enough", [a(), b(2., 2.)]),
    example("One millimetre short", [a(), b(1.999, 3.)]).fails("A@B", mm(1999.), (0., 0.)),
    example("Close at the start", [a(), b(1., 4.)]).fails("A@B", mm(1000.), (0., 0.)),
    example("Nothing located nearby", [a(), Edging::draw("C", &[])])
      .no_verdict("A", "missing_value")
      .no_verdict("C", "missing_value"),
  ]
}

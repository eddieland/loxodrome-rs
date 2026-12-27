//! Check the first crossing with each other chute on a water ride.

use loxodrome_rules::{AtLeast, Example, Judged, Length, Line, Rule, example, measured, meters, mm, near, nothing};

use crate::kinds::{Chute, crossings};

pub const RULE: Rule<Length> = Rule::new("chute.clearance", 1, AtLeast("min_clearance_mm")).reach(meters(1.0));

pub fn judge(chute: Chute) -> Judged<Length> {
  if chute.is_wet()? {
    for other in near::<Chute>(chute, meters(1.0))? {
      if let Some(&at) = crossings(chute, other)?.first() {
        RULE.emit_with(other, || {
          let here = chute.geometry().height_at(at)?;
          let there = other.geometry().height_at(other.nearest(at)?)?;
          Ok(measured((here - there).abs()).at(at))
        });
      }
    }
  }
  nothing()
}

pub fn examples() -> Vec<Example> {
  let ride = Chute::draw("C", &[(0., 0.), (4., 0.)])
    .with(Chute::IS_WET, true)
    .heights(&[mm(2000.); 2]);
  let across = |id, x| Chute::draw(id, &[(x, -1.), (x, 1.)]).with(Chute::IS_WET, false);
  vec![
    example(
      "Only the first partner lacks a survey",
      [
        ride,
        across("A", 1.),
        across("B", 2.).heights(&[mm(501.); 2]),
        across("D", 3.).heights(&[mm(500.); 2]),
      ],
    )
    .no_verdict("C@A", "missing_height")
    .fails("C@B", mm(1499.), (2., 0.)),
    example("Unknown use", [Chute::draw("C", &[(0., 0.), (2., 0.)])]).no_verdict("C", "missing_value"),
  ]
}

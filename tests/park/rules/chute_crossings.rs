//! Check the clearance at every crossing of a water chute.

use loxodrome_rules::{AtLeast, Example, Judged, Length, Line, Rule, example, measured, meters, mm, near, nothing};

use crate::kinds::{Chute, crossings};

pub const RULE: Rule<Length> = Rule::new("chute.crossings", 1, AtLeast("min_clearance_mm")).reach(meters(1.0));

pub fn judge(chute: Chute) -> Judged<Length> {
  if chute.is_wet()? {
    for other in near::<Chute>(chute, meters(1.0))? {
      for at in crossings(chute, other)? {
        RULE.emit_at(other, at, || {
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
  let ride = || {
    Chute::draw("C", &[(0., 0.), (1., 0.), (2., 0.), (3., 0.), (4., 0.)])
      .with(Chute::IS_WET, true)
      .heights(&[mm(2000.); 5])
  };
  let across = |id, x| Chute::draw(id, &[(x, -1.), (x, 0.), (x, 1.)]).with(Chute::IS_WET, false);
  vec![
    example(
      "Only the first partner lacks a survey",
      [
        ride(),
        across("A", 1.),
        across("B", 2.).heights(&[mm(501.); 3]),
        across("D", 3.).heights(&[mm(500.); 3]),
      ],
    )
    .no_verdict("C@A#1", "missing_height")
    .fails("C@B#2", mm(1499.), (2., 0.)),
    example(
      "The same chute crosses twice",
      [
        ride(),
        Chute::draw("B", &[(1., -1.), (1., 0.), (1., 1.), (3., 1.), (3., 0.), (3., -1.)])
          .with(Chute::IS_WET, false)
          .heights(&[mm(501.); 6]),
      ],
    )
    .fails("C@B#1", mm(1499.), (1., 0.))
    .fails("C@B#3", mm(1499.), (3., 0.)),
    example("Unknown use", [Chute::draw("C", &[(0., 0.), (2., 0.)])]).no_verdict("C", "missing_value"),
  ]
}

//! No stretch of a chute falls or climbs too much for its length, seen from above.
//!
//! A stretch is from one drawn position to the next. A finding points at the start of the steepest one, and shows its
//! end. A fall on the spot counts for one of 1 mm.

use loxodrome_rules::{AtMost, Drawn, Example, Judged, Length, Line, Rule, example, measured, meters, mm};

use crate::kinds::Chute;

pub const RULE: Rule<i64> = Rule::new(
  "chute.steep",
  1,
  AtMost("max_fall_mm_for_each_m"),
)
.shows(&["to"]);

pub fn judge(chute: Chute) -> Judged<i64> {
  let places: Vec<_> = chute.places().collect();
  let (mut worst, mut at, mut to) = (-1, chute.start(), chute.end());
  for pair in places.windows(2) {
    let (one, next) = (pair[0], pair[1]);
    let fall = (next.height()? - one.height()?).abs();
    let steep = (fall.part_of(one.distance_to(next).max(mm(1.0))) * 1000.0).round() as i64;
    if steep > worst {
      (worst, at, to) = (steep, one, next);
    }
  }
  Ok(measured(worst).at(at).show("to", to))
}

pub fn examples() -> Vec<Example> {
  // With a position each 2 m.
  let chute = |heights: &[Length]| -> Drawn {
    let at: Vec<_> = (0..heights.len()).map(|at| (2.0 * at as f64, 0.0)).collect();
    Chute::draw("C", &at).heights(heights)
  };
  let origin = (0.0, 0.0);
  vec![
    example("1.4 m on 2 m", [chute(&[meters(1.4), meters(0.0)])]),
    example(
      "Same slope over 2 m and 200 mm",
      [
        chute(&[mm(1402.0), meters(0.0)]),
        Chute::draw("short", &[origin, (0.2, 0.0)]).heights(&[mm(140.2), mm(0.0)]),
      ],
    )
    .fails("C", 701, origin)
    .showing("to", (2.0, 0.0))
    .fails("short", 701, origin)
    .showing("to", (0.2, 0.0)),
    example(
      "Only its middle is steep",
      [chute(&[meters(3.0), meters(2.0), meters(0.0), meters(0.0)])],
    )
    .fails("C", 1000, (2.0, 0.0))
    .showing("to", (4.0, 0.0)),
    example("Up is as steep as down", [chute(&[meters(0.0), meters(2.0)])])
      .fails("C", 1000, origin)
      .showing("to", (2.0, 0.0)),
    example(
      "Nobody measured its heights",
      [Chute::draw("C", &[(0.0, 0.0), (2.0, 0.0)])],
    )
    .no_verdict("C", "missing_height"),
  ]
}

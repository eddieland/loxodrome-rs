//! A chute goes down little on the meter after it comes over its pit.
//!
//! If it never does, the place that is nearest to the pit counts. One that crosses itself, or that swings out by more
//! than 3 m there, is for others to look at.

use loxodrome_rules::{AtMost, Drawn, Example, Judged, Length, Line, Rule, example, measured, meters, mm, nothing};

use crate::kinds::{Chute, Pit, border_nearest, crossings, left_of, length_before, own_crossings, place_along};

pub const RULE: Rule<Length> = Rule::new(
  "chute.enters",
  1,
  AtMost("max_drop_mm"),
);

pub fn judge(chute: Chute) -> Judged<Length> {
  if !own_crossings(chute)?.is_empty() {
    return nothing();
  }
  let pit = chute.into()?;
  let beside = chute.nearest(border_nearest(pit, chute.end())?)?;
  let place = crossings(chute, pit)?.first().copied().unwrap_or(beside);
  let Some(swing) = left_of(chute.start(), chute.end(), place)? else {
    return nothing();
  };
  if swing.abs() > meters(3.0) {
    return nothing();
  }
  let after = place_along(chute, length_before(chute, place)? + meters(1.0))?.unwrap_or(chute.end());
  Ok(measured(chute.geometry().height_at(place)? - chute.geometry().height_at(after)?).at(place))
}

pub fn examples() -> Vec<Example> {
  let chute = |at: &[(f64, f64)], heights: &[f64]| -> Drawn {
    let heights: Vec<Length> = heights.iter().copied().map(meters).collect();
    Chute::draw("C", at).with(Chute::INTO, "P").heights(&heights)
  };
  let pit = || Pit::draw("P", &[(6.0, -1.0), (12.0, -1.0), (12.0, 1.0), (6.0, 1.0)]);
  vec![
    example("Half a meter on each", [chute(&[(0.0, 0.0), (8.0, 0.0)], &[4.0, 0.0]), pit()]),
    example("One on each", [chute(&[(0.0, 0.0), (4.0, 0.0), (8.0, 0.0)], &[4.0, 4.0, 0.0]), pit()])
      .fails("C", mm(1000.0), (6.0, 0.0)),
    example("It ends before", [chute(&[(0.0, 0.0), (4.0, 0.0), (5.0, 0.0)], &[1.0, 1.0, 0.0]), pit()]),
    example("Its end lies on the border", [chute(&[(0.0, 0.0), (6.0, 0.0)], &[6.0, 0.0]), pit()]),
    example("It goes through twice", [chute(&[(0.0, 0.0), (6.5, 0.0), (6.5, 2.0)], &[13.0, 0.0, 0.0]), pit()])
      .fails("C", mm(1000.0), (6.0, 0.0)),
    example("It passes 2 m beside the pit", [chute(&[(0.0, 3.0), (9.0, 3.0), (9.0, 4.0)], &[9.0, 0.0, 0.0]), pit()]),
    example("It swings out", [chute(&[(0.0, 0.0), (6.5, 0.0), (6.5, 9.0)], &[9.0, 9.0, 0.0]), pit()]),
    example(
      "Over itself",
      [
        chute(&[(0.0, 0.0), (8.0, 0.0), (8.0, 3.0), (4.0, 3.0), (4.0, -3.0)], &[9.0, 7.0, 5.0, 3.0, 0.0]),
        pit(),
      ],
    ),
    example("Only half a meter remains over the pit", [chute(&[(5.5, 0.0), (6.5, 0.0)], &[2.0, 0.0]), pit()])
      .fails("C", mm(1000.0), (6.0, 0.0)),
    example(
      "It doubles back with no pit recorded",
      [Chute::draw("C", &[(0.0, 0.0), (1.0, 0.0), (0.0, 0.0)]).heights(&[mm(0.0); 3])],
    ),
  ]
}

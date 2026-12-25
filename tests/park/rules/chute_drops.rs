//! No part of a chute drops far, less what the sand at its end softens.

use loxodrome_rules::{AtMost, Drawn, Example, Judged, Length, Rule, example, measured, meters, mm, nothing};

use crate::kinds::{Chute, Pit, drops, sand, steepest};

pub const RULE: Rule<Length> = Rule::new("chute.drops", 1, AtMost("max_drop_mm"));

pub fn judge(chute: Chute) -> Judged<Length> {
  let Some(place) = steepest(chute)? else {
    return nothing();
  };
  let most = drops(chute)?.into_iter().fold(mm(0.0), Length::max);
  Ok(measured(most - sand(chute)?.unwrap_or(mm(0.0))).at(place))
}

pub fn examples() -> Vec<Example> {
  let heights = |all: [f64; 3]| all.map(meters);
  let chute = |all: [f64; 3]| -> Drawn {
    Chute::draw("C", &[(0.0, 0.0), (2.0, 0.0), (4.0, 0.0)])
      .heights(&heights(all))
      .with(Chute::INTO, "P")
  };
  let pit = || Pit::draw("P", &[(4.0, -1.0), (6.0, -1.0), (6.0, 1.0), (4.0, 1.0)]);
  let sand = |depth: Option<Length>| pit().with(Pit::DEPTH, depth);
  vec![
    example("In two halves", [chute([3.0, 1.5, 0.0]), sand(None)]),
    example("All at once at its end", [chute([2.0, 1.9, 0.0]), sand(None)]).fails("C", mm(1900.0), (2.0, 0.0)),
    example("Into deep sand", [chute([2.0, 1.9, 0.0]), sand(Some(mm(400.0)))]),
    example("Into some sand", [chute([2.0, 0.2, 0.0]), sand(Some(mm(200.0)))]).fails("C", mm(1600.0), (0.0, 0.0)),
    example("It is flat", [chute([1.0, 1.0, 1.0])]),
    example("Nobody knows how deep the sand is", [chute([2.0, 1.0, 0.0]), pit()]).no_verdict("C", "missing_value"),
    example(
      "Nobody measured how high it is",
      [Chute::draw("C", &[(0.0, 0.0), (2.0, 0.0)]).with(Chute::INTO, "P"), sand(None)],
    )
    .no_verdict("C", "missing_height"),
  ]
}

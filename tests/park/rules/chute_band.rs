//! At the first crossing, leave room under the higher chute or keep both at one level.

use loxodrome_rules::{Band, Example, Judged, Length, Line, Rule, example, measured, mm, near, nothing};

use crate::kinds::{Chute, crossings};

pub const RULE: Rule<Length> = Rule::new("chute.band", 1, Band("level_mm", "room_mm")).reach(mm(10.0));

pub fn judge(chute: Chute) -> Judged<Length> {
  for other in near::<Chute>(chute, mm(10.0))? {
    if let Some(&at) = crossings(chute, other)?.first() {
      let gap = chute.geometry().height_at(at)? - other.geometry().height_at(other.nearest(at)?)?;
      if gap > mm(0.0) {
        RULE.emit(other, measured(gap).at(at));
      }
    }
  }
  nothing()
}

pub fn examples() -> Vec<Example> {
  let pair = |height, staff| {
    let mut high = Chute::draw("A", &[(-1.0, 0.0), (1.0, 0.0)]).heights(&[mm(height); 2]);
    if let Some(flag) = staff {
      high = high.with(Chute::STAFFED, flag);
    }
    [high, Chute::draw("B", &[(0.0, -1.0), (0.0, 1.0)]).heights(&[mm(0.0); 2])]
  };
  let at = (0.0, 0.0);
  vec![
    example("One level", pair(1000.0, Some(false))),
    example("Above", pair(1001.0, Some(false))).fails("A@B", mm(1001.0), at),
    example("Below", pair(2999.0, Some(false))).fails("A@B", mm(2999.0), at),
    example("Room", pair(3000.0, Some(false))),
    example("With staff", pair(2800.0, Some(true))),
    example("Unknown", pair(1100.0, None)).no_verdict("A@B", "missing_value"),
    example("Either way", pair(2000.0, None)).fails("A@B", mm(2000.0), at),
    example("Both chutes cross at the same height", pair(0.0, Some(false))),
  ]
}

//! Count where a chute meets itself and mark the first place.

use loxodrome_rules::{AtMost, Example, Judged, Rule, example, measured};

use crate::kinds::{Chute, own_crossings};

pub const RULE: Rule<i64> = Rule::new("chute.turns", 1, AtMost("max_crossings"));

pub fn judge(chute: Chute) -> Judged<i64> {
  let places = own_crossings(chute)?;
  match places.first() {
    Some(&at) => Ok(measured(places.len() as i64).at(at)),
    None => Ok(measured(0)),
  }
}

pub fn examples() -> Vec<Example> {
  vec![
    example("Straight back", [Chute::draw("C", &[(1., 0.), (1., 10.), (1., 8.)])]).fails("C", 1, (1., 10.)),
    example("A narrow hairpin", [Chute::draw("C", &[(1., 0.), (1., 10.), (1.001, 8.)])]),
  ]
}

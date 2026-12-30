//! Mark a short walk halfway between the middles of its kerbs.

use loxodrome_rules::{
  AtLeast, Example, Judged, Known, Length, Line, NoVerdict, Place, Reason, Rule, example, line_through, measured, mm,
};

use crate::kinds::{Kerb, Walk, place_along};

pub const RULE: Rule<Length> = Rule::new("walk.middle", 1, AtLeast("min_length_mm"));

pub fn judge(walk: Walk) -> Judged<Length> {
  let (left, right) = (walk.left()?, walk.right()?);
  for side in [left, right] {
    if side.places().all(|p| side.start().distance_to(p) == mm(0.)) {
      return Err(NoVerdict::on(Reason::TooShort, side));
    }
  }
  let across = line_through([half(left)?, half(right)?])?;
  Ok(measured((left.length() + right.length()) * 0.5).at(half(across)?))
}

fn half(line: impl Line) -> Known<Place> {
  place_along(line, line.length() * 0.5)?.ok_or_else(|| NoVerdict::on(Reason::TooShort, line))
}

pub fn examples() -> Vec<Example> {
  let walk = |length, width| {
    [
      Walk::draw("W", &[(0., width / 2.), (length, width / 2.)])
        .with(Walk::LEFT, "WL")
        .with(Walk::RIGHT, "WR")
        .with(Walk::KERB, ["WL", "WR"]),
      Kerb::draw("WL", &[(0., width), (length, width)]),
      Kerb::draw("WR", &[(0., 0.), (length, 0.)]),
    ]
  };
  vec![
    example("Just long enough", walk(3., 3.)),
    example("One millimetre short", walk(2.999, 3.)).fails("W", mm(2999.), (1.4995, 1.5)),
    example("Two metres", walk(2., 3.)).fails("W", mm(2000.), (1., 1.5)),
    example("Coincident middles", walk(3., 0.)).no_verdict("W", "too_short"),
  ]
}

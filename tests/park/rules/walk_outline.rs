//! The kerbs and their joins must enclose one simple area.

use loxodrome_rules::{AtMost, Example, Judged, Line, NoVerdict, Reason, Rule, example, line_through, measured, mm};

use crate::kinds::{Kerb, Walk, own_crossings};

pub const RULE: Rule<i64> = Rule::new("walk.outline", 1, AtMost("max_crossings"));

pub fn judge(walk: Walk) -> Judged<i64> {
  let (left, right) = (walk.left()?, walk.right()?);
  for side in [left, right] {
    if side.places().all(|p| side.start().distance_to(p) == mm(0.)) {
      return Err(NoVerdict::on(Reason::TooShort, side));
    }
  }
  let back: Vec<_> = right.places().collect();
  let ring = line_through(left.places().chain(back.into_iter().rev()).chain([left.start()]))?;
  let hits = own_crossings(ring)?;
  match hits.first() {
    Some(&at) => Ok(measured(hits.len() as i64).at(at)),
    None => Ok(measured(0).at(ring.start())),
  }
}

pub fn examples() -> Vec<Example> {
  let walk = |left: &[(f64, f64)]| {
    vec![
      Walk::draw("W", &[(0., 1.5), (10., 1.5)])
        .with(Walk::LEFT, "WL")
        .with(Walk::RIGHT, "WR")
        .with(Walk::KERB, ["WL", "WR"]),
      Kerb::draw("WL", left),
      Kerb::draw("WR", &[(0., 0.), (10., 0.)]),
    ]
  };
  vec![
    example("Parallel kerbs", walk(&[(0., 3.), (10., 3.)])),
    example("Crossed joins", walk(&[(10., 3.), (0., 3.)])).fails("W", 1, (5., 1.5)),
    example(
      "A bend crosses the right kerb twice",
      walk(&[(0., 3.), (5., -3.), (10., 3.)]),
    )
    .fails("W", 2, (2.5, 0.)),
    example("Shared start", walk(&[(0., 0.), (10., 3.)])),
    example("Missing kerb", walk(&[(0., 3.), (10., 3.)]).into_iter().take(2)).no_verdict("W", "schema"),
  ]
}

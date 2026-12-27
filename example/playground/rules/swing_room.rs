//! Seats of a swing hang far enough apart.
//!
//! The rule measures the length of the beam, seen from above, and divides it by the
//! number of seats. A swing with zero seats has no comparison.

use loxodrome_rules::{AtLeast, Example, Judged, Length, Rule, example, measured, meters, mm, nothing};

use crate::kinds::{Swing, SwingAgeGroup};
use crate::words::{draw_swing, room};

pub const RULE: Rule<Length> = Rule::new(
  "swing.room",
  1,
  AtLeast("min_room_mm"),
);

pub fn judge(swing: Swing) -> Judged<Length> {
  if swing.seats()? == 0 {
    return nothing();
  }
  Ok(measured(room(swing)?))
}

pub fn examples() -> Vec<Example> {
  let swing = |beam: Length, seats: i64| draw_swing("A", beam).with(Swing::SEATS, seats);
  let origin = (0.0, 0.0);
  vec![
    example("Two seats on 2.4 m, which is just enough", [swing(mm(2_400.0), 2)]),
    example("Two seats on 2.398 m", [swing(mm(2_398.0), 2)]).fails("A", mm(1_199.0), origin),
    example(
      "One meter for each toddler is enough",
      [swing(meters(2.0), 2).with(Swing::AGE_GROUP, SwingAgeGroup::Toddlers)],
    ),
    example(
      "Nobody said who it is for",
      [swing(meters(2.0), 2).with(Swing::AGE_GROUP, None)],
    )
    .fails("A", meters(1.0), origin),
    example(
      "The beam is bent: 3 m and 4 m, for five seats",
      [Swing::draw("A", &[origin, (3.0, 0.0), (3.0, 4.0)])
        .with(Swing::SEATS, 5)
        .with(Swing::AGE_GROUP, SwingAgeGroup::All)],
    ),
    example("The seats are gone", [swing(meters(1.0), 0)]),
    example("Nobody counted the seats", [draw_swing("A", meters(1.0))]).no_verdict("A", "missing_value"),
  ]
}

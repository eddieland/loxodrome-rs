//! Words that rules about a playground share, and what their examples draw.

use loxodrome_rules::{Drawn, Known, Length, Line};

use crate::kinds::{Swing, SwingAgeGroup};

/// The part of the beam that each seat has.
pub fn room(swing: Swing) -> Known<Length> {
  Ok(swing.length() / swing.seats()?)
}

/// A swing of an example for everybody, whose beam leads east from 0, 0.
/// Nobody counted its seats.
pub fn draw_swing(id: &str, beam: Length) -> Drawn {
  Swing::draw(id, &[(0.0, 0.0), (beam.count("m"), 0.0)]).with(Swing::AGE_GROUP, SwingAgeGroup::All)
}

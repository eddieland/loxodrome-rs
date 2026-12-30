//! Helpers in the generated kinds. The shared compiler builds the Python
//! bodies for both Python and TypeScript. Node also runs the TS directly.

use crate::layout::{Layout, camel};

impl Layout {
  // Leave existing quantities and custom measurements in charge of their names.
  pub(crate) fn angles(&self) -> bool {
    self
      .quantities
      .get("Angle")
      .is_some_and(|units| units.get("mdeg") == Some(&1.) && units.get("deg") == Some(&1000.))
      && !self.measures.keys().any(|name| {
        matches!(
          camel(name).as_str(),
          "DirectionDeg" | "TurnDeg" | "Turns" | "AngleBetween"
        )
      })
  }
}

// Both rays must start at the corner. Shift their difference by half a
// turn, so even an oblique exact reversal goes through zero to +180.
// Scale a unit *after* construction to keep fractional millidegrees.
pub(crate) const PYTHON: &str = r#"

def angle_between(before: float, after: float) -> Angle:
    """Smaller unsigned angle between two clockwise bearings in degrees."""
    return Angle(1, "deg") * abs(turn_deg(before, after))


def turns(line: Line) -> list[tuple[Place, Angle]]:
    """Interior vertices and signed turns in order. Skip repeated positions. Right is positive."""
    result: list[tuple[Place, Angle]] = []
    previous = line.start()
    at = previous
    started = False
    for following in line.places():
        forward = direction_deg(at, following)
        if forward is None:
            continue
        if started:
            back = direction_deg(at, previous)
            if back is None:
                raise NoVerdict("too_short", line)
            change = turn_deg(180.0, turn_deg(back, forward))
            result.append((at, Angle(1, "deg") * change))
        previous = at
        at = following
        started = True
    if not started:
        raise NoVerdict("too_short", line)
    return result
"#;

pub(crate) const TYPESCRIPT: &str = r#"
/** Smaller unsigned angle between two clockwise bearings in degrees. */
export function angleBetween(before: number, after: number): Angle {
  return new Angle(1, "deg").times(Math.abs(turnDeg(before, after)));
}

/** Interior vertices and signed turns in order. Skip repeated positions. Right is positive. */
export function turns(line: lox.Line): [lox.Place, Angle][] {
  const result: [lox.Place, Angle][] = [];
  let previous = line.start();
  let at = previous;
  let started = false;
  for (const following of line.places()) {
    const forward = directionDeg(at, following);
    if (forward === null) continue;
    if (started) {
      const back = directionDeg(at, previous);
      if (back === null) throw lox.noVerdictOn("too_short", line);
      const change = turnDeg(180, turnDeg(back, forward));
      result.push([at, new Angle(1, "deg").times(change)]);
    }
    previous = at;
    at = following;
    started = true;
  }
  if (!started) throw lox.noVerdictOn("too_short", line);
  return result;
}
"#;

pub(crate) const RUST: &str = r#"
/// Smaller unsigned angle between two clockwise bearings in degrees.
///
/// # Errors
/// Propagates a failed bearing comparison.
pub fn angle_between(before: f64, after: f64) -> loxodrome_rules::Known<Angle> {
  Ok(Angle::new(1., "deg") * turn_deg(before, after)?.abs())
}

/// Interior vertices and signed turns in order. Skip repeated positions. Right is positive.
///
/// # Errors
/// A missing direction or a line without any plan extent leaves a gap.
pub fn turns(line: impl loxodrome_rules::Line) -> loxodrome_rules::Known<Vec<(loxodrome_rules::Place, Angle)>> {
  use loxodrome_rules::{NoVerdict, Reason};
  let mut result = Vec::new();
  let mut previous = None;
  let mut at = line.start();
  for following in line.places() {
    let Some(forward) = direction_deg(at, following)? else { continue };
    if let Some(place) = previous {
      let back = direction_deg(at, place)?.ok_or_else(|| NoVerdict::on(Reason::TooShort, line))?;
      let change = turn_deg(180., turn_deg(back, forward)?)?;
      result.push((at, Angle::new(1., "deg") * change));
    }
    previous = Some(at);
    at = following;
  }
  if previous.is_none() {
    return Err(NoVerdict::on(Reason::TooShort, line));
  }
  Ok(result)
}
"#;

#[cfg(test)]
mod tests {
  use crate::read;

  #[test]
  fn opt_in_has_the_existing_layout() {
    let header = "name='test'\nversion=1\ncrs='OGC:CRS84'\n";
    let plain = read("test", header).unwrap();
    assert!(!plain.quantities.contains_key("Angle"));
    let source = format!("{header}[quantity.Angle]\n");
    let short = read("test", &source).unwrap();
    let explicit = read("test", &format!("{source}units={{mdeg=1,deg=1000}}")).unwrap();
    assert_eq!(short.json(), explicit.json());
    assert!(short.angles());
    assert!(read("test", &format!("{source}units='deg'")).is_err());
    assert!(!read("test", &format!("{source}units={{deg=1}}")).unwrap().angles());
    for name in ["turns", "angle_between", "turn_deg", "direction_deg"] {
      let custom = format!("{source}[measure.{name}]\nabout='Custom'\ntakes={{x='number'}}\ngives='number'");
      let layout = read("test", &custom).unwrap();
      assert!(!layout.angles());
      assert!(crate::python::print(&layout).contains(&format!("@measurement\ndef {name}(")));
    }
  }
}

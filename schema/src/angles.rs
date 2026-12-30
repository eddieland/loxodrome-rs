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
          "VertexTurnDeg" | "TurnDeg" | "Turns" | "AngleBetween"
        )
      })
  }
}

// Scale a unit *after* construction to keep fractional millidegrees.
pub(crate) const PYTHON: &str = r#"

def angle_between(before: float, after: float) -> Angle:
    """Smaller unsigned angle between two clockwise bearings in degrees."""
    return Angle(1, "deg") * abs(turn_deg(before, after))


def turns(line: Line) -> list[tuple[Place, Angle]]:
    """Interior vertices and signed turns in order. Skip repeated positions. Right is positive."""
    result: list[tuple[Place, Angle]] = []
    for at in line.places():
        change = vertex_turn_deg(line, at)
        if change is not None:
            result.append((at, Angle(1, "deg") * change))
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
  for (const at of line.places()) {
    const change = vertexTurnDeg(line, at);
    if (change !== null) result.push([at, new Angle(1, "deg").times(change)]);
  }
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
  let mut result = Vec::new();
  for at in line.places() {
    if let Some(change) = vertex_turn_deg(line, at)? {
      result.push((at, Angle::new(1., "deg") * change));
    }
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
    for name in ["turns", "angle_between", "turn_deg", "vertex_turn_deg"] {
      let custom = format!("{source}[measure.{name}]\nabout='Custom'\ntakes={{x='number'}}\ngives='number'");
      let layout = read("test", &custom).unwrap();
      assert!(!layout.angles());
      assert!(crate::python::print(&layout).contains(&format!("@measurement\ndef {name}(")));
    }
  }
}

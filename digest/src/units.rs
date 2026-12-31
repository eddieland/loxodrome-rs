//! Default scales for map readings. An explicit schema table takes precedence.

/// A symbol and how many base units it counts.
pub type Scale = (&'static str, f64);

/// Quantity names and their units, smallest first. Length keeps its original
/// index.
pub const QUANTITIES: [(&str, &[Scale]); 6] = [
  (
    "Length",
    &[
      ("um", 1.),
      ("mm", 1e3),
      ("cm", 1e4),
      ("m", 1e6),
      ("km", 1e9),
      ("in", 25400.),
      ("ft", 304800.),
    ],
  ),
  ("Duration", &[("ms", 1.), ("s", 1000.)]),
  ("AreaSize", &[("dm2", 1.), ("m2", 100.)]),
  ("Speed", &[("mm/s", 1.), ("m/s", 1000.)]),
  ("Slope", &[("mm/m", 1.), ("pct", 10.)]),
  ("Angle", &[("mdeg", 1.), ("deg", 1000.)]),
];

/// The default scales when the layout has no table for this name.
pub fn scales(name: &str) -> Option<&'static [Scale]> {
  QUANTITIES.iter().find(|q| q.0 == name).map(|q| q.1)
}

/// Why no column of a map can hold one of these, except for a length. A map
/// rounds a column to whole base units when it is read, so 5.04 pct would
/// pass a limit of 5. A quantity of the schema's own keeps its name and units.
///
/// ```
/// let says = loxodrome_digest::units::no_column("Slope", Some("pct"), "chute.grade").unwrap();
/// assert!(says.ends_with("Record holds = \"number\" and write pct(chute.grade) in the rule"));
/// ```
pub fn no_column(name: &str, unit: Option<&str>, column: &str) -> Option<String> {
  let scales = scales(name).filter(|_| name != QUANTITIES[0].0)?;
  let named = scales.iter().find(|scale| Some(scale.0) == unit).or(scales.last())?;
  let word = named.0.replace('/', "_per_");
  Some(format!(
    "holds {name}, which a column cannot do yet. Record holds = \"number\" and write {word}({column}) in the rule"
  ))
}

/// Base units of a count in some unit. Nothing is rounded: this is
/// `count * factor`. Only when a whole number of base units is this very
/// count, as 1001 mm is 1.001 m, take that and not the float beside it.
/// Every host and every language counts like this.
///
/// ```
/// use loxodrome_digest::units::held;
/// assert_eq!(held(5.04, 10.), 50.4);
/// assert_eq!(held(1.001, 1e6), 1_001_000.);
/// ```
pub fn held(count: f64, factor: f64) -> f64 {
  written(count, factor).unwrap_or(count * factor)
}

/// The same for a number in the source of a rule, which has to come to whole
/// base units.
///
/// # Errors
/// The nearest count that does.
pub fn written(count: f64, factor: f64) -> Result<f64, f64> {
  let near = (count * factor).round_ties_even();
  let back = near / factor;
  if back == count { Ok(near) } else { Err(back) }
}

/// Why a rule with this number is not built. `near` is what [`written`] gave.
pub fn not_held(count: f64, unit: &str, near: f64) -> String {
  format!("{unit} cannot hold {count} exactly. The nearest number that it can hold is {near}")
}

#[cfg(test)]
mod tests {
  use super::*;

  /// Recorded numbers just beside the step to which a unit once rounded, on
  /// both sides of an exact limit of 5, with their base units.
  #[test]
  fn no_unit_rounds_a_recorded_number() {
    for (name, scales) in QUANTITIES {
      for &(unit, factor) in scales {
        let limit = written(5., factor).unwrap();
        assert_eq!(limit, 5. * factor, "{name} {unit}");
        for part in [0.4, 0.499, 0.5, 0.501, 0.6] {
          for count in [5. - part / factor, 5. + part / factor] {
            let base = held(count, factor);
            assert_eq!(base, count * factor, "{name} {unit} {count}");
            assert_eq!(base > limit, count > 5., "{name} {unit} {count}");
            assert_eq!(base < limit, count < 5., "{name} {unit} {count}");
            assert!(written(count, factor).is_err(), "{name} {unit} {count}");
          }
        }
      }
    }
  }

  #[test]
  fn a_count_that_a_unit_holds_stays_whole() {
    // The plain product of each of these is a hair beside it.
    for (count, factor, base) in [(0.29, 100., 29.), (1.1, 100., 110.), (1.001, 1e6, 1_001_000.)] {
      assert_ne!(count * factor, base);
      assert_eq!((held(count, factor), written(count, factor)), (base, Ok(base)));
    }
    for base in -20_000..20_000 {
      for factor in [10., 100., 1e3, 1e4, 1e6, 1e9, 25_400., 304_800.] {
        assert_eq!(written(f64::from(base) / factor, factor), Ok(f64::from(base)));
      }
    }
  }

  #[test]
  fn the_nearest_count_can_be_written() {
    for (count, factor, near) in [
      (5.04, 10., 5.),
      (5.06, 10., 5.1),
      (-5.06, 10., -5.1),
      (10.004, 100., 10.),
      (3.0004, 1e3, 3.),
      (0.5, 1., 0.),
      (0.001, 25_400., 25. / 25_400.),
    ] {
      assert_eq!(written(count, factor), Err(near));
      assert!(written(near, factor).is_ok());
    }
  }

  #[test]
  fn what_is_no_number_stays_none() {
    assert!(held(f64::NAN, 10.).is_nan());
    assert_eq!(held(1e308, 1e9), f64::INFINITY);
    assert!(held(-0., 10.).is_sign_negative());
  }
}

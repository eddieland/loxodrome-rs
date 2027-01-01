//! Drawing advice from the compiler. These expressions describe
//! possible inputs. They never replace a calculation in a rule.

use serde_json::{Value, json};

/// A constant or one reading times a scale plus an offset.
#[derive(Clone, Debug)]
pub(super) enum Expression {
  /// A number known at build time.
  Number(f64),
  /// A measurement or count, in the units of the source.
  Reading(Reading),
}

/// A single unknown in a comparison.
#[derive(Clone, Debug)]
pub(super) struct Reading {
  of: String,
  unit: String,
  scale: f64,
  shift: f64,
}

impl Expression {
  /// Start from a measurement before applying arithmetic.
  pub(super) fn read(of: &str, unit: &str) -> Self {
    Self::Reading(Reading {
      of: of.into(),
      unit: unit.into(),
      scale: 1.,
      shift: 0.,
    })
  }

  /// A plain numeric field or the size of a collection.
  pub(super) fn count() -> Self {
    Self::read("count", "")
  }

  /// Combine simple arithmetic. Leave unsupported expressions alone.
  pub(super) fn math(self, op: &str, other: Self) -> Option<Self> {
    use Expression::{Number, Reading};
    match (self, op, other) {
      (Number(a), "+", Number(b)) => Some(Number(a + b)),
      (Number(a), "-", Number(b)) => Some(Number(a - b)),
      (Number(a), "*", Number(b)) => Some(Number(a * b)),
      (Number(a), "/", Number(b)) if b != 0. => Some(Number(a / b)),
      (Reading(mut input), op, Number(n)) => {
        match op {
          "+" => input.shift += n,
          "-" => input.shift -= n,
          "*" => {
            input.scale *= n;
            input.shift *= n;
          }
          "/" if n != 0. => {
            input.scale /= n;
            input.shift /= n;
          }
          _ => return None,
        }
        Some(Reading(input))
      }
      (Number(n), "+" | "*", input @ Reading(_)) => input.math(op, Number(n)),
      (Number(n), "-", input @ Reading(_)) => input.math("*", Number(-1.))?.math("+", Number(n)),
      _ => None,
    }
  }

  /// Input at equality, and the input change for one unit at the comparison.
  /// For a typed comparison, take the unit from the literal on the other side.
  pub(super) fn target(&self, limit: f64, bound: Option<(&str, &str)>) -> Option<Value> {
    let Self::Reading(input) = self else { return None };
    let unit = match bound {
      Some((of, unit)) if of == input.of && input.unit.is_empty() => unit,
      None if !input.unit.is_empty() || input.of == "count" => &input.unit,
      _ => return None,
    };
    let count = (limit - input.shift) / input.scale;
    let step = input.scale.abs().recip();
    if !count.is_finite() || !step.is_finite() || step == 0. || count.abs() >= loxodrome_digest::LARGEST {
      return None;
    }
    Some(json!({"of":input.of,"unit":unit,"count":count,"step":step}))
  }
}

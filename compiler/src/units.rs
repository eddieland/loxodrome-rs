//! Python spellings for the default tables. Schema quantities get separate
//! identities even when their names match one of these.
use loxodrome_digest::units::QUANTITIES;
use wasm_encoder::{Ieee64, Instruction as W};

use crate::code::Op;
use crate::types::LENGTH;

pub const DURATION: usize = 1;
pub const AREA_SIZE: usize = 2;
pub const SPEED: usize = 3;
pub const SLOPE: usize = 4;
pub const ANGLE: usize = 5;
pub const BEARING_ADVICE: &str = "Use a.turn_to(b) for the signed turn between bearings.";
pub const UNIT_PRODUCT: &str = "Give each unit a number before multiplying, as in m(5) * m(2).";

/// Kinds that 0.1.1 does not have. A schema's own `Angle` is another one.
pub fn is_new(quantity: usize) -> bool {
  (DURATION..=ANGLE).contains(&quantity)
}

pub fn quantity(name: &str) -> Option<usize> {
  QUANTITIES.iter().position(|q| q.0 == name)
}

pub fn unit(name: &str) -> Option<(usize, &'static str)> {
  Some(match name {
    "um" => (LENGTH, "um"),
    "mm" => (LENGTH, "mm"),
    "cm" => (LENGTH, "cm"),
    "m" | "meters" => (LENGTH, "m"),
    "km" => (LENGTH, "km"),
    "ms" => (DURATION, "ms"),
    "s" => (DURATION, "s"),
    "dm2" => (AREA_SIZE, "dm2"),
    "m2" => (AREA_SIZE, "m2"),
    "mm_per_s" => (SPEED, "mm/s"),
    "m_per_s" => (SPEED, "m/s"),
    "mm_per_m" => (SLOPE, "mm/m"),
    "pct" => (SLOPE, "pct"),
    "mdeg" => (ANGLE, "mdeg"),
    "deg" => (ANGLE, "deg"),
    _ => return None,
  })
}

/// [`held`](loxodrome_digest::units::held) of the count on the stack.
pub fn held(factor: f64, [count, base, near]: [u32; 3]) -> [Op; 13] {
  let factor = W::F64Const(Ieee64::from(factor));
  [
    W::LocalTee(count),
    factor.clone(),
    W::F64Mul,
    W::LocalTee(base),
    W::F64Nearest,
    W::LocalTee(near),
    W::LocalGet(base),
    W::LocalGet(near),
    factor,
    W::F64Div,
    W::LocalGet(count),
    W::F64Eq,
    W::Select,
  ]
  .map(Op::W)
}

/// Repairs for errors where naming the two types alone leaves the author stuck.
pub fn repair(left: &crate::types::Type, right: &crate::types::Type) -> Option<&'static str> {
  use crate::types::Type::Quantity;
  match (left, right) {
    (Quantity(a), Quantity(b)) => match (a.number, b.number) {
      (LENGTH, ANGLE) | (ANGLE, LENGTH) => Some("Compare lengths with m(5) and angles with deg(5)."),
      (LENGTH, AREA_SIZE) | (AREA_SIZE, LENGTH) => Some("Use one side for a length, or compare the area with m2(5)."),
      _ => None,
    },
    (Quantity(q), n) | (n, Quantity(q)) if q.number == SLOPE && n.is_number() => {
      Some("Compare a Slope with pct(5) for five percent, or use slope(fall, run).")
    }
    _ => None,
  }
}

#[cfg(test)]
mod tests {
  use loxodrome_digest::units;

  use super::*;

  const WORDS: [&str; 16] = [
    "um", "mm", "cm", "m", "meters", "km", "ms", "s", "dm2", "m2", "mm_per_s", "m_per_s", "mm_per_m", "pct", "mdeg",
    "deg",
  ];

  /// What WebAssembly makes of the instructions of [`held`].
  fn run(count: f64, factor: f64) -> f64 {
    let (mut stack, mut locals) = (vec![count], [0.; 3]);
    for op in held(factor, [0, 1, 2]) {
      let Op::W(op) = op else { panic!("{op:?}") };
      let mut pop = || stack.pop().unwrap();
      let gives = match op {
        W::F64Const(value) => f64::from_bits(value.bits()),
        W::LocalGet(at) => locals[at as usize],
        W::LocalTee(at) => {
          locals[at as usize] = pop();
          locals[at as usize]
        }
        W::F64Nearest => pop().round_ties_even(),
        W::F64Mul => pop() * pop(),
        W::F64Div => {
          let by = pop();
          pop() / by
        }
        W::F64Eq => f64::from(u8::from(pop() == pop())),
        W::Select => {
          let (yes, no, one) = (pop() != 0., pop(), pop());
          if yes { one } else { no }
        }
        _ => panic!("{op:?}"),
      };
      stack.push(gives);
    }
    assert_eq!(stack.len(), 1);
    stack[0]
  }

  /// Just beside the old rounding step of each constructor, on both sides of
  /// an exact limit of 5.
  #[test]
  fn constructors_keep_a_recorded_number() {
    for word in WORDS {
      let (number, symbol) = unit(word).unwrap();
      let factor = QUANTITIES[number].1.iter().find(|scale| scale.0 == symbol).unwrap().1;
      let limit = units::written(5., factor).unwrap();
      for part in [0.4, 0.499, 0.5, 0.501, 0.6] {
        for count in [5. - part / factor, 5. + part / factor] {
          let base = run(count, factor);
          assert_eq!(base, count * factor, "{word}({count})");
          assert_eq!(
            (base > limit, base < limit),
            (count > 5., count < 5.),
            "{word}({count})"
          );
        }
      }
    }
  }

  #[test]
  fn instructions_count_like_the_other_hosts() {
    for (count, factor) in [
      (5.04, 10.),
      (0.29, 100.),
      (1.1, 100.),
      (1.001, 1e6),
      (-5.06, 10.),
      (-0., 10.),
      (0., 1e9),
      (1e308, 1e9),
      (f64::NAN, 10.),
    ] {
      assert_eq!(
        run(count, factor).to_bits(),
        units::held(count, factor).to_bits(),
        "{count} {factor}"
      );
    }
  }

  fn refused(word: &str, reading: &str) -> Option<String> {
    let name = QUANTITIES[unit(word).unwrap().0].0;
    let source = format!(
      r#"from loxodrome.rules import AtMost, {name}, Result, check, limit, rule, {word}
from kinds import Post

@rule("post.some", version=1)
def some(post: Post, max_{word}: AtMost[{name}] = limit({word}(5), exact=True)) -> Result:
    """Some."""
    return check({reading} <= max_{word})
"#
    );
    let kinds = r#"from loxodrome.rules import Point, Schema, value

SCHEMA = Schema("some", version=1)

class Post(Point):
    """It stands."""
    size: float = value()
"#;
    let files = [("rules.some".into(), source.clone()), ("kinds".into(), kinds.into())];
    let world = crate::read(&files, None).unwrap();
    let said = match crate::declare::rule(&world) {
      Ok(rule) => rule.said,
      Err(problem) => return Some(problem.text),
    };
    let said = serde_json::json!({"rule": said, "plain_source": loxodrome_digest::digest(&source)});
    crate::compile(&files, &said, 1).err().map(|problem| problem.text)
  }

  #[test]
  fn written_numbers_name_the_nearest_one() {
    for word in WORDS {
      let (number, symbol) = unit(word).unwrap();
      let factor = QUANTITIES[number].1.iter().find(|scale| scale.0 == symbol).unwrap().1;
      assert_eq!(refused(word, &format!("{word}(post.size)")), None);
      if factor == 1. {
        // A call of the base unit keeps the fraction.
        assert_eq!(refused(word, &format!("{word}(5.04)")), None);
        continue;
      }
      let count = 5. + 0.4 / factor;
      let says = format!("{symbol} cannot hold {count} exactly. The nearest number that it can hold is 5");
      for reading in [format!("{word}({count})"), format!("{count} * {word}")] {
        assert_eq!(refused(word, &reading).as_ref(), Some(&says));
      }
    }
  }
}

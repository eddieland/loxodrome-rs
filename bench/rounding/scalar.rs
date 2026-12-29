use std::io::{self, BufRead};

fn main() {
  for row in io::stdin().lock().lines() {
    let row = row.unwrap();
    let mut words = row.split_whitespace();
    let [raw, low, high, dir, strict, bound, step, slack, error]: [f64; 9] =
      std::array::from_fn(|_| words.next().unwrap().parse().unwrap());
    let x = if step > 0. { (raw / step).round() * step } else { raw };
    let a = if bound < 0. { f64::NEG_INFINITY } else { x - error };
    let b = if bound > 0. { f64::INFINITY } else { x + error };
    let answer = if low != high {
      if a > low + slack && b < high - slack {
        "F"
      } else if b <= low + slack || a >= high - slack {
        "P"
      } else {
        "G"
      }
    } else {
      let fails = |t| {
        let delta = (t - low) * dir;
        delta > slack || strict == 1. && delta == slack
      };
      match (fails(a), fails(b)) {
        (true, true) => "F",
        (false, false) => "P",
        _ => "G",
      }
    };
    assert_eq!(words.next(), Some(answer), "{row}");
    assert_eq!(words.next().unwrap(), format!("{:016x}", (x + 0.).to_bits()), "{row}");
  }
}

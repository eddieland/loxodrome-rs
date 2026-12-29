//! On one stretch the displacement is affine. A gap is its norm, a height
//! difference its signed vertical component. All coordinates are in µm.

type Vector = [f64; 2];

pub(super) fn dot(a: Vector, b: Vector) -> f64 {
  a[0] * b[0] + a[1] * b[1]
}

fn norm(a: Vector) -> f64 {
  dot(a, a).sqrt()
}

pub(super) fn minus(a: Vector, b: Vector) -> Vector {
  [a[0] - b[0], a[1] - b[1]]
}

pub(super) fn between(a: Vector, b: Vector, t: f64) -> Vector {
  if t == 1.0 {
    return b;
  }
  [0, 1].map(|i| a[i] + t * (b[i] - a[i]))
}

#[derive(Clone, Copy, Debug)]
pub(super) struct Curve {
  pub a: Vector,
  pub b: Vector,
  pub signed: bool,
}

impl Curve {
  pub fn clip(self, lo: f64, hi: f64) -> Self {
    Self {
      a: between(self.a, self.b, lo),
      b: between(self.a, self.b, hi),
      ..self
    }
  }

  pub fn value(self, t: f64) -> f64 {
    let p = between(self.a, self.b, t);
    if self.signed {
      return p[0];
    }
    let value = norm(p);
    if value == 0. && self.a != self.b {
      self.altitude()
    } else {
      value
    }
  }

  // When the two products round alike a close miss can still have
  // positive area. Take out the common rounded product before subtracting.
  fn altitude(self) -> f64 {
    let [x, y] = self.a;
    let [u, v] = self.b;
    let product = x * v;
    let cross = libm::fma(x, v, -product) - libm::fma(y, u, -product);
    cross.abs() / norm(minus(self.b, self.a))
  }

  pub fn equal_products(self) -> bool {
    self.a[0] * self.b[1] == self.a[1] * self.b[0]
  }

  // The only possible interior extremum is the foot from the origin.
  pub fn foot(self) -> Option<(f64, f64)> {
    if self.signed {
      return None;
    }
    let d = minus(self.b, self.a);
    let along = -dot(self.a, d);
    let whole = dot(d, d);
    if along > 0.0 && along < whole {
      let t = along / whole;
      let value = if self.equal_products() {
        self.altitude()
      } else {
        self.value(t)
      };
      Some((t, value))
    } else {
      None
    }
  }

  // At a zero use the one-sided derivative the caller needs.
  pub fn change(self, t: f64, incoming: bool) -> f64 {
    let d = minus(self.b, self.a);
    if self.signed {
      return d[0];
    }
    let p = between(self.a, self.b, t);
    let r = norm(p);
    if r != 0.0 {
      dot(p, d) / r
    } else if incoming {
      -norm(d)
    } else {
      norm(d)
    }
  }

  pub fn mean(self) -> f64 {
    if self.signed {
      return (self.a[0] + self.b[0]) * 0.5;
    }
    // Integrate sqrt(x²+h²) along the displacement segment. Express the
    // difference of primitives using the sum of the radii, avoiding the
    // subtraction of two almost equal large numbers on nearly parallel banks.
    let d = minus(self.b, self.a);
    let length = norm(d);
    if length == 0.0 {
      return norm(self.a);
    }
    let sum = norm(self.a) + norm(self.b);
    let x = (dot(self.a, d) + dot(self.b, d)) / length;
    let h = (self.a[0] * d[1] - self.a[1] * d[0]) / length;
    let half = (sum + x * x / sum) * 0.25;
    if length >= sum || h == 0.0 {
      return half;
    }
    half + h * h * libm::atanh(length / sum) / length
  }

  pub fn share_below(self, limit: f64) -> f64 {
    let a = self.value(0.0);
    let b = self.value(1.0);
    if a.max(b) < limit {
      return 1.0;
    }
    if self.signed {
      if a.min(b) >= limit {
        return 0.0;
      }
      return (limit - a.min(b)) / (b - a).abs();
    }
    // Clip the segment to the open disk. Equality along a constant part
    // contributes nothing, and a tangent contributes no length.
    if limit <= 0.0 {
      return 0.0;
    }
    let d = minus(self.b, self.a);
    let length = norm(d);
    if length == 0.0 {
      return 0.0;
    }
    let center = -dot(self.a, d) / length;
    let h = (self.a[0] * d[1] - self.a[1] * d[0]).abs() / length;
    if h >= limit {
      return 0.0;
    }
    let half = ((limit - h) * (limit + h)).sqrt();
    ((center + half).min(length) - (center - half).max(0.0)).max(0.0) / length
  }
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn through_the_origin_and_tangent_to_a_circle() {
    let cross = Curve {
      a: [-1., 0.],
      b: [3., 0.],
      signed: false,
    };
    assert_eq!(cross.foot(), Some((0.25, 0.)));
    assert_eq!(cross.mean(), 1.25);
    assert_eq!(cross.share_below(1.), 0.5);
    let tangent = Curve {
      a: [-1., 1.],
      b: [1., 1.],
      signed: false,
    };
    assert_eq!(tangent.share_below(1.), 0.);
    assert!((tangent.mean() - 1.147793574696319).abs() < 1e-14);
    assert!((tangent.share_below(1.25) - 0.75).abs() < 1e-14);
    let flat = Curve {
      a: [3., 4.],
      b: [3., 4.],
      signed: false,
    };
    assert_eq!(flat.share_below(5.), 0.);
    assert_eq!(flat.mean(), 5.);
    let nearly = Curve {
      b: [3. + 1e-13, 4.],
      ..flat
    };
    assert!((nearly.mean() - 5.).abs() < 1e-12);
    let signed = Curve { signed: true, ..cross };
    assert_eq!(signed.share_below(0.), 0.25);
    assert_eq!(signed.mean(), 1.);
  }
}

//! Expand the ordinary operation verbatim except in a decision recording.
//! Select the macro here because the quantity may belong to another crate.

#[doc(hidden)]
#[cfg(not(all(feature = "decisions", target_arch = "wasm32")))]
#[macro_export]
macro_rules! __lox_operation {
  ($name:ident($this:ident, $other:ident: $ty:ty), $tag:literal, $op:tt $rhs:expr) => {
    fn $name($this, $other: $ty) -> Self {
      Self($this.0 $op $rhs)
    }
  };
}

#[doc(hidden)]
#[cfg(all(feature = "decisions", target_arch = "wasm32"))]
#[macro_export]
macro_rules! __lox_operation {
  ($name:ident($this:ident, $other:ident: $ty:ty), $tag:literal, $op:tt $rhs:expr) => {
    #[track_caller]
    fn $name($this, $other: $ty) -> Self {
      let result = $this.0 $op $rhs;
      Self($crate::observed::operand($tag, $this.0, $rhs, result))
    }
  };
}

#[cfg(all(feature = "decisions", target_arch = "wasm32"))]
#[doc(hidden)]
#[track_caller]
pub fn operand(op: i32, left: f64, right: f64, result: f64) -> f64 {
  crate::imports! { "debug" { quantity_value(at: i32, op: i32, left: f64, right: f64, result: f64) -> f64; } }
  quantity_value(
    crate::answer::location(std::panic::Location::caller()),
    op,
    left,
    right,
    result,
  )
}

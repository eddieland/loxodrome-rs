//! Expand the ordinary operation verbatim except in a decision recording.
//! Select the macro here because the quantity may belong to another crate.
//! Pass the original method through with its own source spans. Emitting the
//! same expression here would change the line table in ordinary modules.

#[doc(hidden)]
#[cfg(not(all(feature = "decisions", target_arch = "wasm32")))]
#[macro_export]
macro_rules! __lox_operation {
  ($tag:literal, $method:item) => {
    $method
  };
}

#[doc(hidden)]
#[cfg(all(feature = "decisions", target_arch = "wasm32"))]
#[macro_export]
macro_rules! __lox_operation {
  ($tag:literal,
    fn $method:ident($this:ident, $other:ident: $ty:ty) -> Self {
      Self($left:ident.0 $op:tt $rhs:expr)
    }
  ) => {
    #[track_caller]
    fn $method($this, $other: $ty) -> Self {
      let result = $left.0 $op $rhs;
      $crate::observed::operand($tag, $left.0, $rhs, result);
      Self(result)
    }
  };
}

#[cfg(all(feature = "decisions", target_arch = "wasm32"))]
#[doc(hidden)]
#[track_caller]
pub fn operand(op: i32, left: f64, right: f64, result: f64) {
  crate::imports! { "debug" { quantity(at: i32, op: i32, left: f64, right: f64, result: f64) -> (); } }
  quantity(
    crate::answer::location(std::panic::Location::caller()),
    op,
    left,
    right,
    result,
  );
}

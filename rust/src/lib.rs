//! What a rule in Rust uses. No kind of thing is known here: `lox-schema`
//! prints those of a schema.
//!
//! A rule is built twice. As a module of WebAssembly it judges, and as a
//! program it says about itself what `contract.md` asks for. Only a module has
//! the words of the engine.

mod along;
mod answer;
mod core;
mod declare;
mod drawing;
mod map;
mod measure;
mod quantity;
mod rule;

pub use along::{Profile, Reading, Side, WithSurvey, height_above, heights, nearest_gap, paired_gap};
pub use answer::{Judge, Judged, Measured, checked_round, divide, logarithm, measured, nothing, run, square_root};
pub use declare::{Drawn, Example, Native, example, say, stamp};
pub use drawing::{GeoLine, GeoLineMaybeZ, GeoLineZ, GeoPoint, GeoPolygon, Ground, MaybeSurveyed, Surveyed};
pub use map::{Area, Destination, Known, Line, NoVerdict, Place, Point, Reason, Thing};
pub use measure::{AnyArea, AnyLine, AnyPoint, AnyThing, near, nearest_unlinked};
pub use quantity::{Length, Value, meters, mm};
pub use rule::{Above, AtLeast, AtMost, Band, Below, Limit, Number, Rule, input};
pub use serde_json::Value as Json;

/// What the printed kinds are made of.
pub mod printed {
  pub use crate::declare::{Leads, Property, Said, Several, To, of_schema, plain};
  pub use crate::drawing::required;
  pub use crate::map::{Held, known, linked, maybe, maybe_linked, maybe_one_of, one_of, several};
  pub use crate::measure::{Passed, made, measured, taken};
  pub use crate::quantity::factor;
}

/// The rules of a crate, by the names of their files in `rules/`. Write it into
/// `lib.rs`, beside `mod kinds`. A module holds the one that `RULE` names when
/// it is built.
#[macro_export]
macro_rules! rules {
  ($($name:ident),* $(,)?) => {
    $(pub mod $name;)*

    #[cfg(target_arch = "wasm32")]
    #[unsafe(no_mangle)]
    extern "C" fn judge(first: i32, second: i32) -> i32 {
      $(if const { $crate::is(option_env!("RULE"), stringify!($name)) } {
        return $crate::run(concat!("rules/", stringify!($name), ".rs"), &$name::RULE, $name::judge, first, second);
      })*
      panic!("say which rule: RULE=…")
    }

    /// In a section of its own.
    #[cfg(target_arch = "wasm32")]
    #[used]
    #[unsafe(link_section = "stamp")]
    static STAMP: [u8; 8] = const {
      let mut stamp = 0;
      $(if $crate::is(option_env!("RULE"), stringify!($name)) {
        stamp = $crate::stamp(
          [super::kinds::LAYOUT, super::kinds::DECLARED],
          super::kinds::WORDS,
          stringify!($name),
          include_str!(concat!("rules/", stringify!($name), ".rs")),
        );
      })*
      stamp.to_le_bytes()
    };

    /// Every rule, to say what it is.
    pub fn all() -> Vec<$crate::Native> {
      vec![$($crate::Native::new(
        stringify!($name),
        include_str!(concat!("rules/", stringify!($name), ".rs")),
        [super::kinds::LAYOUT, super::kinds::DECLARED],
        super::kinds::WORDS,
        &$name::RULE,
        $name::judge,
        $name::examples,
      )),*]
    }
  };
}

/// Whether two names are the same, while the compiler runs.
pub const fn is(asked: Option<&str>, name: &str) -> bool {
  let Some(asked) = asked else { return false };
  quantity::same(asked, name)
}

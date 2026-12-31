//! Write a rule for one kind of thing in a park. The host runs the rule once
//! per thing or link. Give it a measurement. The engine applies the limits,
//! exceptions and severity. To measure between arbitrary coordinates without
//! a map, use [loxodrome-rs](https://github.com/eddieland/loxodrome-rs/tree/main/loxodrome-rs).
//!
//! Start with [`Rule`] for the declaration, [`Judged`] for the return type,
//! [`Length`] for units and [`Example`] for the cases the host checks.
//!
//! ```
//! use loxodrome_rules::{AtLeast, Judged, Length, Rule, measured, mm, nothing};
//!
//! const RULE: Rule<Length> = Rule::new("gate.width", 1, AtLeast("min_width_mm"));
//!
//! fn opening(width: Length, closed: bool) -> Judged<Length> {
//!   if closed {
//!     return nothing();
//!   }
//!   Ok(measured(width))
//! }
//!
//! assert!(opening(mm(899.0), false).is_ok()); // Measured, even if too narrow.
//! assert!(opening(mm(899.0), true).is_ok()); // Skipped, no comparison.
//! ```
//!
//! Neither `is_ok()` nor a bare [`example`] proves a pass. In the
//! playground's `swing_room` example “The seats are gone”, a beam with
//! zero seats returns [`nothing`] without emitting. That gives no finding,
//! gap or passing key. A beam with two seats and enough room also gives
//! no finding or gap. Turn on pass recording and look for
//! `swing.room/A` on the two-seat beam.
//!
//! ## Put a rule on the map
//!
//! In a checkout, work in the [playground crate](https://github.com/eddieland/loxodrome-rs/tree/main/example/playground).
//! Its `build.rs` prints `crate::kinds` from `schema.toml`. The generated
//! `Swing` implements [`Line`]. Import it for `swing.length()`. Read the count
//! with `swing.seats()?`. The existing `swing_room` measures beam length per
//! seat. Here is a complete second rule for that schema,
//! `rules/swing_seats.rs`. The opening `//!` lines become its description. Keep
//! them first.
//!
//! ```
//! //! Limit the number of seats on a beam.
//! # mod kinds {
//! # use loxodrome_rules::{Drawn, Known, Thing, printed::Property};
//! # #[derive(Clone, Copy)]
//! # pub struct Swing(i32);
//! # impl Thing for Swing {
//! #     const TABLE: &'static str = "swing";
//! #     const KINDS: &'static [i32] = &[0];
//! #     const DRAWING: Option<(&'static str, &'static str)> = Some(("geometry", "line"));
//! #     fn at(n:i32) -> Self { Self(n) }
//! #     fn number(self) -> i32 { self.0 }
//! # }
//! # impl Swing {
//! #     pub const SEATS: Property<i64> = Property::new("seats", 1);
//! #     pub fn seats(self) -> Known<i64> { loxodrome_rules::printed::known(self.0, 1) }
//! #     pub fn draw(id:&str, points:&[(f64,f64)]) -> Drawn { Drawn::new::<Self>(id, points) }
//! # }
//! # }
//! use loxodrome_rules::{AtMost, Example, Judged, Rule, example, measured};
//!
//! use crate::kinds::Swing;
//!
//! pub const RULE: Rule<i64> = Rule::new("swing.seats", 1, AtMost("max_seats"));
//!
//! pub fn judge(swing: Swing) -> Judged<i64> {
//!   Ok(measured(swing.seats()?))
//! }
//!
//! pub fn examples() -> Vec<Example> {
//!   let beam = || Swing::draw("A", &[(0.0, 0.0), (3.0, 0.0)]);
//!   vec![
//!     example("At the limit", [beam().with(Swing::SEATS, 2)]),
//!     example("One too many", [beam().with(Swing::SEATS, 3)]).fails("A", 3, (0.0, 0.0)),
//!     example("No count", [beam()]).no_verdict("A", "missing_value"),
//!   ]
//! }
//! # fn main() { assert_eq!(examples().len(), 3); }
//! ```
//!
//! Put `rules/swing_seats.toml` beside it.
//!
//! ```toml
//! severity = "error"
//! max_seats = 2
//! why = "The beam has two pairs of hooks"
//! ```
//!
//! In `lib.rs`, inside `pub mod rules`, change the list to
//! `loxodrome_rules::rules!(swing_room, swing_seats);`. From the root run
//! `make try rule=example/playground/rules/swing_seats.rs`.
//!
//! ## Copy the playground
//!
//! To try the same schema in `example/orchard`, copy `example/playground`
//! there. Keep `build.rs`, `schema.toml`, `words.rs` and the rules together.
//!
//! 1. In the copy's `Cargo.toml` set the package name to `orchard` and the
//!    binary name to `orchard-says`. The build looks up both by folder name.
//!    Keep `../../rust` for `loxodrome-rules` and `../../schema` for the
//!    `loxodrome-schema` build dependency. At a different depth, adjust both
//!    paths relative to the new manifest.
//! 2. In `say.rs` change `playground::rules::all()` to `orchard::rules::all()`.
//!    In the `lib.rs` doctest change `use playground::rules` to `use
//!    orchard::rules`. Update the paths to `example/orchard`.
//! 3. Add `"example/orchard"` to `workspace.members` in the root `Cargo.toml`.
//!    Run `cargo check -p orchard` there and keep the updated `Cargo.lock`. The
//!    rule build uses `--locked` and cannot add the new package itself.
//! 4. Run `cargo test --locked --doc -p orchard`. Then try the original map.
//!
//! `make try rule=example/orchard/rules/swing_room.rs
//! map=example/data/playground.json`
//!
//! See [writing a rule](https://github.com/eddieland/loxodrome-rs/blob/main/skills/lox-write/SKILL.md)
//! and [the language comparison](https://github.com/eddieland/loxodrome-rs/blob/main/RULES.md#the-words).
//!
//! ## Run the rule
//!
//! The native build calls `examples`. It can construct quantities and drawings.
//! **Every call into the engine panics natively.** Only the WebAssembly
//! build can read the map. The `explain` feature records source locations.
//!
//! ## Read a result
//!
//! * `Ok(measured(…))` supplies a value, including zero. [`nothing`] skips the
//!   comparison. Propagate a missing value with `?` so the host records a gap.
//!   `Ok(None)` on an optional field means explicit absence.
//! * Examples use **metres east, then north**. Map rows use integer
//!   **longitude, then latitude** in nanodegrees. See [`Place`] for the grid.
//!   Heights never enter a plan distance.
//! * Only keep handles for one call to `judge`. A bad handle, an invalid
//!   emission or exhausted storage can stop the rule. A gap affects a
//!   judgement. A stop can set the whole rule aside.
//!
//! See [numbers and overrides](https://github.com/eddieland/loxodrome-rs/blob/main/docs/numbers.md),
//! [geometry](https://github.com/eddieland/loxodrome-rs/blob/main/docs/geometry.md), [keys and gaps](https://github.com/eddieland/loxodrome-rs/blob/main/docs/results.md)
//! and [the two builds](https://github.com/eddieland/loxodrome-rs/blob/main/docs/wiki/Rust-and-TypeScript.md).

#![cfg_attr(not(target_arch = "wasm32"), forbid(unsafe_code))]
#![deny(
  missing_docs,
  rustdoc::broken_intra_doc_links,
  rustdoc::private_intra_doc_links,
  rustdoc::invalid_codeblock_attributes
)]
mod along;
mod answer;
mod core;
mod declare;
mod drawing;
mod map;
mod measure;
mod order;
mod quantity;
mod rule;

pub use along::{Profile, Reading, Side, WithSurvey, height_above, heights, nearest_gap, paired_gap};
pub use answer::{Judge, Judged, Measured, checked_round, divide, logarithm, measured, nothing, run, square_root};
pub use declare::{Drawn, Example, Native, example, say, stamp};
pub use drawing::{GeoLine, GeoLineMaybeZ, GeoLineZ, GeoPoint, GeoPolygon, Ground, MaybeSurveyed, Surveyed};
pub use map::{
  Area, Destination, Known, Line, NoVerdict, Place, Point, Reason, Text, TextPattern, Thing, incoming, is_drawn,
};
pub use measure::{AnyArea, AnyLine, AnyPoint, AnyThing, line_through, near, near_drawn, near_if_covered};
pub use order::{OrderKey, in_order, in_order_by, reachable, reachable_with_limit};
pub use quantity::{Length, Value, meters, mm};
pub use rule::{Above, AtLeast, AtMost, Band, Below, Limit, Number, Rule, input};
pub use serde_json::Value as Json;

/// Support for generated kinds and measurements. Use the accessors in
/// `crate::kinds`. They supply the property index, allowed kinds and units.
/// Engine reads panic on a native build. Never reuse a handle across calls.
pub mod printed {
  pub use crate::declare::{Leads, Probe, Property, Said, Several, To, of_schema, plain};
  pub use crate::drawing::{drawn, required};
  pub use crate::map::{
    Held, choice_text, known, linked, maybe, maybe_linked, maybe_one_of, maybe_text, one_of, several, text,
  };
  pub use crate::measure::{Passed, made, measured, taken};
  pub use crate::quantity::factor;
}

/// List file stems once inside `pub mod rules`, beside `crate::kinds`.
/// For `rules!(swing_seats)` the file must supply public `RULE`, `judge`
/// and `examples` as on the [crate page](crate). The native `all()` collects
/// declarations. `RULE=swing_seats` at build time selects the one WebAssembly
/// entry point. Keep overflow checks on in the rule profile.
///
/// # Panics
/// Calling the entry point without a matching selection stops the module.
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

    /// Collect declarations in file-list order. An empty list is valid.
    /// Neither the judges nor the example builders run here.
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

/// Match the compile-time `RULE` value byte for byte. An unset variable
/// matches nothing, even an empty name.
pub const fn is(asked: Option<&str>, name: &str) -> bool {
  let Some(asked) = asked else { return false };
  quantity::same(asked, name)
}

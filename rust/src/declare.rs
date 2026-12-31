//! What a rule says about itself, as data.

use std::marker::PhantomData;

use serde_json::{Value as Json, json};

use crate::answer::Judge;
use crate::map::Thing;
use crate::quantity::{Length, Value};
use crate::rule::Rule;

/// The form of the data, and the edition of the words in `core.rs`.
const FORMAT: u32 = 4;
const WORDS_OF_CORE: u32 = 3;

/// One entry in the native registry built by [`rules!`](crate::rules).
/// It defers example construction until [`say`] selects a name.
pub struct Native {
  /// Name of its file, without an ending.
  pub name: &'static str,
  said: Box<dyn Fn() -> Json>,
}

impl Native {
  /// Capture a source file and the layout, measurement and word digests
  /// printed with the kinds. The signature of `judge` supplies the kind
  /// names. The function itself never runs while printing.
  pub fn new<T: Value, Taken, J: Judge<T, Taken>>(
    name: &'static str,
    source: &'static str,
    schema: [&'static str; 2],
    words: &'static [(&'static str, &'static str)],
    rule: &'static Rule<T>,
    _judge: J,
    examples: fn() -> Vec<Example>,
  ) -> Self {
    Self {
      name,
      said: Box::new(move || {
        json!({
          "format": FORMAT,
          "words_of_core": WORDS_OF_CORE,
          "schema": schema[0],
          "declared": schema[1],
          "stamp": stamp(schema, words, name, source),
          "words": words.iter().map(|(file, digest)| ((*file).to_owned(), json!(digest))).collect::<serde_json::Map<_, _>>(),
          "labels": rule.shows,
          "files": [format!("rules/{name}.rs"), "words.rs"],
          "rule": said(rule, J::FIRST, J::SECOND, &top(source)),
          "examples": examples().into_iter().map(|one| one.0).collect::<Vec<_>>(),
        })
      }),
    }
  }
}

/// Match the native declaration to the selected module. Hash the
/// two schema strings, file stem, exact source bytes and ordered word
/// pairs. Keep 53 bits for JSON. This detects stale builds and offers
/// no authentication. Work is linear in the byte count.
pub const fn stamp(schema: [&str; 2], words: &[(&str, &str)], name: &str, source: &str) -> u64 {
  let mut hash = more(more(of_schema(schema), name), source);
  let mut at = 0;
  while at < words.len() {
    hash = more(more(hash, words[at].0), words[at].1);
    at += 1;
  }
  // As a number in JSON it has to fit into 53 bits.
  hash >> 11
}

/// Start the measurement stamp with the layout and declaration digests,
/// in that order. Unlike [`stamp`](crate::stamp), keep all 64 bits.
pub const fn of_schema(schema: [&str; 2]) -> u64 {
  more(more(0xcbf2_9ce4_8422_2325, schema[0]), schema[1])
}

const fn more(mut hash: u64, text: &str) -> u64 {
  let mut at = 0;
  while at < text.len() {
    hash = (hash ^ text.as_bytes()[at] as u64).wrapping_mul(0x0100_0000_01b3);
    at += 1;
  }
  hash
}

/// Select the first matching file stem in the first command-line
/// argument. Write one JSON declaration on success. An absent or
/// unknown name normally prints the choices and returns exit code 2.
///
/// # Panics
/// The number or kinds of `judge` arguments disagree with `each`,
/// the example builder panics, a process argument is invalid Unicode
/// or writing the result fails.
pub fn say(all: &[Native]) -> std::process::ExitCode {
  let name = std::env::args().nth(1).unwrap_or_default();
  let Some(rule) = all.iter().find(|one| one.name == name) else {
    let known: Vec<_> = all.iter().map(|one| one.name).collect();
    eprintln!(
      "there is no rule {name:?}. There are: {}. If there is a file rules/{name}.rs, write its name into `loxodrome_rules::rules!(…)` of lib.rs",
      known.join(", ")
    );
    return 2.into();
  };
  println!("{}", (rule.said)());
  0.into()
}

/// The text at the top of a file.
fn top(source: &str) -> String {
  let lines = source.lines().map_while(|line| line.strip_prefix("//!"));
  lines.map(str::trim).collect::<Vec<_>>().join("\n")
}

/// Use the first unit of factor 1 for a quantity. Without such a unit
/// cast the base value to a signed whole count. Keep counts below 2⁵³ in
/// magnitude to avoid losing digits on the way through `f64`.
pub fn plain<T: Value>(value: T) -> Json {
  let smallest = T::UNITS.iter().find(|unit| unit.1 == 1.0);
  smallest.map_or_else(
    || json!(value.base() as i64),
    |unit| json!({"count": value.base(), "unit": unit.0, "of": T::NAME}),
  )
}

fn said<T: Value>(rule: &Rule<T>, first: &str, second: Option<&[i32]>, text: &str) -> Json {
  assert!(
    rule.link.is_some() == second.is_some(),
    "{}: `judge` takes one thing, or with `.each(…)` both ends of a link",
    rule.id
  );
  assert!(
    rule.ends.iter().all(|kind| second.is_none_or(|all| all.contains(kind))),
    "{}: the link of `.each(…)` leads to another kind than `judge` takes",
    rule.id
  );
  let mut said = json!({
    "id": rule.id,
    "version": rule.version,
    "text": text,
    "kind": first,
    "link": rule.link,
    "limit": {
      "name": rule.limit.name,
      "stricter": rule.limit.stricter,
      "upper": rule.limit.upper,
      "break_at":rule.limit.break_at,
      "of": T::NAME,
    },
  });
  if let Some(exact) = rule.limit.exact {
    said["limit"]["exact"] = json!(exact);
  }
  said["numbers"] = rule
    .numbers
    .iter()
    .map(|n| {
      let mut declared = json!({"name":n.name,"upper":n.upper,"break_at":n.break_at,"stricter":n.stricter,"of":(!n.of.is_empty()).then_some(n.of)});
      if let Some(exact) = n.exact {
        declared["exact"] = json!(exact);
      }
      declared
    })
    .collect();
  if let Some(end) = rule.horizon {
    said["horizon"] = plain(end);
  }
  if let Some(reach) = rule.reach {
    said["reach"] = plain(reach);
  }
  said
}

/// A property of a kind, to draw it in an example, or to judge each of its
/// links. `T` is what it holds.
#[derive(Debug)]
pub struct Property<T> {
  pub(crate) number: i32,
  pub(crate) name: &'static str,
  holds: PhantomData<T>,
}

impl<T> Property<T> {
  /// Associate the name used in examples with the schema column index
  /// used by engine calls. Generated code keeps these in step.
  pub const fn new(name: &'static str, number: i32) -> Self {
    Self {
      number,
      name,
      holds: PhantomData,
    }
  }
}

/// A drawing or forward list that can be checked without consuming it.
pub trait Probe {
  #[doc(hidden)]
  fn known(owner: i32, property: i32) -> bool;
}

impl Probe for Json {
  fn known(owner: i32, property: i32) -> bool {
    crate::core::drawing_state(owner, property) >= 0
  }
}

impl<K: Thing> Probe for Several<K> {
  fn known(owner: i32, property: i32) -> bool {
    crate::core::written(owner, property) >= 0
  }
}

/// Target kinds for a generated link. A single id, a list and an
/// optional link to the same kind accept the same row types.
pub trait Leads {
  /// Numbers of the kinds that it leads to.
  const KINDS: &'static [i32];
}
impl<K: Thing> Leads for To<K> {
  const KINDS: &'static [i32] = K::KINDS;
}
impl<K: Thing> Leads for Several<K> {
  const KINDS: &'static [i32] = K::KINDS;
}
impl<T: Leads> Leads for Option<T> {
  const KINDS: &'static [i32] = T::KINDS;
}

/// Values accepted by [`Drawn::with`]. Generated choices use their
/// schema spelling. Link ids are resolved later by the host.
pub trait Said {
  /// Encode a property for the native example reader. An absent `Option`
  /// writes explicit JSON null. Omit the property for an unknown value.
  fn said(self) -> Json;
}

macro_rules! said {
  ($($kind:ty),*) => { $(impl Said for $kind { fn said(self) -> Json { json!(self) } })* };
}
said!(i64, f64, bool, String, Json);

impl<T: Said> Said for Option<T> {
  fn said(self) -> Json {
    self.map_or(Json::Null, Said::said)
  }
}

/// One target id in an example, copied from `&str`. The type parameter
/// checks the expected target kind without looking the id up.
#[derive(Debug, Clone)]
pub struct To<K>(String, PhantomData<K>);

impl<K> From<&str> for To<K> {
  fn from(id: &str) -> Self {
    Self(id.to_owned(), PhantomData)
  }
}

impl<K> From<&str> for Several<K> {
  fn from(id: &str) -> Self {
    [id].into()
  }
}

impl<K> Said for To<K> {
  fn said(self) -> Json {
    self.0.into()
  }
}

/// A list of target ids. A single `&str` becomes a one-element list.
/// Arrays keep their order and repeats. An empty array supplies a known
/// empty list. Omit the field for an unknown list.
#[derive(Debug, Clone)]
pub struct Several<K>(Vec<String>, PhantomData<K>);

impl<K, const N: usize> From<[&str; N]> for Several<K> {
  fn from(ids: [&str; N]) -> Self {
    Self(ids.map(str::to_owned).to_vec(), PhantomData)
  }
}

impl<K> Said for Several<K> {
  fn said(self) -> Json {
    self.0.into()
  }
}

/// A row in a native example. Supply the schema kind at construction.
/// Missing fields stay unknown. Use [`Self::with`] to set an explicit null.
#[derive(Debug, Clone)]
pub struct Drawn(Json, Option<&'static str>);

impl Drawn {
  /// Use `(east, north)` offsets in metres from a common origin.
  /// An empty slice omits the drawing. A polygon closes automatically.
  /// A line with optional heights starts with null at each vertex.
  ///
  /// # Panics
  /// More than one position for a point.
  pub fn new<K: Thing>(id: &str, at: &[(f64, f64)]) -> Self {
    let mut values = json!({});
    if let Some((name, shape)) = K::DRAWING.filter(|_| !at.is_empty()) {
      values[name] = match shape {
        "point" => {
          assert_eq!(at.len(), 1);
          json!(at[0])
        }
        "polygon" => json!({"shell":at}),
        "line_maybe_z" => at.iter().map(|(x, y)| json!([x, y, null])).collect(),
        _ => json!(at),
      };
    }
    Self(
      json!({"kind": K::TABLE, "id": id, "values": values}),
      K::DRAWING.map(|d| d.0),
    )
  }
  /// Insert or replace one field. Omit the call to test a missing value.
  /// For an optional field pass `None` to test an explicit null.
  pub fn with<T: Said>(mut self, property: Property<T>, value: impl Into<T>) -> Self {
    self.0["values"][property.name] = value.into().said();
    self
  }
  /// Set one [`Length`] per vertex in drawing order. A measured zero
  /// differs from a missing sample. Repeating this call replaces all heights.
  ///
  /// # Panics
  /// The drawing is absent, is not a line of coordinate arrays or
  /// has a different number of vertices.
  pub fn heights(mut self, all: &[Length]) -> Self {
    let path = self.0["values"][self.1.expect("a line")]
      .as_array_mut()
      .expect("vertices");
    assert_eq!(path.len(), all.len());
    for (point, h) in path.iter_mut().zip(all) {
      point.as_array_mut().unwrap().truncate(2);
      point.as_array_mut().unwrap().push(h.drawn());
    }
    self
  }
}

/// One named case for the host. Start with [`example`] and append
/// expected findings or gaps. A case without either can still skip
/// every comparison.
#[derive(Debug, Clone)]
pub struct Example(Json);

/// A bare example checks for no findings and no gaps. Both a pass and
/// [`crate::nothing`] without emissions satisfy it. To tell them apart,
/// record passes and check the comparison key. Include a failing case
/// to test the limit. Empty input draws no rows.
///
/// ```
/// use loxodrome_rules::{Drawn, example, mm};
/// # use loxodrome_rules::Thing;
/// # #[derive(Clone, Copy)]
/// # struct Gate(i32);
/// # impl Thing for Gate {
/// #     const TABLE: &'static str = "gate";
/// #     const DRAWING: Option<(&'static str, &'static str)> = Some(("geometry", "point"));
/// #     const KINDS: &'static [i32] = &[0];
/// #     fn at(n:i32) -> Self { Self(n) }
/// #     fn number(self) -> i32 { self.0 }
/// # }
/// let gate = Drawn::new::<Gate>("G", &[(2.0, 1.0)]);
/// let narrow = example("One millimetre short", [gate])
///   .fails("G", mm(899.0), (2.0, 1.0))
///   .breaking("min_width_mm");
/// ```
pub fn example(name: &str, things: impl IntoIterator<Item = Drawn>) -> Example {
  let things: Vec<_> = things.into_iter().map(|one| one.0).collect();
  Example(json!({"name": name, "things": things, "expect": []}))
}

impl Example {
  /// An example is judged at several places on the Earth, and turned there.
  /// This one is not turned, for a rule that compares with north.
  #[must_use]
  pub fn north_up(mut self) -> Self {
    self.0["north_up"] = json!(true);
    self
  }

  fn expect(mut self, one: Json) -> Self {
    self.0["expect"].as_array_mut().expect("it is a list").push(one);
    self
  }
  /// Give a value of the rule's type, such as `mm(1199.0)`. The
  /// comparison checks the count in the chosen limit's unit. Only the
  /// pin uses metres east, north, with 2 mm tolerance.
  /// See [the check](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/example.rs).
  /// Give the key after the rule id, e.g. `A/B` for a link or `A@B`
  /// for an emission. [Escape](https://github.com/eddieland/loxodrome-rs/blob/main/docs/results.md) punctuation in ids.
  /// Pass `None` to require no pin when no kind in the key declares geometry.
  pub fn fails<T: Value>(self, on: &str, value: T, at: impl Into<Option<(f64, f64)>>) -> Self {
    self.expect(json!({"on": on, "value": plain(value), "at": at.into(), "shown": {}}))
  }
  /// Allow variation in the last expected reading. The verdict must still
  /// match.
  ///
  /// # Panics
  /// No finding is expected before.
  pub fn within<T: Value>(mut self, tolerance: T) -> Self {
    let last = self.0["expect"].as_array_mut().and_then(|all| all.last_mut());
    last.expect("say first what fails")["tolerance"] = plain(tolerance);
    self
  }

  /// Require this particular limit in the finding.
  /// Pass the TOML name after [`Self::fails`]. Repeating replaces it.
  /// The builder checks only that an expectation exists.
  ///
  /// # Panics
  /// No expectation precedes this call.
  pub fn breaking(mut self, name: &str) -> Self {
    self.0["expect"]
      .as_array_mut()
      .and_then(|all| all.last_mut())
      .expect("say first what fails")["limit"] = json!(name);
    self
  }
  /// Add or replace a named pin on the last expectation. Use metres east
  /// then north.
  ///
  /// # Panics
  /// No expectation precedes this call.
  pub fn showing(mut self, name: &str, at: (f64, f64)) -> Self {
    let last = self.0["expect"].as_array_mut().and_then(|all| all.last_mut());
    last.expect("say first what fails")["shown"][name] = json!(at);
    self
  }
  /// Require a gap with the supplied reason, e.g. `missing_value`.
  /// Use the same subject key as [`Self::fails`].
  pub fn no_verdict(self, on: &str, reason: &str) -> Self {
    self.expect(json!({"on": on, "reason": reason}))
  }
}

#[cfg(all(test, feature = "contract-tests"))]
mod contract_tests;

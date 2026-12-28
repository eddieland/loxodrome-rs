//! What a rule says about itself, as data.

use std::marker::PhantomData;

use serde_json::{Value as Json, json};

use crate::answer::Judge;
use crate::map::Thing;
use crate::quantity::{Length, Value};
use crate::rule::Rule;

/// The form of the data, and the edition of the words in `core.rs`.
const FORMAT: u32 = 3;
const WORDS_OF_CORE: u32 = 3;

/// A rule, to say what it is.
pub struct Native {
  /// Name of its file, without an ending.
  pub name: &'static str,
  said: Box<dyn Fn() -> Json>,
}

impl Native {
  /// `source`: the text of its file. `schema`: the digests that the printed
  /// kinds have, of the schema and of its measurements, and `words` that of
  /// each file with words.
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

/// Stands for what a rule was built from. The program says it and the module
/// has it, so that `lox-schema finish` sees whether they belong together.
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

/// The same for a module of measurements, which `lox-schema measures` works out
/// from the schema.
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

/// Print what the rule says about itself whose name was given to the program.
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

/// A quantity as data, or a whole number.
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
  pub const fn new(name: &'static str, number: i32) -> Self {
    Self {
      number,
      name,
      holds: PhantomData,
    }
  }
}

/// What a link holds.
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

/// What a property can be in an example.
pub trait Said {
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

/// The id of the thing that a link leads to.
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

/// The ids of all things that a link leads to.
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

/// One thing of an example. What it does not say is not known.
#[derive(Debug, Clone)]
pub struct Drawn(Json, Option<&'static str>);

impl Drawn {
  /// A thing with its positions in meters east and north.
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
  /// Say what a property is, such as `.with(Swing::SEATS, 2)`.
  pub fn with<T: Said>(mut self, property: Property<T>, value: impl Into<T>) -> Self {
    self.0["values"][property.name] = value.into().said();
    self
  }
  /// The height at each position.
  pub fn heights(mut self, all: &[Length]) -> Self {
    let path = self.0["values"][self.1.expect("a line")]
      .as_array_mut()
      .expect("vertices");
    assert_eq!(path.len(), all.len());
    for (point, h) in path.iter_mut().zip(all) {
      point.as_array_mut().unwrap().truncate(2);
      point.as_array_mut().unwrap().push(plain(*h));
    }
    self
  }
}

/// A small map and what the rule says about it.
#[derive(Debug, Clone)]
pub struct Example(Json);

/// A small map. Without more, everything on it passes.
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
  /// A finding: on which thing or link ("A/B"), what it measured, and where it
  /// points, in meters.
  pub fn fails<T: Value>(self, on: &str, value: T, at: (f64, f64)) -> Self {
    self.expect(json!({"on": on, "value": plain(value), "at": at, "shown": {}}))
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
  ///
  /// # Panics
  /// No finding is expected before.
  pub fn breaking(mut self, name: &str) -> Self {
    self.0["expect"]
      .as_array_mut()
      .and_then(|all| all.last_mut())
      .expect("say first what fails")["limit"] = json!(name);
    self
  }
  /// Another place that the last finding shows.
  ///
  /// # Panics
  /// No finding is expected before.
  pub fn showing(mut self, name: &str, at: (f64, f64)) -> Self {
    let last = self.0["expect"].as_array_mut().and_then(|all| all.last_mut());
    last.expect("say first what fails")["shown"][name] = json!(at);
    self
  }
  /// No verdict on this thing, and why, such as `missing_value`.
  pub fn no_verdict(self, on: &str, reason: &str) -> Self {
    self.expect(json!({"on": on, "reason": reason}))
  }
}

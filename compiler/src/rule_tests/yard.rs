//! The yard that the cases are judged in, and the few words of the core that
//! they ask. The numbers are made up: what is true on a map is tested in the
//! engine.

use std::sync::LazyLock;

use serde_json::{Value, json};
use wasmtime::{
  Config, Engine, Extern, Func, FuncType, Global, GlobalType, Instance, Module, Mutability, OptLevel, Store, Val,
  ValType,
};

pub(super) const KINDS: &str = r#"from collections.abc import Iterable
from typing import Literal
from loxodrome.rules import Area, GeoLine, GeoLineMaybeZ, GeoLineZ, GeoPoint, GeoPolygon, Length, Line, Links, Place, Point
from loxodrome.rules import Quantity, Schema, Thing, link, measurement, reverse, value

SCHEMA = Schema("yard", version=1)

class Weight(Quantity):
    units = {"g": 1, "kg": 1000}

class Pit(Area):
    geometry: GeoPolygon = value()
    depth: Length | None = value()

class Frame(Line):
    geometry: GeoLine = value()
    posts: Links[Post] = link(at_least=1)

class Slide(Frame):
    height: Length = value()

class Rope(Line):
    geometry: GeoLineZ = value()

class Cable(Line):
    geometry: GeoLineMaybeZ = value()

class Walk(Line):
    geometry: GeoLine = value()
    pace: int = value()
    width: Length = value()
    beside: Links[Walk] = link()

class Post(Point):
    geometry: GeoPoint = value()
    number: int = value()
    load: Weight = value()
    spare: Weight | None = value()
    lost: Length = value()
    share: float = value()
    is_wet: bool = value()
    words: str = value()
    made_of: Literal["wood", "steel"] = value()
    walks: Links[Walk] = link()
    walk: Walk = link()
    pit: Pit | None = link()
    pool: Pit = link()
    frame: Frame = link()
    rope: Rope = link()
    cable: Cable = link()
    carries: Links[Frame] = reverse(lambda: Frame.posts)

@measurement
def sag(walk: Walk, times: int) -> Length | None:
    raise NotImplementedError

@measurement
def heaviest(weights: Iterable[Weight]) -> Weight:
    raise NotImplementedError

@measurement
def spot(walk: Walk) -> Place:
    raise NotImplementedError
"#;

pub(super) fn editions() -> Value {
  json!({"sag": "1", "heaviest": "1", "spot": "1"})
}

/// Kinds in the data, by their number.
const TABLES: [&str; 7] = ["pit", "frame", "slide", "rope", "cable", "walk", "post"];
const POST: i32 = 0;
/// Number, kind and id of each thing. The ids are in another order than the
/// numbers.
const THINGS: [(i32, &str, &str); 10] = [
  (POST, "post", "m"),
  (1, "walk", "f"),
  (2, "walk", "b"),
  (3, "walk", "d"),
  (4, "walk", "a"),
  (5, "walk", "z"),
  (6, "slide", "s"),
  (7, "pit", "p"),
  (8, "rope", "r"),
  (9, "cable", "c"),
];

/// Links in the order in which they are written.
fn links(thing: i32, name: &str) -> &'static [i32] {
  match (thing, name) {
    (POST, "walks") => &[1, 3, 2, 5],
    (POST, "walk") => &[1],
    (POST, "carries") => &[6],
    // This is no frame.
    (POST, "frame") => &[7],
    (POST, "pool") => &[7],
    (POST, "rope") => &[8],
    (POST, "cable") => &[9],
    (1, "beside") => &[3, 2],
    (2, "beside") => &[1],
    (3, "beside") => &[4, 1],
    _ => &[],
  }
}

fn number(thing: i32, name: &str, case: usize) -> f64 {
  match (thing, name) {
    (POST, "number") => case as f64,
    (POST, "load") => 1500.0,
    (POST, "share") => 0.25,
    (POST, "is_wet") => 1.0,
    // `None`, and not known.
    (POST, "spare") => f64::INFINITY,
    (1 | 3, "pace") => 70.0,
    (2, "pace") => 50.0,
    (5, "pace") => 90.0,
    (1, "width") => 2e6,
    (2, "width") => 1e6,
    (3, "width") => 1.5e6,
    _ => f64::NAN,
  }
}

/// What the core remembers during a call.
#[derive(Default)]
struct Core {
  case: usize,
  /// Kind and name of each property that the module asks by number.
  properties: Vec<String>,
  texts: Vec<String>,
  lists: Vec<Vec<f64>>,
  /// The places of a line that the rule makes.
  line: Vec<i32>,
  /// Number and value of each additional limit that was compared.
  also: Vec<(i32, f64)>,
  /// Each question about a drawing or an additional answer, such as
  /// `area_holds(7, 1000)`.
  asked: Vec<String>,
}

impl Core {
  fn answer(&mut self, word: &str, given: &[f64]) -> f64 {
    let int = |at: usize| given[at] as i32;
    let property = |at: usize| self.properties[given[at] as usize].as_str();
    let text = |at: usize| match int(at) {
      -5 => "slow down",
      other => self.texts[other as usize - 100].as_str(),
    };
    let known = |yes: bool| f64::from(u8::from(yes));
    let opaque = [
      "along",
      "area",
      "drawing",
      "emit",
      "geometry",
      "knows",
      "line_n",
      "name",
      "natural",
      "reading",
      "rule_bound",
      "search_bound",
      "vertex",
    ];
    if opaque.iter().any(|one| word.starts_with(one)) && !["along_budget", "along_steps"].contains(&word) {
      let given: Vec<_> = given.iter().map(f64::to_string).collect();
      self.asked.push(format!("{word}({})", given.join(", ")));
    }
    match word {
      "why" => -1.0,
      "kind" => {
        let thing = THINGS.iter().find(|one| one.0 == int(0));
        thing.map_or(-1.0, |one| {
          TABLES.iter().position(|table| *table == one.1).unwrap() as f64
        })
      }
      "precedes" => known(THINGS[int(0) as usize].2 < THINGS[int(1) as usize].2),
      "number_of" => number(int(0), property(1), self.case),
      "text_of" if property(1) == "made_of" => {
        let wood = self.texts.iter().position(|one| one == "wood");
        wood.map_or(-6.0, |at| 100.0 + at as f64)
      }
      "text_of" => -5.0,
      "text_contains" => known(text(0).contains(text(1))),
      "text_starts_with" => known(text(0).starts_with(text(1))),
      "text_ends_with" => known(text(0).ends_with(text(1))),
      "link_count" => links(int(0), property(1)).len() as f64,
      "link_at" => f64::from(links(int(0), property(1))[int(2) as usize]),
      "links_to" => known(links(int(0), property(1)).contains(&int(2))),
      "incoming" => -1.0,
      "written" => known(int(1) >= 0),
      // Places are the numbers from 1000 on: one each metre on one line.
      "place_on" => 1000.0 + given[0] * 10.0 + if int(1) == 0 { 0.0 } else { 3.0 },
      "position_count" => 2.0,
      "place_distance" | "thing_distance" | "distance_to_thing" => (given[0] - given[1]).abs() * 1e6,
      "line_length" => 3e6 * given[0],
      "area_size" => 12.5,
      "place_thing" => f64::from((int(0) - 1000) / 10),
      "line_new" => {
        self.line.clear();
        2000.0
      }
      "line_extend" => {
        self.line.extend(int(1)..=int(2));
        1.0
      }
      "line_has_extent" => known(self.line.iter().any(|one| *one != self.line[0])),
      "list_new" => {
        self.lists.push(Vec::new());
        self.lists.len() as f64 - 1.0
      }
      "list_add" => {
        self.lists[given[0] as usize].push(given[1]);
        1.0
      }
      "list_count" => self.lists[given[0] as usize].len() as f64,
      "list_at" => {
        let found = self.lists[given[0] as usize].get(given[1] as usize);
        found.copied().unwrap_or(f64::NAN)
      }
      // The walks within reach, and none farther than 100 m. The kinds are the
      // second list.
      "near_thing" | "near_place" | "near_pair" | "near_thing_if_covered" | "near_place_if_covered" => {
        let kinds = &self.lists[given[1] as usize];
        let far = given[2];
        if far > 100e6 {
          return -2.0;
        }
        let near = THINGS.iter().filter(|one| {
          let table = TABLES.iter().position(|table| *table == one.1).unwrap() as f64;
          kinds.contains(&table) && one.0 != int(0) && f64::from(one.0) * 1e6 <= far
        });
        let near = near.map(|one| f64::from(one.0)).collect();
        self.lists.push(near);
        self.lists.len() as f64 - 1.0
      }
      "rule_also" => {
        self.also.push((int(0), given[1]));
        1.0
      }
      "rule_input" => 7.0,
      "emit" | "emit_begin" | "emit_gap" | "emit_show" | "name" | "rule_bound" | "search_bound" => 0.0,
      // The walk has no drawing, and nobody knows of the cable.
      "drawing_state" if int(0) == 9 => -1.0,
      "drawing_state" => known(int(0) != 1),
      "geometry_of" => 3000.0,
      "geometry_vertex" => 4000.0,
      "geometry_holds" | "area_holds" | "knows_height" => 1.0,
      "geometry_length" | "geometry_size" | "along_stat" => 2.5,
      // The first case knows no heights.
      "vertex_height" | "geometry_height" if self.case == 0 => f64::NAN,
      "vertex_height" | "geometry_height" => 1500.0,
      "line_nearest" => 1005.0,
      "natural_log" => given[0].ln(),
      "along_open" => 5000.0,
      "along_change" if given[1] <= 0. => -1.,
      "along_change" | "along_slice" => 5001.0,
      "along_read" => 6000.0,
      "along_budget" | "along_steps" => 0.0,
      "reading_length" => 1500.0,
      "reading_place" => 1005.0,
      // The measurements of the schema.
      "sag" if int(0) == 2 => f64::INFINITY,
      "sag" => 1e4 * given[1],
      "heaviest" => self.lists[given[0] as usize].iter().copied().fold(0.0, f64::max),
      // A measurement that breaks the contract: a place is not below zero.
      "spot" if int(0) == 2 => -7.0,
      "spot" => 1005.0,
      _ => panic!("the yard has no word {word}"),
    }
  }
}

pub(super) struct Yard {
  store: Store<Core>,
  judged: Instance,
}

/// What a module says in one of its sections, such as `rule`.
pub(super) fn section(module: &[u8], name: &str) -> Option<Value> {
  let mut all = wasmparser::Parser::new(0).parse_all(module);
  all.find_map(|part| match part {
    Ok(wasmparser::Payload::CustomSection(one)) if one.name() == name => serde_json::from_slice(one.data()).ok(),
    _ => None,
  })
}

fn texts(all: &Value) -> Vec<String> {
  let all = all.as_array().into_iter().flatten();
  all.map(|one| one.as_str().unwrap().to_owned()).collect()
}

impl Yard {
  pub(super) fn open(bytes: &[u8]) -> Self {
    static ENGINE: LazyLock<Engine> = LazyLock::new(|| {
      let mut config = Config::new();
      config.cranelift_opt_level(OptLevel::None);
      Engine::new(&config).unwrap()
    });
    let needs = section(bytes, "rule").expect("a module says what it needs");
    let module = Module::new(&ENGINE, bytes).expect("the bytes are sound");
    let properties = needs["properties"].as_array().into_iter().flatten();
    let core = Core {
      properties: properties.map(|one| one[1].as_str().unwrap().to_owned()).collect(),
      texts: texts(&needs["texts"]),
      ..Core::default()
    };
    let kinds = texts(&needs["kinds"]);
    let mut store = Store::new(&ENGINE, core);
    let mut given: Vec<Extern> = Vec::new();
    for one in module.imports() {
      let name = one.name().to_owned();
      let at = || name.parse::<i32>().unwrap();
      let mut global = |kind, value| {
        let kind = GlobalType::new(kind, Mutability::Const);
        Extern::Global(Global::new(&mut store, kind, value).unwrap())
      };
      given.push(match one.module() {
        "property" => global(ValType::I32, Val::I32(at())),
        // Texts begin at 100.
        "text" => global(ValType::I32, Val::I32(100 + at())),
        "kind" => {
          let own = kinds[at() as usize].as_str();
          let is = |table: &str| table == own || (own, table) == ("frame", "slide");
          let bits = TABLES.iter().enumerate().filter(|one| is(one.1)).map(|one| 1 << one.0);
          global(ValType::I64, Val::I64(bits.sum()))
        }
        _ => Extern::Func(word(&mut store, &name, one.ty().unwrap_func().clone())),
      });
    }
    let judged = Instance::new(&mut store, &module, &given).unwrap();
    Self { store, judged }
  }

  /// The additional limits that were compared so far, with their values.
  pub(super) fn also(&self) -> &[(i32, f64)] {
    &self.store.data().also
  }

  /// The questions so far, without those about lists and links.
  pub(super) fn asked(&self) -> String {
    self.store.data().asked.join(" ")
  }

  /// What `judge` gives for the post if this is its number, and the memory of
  /// the module after it.
  pub(super) fn answer(&mut self, case: usize) -> (i32, Vec<u8>) {
    self.store.data_mut().case = case;
    let judge = self.judged.get_typed_func::<(i32, i32), i32>(&mut self.store, "judge");
    let state = judge.unwrap().call(&mut self.store, (POST, -1)).expect("no rule traps");
    let memory = self.judged.get_memory(&mut self.store, "memory").unwrap();
    (state, memory.data(&self.store).to_vec())
  }

  /// What the module answers for the post if this is its number.
  pub(super) fn judge(&mut self, case: usize) -> String {
    let (state, memory) = self.answer(case);
    match state {
      0 => i64::from_le_bytes(memory[16..24].try_into().unwrap()).to_string(),
      1 => "nothing".to_owned(),
      2 => {
        let reason = i32::from_le_bytes(memory[32..36].try_into().unwrap());
        // Two in between belong to the engine.
        let reason = if reason >= 8 { reason - 2 } else { reason };
        format!("gap: {}", crate::words::REASONS[reason as usize])
      }
      fault => format!("stops: {}", FAULTS[(-fault >> 24) as usize - 1]),
    }
  }
}

fn word(store: &mut Store<Core>, name: &str, kind: FuncType) -> Func {
  let gives = kind.result(0).unwrap();
  let name = name.to_owned();
  Func::new(store, kind, move |mut caller, given, answer| {
    let given: Vec<f64> = given
      .iter()
      .map(|one| match one {
        Val::I32(one) => f64::from(*one),
        one => one.unwrap_f64(),
      })
      .collect();
    let said = caller.data_mut().answer(&name, &given);
    answer[0] = if gives.is_f64() {
      Val::from(said)
    } else {
      Val::I32(said as i32)
    };
    Ok(())
  })
}

/// In the order of their numbers, as in `contract.md`.
const FAULTS: [&str; 16] = [
  "index",
  "zero",
  "steps",
  "memory",
  "empty",
  "root",
  "whole",
  "unequal",
  "missing",
  "count",
  "no number",
  "measured",
  "reach",
  "short line",
  "quantity",
  "window",
];

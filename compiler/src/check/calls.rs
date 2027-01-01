//! Calls: functions and words of the files, functions of Python, and what can
//! be measured on anything.

use loxodrome_digest::units::{not_held, written};
use wasm_encoder::{BlockType, Instruction as W, ValType};

use super::{Body, Done, Fault, code, float, get, gets, set, tee};
use crate::ast::{Expr, Kind, Span};
use crate::code::{ABOUT_THING, COUNT, Helper, Op, Own, at as offset};
use crate::declare::whole;
use crate::helpers::ORDERING;
use crate::types::{AREA, LINE, POINT, Type, View};
use crate::units::{ANGLE, AREA_SIZE, OF_NEW, SLOPE, SPEED};
use crate::words::{FROM, MEASURE};
use crate::world::Item;
use crate::{Problem, hint};

type Named<'e> = &'e [(String, Expr)];

/// Bytes of what was measured: whether it is something, the value, the place,
/// and the list of the places that it shows.
const MEASURED: i32 = 32;
const DIRECTION: u64 = 20;
// ±1 carry a reason and a thing. For a search both come from the engine.
const SEARCH_BOUND: i32 = 2;
const REASON: u64 = 24;
const SUBJECT: u64 = 28;
const IS: u64 = 0;
const AT: u64 = 4;
const VALUE: u64 = 8;
const SHOWN: u64 = 16;

/// Library methods with the receiver that declares each one. Keep this
/// information at resolution time, before lowering adds calls of its own.
fn words_of(kind: &Type) -> Vec<(&'static str, &'static str)> {
  let mut all = Vec::new();
  let mut add = |owner: &'static str, words: &[&'static str]| {
    all.extend(words.iter().map(|&word| (owner, word)));
  };
  match kind {
    Type::Thing(kinds) => {
      add(
        "Thing",
        &["name_in_finding", "knows", "links_to", "precedes", "written"],
      );
      for (base, words) in [
        (POINT, &["place"][..]),
        (LINE, &["start", "end", "places", "length", "nearest"][..]),
        (AREA, &["places", "holds", "square_meters"][..]),
      ] {
        if kinds.is(base) {
          add(crate::types::BASES[base], words);
          add("Ground", &["distance_to"]);
        }
      }
    }
    Type::Quantity(one) => {
      add("Quantity", &["count", "rounded", "part_of"]);
      if one.number == SLOPE {
        add("Slope", &["over"]);
      }
    }
    Type::Height => add("Height", &["above_datum"]),
    Type::Bearing => add("Bearing", &["count", "turn_to"]),
    Type::Profile => add(
      "Profile",
      &[
        "first",
        "up_to",
        "trim",
        "between",
        "min",
        "max",
        "at",
        "mean",
        "max_rate",
        "share_below",
        "rate_at",
        "length",
        "readings",
      ],
    ),
    Type::Place | Type::Ground => add("Ground", &["distance_to"]),
    Type::Geometry("GeoPoint") => add("GeoPoint", &["place"]),
    Type::Geometry(line @ ("GeoLine" | "GeoLineZ" | "GeoLineMaybeZ")) => {
      add("GeoLine", &["start", "end", "length"]);
      if *line != "GeoLine" {
        add("GeoLineZ", &["height_at", "knows_height"]);
      }
    }
    Type::Geometry("GeoPolygon") => add("GeoPolygon", &["holds", "square_meters"]),
    Type::Surveyed | Type::MaybeSurveyed => {
      add("Ground", &["distance_to"]);
      add(
        if *kind == Type::Surveyed {
          "Surveyed"
        } else {
          "MaybeSurveyed"
        },
        &["height_um"],
      );
    }
    Type::Measured => add("Measured", &["at", "show", "lower_bound", "upper_bound", "so_far"]),
    Type::List(_) => add("list", &["append", "sort"]),
    _ => {}
  }
  all
}

impl Body<'_, '_> {
  pub(super) fn call(
    &mut self,
    name: &str,
    values: &[Expr],
    named: Named<'_>,
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    if self.hides(name) {
      return Err(Problem::new(at, format!("`{name}` is a value here, not a function")));
    }
    match self.item(name).cloned() {
      Some(Item::Function(number)) => return self.own(number, false, (values, named), at, out),
      Some(Item::Quantity(number)) => return self.quantity(number, values, named, at, out),
      Some(Item::Strange(problem)) => return Err(problem),
      Some(Item::Known("NoVerdict")) => return Err(Problem::new(at, "write `raise` before it")),
      Some(Item::Known("in_order")) => return self.in_order(values, named, at, out),
      Some(Item::Known("reachable")) => return self.reachable(values, named, at, out),
      Some(Item::Known(word @ "is_drawn")) => {
        let ([thing], []) = (values, named) else {
          return Err(Problem::new(at, "write is_drawn(thing)"));
        };
        if !matches!(self.value(thing, out)?, Type::Thing(_)) {
          return Err(Problem::new(at, "is_drawn takes a thing"));
        }
        self.shared.used.calls.insert(word.to_owned());
        self.shared.used.asks_known = true;
        out.push(Op::W(W::I32Const(-1)));
        Self::word("drawing_state", out);
        out.extend([Op::W(W::I32Const(1)), Op::W(W::I32Eq)]);
        return Ok(Type::Bool);
      }
      Some(Item::Known(" gap")) => {
        self.raise(&values[0], out)?;
        return Ok(Type::Measured);
      }
      Some(Item::Known(" decision")) => {
        let Kind::Int(status) = values[0].kind else {
          unreachable!()
        };
        let reason = match values.get(1).map(|v| &v.kind) {
          Some(Kind::Text(text)) => {
            let Op::Text(index) = self.text(text) else {
              unreachable!()
            };
            index as i32
          }
          _ => -1,
        };
        let address = self.new_measured(1, at, out);
        for (to, n) in [(crate::code::STATUS, status as i32), (VALUE, reason)] {
          out.extend([get(address), Op::W(W::I32Const(n)), Op::W(W::I32Store(offset(to, 2)))]);
        }
        out.push(get(address));
        return Ok(Type::Measured);
      }
      Some(Item::Known(" point")) => {
        let kind = self.value(&values[0], out)?;
        return match &kind {
          Type::Thing(kinds) if kinds.is(POINT) => self.ask(&kind, "place", at, out),
          Type::Thing(kinds) if kinds.is(LINE) => self.ask(&kind, "start", at, out),
          _ if kind.fits(&Type::Ground) => Ok(kind),
          _ => Err(Problem::new(at, "give a place or a point")),
        };
      }
      Some(Item::Known(word @ ("distance" | "height_at" | "knows_height"))) => {
        let ([first, second], []) = (values, named) else {
          return Err(Problem::new(at, format!("give {word} two arguments")));
        };
        let rest = std::slice::from_ref(second);
        if word == "distance" {
          return self.method(first, "distance_to", rest, named, at, out);
        }
        let owner = Expr {
          at: first.at,
          kind: Kind::Attribute(Box::new(first.clone()), "geometry".into()),
        };
        let kind = self.method(&owner, word, rest, named, at, out)?;
        return Ok(if word == "height_at" { Type::Height } else { kind });
      }
      Some(Item::Known("Height")) => {
        let ([level], []) = (values, named) else {
          return Err(Problem::new(at, "Write Height(m(250)) for a level above the datum."));
        };
        self.fitting(level, &Type::length(), "Height takes", out)?;
        return Ok(Type::Height);
      }
      Some(Item::Known("emit")) => {
        let ([other, measured, rest @ ..], []) = (values, named) else {
          return Err(Problem::new(at, "write emit(other, Measured(value).at(place))"));
        };
        let pair = name == " emit";
        if !pair && self.shared.limit != Type::Nothing && self.shared.world.item(0, " emit").is_some() {
          return Err(Problem::new(
            at,
            "pairs sends each answer. Return a check instead of calling emit",
          ));
        }
        return self.emit(other, measured, rest, at, pair, out);
      }
      Some(Item::Known(word @ ("setting" | "also"))) => {
        let Some(Expr {
          kind: Kind::Text(key), ..
        }) = values.first()
        else {
          return Err(Problem::new(at, format!("write the name in {word} in quotes")));
        };
        let Some((slot, number)) = self.shared.numbers.iter().enumerate().find(|(_, n)| n.name == *key) else {
          let advice = match (word, values, named) {
            ("also", [_, value], []) => self.also_hint(key, value),
            ("also", ..) => "Write `also(name, measurement)`".into(),
            _ => "Declare it in numbers".into(),
          };
          return Err(Problem::new(at, format!("no number named {key}. {advice}")));
        };
        if !named.is_empty() || number.input != (word == "setting") {
          return Err(Problem::new(at, format!("wrong use of {key} in {word}")));
        }
        let kind = number.kind.clone();
        out.push(Op::W(W::I32Const(slot as i32)));
        if number.input {
          let requested = match values {
            [_] => Type::Int,
            [
              _,
              Expr {
                kind: Kind::Name(of), ..
              },
            ] => match self.item(of) {
              Some(Item::Quantity(q)) => self.shared.world.quantity_type(*q),
              _ => Type::Nothing,
            },
            _ => Type::Nothing,
          };
          if kind != requested {
            return Err(Problem::new(at, format!("{key} needs {}", kind.shown())));
          }
          Self::word("rule_input", out);
          if kind == Type::Int {
            out.push(Op::W(W::I64TruncSatF64S));
          }
          return Ok(kind);
        }
        let [_, value] = values else {
          return Err(Problem::new(at, format!("also needs a measurement for {key}")));
        };
        let got = self.value(value, out)?;
        if got != kind {
          if let Some(repair) = crate::units::repair(&got, &kind) {
            return Err(Problem::new(value.at, repair));
          }
          return Err(Problem::new(at, format!("{key} needs {}", kind.shown())));
        }
        if kind == Type::Int {
          out.push(Op::W(W::F64ConvertI64S));
        }
        Self::word("rule_also", out);
        out.push(Op::W(W::Drop));
        return Ok(Type::Nothing);
      }
      Some(Item::Known("Measured")) => {
        let ([value], []) = (values, named) else {
          return Err(Problem::new(at, "`Measured` takes one value"));
        };
        return self.measured(value, out);
      }
      Some(Item::Unit(q, symbol, new)) => {
        if new {
          self.shared.new_units();
        }
        let ([value], []) = (values, named) else {
          return Err(Problem::new(at, format!("`{name}` takes one number")));
        };
        return self.in_unit((q, symbol, new), value, at, None, out);
      }
      Some(Item::Known("bearing" | "Bearing")) => {
        self.shared.new_units();
        let ([value], []) = (values, named) else {
          return Err(Problem::new(at, "write bearing(350) or bearing(deg(350))"));
        };
        let kind = self.value(value, out)?;
        if kind.is_number() {
          self.quantity_number(&kind, value.at, out);
          self.bearing(1e9, at, out);
        } else {
          self.convert(
            &kind,
            &self.shared.world.quantity_type(ANGLE),
            "bearing takes",
            value.at,
            out,
          )?;
          self.bearing(1e6, at, out);
        }
        self.shared.used.calls.insert("bearing".to_owned());
        return Ok(Type::Bearing);
      }
      Some(Item::Known("area")) => {
        self.shared.new_units();
        let ([polygon], []) = (values, named) else {
          return Err(Problem::new(at, "write area(pit) for the plan area of a polygon"));
        };
        self.method(polygon, "square_meters", &[], named, at, out)?;
        out.extend([float(100.), Op::W(W::F64Mul)]);
        self.exact(at, out);
        return Ok(self.shared.world.quantity_type(AREA_SIZE));
      }
      Some(Item::Known("slope")) => {
        self.shared.new_units();
        let ([fall, run], []) = (values, named) else {
          return Err(Problem::new(at, "write `slope(fall, run)` with two lengths"));
        };
        self.fitting(fall, &Type::length(), "the fall is", out)?;
        out.extend([float(1000.), Op::W(W::F64Mul)]);
        self.fitting(run, &Type::length(), "the run is", out)?;
        self.nonzero(at, out);
        out.push(Op::W(W::F64Div));
        self.exact(at, out);
        self.shared.used.calls.insert("slope".to_owned());
        return Ok(self.shared.world.quantity_type(SLOPE));
      }
      Some(Item::Known(math @ ("sqrt" | "ceil" | "floor"))) => return self.simple(math, values, named, at, out),
      Some(Item::Known(math @ ("square_root" | "logarithm"))) => {
        let ([value, thing], []) = (values, named) else {
          return Err(Problem::new(at, format!("write `{math}(value, thing)`")));
        };
        self.shared.used.calls.insert(math.to_owned());
        return self.checked_math(math, value, thing, at, out);
      }
      Some(Item::Known(word)) if word.starts_with('$') => return self.of_script(word, values, at, out),
      Some(Item::Known(word @ "line_through")) => {
        let ([places], []) = (values, named) else {
          return Err(Problem::new(at, "write line_through(places)"));
        };
        self.shared.used.calls.insert(word.to_owned());
        return self.line_through(places, at, out);
      }
      Some(Item::Known(word @ ("paired_gap" | "nearest_gap" | "height_above" | "heights"))) => {
        self.shared.used.calls.insert(word.to_owned());
        return self.profile(word, values, named, at, out);
      }
      Some(Item::Known("incoming")) => {
        let ([thing, link], []) = (values, named) else {
          return Err(Problem::new(at, "write `incoming(post, Post.carries)`"));
        };
        return self.incoming(thing, link, out);
      }
      Some(Item::Known(word @ ("near" | "near_drawn" | "near_if_covered"))) => {
        return self.near(word, values, named, at, out);
      }
      Some(Item::Kind(_)) => return Err(Problem::new(at, "a rule makes no things: the map has them")),
      Some(_) => return Err(Problem::new(at, format!("`{name}` has no use in what is judged"))),
      None => {}
    }
    match (name, values, named) {
      ("any" | "all", [list], []) => return self.fold(name, list, None, out),
      ("sum", [list], []) => return self.fold(name, list, None, out),
      ("sum", [list, start], []) => return self.fold(name, list, Some(start), out),
      ("sum", [list], [(word, start)]) if word == "start" => return self.fold(name, list, Some(start), out),
      ("min" | "max", [list], []) => return self.fold(name, list, None, out),
      ("min" | "max", [list], [(word, other)]) if word == "default" => {
        return self.fold(name, list, Some(other), out);
      }
      ("min" | "max", [list], [(word, key)]) if word == "key" => return self.best_by(name, list, key, out),
      ("min" | "max", [_, _, ..], []) => return self.extreme(name, values, out),
      ("list", [list], []) => {
        let (made, of) = self.collect(list, out)?;
        out.push(get(made));
        return Ok(Type::List(Box::new(of)));
      }
      ("sorted", [list], []) => {
        let (made, of) = self.collect(list, out)?;
        self.sort(made, &of, list.at, out)?;
        out.push(get(made));
        return Ok(Type::List(Box::new(of)));
      }
      ("range" | "enumerate" | "zip" | "reversed", ..) => {
        return Err(Problem::new(
          at,
          format!("a compiled rule has `{name}` only after `in`, or as `list({name}(…))`"),
        ));
      }
      ("print" | "str", ..) => {
        return Err(Problem::new(
          at,
          format!("a compiled rule has no `{name}`. Run the file as plain Python to look at values"),
        ));
      }
      ("tuple", ..) => return Err(Problem::new(at, "a compiled rule needs a list here: `list(…)`")),
      _ => {}
    }
    if !super::BUILT_IN.contains(&name) {
      if name == "dict" {
        return Err(Problem::new(at, super::tables::COPY));
      }
      let near: Vec<&str> = self.shared.world.names_in(self.file).chain(super::BUILT_IN).collect();
      let text = format!("a compiled rule knows no function `{name}`{}", hint(name, near));
      return Err(Problem::new(at, text));
    }
    self.simple(name, values, named, at, out)
  }

  /// Only on a failed lookup. The spelling alone must identify one name
  /// before we check the reading and discard its code.
  fn also_hint(&mut self, key: &str, value: &Expr) -> String {
    let check = "Check the additional limits in `numbers`";
    let letters = key.chars().count();
    if !(4..=crate::LONGEST_WORD).contains(&letters) {
      return check.into();
    }
    let mut near = self
      .shared
      .numbers
      .iter()
      .filter(|n| n.name.chars().count().abs_diff(letters) <= 1 && crate::distance(key, &n.name) == 1);
    let number = match (near.next(), near.next()) {
      (Some(n), None) if !n.input => n,
      _ => return check.into(),
    };
    let Ok(kind) = self.value(value, &mut Vec::new()) else {
      return "Cannot determine the type of the second argument to `also`".into();
    };
    if !matches!(kind, Type::Int | Type::Quantity(_)) {
      return "`also` needs a quantity or a whole count".into();
    }
    if number.kind != kind {
      return check.into();
    }
    format!("Did you mean `{}`?", number.name)
  }

  /// A function of Python that takes one value.
  fn simple(&mut self, name: &str, values: &[Expr], named: Named<'_>, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    if let Some((word, value)) = named.first() {
      let more = if ["min", "max", "sorted"].contains(&name) {
        " in a compiled rule. Write a loop"
      } else {
        ""
      };
      return Err(Problem::new(value.at, format!("`{name}` has no `{word}=`{more}")));
    }
    let [value] = values else {
      return Err(Problem::new(at, format!("`{name}` takes one value in a compiled rule")));
    };
    if name == "bool" {
      self.truth(value, false, out)?;
      return Ok(Type::Bool);
    }
    let kind = self.value(value, out)?;
    self.built_in(name, &kind, value.at, at, out)
  }

  /// Call a function of the file. Values are worked out in the order in which
  /// they are written.
  ///
  /// `receiver`: the thing before the dot lies on the stack already.
  fn own(
    &mut self,
    number: usize,
    receiver: bool,
    (values, named): (&[Expr], Named<'_>),
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    let word = &self.shared.world.functions[number];
    let function = &word.function;
    let name = &function.name;
    if let Some(above) = &function.decorator {
      let from = match &above.kind {
        Kind::Name(name) if name == "measurement" => Some(MEASURE),
        Kind::Name(name) if name == "engine_word" => Some(FROM),
        _ => None,
      };
      if let Some(from) = from {
        return self.measure((from, number), values, named, at, out);
      }
      return Err(Problem::new(at, format!("only the engine calls `{name}`")));
    }
    let super::Signature { takes, gives } = self.shared.signature(number)?;
    let before = usize::from(receiver);
    if receiver && !function.parameters.first().is_some_and(|one| one.name == "self") {
      return Err(Problem::new(function.at, "a word of a kind takes `self` first"));
    }
    let most = function.parameters.iter().filter(|one| !one.only_named).count();
    if values.len() + before > most {
      let text = format!("`{name}` takes {} values, and here are {}", most - before, values.len());
      return Err(Problem::new(at, text));
    }
    let mut given: Vec<Option<Vec<u32>>> = vec![None; takes.len()];
    let simple = named.is_empty();
    if receiver {
      given[0] = Some(if simple { Vec::new() } else { self.keep(&takes[0], out) });
    }
    let place = |word: &String| function.parameters.iter().position(|parameter| parameter.name == *word);
    let mut all: Vec<(usize, &Expr)> = values
      .iter()
      .enumerate()
      .map(|(at, value)| (at + before, value))
      .collect();
    for (word, value) in named {
      let Some(place) = place(word) else {
        let near = hint(
          word,
          function.parameters.iter().map(|parameter| parameter.name.as_str()),
        );
        return Err(Problem::new(value.at, format!("`{name}` has no `{word}`{near}")));
      };
      if all.iter().any(|known| known.0 == place) || (receiver && place == 0) {
        return Err(Problem::new(value.at, format!("`{word}` is there twice")));
      }
      all.push((place, value));
    }
    for (place, value) in all {
      let what = format!("`{}` is", function.parameters[place].name);
      self.fitting(value, &takes[place], &what, out)?;
      given[place] = Some(if simple {
        Vec::new()
      } else {
        self.keep(&takes[place], out)
      });
    }
    for (place, parameter) in function.parameters.iter().enumerate() {
      if let Some(slots) = &given[place] {
        gets(slots, out);
        continue;
      }
      let Some(default) = &parameter.default else {
        return Err(Problem::new(at, format!("`{name}` needs `{}`", parameter.name)));
      };
      // A default sees the names of its file, not those of this function.
      // Python works it out where the function begins, with what stands above.
      let names = (std::mem::take(&mut self.names), std::mem::take(&mut self.own));
      let before = (self.file, self.above, self.default);
      (self.file, self.above, self.default) = (word.file, function.at.line, true);
      let done = self.fitting(default, &takes[place], &format!("`{}` is", parameter.name), out);
      ((self.names, self.own), (self.file, self.above, self.default)) = (names, before);
      done?;
    }
    // Helpers in the generated schema share imports with hand-written
    // calls. Record the resolved function separately for the catalogue.
    if self.shared.world.generated == Some(word.file) && word.owner.is_none() {
      self.shared.used.calls.insert(format!("kinds.{name}"));
    }
    self.shared.calls.entry(self.number).or_default().insert(number);
    out.push(Op::Function(number));
    self.pass_on(out);
    Ok(gives)
  }

  fn built_in(&mut self, name: &str, kind: &Type, value_at: Span, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let wrong = |what: &str| {
      let text = format!("`{name}` takes {what}, and this is {}", kind.shown());
      Err(Problem::new(value_at, text))
    };
    Ok(match (name, kind) {
      ("len", Type::List(_) | Type::Links(_) | Type::Table(_)) => {
        out.extend([Op::W(W::I32Load(offset(COUNT, 2))), Op::W(W::I64ExtendI32U)]);
        Type::Int
      }
      ("len", Type::Tuple(all)) => {
        kind.slots().iter().for_each(|_| out.push(Op::W(W::Drop)));
        out.push(Op::W(W::I64Const(all.len() as i64)));
        Type::Int
      }
      ("len", Type::Text | Type::Choice(_)) => return Err(super::text_problem(at)),
      ("len", _) => return wrong("a list"),
      ("abs", Type::Int) => {
        let number = self.keep(&Type::Int, out)[0];
        // A negative number has a counterpart unless it is the smallest.
        let turned = self.local(ValType::I64);
        out.extend([Op::W(W::I64Const(0)), get(number)]);
        self.whole(Helper::Sub, at, out);
        out.extend([
          set(turned),
          get(number),
          get(turned),
          get(number),
          Op::W(W::I64Const(0)),
          Op::W(W::I64GeS),
          Op::W(W::Select),
        ]);
        kind.clone()
      }
      ("abs", Type::Float | Type::Quantity(_)) => {
        out.push(Op::W(W::F64Abs));
        kind.clone()
      }
      ("abs", _) => return wrong("a number or a quantity"),
      ("round" | "floor" | "ceil" | "int", Type::Int | Type::Bool) => {
        self.convert(kind, &Type::Int, "this is", value_at, out)?;
        Type::Int
      }
      ("round" | "floor" | "ceil" | "int", Type::Float) => {
        out.push(Op::W(match name {
          // As in Python: half goes to the even number.
          "round" => W::F64Nearest,
          "floor" => W::F64Floor,
          "ceil" => W::F64Ceil,
          _ => W::F64Trunc,
        }));
        self.as_whole(at, out);
        Type::Int
      }
      ("round" | "floor" | "ceil" | "int", _) => return wrong("a number"),
      ("float" | "sqrt", Type::Int | Type::Bool | Type::Float) => {
        self.number_as_float(kind, value_at, out);
        match name {
          "sqrt" => {
            let square = self.keep(&Type::Float, out)[0];
            out.extend([get(square), float(0.0), Op::W(W::F64Lt)]);
            self.fail_if(code(Fault::Root, at), out);
            out.extend([get(square), Op::W(W::F64Sqrt)]);
            Type::Float
          }
          _ => Type::Float,
        }
      }
      ("float" | "sqrt", _) => return wrong("a number"),
      _ => return Err(Problem::new(at, format!("`{name}` does not work here"))),
    })
  }

  fn checked_math(&mut self, name: &str, value: &Expr, thing: &Expr, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let value_type = self.value(value, out)?;
    if !value_type.is_number() {
      return Err(Problem::new(value.at, format!("`{name}` takes a number")));
    }
    self.number_as_float(&value_type, value.at, out);
    let value = self.keep(&Type::Float, out)[0];
    let thing_type = self.value(thing, out)?;
    if !matches!(thing_type, Type::Thing(_)) {
      return Err(Problem::new(
        thing.at,
        format!("`{name}` needs a thing to name if it gives no verdict"),
      ));
    }
    let subject = self.keep(&thing_type, out)[0];
    let root = name == "square_root";
    out.extend([
      get(value),
      float(0.0),
      Op::W(if root { W::F64Lt } else { W::F64Le }),
      Op::W(W::If(BlockType::Empty)),
    ]);
    self.miss(
      "arithmetic",
      crate::code::ABOUT_THING,
      get(subject),
      Op::W(W::I32Const(0)),
      at,
      out,
    );
    out.extend([Op::W(W::End), get(value)]);
    if root {
      out.push(Op::W(W::F64Sqrt));
    } else {
      Self::word("natural_log", out);
    }
    Ok(Type::Float)
  }

  /// The float on the stack is whole already.
  pub(super) fn as_whole(&mut self, at: Span, out: &mut Vec<Op>) {
    let whole = self.keep(&Type::Float, out)[0];
    out.extend([
      get(whole),
      Op::W(W::F64Abs),
      float(9e18),
      Op::W(W::F64Lt),
      Op::W(W::I32Eqz),
    ]);
    self.fail_if(code(Fault::Whole, at), out);
    out.extend([get(whole), Op::W(W::I64TruncSatF64S)]);
  }

  /// `Weight(25, "kg")`
  fn quantity(&mut self, number: usize, values: &[Expr], named: Named<'_>, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let ([count, unit], []) = (values, named) else {
      let name = &self.shared.world.quantities[number].name;
      return Err(Problem::new(
        at,
        format!("write a number and a unit: `{name}(1, \"…\")`"),
      ));
    };
    if !matches!(unit.kind, Kind::Text(_)) {
      return Err(Problem::new(unit.at, "write the unit in quotes"));
    }
    let first = !crate::units::is_new(number);
    self.amount(number, count, unit, None, (false, first), out)
  }

  pub(super) fn in_unit(
    &mut self,
    (number, symbol, new): (usize, &str, bool),
    count: &Expr,
    at: Span,
    product: Option<&str>,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    self.amount(
      number,
      count,
      &Expr {
        at,
        kind: Kind::Text(symbol.into()),
      },
      product,
      (true, !new && product.is_none()),
      out,
    )
  }

  /// Only module constants may combine literal numbers, also inside of a
  /// quantity: `K = deg(360 / 7)`. A numeric attribute here is a column,
  /// checked by attribute(). Never follow a local or call.
  fn recorded(&self, value: &Expr, file: Option<usize>) -> bool {
    let world = self.shared.world;
    let file = file.or((self.constants > 0).then_some(self.file));
    match &value.kind {
      Kind::Int(_) | Kind::Float(_) => true,
      Kind::Attribute(..) => file.is_none(),
      Kind::Minus(n) if file.is_none() => matches!(n.kind, Kind::Int(_) | Kind::Float(_)),
      Kind::Minus(n) => self.recorded(n, file),
      Kind::Math(_, a, b) if file.is_some() => self.recorded(a, file) && self.recorded(b, file),
      Kind::Name(name) => {
        let item = file.map_or_else(|| self.item(name), |file| world.item(file, name));
        let Some(Item::Constant(i)) = item else { return false };
        let (file, constant) = &world.constants[*i];
        self.recorded(&constant.value, Some(*file))
      }
      _ => false,
    }
  }

  /// The value of arithmetic on written numbers. None if it is anything else
  /// or leaves the whole numbers that a float holds.
  pub(super) fn folded(&self, value: &Expr, file: usize) -> Option<f64> {
    let world = self.shared.world;
    let done = match &value.kind {
      Kind::Int(n) => *n as f64,
      Kind::Float(n) => *n,
      Kind::Minus(n) => -self.folded(n, file)?,
      Kind::Math(sign, a, b) => {
        let (a, b) = (self.folded(a, file)?, self.folded(b, file)?);
        match *sign {
          "+" => a + b,
          "-" => a - b,
          "*" => a * b,
          "/" => a / b,
          _ => return None,
        }
      }
      Kind::Name(name) => {
        let Some(Item::Constant(i)) = world.item(file, name) else {
          return None;
        };
        let (file, constant) = &world.constants[*i];
        self.folded(&constant.value, *file)?
      }
      _ => return None,
    };
    Some(done).filter(|n| n.abs() < EXACT)
  }

  /// The operator form of a calculated count, such as `deg(360) / n` for
  /// `deg(360 / n)`. It needs no exception, since `deg(360)` is written.
  fn scaled(&self, number: usize, count: &Expr, unit: &Expr, direct: bool) -> Option<String> {
    let Kind::Math(sign @ ("*" | "/"), a, b) = &count.kind else {
      return None;
    };
    let literal = |value: &Expr| match &value.kind {
      Kind::Int(n) => Some(n.to_string()),
      Kind::Float(n) => Some(n.to_string()),
      _ => None,
    };
    let (amount, by) = match (literal(a), literal(b)) {
      (Some(amount), _) => (amount, b),
      (None, Some(amount)) if *sign == "*" => (amount, a),
      _ => return None,
    };
    let (Kind::Text(symbol), quantity) = (&unit.kind, &self.shared.world.quantities[number]) else {
      return None;
    };
    let factor = quantity.units.iter().find(|one| one.0 == *symbol)?.1;
    if !(direct && factor == 1.) {
      written(amount.parse().ok()?, factor).ok()?;
    }
    let by = match &by.kind {
      Kind::Name(name) => name.clone(),
      _ => literal(by).unwrap_or_else(|| "n".into()),
    };
    let amount = if direct {
      format!("{}({amount})", symbol.replace('/', "_per_"))
    } else {
      format!("{}({amount}, \"{symbol}\")", quantity.name)
    };
    Some(format!(" To scale a known amount, write {amount} {sign} {by}."))
  }

  /// A number of a unit, in base units. The constructors that 0.1.1 had
  /// (`first`) round it to whole ones in a rule that returns `Measured`, also
  /// in the helpers that it calls. All others keep every digit.
  fn amount(
    &mut self,
    number: usize,
    count: &Expr,
    unit: &Expr,
    product: Option<&str>,
    (direct, first): (bool, bool),
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    let kind = self.value(count, out)?;
    let world = self.shared.world;
    // Python works this out once, when it imports the file.
    let shared = self.constants > 0 || self.default;
    let of_new = shared && world.new_files.get(self.file).is_some_and(|new| *new);
    let legacy = first && world.form == crate::plain::Form::Legacy;
    let old = legacy && !of_new;
    let refused = |text: String| {
      let text = if legacy { OF_NEW.to_owned() } else { text };
      Err(Problem::new(count.at, text))
    };
    if let Some(word) = product
      && let Type::Quantity(q) = &kind
    {
      let name = &q.name;
      let word = word.replace('/', "_per_");
      return Err(Problem::new(
        count.at,
        format!("This is already a {name}, leave out * {word}."),
      ));
    }
    if !kind.is_number() {
      let text = format!("a quantity needs a number, and this is {}", kind.shown());
      return Err(Problem::new(count.at, text));
    }
    let advice = match number {
      SLOPE => "For a grade, write slope(fall, run).",
      ANGLE => "For a turn, write a.turn_to(b).",
      SPEED => "For a speed, write distance / duration.",
      AREA_SIZE => "For an area, write length * width or area(polygon).",
      _ => "",
    };
    if !advice.is_empty() && (kind == Type::Bool || !self.recorded(count, None)) {
      let scaled = self.scaled(number, count, unit, direct).unwrap_or_default();
      let text = format!("Give a literal, a constant made of literals or a number column. {advice}{scaled}");
      return Err(Problem::new(count.at, text));
    }
    if product.is_some() || crate::units::is_new(number) {
      self.shared.new_units();
    }
    let factor = self.factor(number, unit)?;
    let gives = self.shared.world.quantity_type(number);
    // `um(0.5)` keeps its fraction. A larger unit needs whole base units.
    let raw = direct && factor == 1.;
    let last = crate::code::last(out);
    let literal = match last.map(|at| &out[at]) {
      Some(Op::W(W::I64Const(count))) if count.unsigned_abs() < 1 << 53 => Some(*count as f64),
      Some(Op::W(W::F64Const(count))) => Some(f64::from_bits(count.bits())),
      _ => None,
    };
    let base = |n: f64| if raw { n } else { whole(n * factor) };
    if let Some((n, base)) = literal.map(|n| (n, base(n))).filter(|(_, base)| base.abs() < EXACT) {
      if !old
        && !raw
        && let Err(near) = written(n, factor)
        && let Kind::Text(symbol) = &unit.kind
      {
        return refused(not_held(n, symbol, near));
      }
      out.truncate(last.unwrap_or_default());
      if let Some(Op::Literal(_, _, units, ..)) = out.last_mut()
        && let Kind::Text(name) = &unit.kind
      {
        let of = self.shared.world.quantities[number].name.clone();
        *units = Some(Box::new((of, name.clone(), factor)));
      }
      out.push(float(base));
      return Ok(gives);
    }
    // Rules of either style can read it.
    if first
      && !old
      && shared
      && self
        .folded(count, self.file)
        .is_none_or(|n| written(n, factor).is_err())
    {
      let of = &self.shared.world.quantities[number].name;
      let one = match &unit.kind {
        Kind::Text(symbol) if direct => format!("{}(1)", if symbol == "m" { "meters" } else { symbol }),
        Kind::Text(symbol) => format!("{of}(1, \"{symbol}\")"),
        _ => format!("{of}(1, …)"),
      };
      let text = format!(
        "Rules that return Measured round this value and can share it. To keep every digit, write {one} * the number."
      );
      return refused(text);
    }
    if self.shared.checked_units {
      self.quantity_number(&kind, count.at, out);
    } else {
      self.number_as_float(&kind, count.at, out);
    }
    if !raw && !old {
      let locals = [(); 3].map(|()| self.local(ValType::F64));
      out.extend(crate::units::held(factor, locals));
    } else if !raw {
      out.extend([float(factor), Op::W(W::F64Mul), Op::Own(Own::Whole)]);
    }
    self.exact(count.at, out);
    Ok(gives)
  }

  /// Like Python's arithmetic with a float, convert an integer scalar
  /// first. Check the magnitude of the resulting quantity in base units.
  pub(super) fn quantity_number(&mut self, kind: &Type, at: Span, out: &mut Vec<Op>) {
    if *kind == Type::Int {
      out.push(Op::W(W::F64ConvertI64S));
    } else {
      self.number_as_float(kind, at, out);
    }
  }

  /// Also reject NaN and infinities before they can reach a comparison.
  pub(super) fn exact(&mut self, at: Span, out: &mut Vec<Op>) {
    let kept = self.local(ValType::F64);
    out.extend([
      tee(kept),
      Op::W(W::F64Abs),
      float(EXACT),
      Op::W(W::F64Lt),
      Op::W(W::I32Eqz),
    ]);
    let fault = if self.shared.checked_units {
      Fault::Quantity
    } else {
      Fault::Whole
    };
    if self.shared.checked_units && self.shared.world.orders {
      // Preserve in_order's arithmetic gap on the first non-finite key.
      // A finite value beyond the exact range is still a range fault.
      out.extend([
        W::If(BlockType::Empty).into(),
        W::GlobalGet(ORDERING).into(),
        W::I32Const(-1).into(),
        W::I32Ne.into(),
        get(kept),
        W::F64Abs.into(),
        float(f64::INFINITY),
        W::F64Lt.into(),
        W::I32Eqz.into(),
        W::I32And.into(),
        W::If(BlockType::Empty).into(),
      ]);
      self.miss(
        "arithmetic",
        ABOUT_THING,
        W::GlobalGet(ORDERING).into(),
        W::I32Const(0).into(),
        at,
        out,
      );
      out.push(W::End.into());
      self.fail(code(fault, at), out);
      out.push(W::End.into());
    } else {
      self.fail_if(code(fault, at), out);
    }
    out.push(get(kept));
  }

  /// Stage the same value and shown places that a single return would give.
  fn emit(
    &mut self,
    other: &Expr,
    measured: &Expr,
    rest: &[Expr],
    at: Span,
    pair: bool,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    if pair {
      out.push(Op::W(W::Block(BlockType::Empty)));
    }
    let Type::Thing(kind) = self.value(other, out)? else {
      return Err(Problem::new(
        other.at,
        "emit needs a thing to identify this measurement",
      ));
    };
    self.shared.used.reports.insert(("emit", kind.number()));
    let address = self.local(ValType::I32);
    let scoped = matches!(measured.kind, Kind::Lambda(..));
    if let Kind::Lambda(args, body) = &measured.kind {
      if !args.is_empty() || rest.len() > 1 {
        return Err(Problem::new(
          at,
          "give emit a function with no arguments and optionally a place on the judged thing",
        ));
      }
      let partner = self.local(ValType::I32);
      out.extend([tee(partner)]);
      if let [place] = rest {
        self.fitting(place, &Type::Ground, "the station is", out)?;
      } else {
        out.push(Op::W(W::I32Const(-1)));
      }
      Self::word("emit_begin", out);
      self.fail_if(code(Fault::Measured, at), out);
      out.push(Op::W(W::Block(BlockType::Empty)));
      let start = out.len();
      self.fitting(body, &Type::Measured, "emit takes", out)?;
      // An expression can only return early through leave(). Land here
      // even when a helper passed a failure on from deeper in the call.
      let mut depth = 0;
      for op in &mut out[start..] {
        match op {
          Op::W(W::Block(_) | W::Loop(_) | W::If(_)) => depth += 1,
          Op::W(W::End) => depth -= 1,
          Op::W(W::Return) => *op = Op::W(W::Br(depth)),
          _ => {}
        }
      }
      out.extend([
        set(address),
        Op::W(W::End),
        Op::W(W::GlobalGet(super::FAILED)),
        Op::W(W::If(BlockType::Empty)),
      ]);
      self.emission_failure(partner, at, out);
      out.extend([Op::W(W::Else), Op::W(W::I32Const(-1))]);
    } else {
      if !rest.is_empty() {
        return Err(Problem::new(
          at,
          "for a station use emit(other, lambda: Measured(value), place)",
        ));
      }
      self.fitting(measured, &Type::Measured, "emit takes", out)?;
      out.push(set(address));
    }
    out.extend([get(address), Op::W(W::I32Load(offset(IS, 2))), Op::W(W::I32Eqz)]);
    if pair {
      // Done after explicit emissions has no further answer for this partner.
      out.push(Op::W(W::BrIf(0)));
    } else {
      self.fail_if(code(Fault::Measured, at), out);
    }
    // Preserve the target across the branch for either kind of answer.
    let decisions = self.shared.world.form == crate::plain::Form::Decisions;
    if decisions {
      let target = self.local(ValType::I32);
      out.extend([
        set(target),
        get(address),
        Op::W(W::I32Load(offset(crate::code::STATUS, 2))),
        Op::W(W::If(BlockType::Result(ValType::I32))),
        get(target),
      ]);
      for field in [crate::code::STATUS, VALUE, AT] {
        out.extend([get(address), Op::W(W::I32Load(offset(field, 2)))]);
      }
      out.push(Op::Mark(Some(address)));
      Self::word("emit_decided", out);
      out.extend([Op::W(W::Else), get(target)]);
    }
    self.send_bound(address, at, out);
    out.push(get(address));
    if self.shared.limit == Type::Int {
      out.extend([Op::W(W::I64Load(offset(VALUE, 3))), Op::W(W::F64ConvertI64S)]);
    } else {
      out.push(Op::W(W::F64Load(offset(VALUE, 3))));
    }
    out.extend([get(address), Op::W(W::I32Load(offset(AT, 2)))]);
    out.push(Op::Mark(Some(address)));
    Self::word("emit", out);
    if decisions {
      out.push(Op::W(W::End));
    }
    self.fail_if(code(Fault::Measured, at), out);

    let list = self.local(ValType::I32);
    let next = self.local(ValType::I32);
    let left = self.local(ValType::I32);
    out.extend([
      get(address),
      Op::W(W::I32Load(offset(SHOWN, 2))),
      tee(list),
      Op::W(W::If(BlockType::Empty)),
    ]);
    self.pay_for(list, at, out);
    out.extend([
      get(list),
      Op::W(W::I32Load(offset(COUNT, 2))),
      set(left),
      get(list),
      Op::W(W::I32Load(offset(crate::code::VALUES, 2))),
      set(next),
      Op::W(W::Loop(BlockType::Empty)),
      get(left),
      Op::W(W::I32Eqz),
      Op::W(W::BrIf(1)),
      get(next),
      Op::W(W::I32Load(offset(0, 2))),
      get(next),
      Op::W(W::I32Load(offset(8, 2))),
    ]);
    Self::word("emit_show", out);
    self.fail_if(code(Fault::Measured, at), out);
    out.extend([
      get(next),
      Op::W(W::I32Const(16)),
      Op::W(W::I32Add),
      set(next),
      get(left),
      Op::W(W::I32Const(1)),
      Op::W(W::I32Sub),
      set(left),
      Op::W(W::Br(0)),
      Op::W(W::End),
      Op::W(W::End),
    ]);
    if scoped || pair {
      out.push(Op::W(W::End));
    }
    Ok(Type::Nothing)
  }

  /// Convert only recognized gaps. Index errors, traps and budget
  /// exhaustion must propagate to the host as before.
  fn emission_failure(&self, partner: u32, at: Span, out: &mut Vec<Op>) {
    use crate::code::{ABOUT, FAILED, PROPERTY, REASON, SUBJECT};
    let is = |fault| {
      [
        W::GlobalGet(FAILED),
        W::I32Const(24),
        W::I32ShrU,
        W::I32Const(fault),
        W::I32Eq,
      ]
      .map(Op::W)
    };
    out.extend(is(super::MISSING));
    out.push(Op::W(W::If(BlockType::Empty)));
    for field in [REASON, ABOUT, SUBJECT, PROPERTY] {
      out.extend([Op::W(W::I32Const(0)), Op::W(W::I32Load(offset(field, 2)))]);
    }
    out.push(Op::Mark(None));
    Self::word("emit_gap", out);
    self.fail_if(code(Fault::Measured, at), out);
    out.push(Op::W(W::Else));
    let [zero, root] = super::ARITHMETIC;
    out.extend(is(zero));
    out.extend(is(root));
    out.extend([Op::W(W::I32Or), Op::W(W::I32Eqz), Op::W(W::If(BlockType::Empty))]);
    self.leave(out);
    out.extend([
      Op::W(W::End),
      Op::W(W::I32Const(crate::words::reason("arithmetic"))),
      Op::W(W::I32Const(ABOUT_THING)),
      get(partner),
      Op::W(W::I32Const(0)),
    ]);
    out.push(Op::Mark(None));
    Self::word("emit_gap", out);
    self.fail_if(code(Fault::Measured, at), out);
    out.extend([Op::W(W::End), Op::W(W::I32Const(0)), Op::W(W::GlobalSet(FAILED))]);
  }

  /// `Measured(value)`, of the type of the limit.
  fn measured(&mut self, value: &Expr, out: &mut Vec<Op>) -> Done<Type> {
    let kind = self.value(value, out)?;
    let limit = self.shared.limit.clone();
    if kind != limit {
      if let Some(repair) = crate::units::repair(&kind, &limit) {
        return Err(Problem::new(value.at, repair));
      }
      let more = match &kind {
        Type::Maybe(_) => ". It can be None: test it first with `is not None`",
        Type::Bool => ". Write `int(…)`",
        _ => "",
      };
      let text = format!("it measures {}, and the limit is {}{more}", kind.shown(), limit.shown());
      return Err(Problem::new(value.at, text));
    }
    let slot = self.keep(&kind, out)[0];
    let address = self.new_measured(1, value.at, out);
    out.extend([get(address), get(slot)]);
    out.push(Op::W(if kind == Type::Int {
      W::I64Store(offset(VALUE, 3))
    } else {
      W::F64Store(offset(VALUE, 3))
    }));
    out.push(get(address));
    Ok(Type::Measured)
  }

  /// It lies in memory, so that `at` and `show` change it wherever it is known.
  fn new_measured(&mut self, is: i32, at: Span, out: &mut Vec<Op>) -> u32 {
    let decisions = self.shared.world.form == crate::plain::Form::Decisions;
    out.push(Op::W(W::I32Const(if decisions { MEASURED + 8 } else { MEASURED })));
    let address = self.help(Helper::Alloc, at, out);
    if decisions {
      out.extend([
        get(address),
        Op::W(W::I32Const(0)),
        Op::W(W::I32Store(offset(crate::code::STATUS, 2))),
      ]);
    }
    for (to, value) in [(IS, is), (AT, -1), (SHOWN, 0), (DIRECTION, 0)] {
      out.extend([
        get(address),
        if to == IS && is != 0 {
          Op::Measured(at)
        } else {
          Op::W(W::I32Const(value))
        },
        Op::W(W::I32Store(offset(to, 2))),
      ]);
    }
    address
  }

  /// A measurement can be stored, passed through helpers or discarded.
  /// Publish its bound only when the rule actually gives this reading.
  pub(super) fn send_bound(&self, address: u32, at: Span, out: &mut Vec<Op>) {
    out.extend([
      get(address),
      Op::W(W::I32Load(offset(DIRECTION, 2))),
      Op::W(W::If(BlockType::Empty)),
    ]);
    out.extend([
      get(address),
      Op::W(W::I32Load(offset(DIRECTION, 2))),
      Op::W(W::I32Const(SEARCH_BOUND)),
      Op::W(W::I32Eq),
      Op::W(W::If(BlockType::Result(ValType::I32))),
    ]);
    Self::word("search_bound", out);
    out.push(Op::W(W::Else));
    for field in [DIRECTION, REASON, SUBJECT] {
      out.extend([get(address), Op::W(W::I32Load(offset(field, 2)))]);
    }
    Self::word("rule_bound", out);
    out.push(Op::W(W::End));
    self.fail_if(code(Fault::Measured, at), out);
    out.push(Op::W(W::End));
  }

  fn extreme(&mut self, name: &str, values: &[Expr], out: &mut Vec<Op>) -> Done<Type> {
    let mut parts = Vec::new();
    let mut of = Type::Unknown;
    for value in values {
      let mut ops = Vec::new();
      let kind = self.value(value, &mut ops)?;
      if !kind.has_order() {
        let more = if matches!(kind, Type::Maybe(_)) {
          ". Test it first with `is not None`"
        } else {
          ""
        };
        let text = format!("`{name}` cannot compare {}{more}", kind.shown());
        return Err(Problem::new(value.at, text));
      }
      of = of.join(&kind).ok_or_else(|| {
        let text = format!("`{name}` cannot mix {} and {}", of.shown(), kind.shown());
        Problem::new(value.at, text)
      })?;
      parts.push((kind, ops, value.at));
    }
    let best = self.slots(&of)[0];
    for (number, (kind, mut ops, at)) in parts.into_iter().enumerate() {
      out.append(&mut ops);
      self.convert(&kind, &of, "the other one is", at, out)?;
      if number > 0 {
        // Of two equal ones the first, as in Python.
        let next = self.slots(&of)[0];
        out.extend([
          tee(next),
          get(best),
          get(next),
          get(best),
          Op::W(super::values::less(&of, name == "min")),
          Op::W(W::Select),
        ]);
      }
      out.push(set(best));
    }
    out.push(get(best));
    Ok(of)
  }

  fn sort(&mut self, list: u32, of: &Type, at: Span, out: &mut Vec<Op>) -> Done {
    let helper = match of {
      Type::Bearing => return Err(Problem::new(at, crate::units::BEARING_ADVICE)),
      Type::Int => Helper::SortInt,
      Type::Float | Type::Height | Type::Quantity(_) => Helper::SortFloat,
      Type::Unknown => return Ok(()),
      other => {
        let text = format!("a compiled rule sorts numbers and quantities, not {}", other.shown());
        return Err(Problem::new(at, text));
      }
    };
    // As many steps as it can take at most.
    let count = self.local(ValType::I64);
    out.extend([
      get(list),
      Op::W(W::I32Load(offset(COUNT, 2))),
      Op::W(W::I64ExtendI32U),
      tee(count),
      get(count),
      Op::W(W::I64Mul),
      set(count),
    ]);
    self.pay_all(count, at, out);
    out.extend([get(list), Op::W(W::I32Const(code(Fault::Whole, at))), Op::Help(helper)]);
    self.pass_on(out);
    Ok(())
  }

  /// Reduce the input to one turn before rounding to whole nanodegrees.
  pub(super) fn bearing(&mut self, scale: f64, at: Span, out: &mut Vec<Op>) {
    // Check the original magnitude. Scaling before wrapping can turn a
    // value just below a half nanodegree into a tie on the next turn.
    let turn = 360_000_000_000. / scale;
    let input = self.local(ValType::F64);
    out.extend([tee(input), float(scale), Op::W(W::F64Mul)]);
    self.exact(at, out);
    out.extend([
      Op::W(W::Drop),
      get(input),
      get(input),
      float(turn),
      Op::W(W::F64Div),
      Op::W(W::F64Floor),
      float(turn),
      Op::W(W::F64Mul),
      Op::W(W::F64Sub),
      float(scale),
      Op::W(W::F64Mul),
      Op::W(W::F64Nearest),
    ]);
    Self::wrap_bearing(out);
  }

  // The rounded direction or the sum of two directions is in [0, 720°).
  pub(super) fn wrap_bearing(out: &mut Vec<Op>) {
    out.extend([
      Op::W(W::I64TruncF64S),
      Op::W(W::I64Const(360_000_000_000)),
      Op::W(W::I64RemS),
      Op::W(W::F64ConvertI64S),
    ]);
  }

  // Words.

  pub(super) fn method(
    &mut self,
    owner: &Expr,
    name: &str,
    values: &[Expr],
    named: Named<'_>,
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    if let Kind::Name(kind) = &owner.kind {
      match self.item(kind) {
        Some(Item::Known("Measured")) => {
          if name != "nothing" || !values.is_empty() || !named.is_empty() {
            return Err(Problem::new(at, "write `Measured.nothing()`"));
          }
          let address = self.new_measured(0, at, out);
          out.push(get(address));
          return Ok(Type::Measured);
        }
        Some(Item::Quantity(q)) if name == "zero" && values.is_empty() && named.is_empty() => {
          let q = *q;
          self.shared.new_units();
          out.push(float(0.));
          return Ok(self.shared.world.quantity_type(q));
        }
        Some(Item::Kind(_) | Item::Quantity(_)) => {
          return Err(Problem::new(
            at,
            format!("ask a value for `{name}`, and not `{kind}` itself"),
          ));
        }
        _ => {}
      }
    }
    let kind = self.value(owner, out)?;
    if let Type::Table(mut table) = kind {
      if table.view != View::Table {
        return Err(Problem::new(at, super::tables::SHOWS));
      }
      let fixed = table.fixed;
      match (name, values, named) {
        ("setdefault", [index, default], []) if !fixed => return self.or_put(&table, index, default, at, out),
        ("setdefault", ..) if !fixed => return Err(Problem::new(at, "write `table.setdefault(key, default)`")),
        ("get", [index, ..], []) if values.len() <= 2 => {
          return self.lookup(&table, index, values.get(1), false, at, out);
        }
        ("get", ..) => return Err(Problem::new(at, "write `table.get(key)` or `table.get(key, default)`")),
        ("keys", [], []) => table.view = View::Keys,
        ("values", [], []) => table.view = View::Values,
        ("items", [], []) => table.view = View::Items,
        _ if fixed => return Err(Problem::new(at, super::tables::FIXED)),
        _ => return Err(Problem::new(at, format!("no `{name}` here. {}", super::tables::WORDS))),
      }
      return Ok(Type::Table(table));
    }
    if kind.is_text() {
      let word = match name {
        "startswith" => "text_starts_with",
        "endswith" => "text_ends_with",
        "$includes" => "text_contains",
        "lower" | "upper" | "casefold" => {
          return Err(Problem::new(
            at,
            "text tests match case. Fold both texts in the data first, then write `part in text`",
          ));
        }
        _ => return Err(super::text_problem(at)),
      };
      let ([part], []) = (values, named) else {
        return Err(super::text_problem(at));
      };
      if matches!(part.kind, Kind::Tuple(_)) && matches!(name, "startswith" | "endswith") {
        return Err(Problem::new(
          part.at,
          format!(r#"test each text separately. Write `text.{name}("A") or text.{name}("B")`"#),
        ));
      }
      if !self.value(part, out)?.is_text() {
        return Err(super::text_problem(part.at));
      }
      self.text_test(word, at, out);
      return Ok(Type::Bool);
    }
    let own = match &kind {
      Type::Thing(kinds) => {
        self.strange(kinds.number(), name, at)?;
        self.shared.world.word_of(kinds.number(), name)
      }
      Type::Quantity(one) => self.shared.world.quantities[one.number].words.get(name).copied(),
      _ => None,
    };
    if let Some(number) = own {
      return self.own(number, true, (values, named), at, out);
    }
    let Some((base, _)) = words_of(&kind).into_iter().find(|&(_, word)| word == name) else {
      if name == "above_datum" {
        return Err(Problem::new(
          at,
          "Use height_at(line, place) for a height, or declare a length limit with AtMost[Length].",
        ));
      }
      return Err(self.unknown_word(&kind, name, at));
    };
    self.shared.used.calls.insert(format!("{base}.{name}"));
    if kind == Type::Profile {
      return self.on_profile(name, values, named, at, out);
    }
    match (&kind, name) {
      (Type::Measured, "lower_bound" | "upper_bound" | "so_far") => {
        let address = self.keep(&kind, out)[0];
        out.extend([get(address), Op::W(W::I32Load(offset(DIRECTION, 2)))]);
        self.fail_if(code(Fault::Measured, at), out);
        out.extend([get(address), Op::W(W::I32Load(offset(IS, 2))), Op::W(W::I32Eqz)]);
        self.fail_if(code(Fault::Measured, at), out);
        if name == "so_far" {
          if !values.is_empty() || !named.is_empty() {
            return Err(Problem::new(at, "so_far needs no arguments"));
          }
          out.extend([
            get(address),
            Op::W(W::I32Const(SEARCH_BOUND)),
            Op::W(W::I32Store(offset(DIRECTION, 2))),
            get(address),
          ]);
          return Ok(Type::Measured);
        }
        let (
          [
            Expr {
              kind: Kind::Text(reason),
              ..
            },
            thing,
          ],
          [],
        ) = (values, named)
        else {
          return Err(Problem::new(at, "name the reason and the thing left unknown"));
        };
        let code_of = match &**reason {
          "horizon" => 10,
          "not_in_data" => return Err(Problem::new(at, "give the reason for this particular bound")),
          why if crate::words::REASONS.contains(&why) => crate::words::reason(why),
          _ => return Err(Problem::new(at, "unknown reason for a bound")),
        };
        let direction = if name == "lower_bound" { 1 } else { -1 };
        for (field, n) in [(DIRECTION, direction), (REASON, code_of)] {
          out.extend([
            get(address),
            Op::W(W::I32Const(n)),
            Op::W(W::I32Store(offset(field, 2))),
          ]);
        }
        out.push(get(address));
        if !matches!(self.value(thing, out)?, Type::Thing(_)) {
          return Err(Problem::new(thing.at, "a bound names a thing"));
        }
        out.extend([Op::W(W::I32Store(offset(SUBJECT, 2))), get(address)]);
        return Ok(Type::Measured);
      }
      (Type::Measured, "show") => return self.show(values, named, at, out),
      (_, "distance_to") => {
        let ([other], []) = (values, named) else {
          return Err(Problem::new(at, "give distance_to one place or thing"));
        };
        return self.distance_to(&kind, other, at, out);
      }
      (Type::Thing(kinds), "written") => {
        let ([link], []) = (values, named) else {
          return Err(Problem::new(at, "write frame.written(Frame.posts)"));
        };
        return self.written_links(kinds.number(), link, out);
      }
      (Type::Thing(_), "precedes") => {
        let ([other], []) = (values, named) else {
          return Err(Problem::new(at, "give precedes one other thing"));
        };
        if !matches!(self.value(other, out)?, Type::Thing(_)) {
          return Err(Problem::new(at, "precedes takes a thing"));
        }
        Self::word("precedes", out);
        return Ok(Type::Bool);
      }
      (Type::Thing(kinds), "links_to") => {
        let [link, other] = values else {
          return Err(Problem::new(
            at,
            "give a link and its target: `frame.links_to(Frame.posts, post)`",
          ));
        };
        if !named.is_empty() {
          return Err(Problem::new(at, "`links_to` takes two positional arguments"));
        }
        return self.links_to(kinds.number(), link, other, out);
      }
      (Type::Thing(kinds), "knows") => {
        self.shared.used.asks_known = true;
        let number = kinds.number();
        if !named.is_empty() {
          return Err(Problem::new(at, "name the properties: `slide.knows(Slide.height)`"));
        }
        return self.knows_all(number, values, out);
      }
      _ => {}
    }
    let takes: &[Type] = match (&kind, name) {
      (Type::Thing(_), "nearest" | "holds") => &[Type::Place],
      (Type::Measured, "at") | (Type::Geometry(_), "holds" | "height_at" | "knows_height") => &[Type::Ground],
      (Type::Quantity(_), "count" | "rounded") => &[Type::Text],
      (Type::Bearing, "count") => &[Type::Text],
      (Type::Quantity(_), "over") => &[Type::length()],
      (Type::Quantity(_), "part_of") | (Type::Bearing, "turn_to") => std::slice::from_ref(&kind),
      (Type::List(_), "append") => &[Type::Unknown],
      _ => &[],
    };
    if let Some((word, value)) = named.first() {
      let more = if name == "sort" { " in a compiled rule" } else { "" };
      return Err(Problem::new(value.at, format!("`{name}` has no `{word}=`{more}")));
    }
    if name == "count" && values.is_empty() {
      let text = if kind == Type::Bearing {
        "Give count a unit, as in direction.count(deg)."
      } else {
        "Give count a unit, as in d.count(mm) for millimetres."
      };
      return Err(Problem::new(at, text));
    }
    if values.len() != takes.len() {
      let text = if takes.is_empty() {
        format!("`{name}` takes no value")
      } else {
        format!("`{name}` takes one value, and here are {}", values.len())
      };
      return Err(Problem::new(at, text));
    }
    match (&kind, name) {
      (Type::Quantity(_), "over") => {
        self.fitting(&values[0], &Type::length(), "over takes", out)?;
        out.extend([Op::W(W::F64Mul), float(1000.), Op::W(W::F64Div)]);
        self.exact(at, out);
        return Ok(Type::length());
      }
      (Type::Height, "above_datum") => return Ok(Type::length()),
      (Type::Bearing, "count") => {
        let factor = 1e6 * self.factor(ANGLE, &values[0])?;
        out.extend([float(factor), Op::W(W::F64Div)]);
        return Ok(Type::Float);
      }
      (Type::Bearing, "turn_to") => {
        let before = self.keep(&kind, out)[0];
        self.fitting(&values[0], &kind, "turn_to takes", out)?;
        let change = self.local(ValType::F64);
        out.extend([
          get(before),
          Op::W(W::F64Sub),
          tee(change),
          float(360e9),
          Op::W(W::F64Sub),
          get(change),
          get(change),
          float(180e9),
          Op::W(W::F64Gt),
          Op::W(W::Select),
          tee(change),
          float(360e9),
          Op::W(W::F64Add),
          get(change),
          get(change),
          float(-180e9),
          Op::W(W::F64Le),
          Op::W(W::Select),
          float(1e6),
          Op::W(W::F64Div),
        ]);
        return Ok(self.shared.world.quantity_type(ANGLE));
      }
      (Type::Quantity(one), "count") => {
        let factor = self.factor(one.number, &values[0])?;
        out.extend([float(factor), Op::W(W::F64Div)]);
        return Ok(Type::Float);
      }
      (Type::Quantity(one), "rounded") => {
        let factor = self.factor(one.number, &values[0])?;
        out.extend([float(factor), Op::W(W::F64Div), Op::Own(Own::Whole)]);
        self.exact(at, out);
        out.extend([float(factor), Op::W(W::F64Mul)]);
        self.exact(at, out);
        return Ok(kind);
      }
      (Type::List(of), "append") => {
        let list = self.keep(&kind, out)[0];
        let got = self.declared_value(&values[0], Some(of), out)?;
        self.holds(owner, &kind, &got);
        self.convert(&got, of, "this list holds", values[0].at, out)?;
        self.add(list, of, at, out);
        return Ok(Type::Nothing);
      }
      (Type::List(of), "sort") => {
        let list = self.keep(&kind, out)[0];
        self.sort(list, of, at, out)?;
        return Ok(Type::Nothing);
      }
      _ => {}
    }
    for (value, wanted) in values.iter().zip(takes) {
      self.fitting(value, wanted, &format!("`{name}` takes"), out)?;
    }
    self.ask(&kind, name, at, out)
  }

  /// Only a pair of places can be measured without checking for an unknown
  /// drawing.
  fn distance_to(&mut self, kind: &Type, other: &Expr, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let target = self.value(other, out)?;
    let from_thing = matches!(kind, Type::Thing(_));
    let to_thing = matches!(target, Type::Thing(_));
    if !to_thing && !target.fits(&Type::Ground) {
      return Err(Problem::new(other.at, "distance_to takes a place or a thing"));
    }
    match (from_thing, to_thing) {
      (false, false) => {
        Self::word("place_distance", out);
        return Ok(Type::length());
      }
      (true, true) => Self::word("thing_distance", out),
      (true, false) => {
        // Evaluate in source order, then pass the place first in either
        // spelling.
        let place = self.keep(&target, out)[0];
        let thing = self.keep(kind, out)[0];
        out.extend([get(place), get(thing)]);
        Self::word("distance_to_thing", out);
      }
      (false, true) => Self::word("distance_to_thing", out),
    }
    let answer = self.local(ValType::F64);
    out.push(set(answer));
    self.unless_known(answer, &Type::length(), Fault::Measured, at, out);
    out.push(get(answer));
    Ok(Type::length())
  }

  /// A question to the core. The owner and the values lie on the stack.
  fn ask(&mut self, kind: &Type, name: &str, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let number = |value: i32| Op::W(W::I32Const(value));
    match (kind, name) {
      (Type::Thing(kind), "name_in_finding") => {
        self.shared.used.reports.insert(("name", kind.number()));
        Self::word("name", out);
        out.push(Op::W(W::Drop));
        return Ok(Type::Nothing);
      }
      (Type::Geometry(geometry), "start" | "place" | "end") => {
        out.push(number(if name == "end" { -1 } else { 0 }));
        Self::word("geometry_vertex", out);
        return Ok(if *geometry == "GeoLineMaybeZ" {
          Type::MaybeSurveyed
        } else if geometry.ends_with('Z') {
          Type::Surveyed
        } else {
          Type::Ground
        });
      }
      (Type::MaybeSurveyed, "height_um") => {
        self.shared.used.asks_known = true;
        out.push(number(2));
        Self::word("vertex_height", out);
        let h = self.local(ValType::F64);
        out.extend([tee(h), get(h), Op::W(W::F64Eq), get(h), Op::W(W::I64TruncSatF64S)]);
        return Ok(Type::Int.maybe());
      }
      (Type::Surveyed, "height_um") => {
        let point = self.local(ValType::I32);
        let height = self.local(ValType::F64);
        out.extend([tee(point), number(1)]);
        Self::word("vertex_height", out);
        // A broken required survey inside an emission remains a local
        // schema gap. Do not trap converting the sentinel to an integer.
        out.extend([
          tee(height),
          get(height),
          Op::W(W::F64Ne),
          Op::W(W::If(BlockType::Empty)),
          get(point),
        ]);
        Self::word("place_thing", out);
        let owner = self.local(ValType::I32);
        out.push(set(owner));
        self.miss("missing_height", ABOUT_THING, get(owner), number(0), at, out);
        out.extend([Op::W(W::End), get(height), Op::W(W::I64TruncF64S)]);
        return Ok(Type::Int);
      }
      (Type::Thing(_), "place" | "start") => {
        out.push(number(0));
        Self::word("place_on", out);
      }
      (Type::Thing(_), "end") => {
        out.push(number(-1));
        Self::word("place_on", out);
      }
      (Type::Thing(_), "places") => {
        out.push(Op::Own(Own::Places));
        let list = self.local(ValType::I32);
        out.extend([tee(list), Op::W(W::I32Eqz)]);
        self.fail_if(code(Fault::Memory, at), out);
        self.pay_for(list, at, out);
        out.push(get(list));
        return Ok(Type::List(Box::new(Type::Place)));
      }
      (Type::Thing(_) | Type::Geometry(_), "length") => {
        let line = self.keep(kind, out)[0];
        out.push(get(line));
        Self::word(
          if matches!(kind, Type::Geometry(_)) {
            "geometry_length"
          } else {
            "line_length"
          },
          out,
        );
        return Ok(Type::length());
      }
      (Type::Thing(_), "nearest") => {
        let place = self.keep(&Type::Place, out)[0];
        let line = self.keep(kind, out)[0];
        out.extend([get(line), get(place)]);
        Self::word("line_nearest", out);
        let found = self.found(line, at, out);
        out.push(get(found));
        return Ok(Type::Place);
      }
      (Type::Thing(_) | Type::Geometry(_), "holds") => {
        Self::word(
          if matches!(kind, Type::Geometry(_)) {
            "geometry_holds"
          } else {
            "area_holds"
          },
          out,
        );
        out.extend([number(1), Op::W(W::I32Eq)]);
        return Ok(Type::Bool);
      }
      (Type::Thing(_) | Type::Geometry(_), "square_meters") => {
        Self::word(
          if matches!(kind, Type::Geometry(_)) {
            "geometry_size"
          } else {
            "area_size"
          },
          out,
        );
        return Ok(Type::Float);
      }
      (Type::Geometry(_), "knows_height") => {
        Self::word("knows_height", out);
        return Ok(Type::Bool);
      }
      (Type::Geometry(_), "height_at") => {
        let place = self.keep(&Type::Ground, out)[0];
        let height = self.local(ValType::F64);
        out.push(get(place));
        Self::word("geometry_height", out);
        out.extend([
          tee(height),
          get(height),
          Op::W(W::F64Ne),
          Op::W(W::If(BlockType::Empty)),
          get(place),
        ]);
        Self::word("place_thing", out);
        let line = self.keep(&Type::Place, out)[0];
        self.miss("missing_height", ABOUT_THING, get(line), number(0), at, out);
        out.extend([Op::W(W::End), get(height)]);
        return Ok(Type::length());
      }
      (Type::Quantity(_), "part_of") => {
        let whole = self.keep(kind, out)[0];
        let part = self.keep(kind, out)[0];
        out.extend([
          get(part),
          get(whole),
          Op::W(W::F64Div),
          float(0.0),
          get(whole),
          float(0.0),
          Op::W(W::F64Ne),
          Op::W(W::Select),
        ]);
        return Ok(Type::Float);
      }
      (Type::Measured, "at") => {
        let place = self.keep(&Type::Place, out)[0];
        let address = self.keep(kind, out)[0];
        out.extend([
          get(address),
          get(place),
          Op::W(W::I32Store(offset(AT, 2))),
          get(address),
        ]);
        return Ok(Type::Measured);
      }
      _ => return Err(self.unknown_word(kind, name, at)),
    }
    Ok(Type::Place)
  }

  /// End the call with `too_short` if the number on the stack is below 0.
  /// Returns the local that holds it.
  fn found(&mut self, about: u32, at: Span, out: &mut Vec<Op>) -> u32 {
    let found = self.local(ValType::I32);
    out.extend([
      tee(found),
      Op::W(W::I32Const(0)),
      Op::W(W::I32LtS),
      Op::W(W::If(BlockType::Empty)),
    ]);
    self.miss("too_short", ABOUT_THING, get(about), Op::W(W::I32Const(0)), at, out);
    out.push(Op::W(W::End));
    found
  }

  /// `.show(foot=place, …)`. The measurement lies on the stack.
  fn show(&mut self, values: &[Expr], named: Named<'_>, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    if let Some(value) = values.first() {
      return Err(Problem::new(value.at, "give the place a name: `.show(foot=place)`"));
    }
    let address = self.keep(&Type::Measured, out)[0];
    // Python works out all places before the call.
    let mut places = Vec::new();
    for (name, value) in named {
      self.fitting(value, &Type::Ground, "`show` takes", out)?;
      places.push((name, self.keep(&Type::Place, out)[0]));
    }
    let pair = Type::Tuple(vec![Type::Place, Type::Place]);
    let list = self.local(ValType::I32);
    out.extend([
      get(address),
      Op::W(W::I32Load(offset(SHOWN, 2))),
      tee(list),
      Op::W(W::I32Eqz),
      Op::W(W::If(BlockType::Empty)),
      Op::W(W::I32Const(places.len() as i32)),
      Op::W(W::I32Const(pair.stride())),
    ]);
    let made = self.help(Helper::New, at, out);
    out.extend([
      get(made),
      set(list),
      get(address),
      get(list),
      Op::W(W::I32Store(offset(SHOWN, 2))),
      Op::W(W::End),
    ]);
    for (name, place) in places {
      let text = self.label(name);
      out.extend([text, get(place)]);
      self.add(list, &pair, at, out);
    }
    out.push(get(address));
    Ok(Type::Measured)
  }

  /// A value has no such word.
  pub(super) fn unknown_word(&self, kind: &Type, name: &str, at: Span) -> Problem {
    let world = self.shared.world;
    let mut known: Vec<String> = words_of(kind).iter().map(|(_, word)| format!("{word}()")).collect();
    let mut property = false;
    if let Type::Thing(kinds) = kind {
      let own = world.properties.iter().filter(|one| kinds.is(one.owner));
      known.extend(own.map(|one| one.name.clone()));
      property = world.property_of(kinds.number(), name).is_some();
      for one in kinds.0.iter() {
        known.extend(world.kinds[one.number].words.keys().map(|word| format!("{word}()")));
      }
    }
    known.sort();
    let called = format!("{name}()");
    let more = if name == "nearest" && matches!(kind, Type::Geometry(_)) {
      ". Call nearest on the line itself, as in `slide.nearest(post.place())`".into()
    } else if property {
      ". It is a property: leave out the `()`".into()
    } else if known.contains(&called) {
      ". It is a word: write `()` after it".into()
    } else if name == "id" {
      ". A compiled rule compares things themselves, and `NoVerdict` takes them as they are".into()
    } else if let Type::Maybe(_) = kind {
      ". It can be None: test it first with `if … is not None`".into()
    } else if let Some(near) = crate::like(name, known.iter().map(|word| word.trim_end_matches("()"))) {
      format!(". Did you mean `{near}`?")
    } else if known.is_empty() {
      String::new()
    } else {
      format!(". It has: {}", known.join(", "))
    };
    Problem::new(at, format!("{} has no `{name}`{more}", kind.shown()))
  }
}

const EXACT: f64 = 9_007_199_254_740_992.0;

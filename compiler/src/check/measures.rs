//! Measurements that the schema adds: functions of another module.
//!
//! What a value is between two modules stands in `contract.md`. Whatever else
//! comes back ends the call.

mod along;

use wasm_encoder::{BlockType, Instruction as W, ValType};

use super::loops::Source;
use super::{Body, Done, Fault, Measure, code, float, get, gets, set, store, tee};
use crate::ast::{Expr, Kind, Span};
use crate::code::{ABOUT_THING, Op, Own, covered};
use crate::types::{AREA, Kinds, LINE, THING, Type};
use crate::words::AS_SAID;
use crate::world::Item;
use crate::{Problem, hint};

const UNKNOWN: i32 = -1;
const NONE: i32 = -2;
/// From here on a number is a line that is not on the map.
const MADE: i32 = 1 << 30;
/// From here on not each whole number is a float.
const EXACT: f64 = 9_007_199_254_740_992.0;

/// A value that was worked out. Of several, Python keeps the list itself and
/// reads it when the call begins, so another value can still change it.
enum Given<'e> {
  One(Type, Vec<u32>),
  Several(Type, Source, &'e Expr),
}

/// How a value goes from one module to the other.
fn raw(kind: &Type) -> ValType {
  match kind {
    Type::Maybe(of) => raw(of),
    Type::Int | Type::Float | Type::Quantity(_) => ValType::F64,
    _ => ValType::I32,
  }
}

const fn int(value: i32) -> Op {
  Op::W(W::I32Const(value))
}

impl Body<'_, '_> {
  /// Consume the source once. Never let a failed append leave a usable prefix.
  pub(super) fn line_through(&mut self, places: &Expr, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let source = self.stream(places, out)?;
    // Only batch an evaluated list. A generator must stop at the failing
    // append, before evaluating its next expression.
    let batch = matches!(source, Source::List(..)) && !matches!(places.kind, Kind::Each(_));
    let [line, first, count, start, last] = std::array::from_fn(|_| self.local(ValType::I32));
    Self::word("line_new", out);
    out.extend([set(line), int(0), set(count)]);
    self.walk(places, &source, out, |own, kind, out| {
      if *kind == Type::Unknown {
        return Ok(());
      }
      if *kind != Type::Place {
        return Err(Problem::new(
          places.at,
          format!("line_through takes places, got {}", kind.shown()),
        ));
      }
      let point = own.keep(kind, out)[0];
      if batch {
        // Group only handles actually seen in order. Repeats, skips and
        // reversals start a new run, as does reaching the core's bound.
        out.extend([
          get(count),
          Op::W(W::I32Eqz),
          Op::W(W::If(BlockType::Empty)),
          get(point),
          set(start),
          Op::W(W::Else),
          get(last),
          int(1),
          Op::W(W::I32Add),
          get(point),
          Op::W(W::I32Ne),
          get(point),
          get(start),
          Op::W(W::I32Sub),
          int(256),
          Op::W(W::I32GeU),
          Op::W(W::I32Or),
          Op::W(W::If(BlockType::Empty)),
        ]);
        own.extend_line(line, start, last, at, out);
        out.extend([
          get(point),
          set(start),
          Op::W(W::End),
          Op::W(W::End),
          get(point),
          set(last),
        ]);
      } else {
        own.extend_line(line, point, point, at, out);
      }
      out.extend([get(count), int(1), Op::W(W::I32Add), set(count)]);
      out.extend([
        get(count),
        int(1),
        Op::W(W::I32Eq),
        Op::W(W::If(BlockType::Empty)),
        get(point),
        set(first),
        Op::W(W::End),
      ]);
      Ok(())
    })?;
    out.extend([get(count), int(2), Op::W(W::I32LtS)]);
    self.fail_if(code(Fault::ShortLine, at), out);
    if batch {
      self.extend_line(line, start, last, at, out);
    }
    out.push(get(line));
    Self::word("line_has_extent", out);
    out.extend([int(1), Op::W(W::I32Ne), Op::W(W::If(BlockType::Empty)), get(first)]);
    Self::word("place_thing", out);
    let owner = self.local(ValType::I32);
    out.push(set(owner));
    self.miss("too_short", ABOUT_THING, get(owner), int(0), at, out);
    out.extend([Op::W(W::End), get(line)]);
    Ok(Type::Thing(self.shared.world.kinds[LINE].kinds.clone()))
  }

  fn extend_line(&mut self, line: u32, first: u32, last: u32, at: Span, out: &mut Vec<Op>) {
    out.extend([get(line), get(first), get(last)]);
    Self::word("line_extend", out);
    let result = self.local(ValType::I32);
    out.push(set(result));
    self.unless_known(result, &Type::Place, Fault::Measured, at, out);
  }

  /// What it takes, and whether that is a list of these.
  fn takes(&self, file: usize, kind: &Expr) -> Done<(Type, bool)> {
    let world = self.shared.world;
    let (kind, several) = match &kind.kind {
      Kind::Index(what, of) if matches!(&what.kind, Kind::Name(name) if matches!(world.item(file, name), Some(Item::Known("Iterable")))) => {
        (&**of, true)
      }
      _ => (kind, false),
    };
    Ok((world.type_of(file, kind)?, several))
  }

  /// Ask a measurement of the schema, or one of the engine that is printed with
  /// it: `from` is the module that has it. Values are worked out in the order
  /// in which they are written.
  pub(super) fn measure(
    &mut self,
    (from, number): (&'static str, usize),
    values: &[Expr],
    named: &[(String, Expr)],
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    let world = self.shared.world;
    let (file, function) = (world.functions[number].file, &world.functions[number].function);
    let name = &function.name;
    let Some(returns) = function.returns.as_ref().filter(|_| world.schema == Some(file)) else {
      let text = format!("only a schema adds a measurement: write `[measure.{name}]` there");
      return Err(Problem::new(function.at, text));
    };
    let gives = world.type_of(file, returns)?;
    let all = &function.parameters;
    if values.len() > all.len() {
      let text = format!("`{name}` takes {} values, and here are {}", all.len(), values.len());
      return Err(Problem::new(at, text));
    }
    let mut written: Vec<(usize, &Expr)> = values.iter().enumerate().collect();
    for (word, value) in named {
      let Some(place) = all.iter().position(|one| one.name == *word) else {
        let near = hint(word, all.iter().map(|one| one.name.as_str()));
        return Err(Problem::new(value.at, format!("`{name}` has no `{word}`{near}")));
      };
      if written.iter().any(|known| known.0 == place) {
        return Err(Problem::new(value.at, format!("`{word}` is there twice")));
      }
      written.push((place, value));
    }
    if let Some((_, one)) = (0..)
      .zip(all)
      .find(|(place, _)| written.iter().all(|known| known.0 != *place))
    {
      return Err(Problem::new(at, format!("`{name}` needs `{}`", one.name)));
    }
    let mut given: Vec<(usize, Given, Span)> = Vec::new();
    for (count, &(place, value)) in written.iter().enumerate() {
      let (wanted, several) = self.takes(file, &all[place].kind)?;
      let what = format!("`{}` takes", all[place].name);
      let one = if several {
        // What stands without square brackets is worked out when the call
        // begins. If something else could go wrong before, a reader would not
        // see in which order.
        let source = if count + 1 < written.len() {
          self.source(value, out)?
        } else {
          self.stream(value, out)?
        };
        Given::Several(wanted, source, value)
      } else {
        self.fitting(value, &wanted, &what, out)?;
        let slots = self.keep(&wanted, out);
        Given::One(wanted, slots)
      };
      given.push((place, one, value.at));
    }
    given.sort_by_key(|one| one.0);
    let mut raws = Vec::new();
    for (_, one, at) in given {
      raws.push(match one {
        Given::One(kind, slots) => {
          self.wide(&kind, &slots, at, out);
          let slot = self.local(raw(&kind));
          out.push(set(slot));
          (slot, raw(&kind))
        }
        Given::Several(wanted, source, values) => {
          let what = format!("`{}` takes several", all[raws.len()].name);
          (self.list_out(&wanted, &source, values, &what, out)?, ValType::I32)
        }
      });
    }
    // Nobody should get the reason of something that went wrong before.
    Self::word("why", out);
    out.push(Op::W(W::Drop));
    out.extend(raws.iter().map(|one| get(one.0)));
    let answer = self.local(raw(&gives));
    let known = self.shared.measures.iter().position(|one| one.number == number);
    let known = known.unwrap_or_else(|| {
      self.shared.measures.push(Measure {
        from,
        number,
        name: name.clone(),
        takes: raws.iter().map(|one| one.1).collect(),
        gives: raw(&gives),
        at,
      });
      self.shared.measures.len() - 1
    });
    out.extend([Op::Measure(known), set(answer)]);
    self.unless_known(answer, &gives, Fault::Measured, at, out);
    self.back(&gives, answer, at, out)?;
    Ok(gives)
  }

  /// Call `near(Kind, to, within)`.
  pub(super) fn near(
    &mut self,
    mode: &str,
    values: &[Expr],
    named: &[(String, Expr)],
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    let (answer, of, owner) = self.search(mode, values, named, at, out)?;
    if owner.is_some() {
      return Err(Problem::new(at, "use once_per_pair=True directly in a for loop"));
    }
    let list = Type::List(Box::new(of));
    let gives = if mode == "near_if_covered" { list.maybe() } else { list };
    self.back(&gives, answer, at, out)?;
    Ok(gives)
  }

  pub(super) fn search(
    &mut self,
    mode: &str,
    values: &[Expr],
    named: &[(String, Expr)],
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<(u32, Type, Option<u32>)> {
    // A direct loop keeps the origin to test pair ownership without evaluating
    // it again.
    self.shared.used.calls.insert(mode.to_owned());
    let bad = || Problem::new(at, "write `near(…, …, …)`: a kind, a place or a thing, and a length");
    let [kind, to, within] = values else { return Err(bad()) };
    let once = match named {
      [] => false,
      [(key, option)] if matches!(mode, "near" | "near_pair") && key == "once_per_pair" => {
        let Kind::Bool(once) = option.kind else {
          return Err(Problem::new(option.at, "write once_per_pair=True or leave it out"));
        };
        once
      }
      _ => return Err(bad()),
    };
    let number = match &kind.kind {
      Kind::Name(name) if !self.hides(name) => match self.item(name) {
        Some(Item::Kind(number)) if *number > AREA => Some(*number),
        _ => None,
      },
      _ => None,
    };
    let number = number.ok_or_else(|| Problem::new(kind.at, "`near` takes a kind of the schema first"))?;
    let of = Type::Thing(self.shared.world.kinds[number].kinds.clone());
    let origin = self.value(to, out)?;
    if once && origin != of {
      return Err(Problem::new(
        to.at,
        "once_per_pair needs a thing of the kind being searched",
      ));
    }
    let word = match origin {
      Type::Place if mode == "near_if_covered" => "near_place_if_covered",
      Type::Thing(_) if mode == "near_if_covered" => "near_thing_if_covered",
      Type::Place if mode == "near_drawn" => "near_place_drawn",
      Type::Thing(_) if mode == "near_drawn" => "near_thing_drawn",
      Type::Place => "near_place",
      Type::Thing(_) if mode == "near_pair" => "near_pair",
      Type::Thing(_) => "near_thing",
      other => {
        let text = format!("`near` takes a place or a thing, and this is {}", other.shown());
        return Err(Problem::new(to.at, text));
      }
    };
    let [from, kinds, answer] = [(); 3].map(|()| self.local(ValType::I32));
    out.push(set(from));
    self.fitting(within, &Type::length(), "`near` takes", out)?;
    let far = self.keep(&Type::length(), out);
    self.wide(&Type::length(), &far, within.at, out);
    let far = self.local(ValType::F64);
    out.push(set(far));
    self.kinds_out(number, kinds, out);
    Self::word("why", out);
    out.extend([Op::W(W::Drop), get(from), get(kinds), get(far)]);
    Self::word(word, out);
    out.push(set(answer));
    self.unless_known(answer, &Type::List(Box::new(of.clone())), Fault::Reach, at, out);
    Ok((answer, of, once.then_some(from)))
  }

  /// Make a list of the engine with the numbers of all kinds that one covers.
  fn kinds_out(&mut self, kind: usize, list: u32, out: &mut Vec<Op>) {
    let left = self.local(ValType::I64);
    let covers = self.covers(kind);
    Self::word("list_new", out);
    out.extend([
      set(list),
      covers,
      set(left),
      Op::W(W::Block(BlockType::Empty)),
      Op::W(W::Loop(BlockType::Empty)),
      get(left),
      Op::W(W::I64Eqz),
      Op::W(W::BrIf(1)),
      get(list),
      get(left),
      Op::W(W::I64Ctz),
      Op::W(W::F64ConvertI64U),
    ]);
    Self::word("list_add", out);
    // Without its lowest bit.
    out.extend([
      Op::W(W::Drop),
      get(left),
      get(left),
      Op::W(W::I64Const(1)),
      Op::W(W::I64Sub),
      Op::W(W::I64And),
      set(left),
      Op::W(W::Br(0)),
      Op::W(W::End),
      Op::W(W::End),
    ]);
  }

  /// End the call with the reason that the measurement gave, if it does not
  /// know.
  pub(super) fn unless_known(&mut self, answer: u32, gives: &Type, unsaid: Fault, at: Span, out: &mut Vec<Op>) {
    let why = self.local(ValType::I32);
    out.extend(match raw(gives) {
      ValType::F64 => [get(answer), get(answer), Op::W(W::F64Ne)],
      _ => [get(answer), int(UNKNOWN), Op::W(W::I32Eq)],
    });
    out.push(Op::W(W::If(BlockType::Empty)));
    Self::word("why", out);
    out.extend([tee(why), int(0), Op::W(W::I32LtS)]);
    self.fail_if(code(unsaid, at), out);
    out.extend([
      int(code(Fault::Missing, at)),
      int(AS_SAID),
      int(ABOUT_THING),
      get(why),
      int(0),
      Op::Own(Own::Miss),
    ]);
    self.leave(out);
    out.push(Op::W(W::End));
  }

  /// End the call unless the number on the stack is 1.
  fn sound(&self, at: Span, out: &mut Vec<Op>) {
    out.push(Op::W(W::I32Eqz));
    self.fail_if(code(Fault::Measured, at), out);
  }

  /// Put a value as another module gets it.
  fn wide(&mut self, kind: &Type, slots: &[u32], at: Span, out: &mut Vec<Op>) {
    gets(slots, out);
    match kind {
      Type::Int => {
        self.as_float(at, out);
        let count = self.local(ValType::F64);
        out.push(set(count));
        self.is_whole(count, EXACT, out);
        out.push(Op::W(W::I32Eqz));
        self.fail_if(code(Fault::Whole, at), out);
        out.push(get(count));
      }
      Type::Float | Type::Quantity(_) => {
        out.extend([
          Op::W(W::F64Abs),
          float(f64::INFINITY),
          Op::W(W::F64Lt),
          Op::W(W::I32Eqz),
        ]);
        self.fail_if(code(Fault::NoNumber, at), out);
        gets(slots, out);
      }
      _ => {}
    }
  }

  /// Make a list of the engine, since no module sees the memory of another one.
  fn list_out(&mut self, wanted: &Type, source: &Source, values: &Expr, what: &str, out: &mut Vec<Op>) -> Done<u32> {
    let (list, at) = (self.local(ValType::I32), values.at);
    Self::word("list_new", out);
    out.push(set(list));
    self.walk(values, source, out, |own, kind, out| {
      // A list with nothing in it does not say of what.
      if *kind == Type::Unknown {
        return Ok(());
      }
      if !kind.fits(wanted) || (*kind == Type::Bool) != (*wanted == Type::Bool) {
        let hint = match (kind, wanted) {
          (Type::Int, Type::Float) => ". In Python they stay whole numbers: write `2.0` or `float(…)`",
          _ => "",
        };
        let text = format!("{what} {}, and here are {}{hint}", wanted.shown(), kind.shown());
        return Err(Problem::new(at, text));
      }
      let slots = own.slots(kind);
      store(&slots, out);
      own.wide(kind, &slots, at, out);
      let entry = own.local(ValType::F64);
      if raw(kind) == ValType::I32 {
        out.push(Op::W(W::F64ConvertI32S));
      }
      out.extend([set(entry), get(list), get(entry)]);
      Self::word("list_add", out);
      out.extend([int(1), Op::W(W::I32LtS)]);
      own.fail_if(code(Fault::Memory, at), out);
      Ok(())
    })?;
    Ok(list)
  }

  /// Put the value for an answer that is known.
  pub(super) fn back(&mut self, kind: &Type, answer: u32, at: Span, out: &mut Vec<Op>) -> Done {
    match kind {
      Type::Maybe(of) => {
        let (is, slots) = (self.local(ValType::I32), self.slots(of));
        out.extend(match raw(of) {
          ValType::F64 => [get(answer), float(f64::INFINITY), Op::W(W::F64Ne)],
          _ => [get(answer), int(NONE), Op::W(W::I32Ne)],
        });
        out.extend([tee(is), Op::W(W::If(BlockType::Empty))]);
        self.back(of, answer, at, out)?;
        store(&slots, out);
        out.extend([Op::W(W::End), get(is)]);
        gets(&slots, out);
      }
      Type::List(of) => {
        let count = self.local(ValType::I32);
        out.push(get(answer));
        Self::word("list_count", out);
        out.extend([tee(count), int(0), Op::W(W::I32GeS)]);
        self.sound(at, out);
        let times = self.local(ValType::I64);
        out.extend([get(count), Op::W(W::I64ExtendI32U), set(times)]);
        let source = Source::Measured(answer, times, (**of).clone(), at);
        let (list, _) = self.gathered(at, out, |own, out, work| own.each(&source, at, out, work))?;
        out.push(get(list));
      }
      _ => self.one_back(kind, answer, at, out),
    }
    Ok(())
  }

  /// The same for one value that is there.
  fn one_back(&mut self, kind: &Type, answer: u32, at: Span, out: &mut Vec<Op>) {
    match kind {
      Type::Float | Type::Quantity(_) => {
        out.extend([get(answer), Op::W(W::F64Abs), float(f64::INFINITY), Op::W(W::F64Lt)]);
      }
      Type::Int => {
        self.is_whole(answer, EXACT, out);
        self.sound(at, out);
        out.extend([get(answer), Op::W(W::I64TruncSatF64S)]);
        return;
      }
      Type::Bool => out.extend([get(answer), int(2), Op::W(W::I32LtU)]),
      Type::Thing(kinds) => self.is_one(kinds, answer, out),
      _ => out.extend([get(answer), int(0), Op::W(W::I32GeS)]),
    }
    self.sound(at, out);
    out.push(get(answer));
  }

  /// Whether a float is a whole number below some other.
  fn is_whole(&mut self, answer: u32, below: f64, out: &mut Vec<Op>) {
    out.extend([
      get(answer),
      Op::W(W::F64Trunc),
      get(answer),
      Op::W(W::F64Eq),
      get(answer),
      Op::W(W::F64Abs),
      float(below),
      Op::W(W::F64Lt),
      Op::W(W::I32And),
    ]);
  }

  /// Whether a number is that of a thing of this kind. The numbers of all kinds
  /// look the same.
  fn is_one(&mut self, kinds: &Kinds, answer: u32, out: &mut Vec<Op>) {
    let (tables, kind) = (self.local(ValType::I64), self.local(ValType::I32));
    let world = self.shared.world;
    out.push(Op::W(W::I64Const(0)));
    // A schema has no kind `Line`, but some that are lines.
    let all = match kinds.number() {
      base @ ..=AREA => (AREA + 1..world.kinds.len())
        .filter(|&one| world.kinds[one].kinds.is(base))
        .collect(),
      number => vec![number],
    };
    for one in all {
      let covers = self.covers(one);
      out.extend([covers, Op::W(W::I64Or)]);
    }
    out.push(set(tables));
    out.extend(covered(answer, tables, kind));
    // One that is not on the map has no kind.
    if [THING, LINE].contains(&kinds.number()) {
      out.extend([get(answer), int(MADE), Op::W(W::I32GeS), get(answer)]);
      Self::word("position_count", out);
      out.extend([int(1), Op::W(W::I32GtS), Op::W(W::I32And), Op::W(W::I32Or)]);
    }
  }

  /// Put one value of a list that a measurement gave.
  pub(super) fn entry(&mut self, list: u32, counter: u32, of: &Type, at: Span, out: &mut Vec<Op>) {
    let wide = self.local(ValType::F64);
    out.extend([get(list), get(counter), Op::W(W::I32WrapI64)]);
    Self::word("list_at", out);
    out.push(set(wide));
    if raw(of) == ValType::F64 {
      return self.one_back(of, wide, at, out);
    }
    self.is_whole(wide, f64::from(1u32 << 31), out);
    self.sound(at, out);
    let answer = self.local(ValType::I32);
    out.extend([get(wide), Op::W(W::I32TruncSatF64S), set(answer)]);
    self.one_back(of, answer, at, out);
  }
}

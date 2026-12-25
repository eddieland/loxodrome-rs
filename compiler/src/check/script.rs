//! What TypeScript asks of a list or a number and Python does not. Only a tree
//! from there can name these: no file in Python can import them.

use wasm_encoder::{Instruction as W, ValType};

use super::{Body, Done, Fault, Variable, code, float, get, gets, set, store, tee};
use crate::Problem;
use crate::ast::{Expr, Fold, Span};
use crate::code::{COUNT, Op, VALUES, at as offset};
use crate::types::Type;

const TWO_NOTHINGS: &str = "what this list holds can be `null` already, and then nobody could tell it from no value";

impl Body<'_, '_> {
  pub(super) fn of_script(&mut self, word: &str, values: &[Expr], at: Span, out: &mut Vec<Op>) -> Done<Type> {
    match (word, values) {
      ("$at" | "$maybe_at" | "$maybe_at_end", [list, place]) => self.pick(word, list, place, at, out),
      ("$first", [each]) => {
        let (found, of) = self.first(each, out)?;
        gets(&found, out);
        Ok(of.maybe())
      }
      ("$found", [each]) => {
        let (found, of) = self.first(each, out)?;
        out.extend([get(found[0]), Op::W(W::I32Eqz)]);
        self.fail_if(code(Fault::Index, at), out);
        gets(&found[1..], out);
        Ok(of)
      }
      ("$or", [one, other]) => self.or(one, other, at, out),
      ("$round", [value]) => self.half_up(value, at, out),
      _ => Err(Problem::new(at, format!("`{word}` gets other values"))),
    }
  }

  /// `list[at]`. Beyond both ends it stops, or there is none.
  fn pick(&mut self, word: &str, list: &Expr, place: &Expr, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let kind = self.value(list, out)?;
    let Some(of) = kind.holds().cloned() else {
      let text = format!("only a list has positions, and this is {}", kind.shown());
      return Err(Problem::new(list.at, text));
    };
    let list = self.keep(&kind, out)[0];
    let (number, count) = (self.local(ValType::I64), self.local(ValType::I64));
    self.fitting(place, &Type::Int, "a position in a list is", out)?;
    out.extend([
      set(number),
      get(list),
      Op::W(W::I32Load(offset(COUNT, 2))),
      Op::W(W::I64ExtendI32U),
      set(count),
    ]);
    if word == "$maybe_at_end" {
      out.extend([
        get(number),
        get(count),
        Op::W(W::I64Add),
        get(number),
        get(number),
        Op::W(W::I64Const(0)),
        Op::W(W::I64LtS),
        Op::W(W::Select),
        set(number),
      ]);
    }
    let address = self.local(ValType::I32);
    let mut read = vec![
      get(list),
      Op::W(W::I32Load(offset(VALUES, 2))),
      get(number),
      Op::W(W::I32WrapI64),
      Op::W(W::I32Const(of.stride())),
      Op::W(W::I32Mul),
      Op::W(W::I32Add),
      set(address),
    ];
    Self::load(address, 0, &of, &mut read);
    if word == "$at" {
      out.extend([get(number), get(count), Op::W(W::I64GeU)]);
      self.fail_if(code(Fault::Index, place.at), out);
      out.append(&mut read);
      return Ok(of);
    }
    if matches!(of, Type::Maybe(_)) {
      return Err(Problem::new(at, TWO_NOTHINGS));
    }
    out.extend([get(number), get(count), Op::W(W::I64LtU)]);
    self.depth += 1;
    self.join_both((&of, at, read), (&Type::Nothing, at, Vec::new()), at, out)
  }

  /// The first of `value for … in … if …`, behind whether there is one. It
  /// does not look at those that come later.
  fn first(&mut self, values: &Expr, out: &mut Vec<Op>) -> Done<(Vec<u32>, Type)> {
    let seen = self.local(ValType::I32);
    out.extend([Op::W(W::I32Const(0)), set(seen)]);
    let (mut found, mut of) = (Vec::new(), Type::Unknown);
    self.over(values, out, |own, kind, out| {
      if matches!(kind, Type::Maybe(_)) {
        return Err(Problem::new(values.at, TWO_NOTHINGS));
      }
      of = kind.clone();
      found = own.keep(kind, out);
      let end = own.loops.last().map_or(0, |ends| ends.0);
      out.extend([Op::W(W::I32Const(1)), set(seen), Op::W(W::Br(own.depth - end - 1))]);
      Ok(())
    })?;
    found.insert(0, seen);
    Ok((found, of))
  }

  /// `one ?? other`: 0 and `false` are values.
  fn or(&mut self, one: &Expr, other: &Expr, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let kind = self.value(one, out)?;
    let of = match &kind {
      Type::Maybe(of) => of,
      Type::Nothing => return self.value(other, out),
      _ => return Ok(kind),
    };
    let kept = self.keep(&kind, out);
    out.push(get(kept[0]));
    let (mut first, mut second) = (Vec::new(), Vec::new());
    gets(&kept[1..], &mut first);
    self.depth += 1;
    let two = self.value(other, &mut second)?;
    self.join_both((of, one.at, first), (&two, other.at, second), at, out)
  }

  /// `Math.round`: a half goes up, also below 0. Adding 0.5 and going down
  /// would make 1 of 0.49999999999999994.
  fn half_up(&mut self, value: &Expr, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let kind = self.value(value, out)?;
    match kind {
      Type::Int => return Ok(kind),
      Type::Float => {}
      _ => {
        let text = format!("`Math.round` takes a number, and this is {}", kind.shown());
        return Err(Problem::new(value.at, text));
      }
    }
    let (count, below) = (self.local(ValType::F64), self.local(ValType::F64));
    out.extend([
      tee(count),
      Op::W(W::F64Floor),
      tee(below),
      get(count),
      get(below),
      Op::W(W::F64Sub),
      float(0.5),
      Op::W(W::F64Ge),
      Op::W(W::F64ConvertI32U),
      Op::W(W::F64Add),
    ]);
    self.as_whole(at, out);
    Ok(Type::Int)
  }

  /// `list.reduce((so_far, one) => value, start)`. Without a start it begins
  /// with the first of them, and stops if there is none.
  pub(super) fn reduce(&mut self, fold: &Fold, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let source = self.source(&fold.list, out)?;
    let kind = self.shared.world.type_of(self.file, &fold.kind)?;
    let slots = self.slots(&kind);
    let seen = self.local(ValType::I32);
    if let Some(start) = &fold.start {
      self.fitting(start, &kind, "`reduce` begins with", out)?;
      store(&slots, out);
    }
    out.extend([Op::W(W::I32Const(i32::from(fold.start.is_some()))), set(seen)]);
    let (names, known) = (self.names.clone(), self.known.clone());
    let variable = Variable {
      kind: kind.clone(),
      slots: slots.clone(),
      line: at.line,
    };
    self.names.insert(fold.so_far.clone(), variable);
    self.forget(&fold.so_far);
    self.learn(fold.so_far.clone());
    self.each(&source, fold.list.at, out, |own, one, out| {
      own.unpack(&fold.target, one, out)?;
      let mut next = Vec::new();
      if fold.start.is_some() {
        own.fitting(&fold.value, &kind, "`reduce` goes on with", out)?;
        store(&slots, out);
        return Ok(());
      }
      own.depth += 1;
      own.fitting(&fold.value, &kind, "`reduce` goes on with", &mut next)?;
      let mut first = Vec::new();
      own.fitting(&fold.target, &kind, "`reduce` begins with", &mut first)?;
      own.depth -= 1;
      out.extend([get(seen), Op::W(W::If(wasm_encoder::BlockType::Empty))]);
      out.append(&mut next);
      store(&slots, out);
      out.push(Op::W(W::Else));
      out.append(&mut first);
      store(&slots, out);
      out.extend([Op::W(W::I32Const(1)), set(seen), Op::W(W::End)]);
      Ok(())
    })?;
    (self.names, self.known) = (names, known);
    out.extend([get(seen), Op::W(W::I32Eqz)]);
    self.fail_if(code(Fault::Empty, at), out);
    gets(&slots, out);
    Ok(kind)
  }
}

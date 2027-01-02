//! Both source languages walk the engine list directly. A swing holds
//! two reading handles and the change. Only ask for offsets on .length.

use wasm_encoder::BlockType;

use super::{Body, Done, Expr, Op, Source, Span, Type, ValType, W, float, get, int, set};
use crate::code::Helper;

#[derive(Clone, Copy)]
struct Extreme {
  first: u32,
  last: u32,
  value: u32,
}

impl Body<'_, '_> {
  pub(super) fn swings(&mut self, limit: &Expr, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    self.fitting(limit, &Type::length(), "`swings` takes", out)?;
    let limit = self.keep(&Type::length(), out)[0];
    out.extend([
      get(limit),
      float(0.),
      Op::W(W::F64Gt),
      get(limit),
      float(f64::INFINITY),
      Op::W(W::F64Lt),
      Op::W(W::I32And),
    ]);
    self.sound(at, out);

    let readings = self.along_answer("along_walk", &Type::List(Box::new(Type::Reading)), at, out);
    let times = self.local(ValType::I64);
    out.push(get(readings));
    Self::word("list_count", out);
    out.extend([
      Op::W(W::I64ExtendI32S),
      set(times),
      get(times),
      Op::W(W::I64Const(0)),
      Op::W(W::I64GtS),
    ]);
    self.sound(at, out);
    let source = Source::Measured(readings, times, Type::Reading, at);
    out.extend([int(4), int(Type::ProfileSwing.stride())]);
    let list = self.help(Helper::New, at, out);
    let direction = self.local(ValType::I32);
    let [low, high] = [f64::INFINITY, f64::NEG_INFINITY].map(|initial| {
      let value = self.local(ValType::F64);
      out.extend([float(initial), set(value)]);
      Extreme {
        first: self.local(ValType::I32),
        last: self.local(ValType::I32),
        value,
      }
    });
    out.extend([int(0), set(direction)]);
    let emit = |body: &mut Self, start: Extreme, end: Extreme, out: &mut Vec<Op>| {
      out.extend([
        get(start.last),
        get(end.first),
        get(end.value),
        get(start.value),
        Op::W(W::F64Sub),
      ]);
      body.add(list, &Type::ProfileSwing, at, out);
    };
    let moves = [(1, low, high), (-1, high, low)];
    self.each(&source, at, out, |body, _, out| {
      let here = body.local(ValType::I32);
      let value = body.local(ValType::F64);
      out.extend([set(here), get(here)]);
      body.reading("value", at, out)?;
      out.push(set(value));
      for (sign, start, end) in moves {
        // A move away from the tracked extreme closes the previous
        // swing, if any, and starts tracking the opposite extreme.
        let (a, b) = if sign > 0 {
          (value, start.value)
        } else {
          (start.value, value)
        };
        out.extend([
          get(direction),
          int(sign),
          Op::W(W::I32Ne),
          get(a),
          get(b),
          Op::W(W::F64Sub),
          get(limit),
          Op::W(W::F64Ge),
          Op::W(W::I32And),
          Op::W(W::If(BlockType::Empty)),
          get(direction),
          Op::W(W::If(BlockType::Empty)),
        ]);
        emit(body, end, start, out);
        out.extend([
          Op::W(W::End),
          int(sign),
          set(direction),
          get(here),
          set(end.first),
          get(here),
          set(end.last),
          get(value),
          set(end.value),
          Op::W(W::End),
        ]);
      }
      // Before the first move track both. Afterwards freeze the start.
      for (sign, _, end) in moves {
        let (a, b) = if sign > 0 {
          (value, end.value)
        } else {
          (end.value, value)
        };
        out.extend([
          get(direction),
          int(-sign),
          Op::W(W::I32Ne),
          get(a),
          get(b),
          Op::W(W::F64Ge),
          Op::W(W::I32And),
          Op::W(W::If(BlockType::Empty)),
          get(here),
          set(end.last),
          get(a),
          get(b),
          Op::W(W::F64Gt),
          Op::W(W::If(BlockType::Empty)),
          get(here),
          set(end.first),
          get(value),
          set(end.value),
          Op::W(W::End),
          Op::W(W::End),
        ]);
      }
      Ok(())
    })?;
    for (sign, start, end) in moves {
      out.extend([
        get(direction),
        int(sign),
        Op::W(W::I32Eq),
        Op::W(W::If(BlockType::Empty)),
      ]);
      emit(self, start, end, out);
      out.push(Op::W(W::End));
    }
    out.push(get(list));
    Ok(Type::List(Box::new(Type::ProfileSwing)))
  }

  pub(in crate::check) fn swing_field(&mut self, name: &str, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let slots = self.keep(&Type::ProfileSwing, out);
    let kind = match name {
      "start" | "end" => {
        out.push(get(slots[usize::from(name == "end")]));
        Type::Reading
      }
      "change" => {
        out.push(get(slots[2]));
        Type::length()
      }
      "length" => {
        for i in [1, 0] {
          out.push(get(slots[i]));
          self.reading("after", at, out)?;
        }
        out.push(Op::W(W::F64Sub));
        Type::length()
      }
      _ => return Err(self.unknown_word(&Type::ProfileSwing, name, at)),
    };
    self.shared.used.calls.insert(format!("ProfileSwing.{name}"));
    Ok(kind)
  }
}

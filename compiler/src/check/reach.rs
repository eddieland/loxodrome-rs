//! Exact transitive closure over a one-step expression. Ordinary compiled
//! property accesses retain their gaps, dependencies and piece checks.
use wasm_encoder::{BlockType, Instruction as W, ValType};

use super::loops::Source;
use super::{Body, Done, get, set, tee};
use crate::Problem;
use crate::ast::{Expr, Span};
use crate::code::{ABOUT_THING, COUNT, Helper, Op, at as offset};
use crate::types::Type;

const EMPTY: BlockType = BlockType::Empty;

fn int(value: i32) -> Op {
  Op::W(W::I32Const(value))
}

impl Body<'_, '_> {
  pub(super) fn reachable(
    &mut self,
    values: &[Expr],
    named: &[(String, Expr)],
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    self.shared.used.calls.insert("reachable".to_owned());
    let (start, neighbours, steps) = match (values, named) {
      ([start, next], []) => (start, next, None),
      ([start, next, limit], []) => (start, next, Some(limit)),
      ([start, next], [(name, limit)]) if name == "steps" => (start, next, Some(limit)),
      _ => {
        return Err(Problem::new(
          at,
          "write reachable(start, lambda one: one.links) with optional steps",
        ));
      }
    };
    let kind = self.value(start, out)?;
    if !matches!(kind, Type::Thing(_)) {
      return Err(Problem::new(start.at, "start reachable at a thing"));
    }
    let first = self.keep(&kind, out)[0];
    let left = self.local(ValType::I64);
    if let Some(limit) = steps {
      self.fitting(limit, &Type::Int, "the step limit is", out)?;
      out.extend([tee(left), W::I64Const(0).into(), W::I64LtS.into(), W::If(EMPTY).into()]);
      self.miss("cannot_measure", ABOUT_THING, get(first), int(0), at, out);
      out.push(W::End.into());
    }

    let seen = self.zeroed(1024, at, out);
    self.visit(seen, first, at, out);
    out.push(W::Drop.into());
    let [result, layer, next] = std::array::from_fn(|_| {
      out.extend([int(4), int(8)]);
      self.help(Helper::New, at, out)
    });
    out.push(get(first));
    self.add(layer, &kind, at, out);

    // Reuse both frontier lists. Sort the entire new layer before expanding
    // any of it, including before a read that could end the judgement.
    out.extend([Op::W(W::Block(EMPTY)), Op::W(W::Loop(EMPTY))]);
    let bill = self.pay(at, out);
    out.extend([get(next), int(0), W::I32Store(offset(COUNT, 2)).into()]);
    self.each(&Source::List(layer, kind.clone()), at, out, |own, item, out| {
      let here = own.local(ValType::I32);
      out.push(tee(here));
      let links = own.unary(neighbours, item, out)?;
      if !links.holds().is_some_and(|of| of.fits(item)) {
        return Err(Problem::new(
          neighbours.at,
          format!("give a list of {} neighbours", item.shown()),
        ));
      }
      let list = own.keep(&links, out)[0];
      // Even a literal [] has a known element type here.
      own.each(&Source::List(list, item.clone()), at, out, |own, _, out| {
        let other = own.local(ValType::I32);
        out.push(set(other));
        own.visit(seen, other, at, out);
        out.push(W::If(EMPTY).into());
        if steps.is_some() {
          out.extend([get(left), W::I64Eqz.into(), W::If(EMPTY).into()]);
          own.miss("cannot_measure", ABOUT_THING, get(here), int(0), at, out);
          out.push(W::End.into());
        }
        out.push(get(other));
        own.add(next, item, at, out);
        out.push(W::End.into());
        Ok(())
      })
    })?;
    out.extend([
      get(next),
      W::I32Load(offset(COUNT, 2)).into(),
      W::I32Eqz.into(),
      W::BrIf(1).into(),
    ]);
    if steps.is_some() {
      out.extend([get(left), W::I64Const(1).into(), W::I64Sub.into(), set(left)]);
    }
    self.order(next, &kind, at, out);
    self.each(&Source::List(next, kind.clone()), at, out, |own, item, out| {
      own.add(result, item, at, out);
      Ok(())
    })?;
    out.extend([get(layer), get(next), set(layer), set(next)]);
    bill.settle(out);
    out.extend([Op::W(W::Br(0)), W::End.into(), W::End.into(), get(result)]);
    Ok(Type::List(Box::new(kind)))
  }

  fn zeroed(&mut self, bytes: i32, at: Span, out: &mut Vec<Op>) -> u32 {
    out.push(int(bytes));
    let page = self.help(Helper::Alloc, at, out);
    out.extend([get(page), int(0), int(bytes), W::MemoryFill(0).into()]);
    page
  }

  /// Test and set membership, returning true on first discovery. A sparse
  /// bitmap splits a non-negative handle into 8 + 9 + 9 + 5 bits. No scan
  /// or assumption about the order, density or number of map rows.
  fn visit(&mut self, root: u32, thing: u32, at: Span, out: &mut Vec<Op>) {
    let [slot, page, mask, old] = std::array::from_fn(|_| self.local(ValType::I32));
    out.push(get(root));
    for shift in [23, 14, 5] {
      out.extend([
        get(thing),
        int(shift),
        W::I32ShrU.into(),
        int(511),
        W::I32And.into(),
        int(2),
        W::I32Shl.into(),
        W::I32Add.into(),
        tee(slot),
        W::I32Load(offset(0, 2)).into(),
      ]);
      if shift != 5 {
        out.extend([tee(page), W::I32Eqz.into(), W::If(EMPTY).into()]);
        let child = self.zeroed(2048, at, out);
        out.extend([
          get(slot),
          get(child),
          tee(page),
          W::I32Store(offset(0, 2)).into(),
          W::End.into(),
          get(page),
        ]);
      }
    }
    out.extend([
      set(old),
      get(slot),
      get(old),
      int(1),
      get(thing),
      W::I32Shl.into(),
      tee(mask),
      W::I32Or.into(),
      W::I32Store(offset(0, 2)).into(),
      get(old),
      get(mask),
      W::I32And.into(),
      W::I32Eqz.into(),
    ]);
  }
}

//! A stable merge of things by an optional reading and then by id.
//! All scratch space belongs to this judgement.
use wasm_encoder::{BlockType, Instruction as W, ValType};

use super::loops::Source;
use super::{Body, Done, float, get, set, tee};
use crate::Problem;
use crate::ast::{Expr, Kind, Span};
use crate::code::{ABOUT_THING, COUNT, FIRST, Helper, Op, VALUES, at as offset};
use crate::helpers::ORDERING;
use crate::types::Type;

impl Body<'_, '_> {
  pub(super) fn unary(&mut self, f: &Expr, kind: &Type, out: &mut Vec<Op>) -> Done<Type> {
    let Kind::Lambda(names, body) = &f.kind else {
      return Err(Problem::new(f.at, "write a lambda taking one thing"));
    };
    let [(name, at)] = names.as_slice() else {
      return Err(Problem::new(f.at, "this lambda takes one thing"));
    };
    let saved = (self.names.clone(), self.known.clone(), self.hints.clone());
    self.names.remove(name);
    self.hints.remove(name);
    self.forget(name);
    self.unpack(
      &Expr {
        at: *at,
        kind: Kind::Name(name.clone()),
      },
      kind,
      out,
    )?;
    let result = self.value(body, out);
    (self.names, self.known, self.hints) = saved;
    result
  }

  pub(super) fn in_order(
    &mut self,
    values: &[Expr],
    named: &[(String, Expr)],
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    self.shared.used.calls.insert("in_order".to_owned());
    let (list, key) = match (values, named) {
      ([list], []) => (list, None),
      ([list, key], []) => (list, Some(key)),
      ([list], [(name, key)]) if name == "key" => (list, Some(key)),
      _ => {
        return Err(Problem::new(
          at,
          "write in_order(things) or in_order(things, lambda one: reading)",
        ));
      }
    };
    let kind = self.value(list, out)?;
    let Some(of @ Type::Thing(_)) = kind.holds() else {
      return Err(Problem::new(list.at, "in_order takes a list of things"));
    };
    let source = Source::List(self.keep(&kind, out)[0], of.clone());
    // Read each key exactly once in input order, even for a singleton.
    let (made, entry) = self.gathered(at, out, |own, out, add| {
      own.each(&source, at, out, |own, item, out| {
        if let Some(key) = key {
          let thing = own.local(ValType::I32);
          out.extend([tee(thing), get(thing)]);
          // Non-finite quantities can stop inside a helper, before the
          // ordinary key check below. Save the previous key for nesting.
          let saved = (own.shared.checked_units && own.shared.world.orders).then(|| {
            let saved = own.local(ValType::I32);
            out.extend([
              W::GlobalGet(ORDERING).into(),
              set(saved),
              get(thing),
              W::GlobalSet(ORDERING).into(),
            ]);
            saved
          });
          let by = own.unary(key, item, out)?;
          if let Some(saved) = saved {
            out.extend([get(saved), W::GlobalSet(ORDERING).into()]);
          }
          if !by.has_order() {
            return Err(Problem::new(key.at, "order by a number or quantity"));
          }
          if by != Type::Int {
            // One comparison rejects NaN and both infinities before the merge.
            let value = own.local(ValType::F64);
            out.extend([
              tee(value),
              W::F64Abs.into(),
              float(f64::INFINITY),
              W::F64Lt.into(),
              W::I32Eqz.into(),
              W::If(BlockType::Empty).into(),
            ]);
            own.miss(
              "arithmetic",
              ABOUT_THING,
              get(thing),
              W::I32Const(0).into(),
              key.at,
              out,
            );
            out.extend([W::End.into(), get(value)]);
          }
          add(own, &Type::Tuple(vec![item.clone(), by]), out)
        } else {
          add(own, item, out)
        }
      })
    })?;
    self.order(made, &entry, at, out);
    if key.is_some() {
      let (plain, _) = self.gathered(at, out, |own, out, add| {
        own.each(&Source::List(made, entry), at, out, |own, _, out| {
          out.push(W::Drop.into());
          add(own, of, out)
        })
      })?;
      out.push(get(plain));
    } else {
      out.push(get(made));
    }
    Ok(Type::List(Box::new(of.clone())))
  }

  /// Merge runs of 1, 2, 4, ... records. Cursors are byte addresses.
  pub(super) fn order(&mut self, list: u32, entry: &Type, at: Span, out: &mut Vec<Op>) {
    let [base, end, size, width, left, middle, right, stop, dest, a, b, bill] =
      std::array::from_fn(|_| self.local(ValType::I32));
    let cost = self.local(ValType::I64);
    let stride = entry.stride();
    macro_rules! emit {
      ($($op:expr),* $(,)?) => { out.extend::<[Op; _]>([$(Op::from($op)),*]) };
    }
    use W::{Block, Br, BrIf, Else, End, I32Add, I32Const as int, I32GeU, I32Load as load, If, Loop};
    let empty = BlockType::Empty;
    emit!(
      get(list),
      load(offset(COUNT, 2)),
      tee(bill),
      int(1),
      W::I32GtU,
      If(empty),
      get(list),
      load(offset(VALUES, 2)),
      tee(base),
      get(bill),
      int(stride),
      W::I32Mul,
      tee(size),
      I32Add,
      set(end),
      get(size),
    );
    let scratch = self.help(Helper::Alloc, at, out);
    emit!(
      int(stride),
      set(width),
      Block(empty),
      Loop(empty),
      get(width),
      get(size),
      I32GeU,
      BrIf(1),
      // Pay for a whole pass including at most one precedes per output.
      get(bill),
      W::I64ExtendI32U,
      W::I64Const(12),
      W::I64Mul,
      set(cost),
    );
    self.pay_all(cost, at, out);
    emit!(
      get(scratch),
      set(dest),
      get(base),
      set(left),
      Block(empty),
      Loop(empty),
      get(left),
      get(end),
      I32GeU,
      BrIf(1),
    );
    for (from, to) in [(left, middle), (middle, stop)] {
      emit!(
        get(from),
        get(width),
        I32Add,
        tee(to),
        get(end),
        I32GeU,
        If(empty),
        get(end),
        set(to),
        End
      );
    }
    // Take the right head only when strictly earlier. Never load an exhausted
    // run.
    let test = BlockType::Result(ValType::I32);
    emit!(
      get(middle),
      set(right),
      Block(empty),
      Loop(empty),
      get(left),
      get(middle),
      I32GeU,
      If(test),
      get(right),
      get(stop),
      I32GeU,
      BrIf(2), // Finished both runs. Resume at stop, the next pair.
      int(1),
      Else,
      get(right),
      get(stop),
      I32GeU,
      If(test),
      int(0),
      Else,
    );
    if let Type::Tuple(fields) = entry {
      let key = offset(8, 3);
      let (read, eq, lt) = if fields[1] == Type::Int {
        (W::I64Load(key), W::I64Eq, W::I64LtS)
      } else {
        (W::F64Load(key), W::F64Eq, W::F64Lt)
      };
      emit!(get(right), read.clone(), get(left), read.clone(), eq, If(test));
      emit!(
        get(right),
        load(offset(0, 2)),
        set(a),
        get(left),
        load(offset(0, 2)),
        set(b)
      );
      compare_ids(a, b, out);
      emit!(Else, get(right), read.clone(), get(left), read, lt, End);
    } else {
      emit!(
        get(right),
        load(offset(0, 2)),
        set(a),
        get(left),
        load(offset(0, 2)),
        set(b)
      );
      compare_ids(a, b, out);
    }
    emit!(
      End,
      End,
      If(empty),
      get(dest),
      get(right),
      int(stride),
      W::MemoryCopy { src_mem: 0, dst_mem: 0 },
      get(right),
      int(stride),
      I32Add,
      set(right),
      Else,
      get(dest),
      get(left),
      int(stride),
      W::MemoryCopy { src_mem: 0, dst_mem: 0 },
      get(left),
      int(stride),
      I32Add,
      set(left),
      End,
      get(dest),
      int(stride),
      I32Add,
      set(dest),
      Br(0),
      End,
      End,
      get(stop),
      set(left),
      Br(0),
      End,
      End,
      get(base),
      get(scratch),
      get(size),
      W::MemoryCopy { src_mem: 0, dst_mem: 0 },
      get(width),
      get(width),
      I32Add,
      set(width),
      Br(0),
      End,
      End,
      End,
    );
  }
}

// precedes(judged, other) also claims a symmetric pair. Put the judged
// thing second so sorting never reports a missing owner on a selection.
fn compare_ids(a: u32, b: u32, out: &mut Vec<Op>) {
  out.extend([
    get(a),
    get(b),
    W::I32Eq.into(),
    W::If(BlockType::Result(ValType::I32)).into(),
    W::I32Const(0).into(),
    W::Else.into(),
    get(a),
    W::I32Const(0).into(),
    W::I32Load(offset(FIRST, 2)).into(),
    W::I32Eq.into(),
    W::If(BlockType::Result(ValType::I32)).into(),
    get(b),
    get(a),
  ]);
  out.push(Op::Word(crate::words::number("precedes")));
  out.extend([W::I32Eqz.into(), W::Else.into(), get(a), get(b)]);
  out.push(Op::Word(crate::words::number("precedes")));
  out.extend([Op::W(W::End), Op::W(W::End)]);
}

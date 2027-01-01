//! Loops, and everything that goes through a list.

use wasm_encoder::{BlockType, Instruction as W, ValType};

use super::{Body, Done, Fault, code, get, gets, set, store, tee};
use crate::Problem;
use crate::ast::{Expr, Kind, Span, Statement};
use crate::code::{COUNT, Helper, Op, VALUES, at as offset};
use crate::types::{Table, Type, View};

/// What a loop goes through.
pub(super) enum Source {
  /// Start and count in locals, and the step.
  Range(u32, u32, i64),
  /// A list, and what it holds.
  List(u32, Type),
  /// The last is how many entries there were when Python began to read, if
  /// that was before the loop.
  Table(u32, Box<Table>, Option<u32>),
  /// The address of each row of this many bytes.
  Rows(u32, i32),
  /// With numbers from a start on.
  Counted(Option<(u32, Span)>, Box<Self>),
  /// With the place of `strict=True`, if it is there.
  Zip(Vec<Self>, Option<Span>),
  /// From the last to the first. The local holds how many there are.
  Back(u32, Box<Self>),
  /// Its number in the engine and how many it has, in locals. What a
  /// measurement gave, and the place where it was asked.
  Measured(u32, u32, Type, Span),
  /// A direct loop over near reads one result at a time, without counting.
  Nearby(u32, u32, Type),
}

impl Source {
  /// The lists that have to end together, if this is a `zip` that says so.
  fn strict(&self) -> Option<(&[Self], Span)> {
    match self {
      Self::Zip(all, strict) => strict.map(|at| (all.as_slice(), at)),
      Self::Counted(_, of) => of.strict(),
      _ => None,
    }
  }
}

impl Body<'_, '_> {
  pub(super) fn repeat(&mut self, condition: &Expr, body: &[Statement], at: Span, out: &mut Vec<Op>) -> Done {
    self.forget_stored(body, None);
    let before = self.known.clone();
    out.extend([Op::W(W::Block(BlockType::Empty)), Op::W(W::Loop(BlockType::Empty))]);
    self.depth += 2;
    self.loops.push((self.depth - 2, self.depth - 1));
    let bill = self.pay(at, out);
    let forever = matches!(condition.kind, Kind::Bool(true));
    let mut no = Default::default();
    if !forever {
      let yes;
      (yes, no) = self.asks(condition, out)?;
      out.extend([Op::W(W::I32Eqz), Op::W(W::BrIf(1))]);
      self.learn_all(yes);
    }
    self.block(body, out)?;
    if self.known.is_some() {
      out.push(Op::W(W::Br(0)));
    }
    bill.settle(out);
    self.loops.pop();
    self.depth -= 2;
    out.extend([Op::W(W::End), Op::W(W::End)]);
    self.known = before;
    if !leaves(body) {
      self.learn_all(no);
      if forever {
        out.push(Op::W(W::Unreachable));
        self.known = None;
      }
    }
    Ok(())
  }

  pub(super) fn go_through(&mut self, target: &Expr, list: &Expr, body: &[Statement], out: &mut Vec<Op>) -> Done {
    self.forget_stored(body, Some(target));
    let before = self.known.clone();
    let mut owner = None;
    let source = if let Kind::Call(function, values, named) = &list.kind
      && let Kind::Name(name) = &function.kind
      && !self.hides(name)
      && let Some(crate::world::Item::Known(mode @ ("near" | "near_drawn"))) = self.item(name)
    {
      let mode = if name == " near" { "near_pair" } else { mode };
      self.search(mode, values, named, list.at, out).map(|(list, of, from)| {
        owner = from;
        Source::Nearby(list, self.local(ValType::F64), of)
      })
    } else {
      self.source(list, out)
    };
    if self.lenient && source.is_err() {
      self.block(body, out)?;
      self.known = before;
      return Ok(());
    }
    let source = source?;
    self.each(&source, list.at, out, |own, kind, out| {
      if let Some(from) = owner {
        // Test before binding the loop variable. A skipped neighbour never
        // becomes the target.
        let other = own.local(ValType::I32);
        out.extend([set(other), get(from), get(other)]);
        Self::word("precedes", out);
        out.extend([Op::W(W::I32Eqz), Op::W(W::BrIf(0)), get(other)]);
      }
      own.unpack(target, kind, out)?;
      own.block(body, out)
    })?;
    self.known = before;
    Ok(())
  }

  /// Do something for each value of a source. The value lies on the stack.
  pub(super) fn each(
    &mut self,
    source: &Source,
    at: Span,
    out: &mut Vec<Op>,
    work: impl FnOnce(&mut Self, &Type, &mut Vec<Op>) -> Done,
  ) -> Done {
    let counter = self.local(ValType::I64);
    let mut began = Vec::new();
    self.begin(source, &mut began, out);
    out.extend([
      Op::W(W::I64Const(0)),
      set(counter),
      Op::W(W::Block(BlockType::Empty)),
      Op::W(W::Loop(BlockType::Empty)),
    ]);
    self.depth += 3;
    self.loops.push((self.depth - 3, self.depth - 1));
    if !began.is_empty() {
      self.unchanged(source, &mut began.into_iter(), counter, at, out);
    }
    if let Source::Nearby(list, item, _) = source {
      out.extend([get(*list), get(counter), Op::W(W::I32WrapI64)]);
      Self::word("list_at", out);
      out.extend([tee(*item), get(*item), Op::W(W::F64Ne)]);
    } else {
      out.push(get(counter));
      self.times(source, out);
      out.push(Op::W(W::I64GeU));
    }
    if let Some((all, strict)) = source.strict() {
      // All of them have to be at their end.
      out.push(Op::W(W::If(BlockType::Empty)));
      for one in all {
        out.push(get(counter));
        self.times(one, out);
        out.push(Op::W(W::I64LtU));
        self.fail_if(code(Fault::Unequal, strict), out);
      }
      out.extend([Op::W(W::Br(2)), Op::W(W::End)]);
    } else {
      out.push(Op::W(W::BrIf(1)));
    }
    let bill = self.pay(at, out);
    out.push(Op::W(W::Block(BlockType::Empty)));
    let kind = self.one_of(source, counter, out);
    work(self, &kind, out)?;
    bill.settle(out);
    self.loops.pop();
    self.depth -= 3;
    out.extend([
      Op::W(W::End),
      get(counter),
      Op::W(W::I64Const(1)),
      Op::W(W::I64Add),
      set(counter),
      Op::W(W::Br(0)),
      Op::W(W::End),
      Op::W(W::End),
    ]);
    Ok(())
  }

  /// Remember how many entries each dict has, in the order of the source.
  fn begin(&mut self, source: &Source, began: &mut Vec<u32>, out: &mut Vec<Op>) {
    match source {
      Source::Table(_, _, Some(known)) => began.push(*known),
      Source::Table(list, _, None) if self.shared.fills => began.push(self.size_now(*list, out)),
      Source::Counted(_, of) => self.begin(of, began, out),
      Source::Zip(all, _) => all.iter().for_each(|one| self.begin(one, began, out)),
      _ => {}
    }
  }

  /// Python begins to read each dict of this source now, and not at the loop.
  fn mark(&mut self, source: &mut Source, out: &mut Vec<Op>) {
    match source {
      Source::Table(list, _, known @ None) if self.shared.fills => *known = Some(self.size_now(*list, out)),
      Source::Counted(_, of) => self.mark(of, out),
      Source::Zip(all, _) => all.iter_mut().for_each(|one| self.mark(one, out)),
      _ => {}
    }
  }

  fn size_now(&mut self, list: u32, out: &mut Vec<Op>) -> u32 {
    let count = self.local(ValType::I32);
    out.extend([get(list), Op::W(W::I32Load(offset(COUNT, 2))), set(count)]);
    count
  }

  /// End the call where Python says that a dict changed its size: when it is
  /// asked for the next value, also after the last one. An entry never goes
  /// away, so the count tells it.
  fn unchanged(
    &mut self,
    source: &Source,
    began: &mut impl Iterator<Item = u32>,
    counter: u32,
    at: Span,
    out: &mut Vec<Op>,
  ) {
    match source {
      Source::Table(list, ..) => {
        let Some(count) = began.next() else { return };
        out.extend([
          get(*list),
          Op::W(W::I32Load(offset(COUNT, 2))),
          get(count),
          Op::W(W::I32Ne),
        ]);
        self.fail_if(code(Fault::Changed, at), out);
      }
      Source::Counted(_, of) => self.unchanged(of, began, counter, at, out),
      Source::Zip(all, _) => {
        // Python asks nobody after the first that has ended.
        out.push(Op::W(W::Block(BlockType::Empty)));
        for one in all {
          self.unchanged(one, began, counter, at, out);
          out.push(get(counter));
          self.times(one, out);
          out.extend([Op::W(W::I64GeU), Op::W(W::BrIf(0))]);
        }
        out.push(Op::W(W::End));
      }
      _ => {}
    }
  }

  /// How many values there are. A list is asked again in each round, since the
  /// loop can add to it.
  fn times(&mut self, source: &Source, out: &mut Vec<Op>) {
    match source {
      Source::Nearby(..) => unreachable!("a direct search loop never counts"),
      Source::Range(_, times, _) | Source::Back(times, _) | Source::Measured(_, times, ..) => out.push(get(*times)),
      Source::List(list, _) | Source::Table(list, ..) | Source::Rows(list, _) => {
        out.extend([get(*list), Op::W(W::I32Load(offset(COUNT, 2))), Op::W(W::I64ExtendI32U)])
      }
      Source::Counted(_, of) => self.times(of, out),
      Source::Zip(all, _) => {
        let least = self.local(ValType::I64);
        out.extend([Op::W(W::I64Const(-1)), set(least)]);
        for one in all {
          let times = self.local(ValType::I64);
          self.times(one, out);
          out.extend([
            tee(times),
            get(least),
            get(times),
            get(least),
            Op::W(W::I64LtU),
            Op::W(W::Select),
            set(least),
          ]);
        }
        out.push(get(least));
      }
    }
  }

  /// Put one value on the stack.
  fn one_of(&mut self, source: &Source, counter: u32, out: &mut Vec<Op>) -> Type {
    match source {
      Source::Range(from, _, step) => {
        out.extend([
          get(*from),
          get(counter),
          Op::W(W::I64Const(*step)),
          Op::W(W::I64Mul),
          Op::W(W::I64Add),
        ]);
        Type::Int
      }
      Source::Table(list, table, _) => {
        let row = table.row();
        let (from, kind) = match table.view {
          View::Table | View::Keys => (0, &table.key),
          View::Values => (table.key.stride(), &table.value),
          View::Items => (0, &row),
        };
        self.element(*list, counter, row.stride(), from, kind, out);
        kind.clone()
      }
      Source::List(list, of) => {
        self.element(*list, counter, of.stride(), 0, of, out);
        of.clone()
      }
      Source::Rows(list, stride) => {
        let address = Self::place_of(self.local(ValType::I32), *list, counter, *stride, out);
        out.push(get(address));
        Type::Place
      }
      Source::Nearby(_, item, of) => {
        out.extend([get(*item), Op::W(W::I32TruncSatF64S)]);
        of.clone()
      }
      Source::Measured(list, _, of, at) => {
        self.entry(*list, counter, of, *at, out);
        of.clone()
      }
      Source::Counted(from, of) => {
        out.push(get(counter));
        if let Some((from, at)) = from {
          out.push(get(*from));
          self.whole(Helper::Add, *at, out);
        }
        Type::Tuple(vec![Type::Int, self.one_of(of, counter, out)])
      }
      Source::Zip(all, _) => Type::Tuple(all.iter().map(|one| self.one_of(one, counter, out)).collect()),
      Source::Back(times, of) => {
        let from_end = self.local(ValType::I64);
        out.extend([
          get(*times),
          Op::W(W::I64Const(1)),
          Op::W(W::I64Sub),
          get(counter),
          Op::W(W::I64Sub),
          set(from_end),
        ]);
        self.one_of(of, from_end, out)
      }
    }
  }

  fn element(&mut self, list: u32, counter: u32, stride: i32, from: i32, of: &Type, out: &mut Vec<Op>) {
    let address = Self::place_of(self.local(ValType::I32), list, counter, stride, out);
    Self::load(address, from, of, out);
  }

  fn place_of(address: u32, list: u32, counter: u32, stride: i32, out: &mut Vec<Op>) -> u32 {
    out.extend([
      get(list),
      Op::W(W::I32Load(offset(VALUES, 2))),
      get(counter),
      Op::W(W::I32WrapI64),
      Op::W(W::I32Const(stride)),
      Op::W(W::I32Mul),
      Op::W(W::I32Add),
      set(address),
    ]);
    address
  }

  /// Work out what stands after `in`, once.
  pub(super) fn source(&mut self, list: &Expr, out: &mut Vec<Op>) -> Done<Source> {
    self
      .source_or_text(list, out)?
      .ok_or_else(|| super::text_problem(list.at))
  }

  /// Only membership accepts text. Leave its handle on the stack
  /// instead of making a loop. Evaluate the right operand just once.
  pub(super) fn source_or_text(&mut self, list: &Expr, out: &mut Vec<Op>) -> Done<Option<Source>> {
    if let Kind::Call(function, values, named) = &list.kind
      && let Kind::Name(name) = &function.kind
      && self.is_built_in(name)
    {
      match (name.as_str(), values.as_slice(), named.as_slice()) {
        ("range", [_] | [_, _] | [_, _, _], []) => return self.range(values, out).map(Some),
        ("enumerate", [inner], _) | ("enumerate", [inner, _], []) => {
          let of = Box::new(self.source(inner, out)?);
          let start = match (values.get(1), named.as_slice()) {
            (Some(start), _) => Some(start),
            (None, []) => None,
            (None, [(word, start)]) if word == "start" => Some(start),
            _ => return Err(Problem::new(list.at, "`enumerate` takes a list and `start=`")),
          };
          let start = match start {
            None => None,
            Some(start) => {
              self.fitting(start, &Type::Int, "the start is", out)?;
              Some((self.keep(&Type::Int, out)[0], start.at))
            }
          };
          let mut source = Source::Counted(start, of);
          self.mark(&mut source, out);
          return Ok(Some(source));
        }
        ("zip", [_, _, ..], _) => {
          let strict = match named.as_slice() {
            [] => false,
            [
              (
                word,
                Expr {
                  kind: Kind::Bool(strict),
                  ..
                },
              ),
            ] if word == "strict" => *strict,
            _ => {
              return Err(Problem::new(
                list.at,
                "`zip` takes lists, and `strict=True` or `strict=False`",
              ));
            }
          };
          let all: Vec<Source> = values.iter().map(|one| self.source(one, out)).collect::<Done<_>>()?;
          if all.iter().any(|one| one.strict().is_some()) {
            let text = "a compiled rule has `zip(…, strict=True)` only outside. Make a list of it: `list(zip(…))`";
            return Err(Problem::new(list.at, text));
          }
          let mut source = Source::Zip(all, strict.then_some(list.at));
          self.mark(&mut source, out);
          return Ok(Some(source));
        }
        ("reversed", [inner], []) => {
          let of = Box::new(self.source(inner, out)?);
          if !matches!(*of, Source::Range(..) | Source::List(..)) {
            let text = "only a list or a range can be turned round. Make a list of it: `list(…)`";
            return Err(Problem::new(inner.at, text));
          }
          self.times(&of, out);
          let times = self.keep(&Type::Int, out)[0];
          return Ok(Some(Source::Back(times, of)));
        }
        _ => {}
      }
    }
    if let Kind::Each(_) = &list.kind {
      let text = "put this in square brackets. Without them Python works out each value only when it is asked for";
      return Err(Problem::new(list.at, text));
    }
    let kind = self.value(list, out)?;
    match kind {
      Type::Text | Type::Choice(_) => Ok(None),
      Type::Table(table) => Ok(Some(Source::Table(self.keep(&Type::Place, out)[0], table, None))),
      Type::List(of) | Type::Links(of) => {
        let slots = self.keep(&Type::Place, out);
        Ok(Some(Source::List(slots[0], *of)))
      }
      Type::Tuple(kinds) => {
        let (made, of) = self.gather(&kinds, list.at, out)?;
        Ok(Some(Source::List(made, of)))
      }
      other => Err(Problem::new(
        list.at,
        format!("a loop goes through a list or a range, and this is {}", other.shown()),
      )),
    }
  }

  fn range(&mut self, values: &[Expr], out: &mut Vec<Op>) -> Done<Source> {
    let step = match values.get(2) {
      None => 1,
      Some(Expr {
        kind: Kind::Int(step), ..
      }) if *step != 0 => *step,
      Some(other) => {
        return Err(Problem::new(
          other.at,
          "the step of a compiled rule is a number such as 2 or -1",
        ));
      }
    };
    let (from, to, times) = (
      self.local(ValType::I64),
      self.local(ValType::I64),
      self.local(ValType::I64),
    );
    if values.len() == 1 {
      out.push(Op::W(W::I64Const(0)));
    } else {
      self.fitting(&values[0], &Type::Int, "a range starts with", out)?;
    }
    out.push(set(from));
    self.fitting(
      &values[usize::from(values.len() > 1)],
      &Type::Int,
      "a range ends with",
      out,
    )?;
    out.push(set(to));
    // (to - from - 1) / step + 1 without signs, and 0 if nothing lies between.
    let (high, low) = if step > 0 { (to, from) } else { (from, to) };
    out.extend([
      get(high),
      get(low),
      Op::W(W::I64Sub),
      Op::W(W::I64Const(1)),
      Op::W(W::I64Sub),
      Op::W(W::I64Const(step.unsigned_abs() as i64)),
      Op::W(W::I64DivU),
      Op::W(W::I64Const(1)),
      Op::W(W::I64Add),
      Op::W(W::I64Const(0)),
      get(high),
      get(low),
      Op::W(W::I64GtS),
      Op::W(W::Select),
      set(times),
    ]);
    Ok(Source::Range(from, times, step))
  }

  /// Go through a list, or through `value for name in list if condition`.
  pub(super) fn over(
    &mut self,
    values: &Expr,
    out: &mut Vec<Op>,
    work: impl FnOnce(&mut Self, &Type, &mut Vec<Op>) -> Done,
  ) -> Done {
    let source = self.stream(values, out)?;
    self.walk(values, &source, out, work)
  }

  /// The first half of [`Self::over`]: what Python works out before it looks at
  /// the next value of the call.
  pub(super) fn stream(&mut self, values: &Expr, out: &mut Vec<Op>) -> Done<Source> {
    match &values.kind {
      Kind::Each(each) => {
        // Python begins to read here, before the next value of the call.
        let mut source = self.source(&each.list, out)?;
        self.mark(&mut source, out);
        Ok(source)
      }
      _ => self.source(values, out),
    }
  }

  /// The second half: the loop. The names of `for … in` hold only inside.
  pub(super) fn walk(
    &mut self,
    values: &Expr,
    source: &Source,
    out: &mut Vec<Op>,
    work: impl FnOnce(&mut Self, &Type, &mut Vec<Op>) -> Done,
  ) -> Done {
    let Kind::Each(each) = &values.kind else {
      return self.each(source, values.at, out, work);
    };
    let (names, known, hints) = (self.names.clone(), self.known.clone(), self.hints.clone());
    let mut inside = std::collections::HashSet::new();
    super::targets(&each.target, &mut inside);
    for name in &inside {
      self.names.remove(name);
      self.hints.remove(name);
      self.forget(name);
    }
    let done = self.each(source, each.list.at, out, |own, kind, out| {
      own.unpack(&each.target, kind, out)?;
      if let Some(condition) = &each.condition {
        let (yes, _) = own.truth(condition, false, out)?;
        out.extend([Op::W(W::I32Eqz), Op::W(W::BrIf(0))]);
        own.learn_all(yes);
      }
      let kind = own.value(&each.value, out)?;
      work(own, &kind, out)
    });
    let learned = std::mem::replace(&mut self.hints, hints);
    for (name, kind) in learned {
      if !inside.contains(&name) {
        self.hints.insert(name, kind);
      }
    }
    (self.names, self.known) = (names, known);
    done
  }

  /// Make a list of everything that comes. Returns it with what it holds.
  pub(super) fn collect(&mut self, values: &Expr, out: &mut Vec<Op>) -> Done<(u32, Type)> {
    let source = self.stream(values, out)?;
    self.gathered(values.at, out, |own, out, work| own.walk(values, &source, out, work))
  }

  /// A list the other way round.
  pub(super) fn turned(&mut self, list: u32, of: Type, at: Span, out: &mut Vec<Op>) -> Done<(u32, Type)> {
    let of = Box::new(Source::List(list, of));
    self.times(&of, out);
    let source = Source::Back(self.keep(&Type::Int, out)[0], of);
    self.gathered(at, out, |own, out, work| own.each(&source, at, out, work))
  }

  pub(super) fn gathered(
    &mut self,
    at: Span,
    out: &mut Vec<Op>,
    go: impl FnOnce(&mut Self, &mut Vec<Op>, &mut dyn FnMut(&mut Self, &Type, &mut Vec<Op>) -> Done) -> Done,
  ) -> Done<(u32, Type)> {
    let list = self.local(ValType::I32);
    let mut inside = Vec::new();
    let mut of = Type::Unknown;
    go(self, &mut inside, &mut |own, kind, out| {
      of = kind.clone();
      own.add(list, kind, at, out);
      Ok(())
    })?;
    out.extend([Op::W(W::I32Const(4)), Op::W(W::I32Const(of.stride()))]);
    let made = self.help(Helper::New, at, out);
    out.extend([get(made), set(list)]);
    out.append(&mut inside);
    Ok((list, of))
  }

  /// Add the value on the stack to a list.
  pub(super) fn add(&mut self, list: u32, kind: &Type, at: Span, out: &mut Vec<Op>) {
    let slots = self.keep(kind, out);
    out.extend([get(list), Op::W(W::I32Const(kind.stride()))]);
    let address = self.help(Helper::Room, at, out);
    Self::save(address, 0, kind, &slots, out);
  }

  /// Make a list of values that lie on the stack.
  pub(super) fn gather(&mut self, kinds: &[Type], at: Span, out: &mut Vec<Op>) -> Done<(u32, Type)> {
    let mut of = Type::Unknown;
    for kind in kinds {
      let joined = of.join(kind);
      of = joined.ok_or_else(|| {
        Problem::new(
          at,
          format!(
            "a list holds values of one type, and here are {} and {}",
            of.shown(),
            kind.shown()
          ),
        )
      })?;
    }
    let slots = self.keep(&Type::Tuple(kinds.to_vec()), out);
    out.extend([Op::W(W::I32Const(kinds.len() as i32)), Op::W(W::I32Const(of.stride()))]);
    let list = self.help(Helper::New, at, out);
    out.extend([
      get(list),
      Op::W(W::I32Const(kinds.len() as i32)),
      Op::W(W::I32Store(offset(COUNT, 2))),
    ]);
    let mut rest = slots.as_slice();
    for (number, kind) in kinds.iter().enumerate() {
      let (own, after) = rest.split_at(kind.slots().len());
      rest = after;
      gets(own, out);
      self.convert(kind, &of, "the list holds", at, out)?;
      let own = self.keep(&of, out);
      // The values of a new list lie right behind it.
      Self::save(list, 16 + number as i32 * of.stride(), &of, &own, out);
    }
    Ok((list, of))
  }

  /// `any`, `all`, `sum`, `min` and `max` of a list or of `… for … in …`.
  pub(super) fn fold(&mut self, name: &str, values: &Expr, more: Option<&Expr>, out: &mut Vec<Op>) -> Done<Type> {
    match name {
      "any" | "all" => {
        let source = self.stream(values, out)?;
        self.any_or_all(name, values, &source, out)?;
        Ok(Type::Bool)
      }
      "sum" => self.sum(values, more, out),
      _ => self.best(name, values, more, out),
    }
  }

  pub(super) fn any_or_all(&mut self, name: &str, values: &Expr, source: &Source, out: &mut Vec<Op>) -> Done {
    let ends = i32::from(name == "any");
    let result = self.local(ValType::I32);
    out.extend([Op::W(W::I32Const(1 - ends)), set(result)]);
    self.walk(values, source, out, |own, kind, out| {
      own.holds_true(kind, values.at, out)?;
      if ends == 0 {
        out.push(Op::W(W::I32Eqz));
      }
      let end = own.loops.last().map_or(0, |ends| ends.0);
      out.extend([
        Op::W(W::If(BlockType::Empty)),
        Op::W(W::I32Const(ends)),
        set(result),
        Op::W(W::Br(own.depth - end)),
        Op::W(W::End),
      ]);
      Ok(())
    })?;
    out.push(get(result));
    Ok(())
  }

  fn sum(&mut self, values: &Expr, start: Option<&Expr>, out: &mut Vec<Op>) -> Done<Type> {
    let source = self.stream(values, out)?;
    let begins = match start {
      Some(start) => self.value(start, out)?,
      None => {
        out.push(Op::W(W::I64Const(0)));
        Type::Int
      }
    };
    if !matches!(begins, Type::Int | Type::Bool | Type::Float | Type::Quantity(_)) {
      return Err(Problem::new(values.at, format!("`sum` cannot add {}", begins.shown())));
    }
    let total = if begins == Type::Bool {
      Type::Int
    } else {
      begins.clone()
    };
    self.convert(&begins, &total, "the sum is", values.at, out)?;
    let amount = self.keep(&total, out)[0];
    self.walk(values, &source, out, |own, kind, out| {
      if begins == Type::Float || *kind == Type::Float {
        let text = "add floats in a loop. Python's `sum` corrects for rounding, so its last digits can differ";
        return Err(Problem::new(values.at, text));
      }
      if !kind.fits(&total) {
        let hint = match kind {
          Type::Quantity(_) => ". Begin with 0 of its unit, such as `sum(values, mm(0))`",
          _ => "",
        };
        let text = format!("`sum` cannot add {} and {}{hint}", begins.shown(), kind.shown());
        return Err(Problem::new(values.at, text));
      }
      own.convert(kind, &total, "the sum is", values.at, out)?;
      let new = own.keep(&total, out)[0];
      out.extend([get(amount), get(new)]);
      if matches!(total, Type::Quantity(_)) {
        out.push(Op::W(W::F64Add));
        if own.shared.checked_units {
          own.exact(values.at, out);
        }
      } else {
        own.whole(Helper::Add, values.at, out);
      }
      out.push(set(amount));
      Ok(())
    })?;
    out.push(get(amount));
    Ok(total)
  }

  /// `min(things, key=lambda one: …)`: of equal ones the first, as in Python.
  pub(super) fn best_by(&mut self, name: &str, values: &Expr, key: &Expr, out: &mut Vec<Op>) -> Done<Type> {
    let Kind::Lambda(names, by) = &key.kind else {
      return Err(Problem::new(key.at, "a compiled rule needs a `lambda` here"));
    };
    let [(word, word_at)] = names.as_slice() else {
      return Err(Problem::new(key.at, "this `lambda` gets one value"));
    };
    // The names of `for x in …` in the brackets are not for the `lambda`.
    let outside = (self.names.clone(), self.known.clone(), self.hints.clone());
    let source = self.stream(values, out)?;
    let seen = self.local(ValType::I32);
    out.extend([Op::W(W::I32Const(0)), set(seen)]);
    let (mut best, mut of) = (Vec::new(), Type::Unknown);
    self.walk(values, &source, out, |own, kind, out| {
      of = kind.clone();
      let new = own.keep(kind, out);
      best = own.slots(kind);
      let (names, known, hints) = (own.names.clone(), own.known.clone(), own.hints.clone());
      (own.names, own.known, own.hints) = outside.clone();
      own.names.remove(word);
      own.hints.remove(word);
      own.forget(word);
      gets(&new, out);
      own.unpack(
        &Expr {
          at: *word_at,
          kind: Kind::Name(word.clone()),
        },
        kind,
        out,
      )?;
      let by_kind = own.value(by, out)?;
      (own.names, own.known, own.hints) = (names, known, hints);
      if !by_kind.has_order() {
        let text = format!("`{name}` cannot compare {}", by_kind.shown());
        return Err(Problem::new(by.at, text));
      }
      let (now, least) = (own.local(by_kind.slots()[0]), own.local(by_kind.slots()[0]));
      out.extend([
        tee(now),
        get(least),
        Op::W(super::values::less(&by_kind, name == "min")),
        get(seen),
        Op::W(W::I32Eqz),
        Op::W(W::I32Or),
        Op::W(W::If(BlockType::Empty)),
        get(now),
        set(least),
      ]);
      gets(&new, out);
      store(&best, out);
      out.extend([Op::W(W::I32Const(1)), set(seen), Op::W(W::End)]);
      Ok(())
    })?;
    out.extend([get(seen), Op::W(W::I32Eqz)]);
    self.fail_if(code(Fault::Empty, values.at), out);
    gets(&best, out);
    Ok(of)
  }

  fn best(&mut self, name: &str, values: &Expr, default: Option<&Expr>, out: &mut Vec<Op>) -> Done<Type> {
    let source = self.stream(values, out)?;
    // Python works out the default first, also if it does not need it.
    let other = match default {
      None => None,
      Some(default) => {
        let kind = self.value(default, out)?;
        let slots = self.keep(&kind, out);
        Some((default, kind, slots))
      }
    };
    let seen = self.local(ValType::I32);
    out.extend([Op::W(W::I32Const(0)), set(seen)]);
    let (mut best, mut of) = (0, Type::Unknown);
    self.walk(values, &source, out, |own, kind, out| {
      if *kind == Type::Unknown {
        let text = format!("this list is empty, or holds {}", kind.shown());
        return Err(Problem::new(values.at, text));
      }
      if !kind.has_order() {
        let text = format!("`{name}` cannot compare {}", kind.shown());
        return Err(Problem::new(values.at, text));
      }
      of = kind.clone();
      best = own.local(kind.slots()[0]);
      let new = own.local(kind.slots()[0]);
      // Of two equal ones the first, as in Python.
      out.extend([
        tee(new),
        get(best),
        get(new),
        get(best),
        Op::W(super::values::less(kind, name == "min")),
        get(seen),
        Op::W(W::I32Eqz),
        Op::W(W::I32Or),
        Op::W(W::Select),
        set(best),
        Op::W(W::I32Const(1)),
        set(seen),
      ]);
      Ok(())
    })?;
    let Some((default, other, slots)) = other else {
      out.extend([get(seen), Op::W(W::I32Eqz)]);
      self.fail_if(code(Fault::Empty, values.at), out);
      out.push(get(best));
      return Ok(of);
    };
    let kind = of.join(&other).ok_or_else(|| {
      let text = format!("the default is {}, and the values are {}", other.shown(), of.shown());
      Problem::new(default.at, text)
    })?;
    let result = self.slots(&kind);
    out.extend([get(seen), Op::W(W::If(BlockType::Empty)), get(best)]);
    self.convert(&of, &kind, "the other one is", values.at, out)?;
    store(&result, out);
    out.push(Op::W(W::Else));
    gets(&slots, out);
    self.convert(&other, &kind, "the other one is", default.at, out)?;
    store(&result, out);
    out.push(Op::W(W::End));
    gets(&result, out);
    Ok(kind)
  }
}

/// Whether a loop can be left with `break`.
fn leaves(body: &[Statement]) -> bool {
  use crate::ast::Do;
  body.iter().any(|statement| match &statement.kind {
    Do::Break => true,
    Do::If(cases, other) => cases.iter().any(|case| leaves(&case.1)) || other.as_deref().is_some_and(leaves),
    _ => false,
  })
}

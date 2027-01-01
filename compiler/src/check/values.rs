//! Expressions: names, conditions, comparisons, arithmetic and positions.

use wasm_encoder::{BlockType, Instruction as W, ValType};

use super::{BUILT_IN, Body, Done, Facts, Fault, code, float, get, gets, set, store, tee};
use crate::Problem;
use crate::ast::{Expr, Kind, Span};
use crate::code::{ABOUT_PROPERTY, COUNT, Helper, Op, Own, VALUES, at as offset};
use crate::types::{THING, Type, View};
use crate::units::{ANGLE, AREA_SIZE, BEARING_ADVICE, DURATION, HEIGHT_ADVICE, SPEED, UNIT_PRODUCT};
use crate::world::{Holds, Item};

impl Body<'_, '_> {
  /// 1 or 0 for a condition. Returns what is known if it holds, and if not.
  ///
  /// `strict`: the result is used as a value. Python gives one of the two
  /// values for `a or b`, so then both have to be true or false.
  pub(super) fn truth(&mut self, value: &Expr, strict: bool, out: &mut Vec<Op>) -> Done<(Facts, Facts)> {
    match &value.kind {
      Kind::Not(inner) => {
        let (yes, no) = self.truth(inner, false, out)?;
        out.push(Op::W(W::I32Eqz));
        Ok((no, yes))
      }
      Kind::All(parts) | Kind::Any(parts) => {
        let all = matches!(value.kind, Kind::All(_));
        let before = self.known.clone();
        let result = self.local(ValType::I32);
        out.push(Op::W(W::Block(BlockType::Empty)));
        self.depth += 1;
        // `every` holds if all parts went the way that goes on, `some` if one
        // did not.
        let (mut every, mut some) = (Facts::new(), None::<Facts>);
        for part in parts {
          let (yes, no) = self.truth(part, strict, out)?;
          let (on, off) = if all { (yes, no) } else { (no, yes) };
          out.push(tee(result));
          if all {
            out.push(Op::W(W::I32Eqz));
          }
          out.push(Op::W(W::BrIf(0)));
          // The parts before this one have held if it is asked at all.
          let off: Facts = off.union(&every).cloned().collect();
          some = Some(some.map_or_else(|| off.clone(), |some| some.intersection(&off).cloned().collect()));
          self.learn_all(on.clone());
          every.extend(on);
        }
        self.depth -= 1;
        self.known = before;
        out.extend([Op::W(W::End), get(result)]);
        let some = some.unwrap_or_default();
        Ok(if all { (every, some) } else { (some, every) })
      }
      Kind::Compare(first, rest) if rest.iter().any(|(sign, _)| sign.starts_with("is")) => {
        let [(sign, right)] = rest.as_slice() else {
          return Err(Problem::new(value.at, "compare with None by itself"));
        };
        if !matches!(right.kind, Kind::Nothing) {
          return Err(Problem::new(right.at, "`is` compares only with None. Write `==`"));
        }
        let kind = self.value(first, out)?;
        let slots = kind.slots();
        if matches!(kind, Type::Maybe(_)) {
          slots.iter().skip(1).for_each(|_| out.push(Op::W(W::Drop)));
          out.push(Op::W(W::I32Eqz));
        } else {
          slots.iter().for_each(|_| out.push(Op::W(W::Drop)));
          out.push(Op::W(W::I32Const(i32::from(kind == Type::Nothing))));
        }
        let there: Facts = self.path(first).into_iter().collect();
        Ok(if *sign == "is" {
          (Facts::new(), there)
        } else {
          out.push(Op::W(W::I32Eqz));
          (there, Facts::new())
        })
      }
      _ => {
        let kind = self.value(value, out)?;
        if strict && kind != Type::Bool {
          return Err(Problem::new(
            value.at,
            "as a value, `and` joins only what is true or false. So does `or` after such a value. Write `… if … else …`",
          ));
        }
        self.holds_true(&kind, value.at, out)?;
        let there = self.path(value).filter(|_| matches!(kind, Type::Maybe(_)));
        Ok((there.into_iter().collect(), Facts::new()))
      }
    }
  }

  /// Turn the value on the stack into 1 or 0, as Python does: 0, an empty list,
  /// an empty text and `None` are false.
  pub(super) fn holds_true(&mut self, kind: &Type, at: Span, out: &mut Vec<Op>) -> Done {
    match kind {
      Type::Bool => {}
      Type::Nothing => out.push(Op::W(W::I32Const(0))),
      Type::Int => out.extend([Op::W(W::I64Const(0)), Op::W(W::I64Ne)]),
      Type::Float => out.extend([float(0.0), Op::W(W::F64Ne)]),
      Type::List(_) | Type::Links(_) | Type::Table(_) => out.extend([
        Op::W(W::I32Load(offset(COUNT, 2))),
        Op::W(W::I32Const(0)),
        Op::W(W::I32Ne),
      ]),
      Type::Text | Type::Choice(_) => {
        let nothing = self.text("");
        out.extend([nothing, Op::W(W::I32Ne)]);
      }
      Type::Maybe(of) => {
        let slots = self.keep(kind, out);
        out.push(get(slots[0]));
        match **of {
          Type::Bool
          | Type::Int
          | Type::Float
          | Type::List(_)
          | Type::Links(_)
          | Type::Table(_)
          | Type::Text
          | Type::Choice(_) => {
            gets(&slots[1..], out);
            self.holds_true(of, at, out)?;
            out.push(Op::W(W::I32And));
          }
          Type::Quantity(_) => {
            return Err(Problem::new(
              at,
              "write `is not None`: Python takes no quantity as true or false",
            ));
          }
          _ => {}
        }
      }
      Type::Quantity(one) => {
        let text = format!("{} is neither true nor false. Compare it with another one", one.name);
        return Err(Problem::new(at, text));
      }
      other => {
        let text = format!("this is {}, which always counts as true", other.shown());
        return Err(Problem::new(at, text));
      }
    }
    Ok(())
  }

  /// Write the code of an expression. Its value then lies on the stack.
  pub(super) fn value(&mut self, value: &Expr, out: &mut Vec<Op>) -> Done<Type> {
    self.declared_value(value, None, out)
  }

  pub(super) fn declared_value(&mut self, value: &Expr, declared: Option<&Type>, out: &mut Vec<Op>) -> Done<Type> {
    let around = std::mem::replace(&mut self.at, value.at);
    out.push(Op::At(value.at));
    let kind = self.written(value, declared, out);
    self.at = around;
    // What follows belongs to the expression around this one again.
    out.push(Op::At(around));
    kind
  }

  fn written(&mut self, value: &Expr, declared: Option<&Type>, out: &mut Vec<Op>) -> Done<Type> {
    let at = value.at;
    if self.shared.left == 0 {
      return Err(Problem::new(at, "this rule is too long to be compiled"));
    }
    self.shared.left -= 1;
    Ok(match &value.kind {
      Kind::Int(number) => {
        out.push(Op::Literal(at, *number as f64, None, self.constants > 0, None));
        out.push(Op::W(W::I64Const(*number)));
        Type::Int
      }
      Kind::Float(number) => {
        out.push(Op::Literal(at, *number, None, self.constants > 0, None));
        out.push(float(*number));
        Type::Float
      }
      Kind::Bool(holds) => {
        out.push(Op::W(W::I32Const(i32::from(*holds))));
        Type::Bool
      }
      Kind::Text(text) => {
        let number = self.text(text);
        out.push(number);
        Type::Text
      }
      Kind::Nothing => Type::Nothing,
      Kind::Name(name) => self.name(name, at, out)?,
      Kind::Not(_) => {
        self.truth(value, false, out)?;
        Type::Bool
      }
      Kind::Any(parts) => {
        // Only looks at what kind of value it is.
        if self.value(&parts[0], &mut Vec::new())? == Type::Bool {
          self.truth(value, true, out)?;
          Type::Bool
        } else {
          self.first_true(parts, at, out)?
        }
      }
      Kind::All(_) => {
        self.truth(value, true, out)?;
        Type::Bool
      }
      Kind::Compare(first, rest) => {
        if rest.iter().any(|(sign, _)| sign.starts_with("is")) {
          self.truth(value, false, out)?;
        } else {
          self.comparison(first, rest, at, out)?;
        }
        Type::Bool
      }
      Kind::Minus(inner) => match self.value(inner, out)? {
        Type::Int => {
          let number = self.keep(&Type::Int, out)[0];
          out.extend([Op::W(W::I64Const(0)), get(number)]);
          self.whole(Helper::Sub, at, out);
          Type::Int
        }
        Type::Float => {
          out.push(Op::W(W::F64Neg));
          Type::Float
        }
        Type::Quantity(one) => {
          let text = format!("{} has no negative. Take it from 0 of its unit", one.name);
          return Err(Problem::new(at, text));
        }
        Type::Bearing => return Err(Problem::new(at, BEARING_ADVICE)),
        other => return Err(Problem::new(at, format!("{} has no negative", other.shown()))),
      },
      Kind::Choice(condition, one, other) => self.either(condition, [one, other], declared, at, out)?,
      Kind::Tuple(all) if !all.is_empty() => {
        let wanted = match declared {
          Some(Type::Tuple(wanted)) if wanted.len() == all.len() => wanted.as_slice(),
          _ => &[],
        };
        let parts = all.iter().enumerate();
        let kinds = parts.map(|(at, part)| self.declared_value(part, wanted.get(at), out));
        small(Type::Tuple(kinds.collect::<Done<_>>()?), at)?
      }
      Kind::List(all) => small(self.list(all, declared, at, out)?, at)?,
      Kind::Math(sign, left, right) => self.math(sign, left, right, at, out)?,
      Kind::Index(list, index) => self.position(list, index, at, out)?,
      Kind::Attribute(owner, name) => self.attribute(owner, name, at, out)?,
      Kind::Call(function, values, named) => match &function.kind {
        Kind::Name(name) => self.call(name, values, named, at, out)?,
        Kind::Attribute(owner, name) => self.method(owner, name, values, named, at, out)?,
        _ => return Err(Problem::new(at, "this cannot be called")),
      },
      Kind::Each(_) => {
        return Err(Problem::new(
          at,
          "put this in square brackets to make a list of it, or into `any(…)`, `all(…)`, `sum(…)`, `min(…)` or `max(…)`",
        ));
      }
      Kind::Fold(fold) => self.reduce(fold, at, out)?,
      Kind::Lambda(..) => {
        return Err(Problem::new(
          at,
          "use `lambda` in `emit` or as `key=` of `min` and `max`",
        ));
      }
      Kind::Star(_) => return Err(Problem::new(at, "`*` can stand only among names that get a value")),
      Kind::Slice(..) => return Err(Problem::new(at, "this belongs between square brackets")),
      Kind::Dict(entries) => small(self.table(entries, declared, at, out)?, at)?,
      Kind::DictEach(key, each) => small(self.table_of(key, each, declared, at, out)?, at)?,
      Kind::Tuple(_) => return Err(Problem::new(at, "an empty tuple has no use here")),
    })
  }

  fn list(&mut self, all: &[Expr], declared: Option<&Type>, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let wanted = match declared {
      Some(Type::List(of)) => Some(&**of),
      Some(Type::Maybe(of)) => of.holds(),
      _ => None,
    };
    let (list, mut of) = match all {
      [each] if matches!(each.kind, Kind::Each(_)) => self.collect(each, out)?,
      [] => {
        // Without room, since nobody knows yet how large a value is.
        out.extend([Op::W(W::I32Const(0)), Op::W(W::I32Const(0))]);
        (self.help(Helper::New, at, out), Type::Unknown)
      }
      _ => {
        let kinds: Vec<Type> = all
          .iter()
          .map(|one| self.declared_value(one, wanted, out))
          .collect::<Done<_>>()?;
        self.gather(&kinds, at, out)?
      }
    };
    // Nobody else knows the new list yet, so its dicts can become read-only.
    if let Some(wanted) = wanted
      && of.fits(wanted)
      && of.read_only() == wanted.read_only()
    {
      of = wanted.clone();
    }
    out.push(get(list));
    Ok(Type::List(Box::new(of)))
  }

  /// `one or other` as a value: the first that counts as true, or the last.
  fn first_true(&mut self, parts: &[Expr], at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let mut kind = self.value(&parts[0], out)?;
    for part in &parts[1..] {
      let kept = self.keep(&kind, out);
      gets(&kept, out);
      self.holds_true(&kind, at, out)?;
      // `None` does not count as true.
      let (there, slots) = match kind {
        Type::Maybe(of) => (*of, &kept[1..]),
        other => (other, &kept[..]),
      };
      let (mut first, mut second) = (Vec::new(), Vec::new());
      gets(slots, &mut first);
      self.depth += 1;
      let other = self.value(part, &mut second)?;
      kind = self.join_both((&there, at, first), (&other, part.at, second), at, out)?;
    }
    Ok(kind)
  }

  fn either(
    &mut self,
    condition: &Expr,
    [one, other]: [&Expr; 2],
    declared: Option<&Type>,
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    let (yes, no) = self.truth(condition, false, out)?;
    let before = self.known.clone();
    let (mut first, mut second) = (Vec::new(), Vec::new());
    self.depth += 1;
    self.learn_all(yes);
    let one_kind = self.declared_value(one, declared, &mut first)?;
    self.known.clone_from(&before);
    self.learn_all(no);
    let other_kind = self.declared_value(other, declared, &mut second)?;
    self.known = before;
    self.join_both((&one_kind, one.at, first), (&other_kind, other.at, second), at, out)
  }

  /// One of two values, by the condition on the stack. Their code was written
  /// one level deeper.
  pub(super) fn join_both(
    &mut self,
    (one_kind, one_at, mut first): (&Type, Span, Vec<Op>),
    (other_kind, other_at, mut second): (&Type, Span, Vec<Op>),
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    let kind = one_kind.join(other_kind).ok_or_else(|| {
      let text = format!(
        "one value is {} and the other is {}",
        one_kind.shown(),
        other_kind.shown()
      );
      Problem::new(at, text)
    })?;
    self.convert(one_kind, &kind, "the other one is", one_at, &mut first)?;
    self.convert(other_kind, &kind, "the other one is", other_at, &mut second)?;
    self.depth -= 1;
    let slots = self.slots(&kind);
    out.push(Op::W(W::If(BlockType::Empty)));
    out.append(&mut first);
    store(&slots, out);
    out.push(Op::W(W::Else));
    out.append(&mut second);
    store(&slots, out);
    out.push(Op::W(W::End));
    gets(&slots, out);
    Ok(kind)
  }

  fn name(&mut self, name: &str, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    if let Some(variable) = self.names.get(name) {
      if !self.knows(name) {
        return Err(Problem::new(
          at,
          format!(
            "`{name}` may have no value here. It gets one in line {}, but not on every way",
            variable.line
          ),
        ));
      }
      if let Type::Maybe(of) = &variable.kind
        && self.knows(&format!("{name}?"))
      {
        gets(&variable.slots[1..], out);
        return Ok((**of).clone());
      }
      gets(&variable.slots, out);
      return Ok(variable.kind.clone());
    }
    if self.own.contains(name) {
      let text = format!("`{name}` gets its value only in a later line, and hides any other `{name}` in this function");
      return Err(Problem::new(at, text));
    }
    let world = self.shared.world;
    let shown = match world.item(self.file, name) {
      Some(Item::Constant(number)) => {
        let (file, constant) = &world.constants[*number];
        if *file == self.file && constant.at.line >= self.above {
          return Err(Problem::new(
            at,
            format!("`{name}` gets its value only in a later line"),
          ));
        }
        if matches!(constant.value.kind, Kind::Dict(_)) {
          self
            .shared
            .used
            .table_reads
            .insert((*number, self.file, name.to_owned()));
        }
        if let Some((kind, slot)) = self.tables.get(number) {
          out.push(get(*slot));
          return Ok(kind.clone());
        }
        let check = |part| super::constant(world, *file, part, "at the top of a file");
        if let Kind::Dict(entries) = &constant.value.kind {
          for (key, value) in entries {
            check(key)?;
            check(value)?;
          }
        } else {
          check(&constant.value)?;
        }
        if self.constants == super::DEEPEST {
          return Err(Problem::new(at, "too many values at the top build on each other"));
        }
        self.constants += 1;
        if !self.shared.used.constants.contains(number) {
          self.shared.used.constants.push(*number);
        }
        // Its value is worked out here again, without the names of this
        // function.
        let names = (std::mem::take(&mut self.names), std::mem::take(&mut self.own));
        let old = (self.file, self.above);
        (self.file, self.above) = (*file, constant.at.line);
        let kind = if matches!(constant.value.kind, Kind::Dict(_)) {
          let mut init = Vec::new();
          let declared = constant
            .kind
            .as_ref()
            .map(|e| {
              if matches!(&e.kind, Kind::Name(word) if word == "Final") {
                return Err(Problem::new(
                  e.at,
                  "leave off Final and write the table itself, or use Mapping to check for writes",
                ));
              }
              // Nobody fills it, whatever its annotation is called. It is
              // never None either.
              world.type_of(*file, e).map(|kind| match kind.read_only() {
                Type::Maybe(of) => *of,
                other => other,
              })
            })
            .transpose();
          declared.and_then(|declared| {
            let kind = self.declared_value(&constant.value, declared.as_ref(), &mut init)?;
            if let Some(wanted) = declared {
              self.convert(&kind, &wanted, "the table is", constant.at, &mut init)?;
            }
            let slot = self.keep(&kind, &mut init)[0];
            self.tables.insert(*number, (kind.clone(), slot));
            self.initialise.append(&mut init);
            out.push(get(slot));
            Ok(kind)
          })
        } else {
          self.value(&constant.value, out)
        };
        self.constants -= 1;
        (self.file, self.above) = old;
        (self.names, self.own) = names;
        return kind;
      }
      Some(Item::Strange(problem)) => return Err(problem.clone()),
      Some(Item::Kind(_)) => format!("`{name}` is a kind of thing, and has no value itself"),
      Some(_) => format!("`{name}` has to be called: `{name}(…)`"),
      None if BUILT_IN.contains(&name) => format!("`{name}` has to be called: `{name}(…)`"),
      None => {
        let near = crate::hint(
          name,
          world
            .names_in(self.file)
            .chain(BUILT_IN)
            .chain(self.names.keys().map(String::as_str)),
        );
        format!("there is no `{name}`{near}")
      }
    };
    Err(Problem::new(at, shown))
  }

  // Comparisons.

  fn comparison(&mut self, first: &Expr, rest: &[(&'static str, Expr)], at: Span, out: &mut Vec<Op>) -> Done {
    if let [(sign @ ("in" | "not in"), list)] = rest {
      return self.contains(first, list, *sign == "in", out);
    }
    let mut left = Vec::new();
    let mut left_kind = self.value(first, &mut left)?;
    let mut left_at = first.at;
    let last = rest.len() - 1;
    let result = self.local(ValType::I32);
    out.push(Op::W(W::Block(BlockType::Empty)));
    self.depth += 1;
    for (number, (sign, right)) in rest.iter().enumerate() {
      if sign.ends_with("in") {
        return Err(Problem::new(at, "write `in` as a comparison of its own"));
      }
      let mut right_ops = Vec::new();
      let mut right_kind = self.value(right, &mut right_ops)?;
      // A text that stands here is compared with what the other side can be.
      let before = if number == 0 { first } else { &rest[number - 1].1 };
      self.guide(before, right, &mut left, &mut right_ops);
      for (kind, value) in [(&mut left_kind, before), (&mut right_kind, right)] {
        if let Kind::Text(text) = &value.kind {
          *kind = Type::Choice([text.clone()].into());
        }
      }
      // `a < b < c` works out `b` once.
      let mut next = Vec::new();
      if number < last {
        let slots = self.keep(&right_kind, &mut right_ops);
        gets(&slots, &mut right_ops);
        gets(&slots, &mut next);
      }
      let both = left_at.to(right.at);
      self.compare(sign, [&left_kind, &right_kind], [&mut left, &mut right_ops], both, out)?;
      out.push(set(result));
      if number < last {
        out.extend([get(result), Op::W(W::I32Eqz), Op::W(W::BrIf(0))]);
      }
      (left, left_kind, left_at) = (next, right_kind, right.at);
    }
    self.depth -= 1;
    out.extend([Op::W(W::End), get(result)]);
    Ok(())
  }

  /// Compare two values of which the code is ready.
  fn compare(
    &mut self,
    sign: &str,
    kinds: [&Type; 2],
    [left, right]: [&mut Vec<Op>; 2],
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done {
    let equality = ["==", "!="].contains(&sign);
    // `None == "toddlers"` is false.
    if let ([Type::Maybe(of), one], true) = (kinds, equality)
      && !matches!(one, Type::Maybe(_))
    {
      out.append(left);
      let slots = self.keep(kinds[0], out);
      if !matches!(
        **of,
        Type::Int | Type::Float | Type::Bool | Type::Text | Type::Choice(_) | Type::Thing(_)
      ) {
        let text = format!("{} can be None. Test it first with `is not None`", kinds[0].shown());
        return Err(Problem::new(at, text));
      }
      if *one == Type::Nothing {
        out.append(right);
        out.extend([get(slots[0]), Op::W(W::I32Eqz)]);
      } else {
        out.append(right);
        let others = self.keep(one, out);
        let (mut value, mut other) = (Vec::new(), Vec::new());
        gets(&slots[1..], &mut value);
        gets(&others, &mut other);
        // There is no thing to ask for without one.
        out.extend([get(slots[0]), Op::W(W::If(BlockType::Result(ValType::I32)))]);
        self.compare("==", [of, one], [&mut value, &mut other], at, out)?;
        out.extend([Op::W(W::Else), Op::W(W::I32Const(0)), Op::W(W::End)]);
      }
      if sign == "!=" {
        out.push(Op::W(W::I32Eqz));
      }
      return Ok(());
    }
    if let ([one, Type::Maybe(_)], true) = (kinds, equality)
      && !matches!(one, Type::Maybe(_))
    {
      let slots = self.keep(one, left);
      out.append(left);
      let mut value = Vec::new();
      gets(&slots, &mut value);
      return self.compare(sign, [kinds[1], one], [right, &mut value], at, out);
    }
    let kind = match kinds {
      [one, two] if one.is_number() && two.is_number() && kinds.contains(&&Type::Float) => {
        self.number_as_float(one, at, left);
        self.number_as_float(two, at, right);
        out.append(left);
        out.append(right);
        out.push(Op::W(sign_of(sign, &Type::Float)));
        return Ok(());
      }
      [one, two] if one.is_number() && two.is_number() => one.join(two),
      [Type::Height, Type::Height] => Some(Type::Height),
      [Type::Bearing, Type::Bearing] if equality => Some(Type::Bearing),
      [Type::Bearing, _] | [_, Type::Bearing] => return Err(Problem::new(at, BEARING_ADVICE)),
      [Type::Quantity(one), Type::Quantity(two)] if one == two => Some(kinds[0].clone()),
      [Type::Choice(one), Type::Choice(two)] if equality => {
        if !one.iter().any(|text| two.contains(text)) {
          let text = format!(
            "these are never the same: one is {}, the other {}",
            one.join(", "),
            two.join(", ")
          );
          return Err(Problem::new(at, text));
        }
        Some(Type::Text)
      }
      [one, two] if equality && one.is_text() && two.is_text() => Some(Type::Text),
      [Type::Thing(_), Type::Thing(_)] if equality => {
        out.append(left);
        out.append(right);
        out.push(Op::W(if sign == "==" { W::I32Eq } else { W::I32Ne }));
        return Ok(());
      }
      _ => None,
    };
    let Some(kind) = kind else {
      if kinds.iter().any(|k| k.is_text()) {
        return Err(super::text_problem(at));
      }
      return Err(Problem::new(at, incomparable(kinds)));
    };
    self.convert(kinds[0], &kind, "this is", at, left)?;
    self.convert(kinds[1], &kind, "this is", at, right)?;
    out.append(left);
    out.append(right);
    out.push(Op::W(sign_of(sign, &kind)));
    Ok(())
  }

  /// `slide in slides`, or a number in `(1, 2)`.
  fn contains(&mut self, one: &Expr, list: &Expr, holds: bool, out: &mut Vec<Op>) -> Done {
    let called = |name: &str, at: Span| Expr {
      at,
      kind: Kind::Name(name.into()),
    };
    let equal = |other: Expr| Expr {
      at: one.at.to(list.at),
      kind: Kind::Compare(Box::new(called(" one", one.at)), vec![("==", other)]),
    };
    let mut outside = vec![(" one".to_owned(), self.hold(" one", one, out)?)];
    if let Some(held) = self.names.get(" one")
      && matches!(held.kind, Type::Float | Type::Quantity(_))
    {
      // Python finds what is no number by its identity.
      let slot = held.slots[0];
      out.extend([get(slot), get(slot), Op::W(W::F64Ne)]);
      self.fail_if(code(Fault::NoNumber, one.at), out);
    }
    if let Kind::Tuple(all) | Kind::List(all) = &list.kind
      && !all.iter().any(|one| matches!(one.kind, Kind::Each(_)))
    {
      // Python works out all of them before it looks at the first.
      let mut parts = Vec::new();
      for (number, part) in all.iter().enumerate() {
        if matches!(part.kind, Kind::Int(_) | Kind::Text(_) | Kind::Float(_)) {
          parts.push(equal(part.clone()));
        } else {
          let name = format!(" part {number}");
          let before = self.hold(&name, part, out)?;
          parts.push(equal(called(&name, part.at)));
          outside.push((name, before));
        }
      }
      if parts.is_empty() {
        out.push(Op::W(W::I32Const(0)));
      } else {
        let kind = Kind::Any(parts);
        self.truth(&Expr { at: one.at, kind }, true, out)?;
      }
    } else if let Some(source) = self.source_or_text(list, out)? {
      if let super::loops::Source::Table(address, table, _) = &source
        && matches!(table.view, View::Table | View::Keys)
      {
        let part = self.names[" one"].clone();
        self.find_key(*address, table, &part.kind, &part.slots, one.at, out)?;
      } else {
        let each = crate::ast::Each {
          value: equal(called(" each", one.at)),
          target: called(" each", one.at),
          list: list.clone(),
          condition: None,
        };
        let all = Expr {
          at: list.at,
          kind: Kind::Each(Box::new(each)),
        };
        self.any_or_all("any", &all, &source, out)?;
      }
    } else {
      let part = &self.names[" one"];
      if !part.kind.is_text() {
        return Err(super::text_problem(one.at));
      }
      out.push(get(part.slots[0]));
      self.text_test("text_contains", list.at, out);
    }
    for (name, before) in outside.into_iter().rev() {
      self.release(&name, before);
    }
    if !holds {
      out.push(Op::W(W::I32Eqz));
    }
    Ok(())
  }

  // Arithmetic.

  /// Call one of the helpers for whole numbers, and end the call if the result
  /// needs more than 64 bits.
  pub(super) fn whole(&self, helper: Helper, at: Span, out: &mut Vec<Op>) {
    out.extend([Op::W(W::I32Const(code(Fault::Whole, at))), Op::Help(helper)]);
    self.pass_on(out);
  }

  fn math(&mut self, sign: &str, left: &Expr, right: &Expr, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    if sign == "*"
      && let Kind::Name(name) = &right.kind
      && !self.hides(name)
      && let Some(Item::Unit(q, symbol, new)) = self.item(name)
    {
      if let Kind::Name(other) = &left.kind
        && !self.hides(other)
        && matches!(self.item(other), Some(Item::Unit(..)))
      {
        return Err(Problem::new(at, UNIT_PRODUCT));
      }
      return self.in_unit((*q, symbol, *new), left, at, Some(symbol), out);
    }
    let one = self.value(left, out)?;
    let mut second = Vec::new();
    let two = self.value(right, &mut second)?;
    let wrong = |more: &str| {
      let text = format!("`{sign}` does not work with {} and {}{more}", one.shown(), two.shown());
      Err(Problem::new(at, text))
    };
    if one.is_text() || two.is_text() {
      return Err(super::text_problem(at));
    }
    if sign == "|" {
      return wrong("");
    }
    if let (Type::List(_), Type::List(_)) | (Type::Links(_), Type::Links(_)) = (&one, &two) {
      let Some(kind) = one.join(&two).filter(|_| sign == "+") else {
        return wrong("");
      };
      let Some(of) = kind.holds().cloned() else {
        return wrong("");
      };
      self.convert(&one, &kind, "this is", left.at, out)?;
      self.convert(&two, &kind, "this is", right.at, &mut second)?;
      out.append(&mut second);
      out.push(Op::W(W::I32Const(of.stride())));
      let list = self.help(Helper::Join, at, out);
      self.pay_for(list, at, out);
      out.push(get(list));
      return Ok(kind);
    }
    // A divisor that is a number other than 0 needs no test.
    let safe =
      matches!(right.kind, Kind::Int(value) if value != 0) || matches!(right.kind, Kind::Float(value) if value != 0.0);
    let whole = |kind: &Type| matches!(kind, Type::Int | Type::Bool);
    if sign == "//" || sign == "%" {
      if !whole(&one) || !whole(&two) {
        return wrong(". Both have to be int. For floats write `floor(a / b)`");
      }
      self.convert(&one, &Type::Int, "this is", left.at, out)?;
      self.convert(&two, &Type::Int, "this is", right.at, &mut second)?;
      out.append(&mut second);
      if !safe {
        let divisor = self.local(ValType::I64);
        out.extend([tee(divisor), Op::W(W::I64Eqz)]);
        self.fail_if(code(Fault::Zero, at), out);
        out.push(get(divisor));
      }
      if sign == "%" {
        out.push(Op::Help(Helper::FloorMod));
      } else {
        self.whole(Helper::FloorDiv, at, out);
      }
      return Ok(Type::Int);
    }
    let helper = match sign {
      "+" => Some(Helper::Add),
      "-" => Some(Helper::Sub),
      "*" => Some(Helper::Mul),
      _ => None,
    };
    let unit = ". Give the number a unit, such as mm(300)";
    let result = match (&one, sign, &two) {
      (a, "+" | "-" | "*", b) if whole(a) && whole(b) => Type::Int,
      (a, _, b) if a.is_number() && b.is_number() => Type::Float,
      (Type::Height, "-", Type::Height) => Type::length(),
      (Type::Height, "+" | "-", b) | (b, "+", Type::Height) if *b == Type::length() => Type::Height,
      (Type::Height, _, _) | (_, _, Type::Height) => return Err(Problem::new(at, HEIGHT_ADVICE)),
      (Type::Bearing, "+", Type::Quantity(q)) if q.number == ANGLE => {
        out.append(&mut second);
        self.bearing(1e6, at, out);
        out.push(Op::W(W::F64Add));
        Self::wrap_bearing(out);
        return Ok(Type::Bearing);
      }
      (Type::Bearing, _, _) | (_, _, Type::Bearing) => return Err(Problem::new(at, BEARING_ADVICE)),
      (Type::Quantity(a), "+" | "-", Type::Quantity(b)) if a == b => one.clone(),
      (Type::Quantity(a), _, Type::Quantity(b)) if a != b && a.name == b.name => {
        return Err(Problem::new(at, incomparable([&one, &two])));
      }
      (Type::Quantity(_), "*" | "/", b) if b.is_number() => one.clone(),
      (a, "*", Type::Quantity(_)) if a.is_number() => two.clone(),
      (Type::Quantity(a), "*", Type::Quantity(b)) if a.number == crate::types::LENGTH && a == b => {
        self.shared.new_units();
        out.append(&mut second);
        out.extend([Op::W(W::F64Mul), float(1e10), Op::W(W::F64Div)]);
        self.exact(at, out);
        return Ok(self.shared.world.quantity_type(AREA_SIZE));
      }
      (Type::Quantity(a), "/", Type::Quantity(b)) if a == b => {
        if crate::units::quantity(&a.name) != Some(a.number) {
          return Err(Problem::new(
            at,
            "For a schema quantity, write one.part_of(other) for a ratio.",
          ));
        }
        self.shared.new_units();
        Type::Float
      }
      (a, "/", Type::Quantity(b)) if a.is_number() => {
        let name = &b.name;
        return Err(Problem::new(
          at,
          format!(
            "A number divided by {name} gives an inverse unit. Divide two quantities of the same kind for a ratio."
          ),
        ));
      }
      (Type::Quantity(a), "/", Type::Quantity(b)) if a.number == crate::types::LENGTH && b.number == DURATION => {
        self.shared.new_units();
        self.shared.world.quantity_type(SPEED)
      }
      (Type::Quantity(_), "/", Type::Quantity(_)) => {
        return wrong(". Divide two quantities of the same kind for a ratio");
      }
      (Type::Quantity(_), "+" | "-", b) if b.is_number() => return wrong(unit),
      (a, "+" | "-", Type::Quantity(_)) if a.is_number() => return wrong(unit),
      (Type::Maybe(_), ..) | (_, _, Type::Maybe(_)) => {
        return wrong(". One of them can be None: test it first with `is not None`");
      }
      _ => return wrong(""),
    };
    if let (Type::Int, Some(helper)) = (&result, helper) {
      self.convert(&one, &result, "this is", left.at, out)?;
      self.convert(&two, &result, "this is", right.at, &mut second)?;
      out.append(&mut second);
      self.whole(helper, at, out);
      return Ok(result);
    }
    let check_quantity = self.shared.checked_units && matches!(result, Type::Height | Type::Quantity(_));
    if check_quantity {
      self.quantity_number(&one, left.at, out);
      self.quantity_number(&two, right.at, &mut second);
    } else {
      self.number_as_float(&one, left.at, out);
      self.number_as_float(&two, right.at, &mut second);
    }
    out.append(&mut second);
    if sign == "/" && !safe {
      self.nonzero(at, out);
    }
    out.push(Op::W(match sign {
      "+" => W::F64Add,
      "-" => W::F64Sub,
      "*" => W::F64Mul,
      _ => W::F64Div,
    }));
    if check_quantity {
      self.exact(at, out);
    }
    Ok(result)
  }

  pub(super) fn nonzero(&mut self, at: Span, out: &mut Vec<Op>) {
    let divisor = self.local(ValType::F64);
    out.extend([tee(divisor), float(0.0), Op::W(W::F64Eq)]);
    self.fail_if(code(Fault::Zero, at), out);
    out.push(get(divisor));
  }

  // Lists.

  /// Pay for a list that was copied: one step for each value.
  pub(super) fn pay_for(&mut self, list: u32, at: Span, out: &mut Vec<Op>) {
    let count = self.local(ValType::I64);
    out.extend([
      get(list),
      Op::W(W::I32Load(offset(COUNT, 2))),
      Op::W(W::I64ExtendI32U),
      set(count),
    ]);
    self.pay_all(count, at, out);
  }

  /// `list[i]`, `list[a:b]`, `list[::-1]` and `pair[0]`.
  fn position(&mut self, list: &Expr, index: &Expr, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let kind = self.value(list, out)?;
    if kind.is_text() {
      return Err(Problem::new(
        list.at,
        "text cannot be sliced or indexed. Write `text.startswith(part)` for a prefix or `text.endswith(part)` for a suffix",
      ));
    }
    if let Kind::Slice(from, to, turned) = &index.kind {
      if *turned {
        let Some(of) = kind.holds() else {
          let text = format!("only a list can be turned round, and this is {}", kind.shown());
          return Err(Problem::new(list.at, text));
        };
        let kept = self.keep(&kind, out)[0];
        let (made, _) = self.turned(kept, of.clone(), at, out)?;
        out.push(get(made));
        return Ok(kind);
      }
      let Some(of) = kind.holds().cloned() else {
        let text = format!("only a list has parts, and this is {}", kind.shown());
        return Err(Problem::new(list.at, text));
      };
      for (end, other) in [(from, 0), (to, i64::MAX)] {
        match end {
          Some(end) => self.fitting(end, &Type::Int, "a position in a list is", out)?,
          None => out.push(Op::W(W::I64Const(other))),
        }
      }
      out.push(Op::W(W::I32Const(of.stride())));
      let made = self.help(Helper::Part, at, out);
      self.pay_for(made, at, out);
      out.push(get(made));
      return Ok(kind);
    }
    match &kind {
      Type::Table(table) if table.view == View::Table => self.lookup(table, index, None, true, at, out),
      Type::List(of) | Type::Links(of) => {
        let address = self.address(of, index, out)?;
        Self::load(address, 0, of, out);
        Ok((**of).clone())
      }
      Type::Tuple(all) => {
        let count = all.len() as i64;
        let place = match index.kind {
          Kind::Int(place) if (-count..count).contains(&place) => place.rem_euclid(count) as usize,
          Kind::Int(_) => return Err(Problem::new(index.at, format!("this has {count} values"))),
          _ => {
            return Err(Problem::new(
              index.at,
              "ask for a value of a tuple with a number, such as `[0]`. A list takes any position",
            ));
          }
        };
        let slots = self.keep(&kind, out);
        let before: usize = all[..place].iter().map(|kind| kind.slots().len()).sum();
        let own = all[place].slots().len();
        gets(&slots[before..before + own], out);
        Ok(all[place].clone())
      }
      other => Err(Problem::new(
        list.at,
        format!("only a list has positions, and this is {}", other.shown()),
      )),
    }
  }

  /// The address of a value of the list on the stack, in a new local.
  pub(super) fn address(&mut self, of: &Type, index: &Expr, out: &mut Vec<Op>) -> Done<u32> {
    let list = self.keep(&Type::Place, out)[0];
    let (place, count) = (self.local(ValType::I64), self.local(ValType::I64));
    self.fitting(index, &Type::Int, "a position in a list is", out)?;
    out.extend([
      set(place),
      get(list),
      Op::W(W::I32Load(offset(COUNT, 2))),
      Op::W(W::I64ExtendI32U),
      set(count),
    ]);
    if !matches!(index.kind, Kind::Int(place) if place >= 0) {
      // -1 is the last one.
      out.extend([
        get(place),
        get(count),
        Op::W(W::I64Add),
        get(place),
        get(place),
        Op::W(W::I64Const(0)),
        Op::W(W::I64LtS),
        Op::W(W::Select),
        set(place),
      ]);
    }
    out.extend([get(place), get(count), Op::W(W::I64GeU)]);
    self.fail_if(code(Fault::Index, index.at), out);
    let address = self.local(ValType::I32);
    out.extend([
      get(list),
      Op::W(W::I32Load(offset(VALUES, 2))),
      get(place),
      Op::W(W::I32WrapI64),
      Op::W(W::I32Const(of.stride())),
      Op::W(W::I32Mul),
      Op::W(W::I32Add),
      set(address),
    ]);
    Ok(address)
  }

  /// `slide.height`: a property of a thing.
  fn attribute(&mut self, owner: &Expr, name: &str, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    if let Kind::Name(kind) = &owner.kind
      && let Some(Item::Kind(_)) = self.item(kind)
    {
      let text = format!("`{kind}.{name}` has a value only for one {kind}. `slide.knows(…)` and `each=` take it so");
      return Err(Problem::new(at, text));
    }
    let kind = self.value(owner, out)?;
    if kind.is_text() {
      return Err(super::text_problem(at));
    }
    if kind == Type::Reading {
      return self.reading(name, at, out);
    }
    let Type::Thing(kinds) = &kind else {
      return Err(self.unknown_word(&kind, name, at));
    };
    let Some(property) = self.shared.world.property_of(kinds.number(), name) else {
      return Err(self.unknown_word(&kind, name, at));
    };
    self.strange(kinds.number(), name, at)?;
    let whole = Expr {
      at,
      kind: Kind::Attribute(Box::new(owner.clone()), name.into()),
    };
    let there = self.path(&whole).is_some_and(|path| self.knows(&path));
    self.property(property, there, at, out)
  }

  /// A class can have something of this name that a compiled rule cannot use.
  pub(super) fn strange(&mut self, kind: usize, name: &str, at: Span) -> Done {
    let world = self.shared.world;
    for one in world.kinds[kind].kinds.0.iter() {
      if let Some((_, problem)) = world.kinds[one.number].strange.iter().find(|strange| strange.0 == name) {
        return Err(problem.clone());
      }
    }
    if world.is_changed_below(kind, name) {
      let text = format!(
        "a part of {} has another `{name}`, and a compiled rule does not choose",
        world.kinds[kind].name
      );
      return Err(Problem::new(at, text));
    }
    Ok(())
  }

  /// Read a property of the thing on the stack. `there`: it is known not to be
  /// `None`.
  fn property(&mut self, number: usize, there: bool, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let place = self.used(number);
    let property = &self.shared.world.properties[number];
    let (optional, at_least) = (property.optional, property.at_least);
    let thing = self.local(ValType::I32);
    let index = Op::W(W::I32Const(place as i32));
    let (wanted, slot) = match &property.holds {
      Holds::Links(to, several) => {
        let (to, several) = (*to, *several);
        out.push(Op::Property(place));
        out.push(index);
        out.push(Op::W(W::I32Const(if several { at_least } else { optional.into() })));
        let covers = self.covers(to);
        out.push(covers);
        out.push(Op::W(W::I32Const(code(Fault::Missing, at))));
        let of = Type::Thing(self.shared.world.kinds[to].kinds.clone());
        if several {
          // No list: something is missing, or there is no memory.
          out.push(Op::Own(Own::Links));
          let list = self.local(ValType::I32);
          out.extend([tee(list), Op::W(W::I32Eqz), Op::W(W::If(BlockType::Empty))]);
          out.extend([
            Op::W(W::GlobalGet(super::FAILED)),
            Op::W(W::I32Eqz),
            Op::W(W::If(BlockType::Empty)),
            Op::W(W::I32Const(code(Fault::Memory, at))),
            Op::W(W::GlobalSet(super::FAILED)),
            Op::W(W::End),
          ]);
          self.leave(out);
          out.extend([Op::W(W::End), get(list)]);
          self.pay_for(list, at, out);
          return Ok(Type::Links(Box::new(of)));
        }
        out.push(Op::Own(Own::One));
        let target = self.local(ValType::I32);
        out.push(set(target));
        self.pass_on(out);
        if optional && !there {
          out.extend([get(target), Op::W(W::I32Const(0)), Op::W(W::I32GeS), get(target)]);
          return Ok(of.maybe());
        }
        out.push(get(target));
        return Ok(of);
      }
      Holds::Value(Type::Geometry(view)) => {
        let view = *view;
        let survey = match view {
          "GeoLineZ" => 1,
          "GeoLineMaybeZ" => 2,
          "GeoPoint" => 3,
          "GeoPolygon" => 4,
          _ => 0,
        };
        out.extend([Op::Property(place), Op::W(W::I32Const(survey))]);
        Self::word("geometry_of", out);
        let kind = Type::Geometry(view);
        if optional && !there {
          out.extend([tee(thing), Op::W(W::I32Const(-1)), Op::W(W::I32Ne), get(thing)]);
          return Ok(kind.maybe());
        }
        return Ok(kind);
      }
      Holds::Value(kind) if kind.is_text() => (kind.clone(), ValType::I32),
      Holds::Value(kind) => (kind.clone(), ValType::F64),
      // `strange` has already told whoever asks.
      Holds::Unclear => return Err(Problem::new(at, "it is not clear what this property holds")),
    };
    out.extend([tee(thing), Op::Property(place)]);
    let value = self.local(slot);
    if slot == ValType::I32 {
      Self::word("text_of", out);
      out.extend([tee(value), Op::W(W::I32Const(-1)), Op::W(W::I32Eq)]);
    } else {
      Self::word("number_of", out);
      out.extend([tee(value), get(value), Op::W(W::F64Ne)]);
    }
    out.push(Op::W(W::If(BlockType::Empty)));
    self.miss("missing_value", ABOUT_PROPERTY, get(thing), index, at, out);
    out.push(Op::W(W::End));
    if optional && !there {
      out.push(get(value));
      out.extend(if slot == ValType::I32 {
        [Op::W(W::I32Const(-2)), Op::W(W::I32Ne)]
      } else {
        [float(f64::INFINITY), Op::W(W::F64Ne)]
      });
    }
    out.push(get(value));
    match wanted {
      Type::Int => out.push(Op::W(W::I64TruncSatF64S)),
      Type::Bool => out.extend([float(0.0), Op::W(W::F64Ne)]),
      _ => {}
    }
    Ok(if optional && !there { wanted.maybe() } else { wanted })
  }

  fn named_property(&self, value: &Expr) -> Done<usize> {
    let wrong = || Problem::new(value.at, "write the property with its kind, such as `Slide.height`");
    let Kind::Attribute(owner, name) = &value.kind else {
      return Err(wrong());
    };
    let Kind::Name(owner) = &owner.kind else {
      return Err(wrong());
    };
    let Some(Item::Kind(owner)) = self.item(owner) else {
      return Err(wrong());
    };
    self.shared.world.property_of(*owner, name).ok_or_else(wrong)
  }

  pub(super) fn incoming(&mut self, thing: &Expr, link: &Expr, out: &mut Vec<Op>) -> Done<Type> {
    let Type::Thing(kinds) = self.value(thing, out)? else {
      return Err(Problem::new(thing.at, "give the thing the links point to"));
    };
    let n = self.named_property(link)?;
    let p = &self.shared.world.properties[n];
    let Holds::Links(to, true) = p.holds else {
      return Err(Problem::new(link.at, "give a reverse list here"));
    };
    if p.reverse_of.is_none() || !kinds.is(p.owner) {
      return Err(Problem::new(link.at, "give a reverse list of this kind"));
    }
    self.strange(kinds.number(), &p.name, link.at)?;
    let of = Type::Thing(self.shared.world.kinds[to].kinds.clone());
    let place = self.used(n);
    let owner = self.local(ValType::I32);
    let answer = self.local(ValType::I32);
    out.extend([tee(owner), Op::Property(place)]);
    Self::word("incoming", out);
    out.extend([
      tee(answer),
      Op::W(W::I32Const(0)),
      Op::W(W::I32LtS),
      Op::W(W::If(BlockType::Empty)),
    ]);
    self.miss(
      "missing_link",
      ABOUT_PROPERTY,
      get(owner),
      Op::W(W::I32Const(place as i32)),
      link.at,
      out,
    );
    out.push(Op::W(W::End));
    self.back(&Type::List(Box::new(of.clone())), answer, link.at, out)?;
    Ok(Type::Links(Box::new(of)))
  }

  /// A count needs the source list alone.
  pub(super) fn written_links(&mut self, kind: usize, link: &Expr, out: &mut Vec<Op>) -> Done<Type> {
    let n = self.named_property(link)?;
    let p = &self.shared.world.properties[n];
    if !p.words().contains(&"written") || !self.shared.world.kinds[kind].kinds.is(p.owner) {
      return Err(Problem::new(link.at, "give a forward link list of this kind"));
    }
    self.strange(kind, &p.name, link.at)?;
    let place = self.used(n);
    let from = self.local(ValType::I32);
    let count = self.local(ValType::I32);
    out.extend([tee(from), Op::Property(place)]);
    Self::word("written", out);
    out.extend([
      tee(count),
      Op::W(W::I32Const(0)),
      Op::W(W::I32LtS),
      Op::W(W::If(BlockType::Empty)),
    ]);
    self.miss(
      "missing_link",
      ABOUT_PROPERTY,
      get(from),
      Op::W(W::I32Const(place as i32)),
      link.at,
      out,
    );
    out.extend([Op::W(W::End), get(count), Op::W(W::I64ExtendI32U)]);
    Ok(Type::Int)
  }

  /// Ask for membership without constructing a list of live targets.
  pub(super) fn links_to(&mut self, kind: usize, link: &Expr, other: &Expr, out: &mut Vec<Op>) -> Done<Type> {
    let found = self.named_property(link)?;
    let property = &self.shared.world.properties[found];
    let Holds::Links(to, _) = property.holds else {
      return Err(Problem::new(link.at, "give a link here"));
    };
    if !self.shared.world.kinds[kind].kinds.is(property.owner) {
      return Err(Problem::new(link.at, "this kind does not have that link"));
    }
    self.strange(kind, &property.name, link.at)?;
    let target = Type::Thing(self.shared.world.kinds[to].kinds.clone());
    let place = self.used(found);
    let from = self.local(ValType::I32);
    let answer = self.local(ValType::I32);
    out.extend([tee(from), Op::Property(place)]);
    let got = self.value(other, out)?;
    self.convert(&got, &target, "this link leads to", other.at, out)?;
    Self::word("links_to", out);
    out.extend([
      tee(answer),
      Op::W(W::I32Const(0)),
      Op::W(W::I32LtS),
      Op::W(W::If(BlockType::Empty)),
    ]);
    self.miss(
      "missing_link",
      ABOUT_PROPERTY,
      get(from),
      Op::W(W::I32Const(place as i32)),
      link.at,
      out,
    );
    out.extend([Op::W(W::End), get(answer)]);
    Ok(Type::Bool)
  }

  /// Whether the data has some properties of the thing on the stack:
  /// `slide.knows(Slide.height)`.
  pub(super) fn knows_all(&mut self, kind: usize, values: &[Expr], out: &mut Vec<Op>) -> Done<Type> {
    let thing = self.keep(&Type::Place, out)[0];
    let all = self.local(ValType::I32);
    out.extend([Op::W(W::I32Const(1)), set(all)]);
    out.push(Op::W(W::Block(BlockType::Empty)));
    for value in values {
      let found = self.named_property(value)?;
      let own = &self.shared.world.properties[found];
      let fits = self.shared.world.kinds[kind].kinds.is(own.owner) || kind == THING;
      let holds = &own.holds;
      let list = matches!(holds, Holds::Links(_, true));
      if !fits || !own.words().contains(&"knows") {
        let text = "knows needs a value, single link or forward list of this kind";
        return Err(Problem::new(value.at, text));
      }
      let geometry = matches!(holds, Holds::Value(Type::Geometry(_)));
      let text = matches!(holds, Holds::Value(kind) if kind.is_text());
      let link = if let Holds::Links(to, false) = holds {
        Some((*to, own.optional))
      } else {
        None
      };
      let place = self.used(found);
      self.shared.used.known_properties.insert(place);
      out.extend([get(thing), Op::Property(place)]);
      if geometry {
        Self::word("drawing_state", out);
        out.extend([Op::W(W::I32Const(0)), Op::W(W::I32GeS)]);
      } else if list {
        // An empty list is supplied even if it falls short of the minimum.
        Self::word("written", out);
        out.extend([Op::W(W::I32Const(0)), Op::W(W::I32GeS)]);
      } else if let Some((to, optional)) = link {
        // The single-link helper can fail only with a missing list or
        // target. An explicitly absent optional end is known.
        let covers = self.covers(to);
        out.extend([
          Op::W(W::I32Const(place as i32)),
          Op::W(W::I32Const(optional.into())),
          covers,
          Op::W(W::I32Const(code(Fault::Missing, value.at))),
          Op::Own(Own::One),
          Op::W(W::Drop),
          Op::W(W::GlobalGet(super::FAILED)),
          Op::W(W::I32Eqz),
          Op::W(W::I32Const(0)),
          Op::W(W::GlobalSet(super::FAILED)),
        ]);
      } else if text {
        Self::word("text_of", out);
        out.extend([Op::W(W::I32Const(-1)), Op::W(W::I32Ne)]);
      } else {
        let number = self.local(ValType::F64);
        Self::word("number_of", out);
        out.extend([tee(number), get(number), Op::W(W::F64Eq)]);
      }
      out.extend([tee(all), Op::W(W::I32Eqz), Op::W(W::BrIf(0))]);
    }
    out.extend([Op::W(W::End), get(all)]);
    Ok(Type::Bool)
  }
}

/// A line such as `x = (x, x)` doubles the type each time that it is read.
fn small(kind: Type, at: Span) -> Done<Type> {
  if kind.size() > 1_000 {
    return Err(Problem::new(at, "this has too many values in one"));
  }
  Ok(kind)
}

fn incomparable(kinds: [&Type; 2]) -> String {
  let [one, two] = kinds;
  if let Some(repair) = crate::units::repair(one, two) {
    return repair.to_owned();
  }
  let more = if kinds.contains(&&Type::Place) {
    ". For places, write `one.distance_to(other) <= mm(1)`"
  } else if let [Type::Quantity(a), Type::Quantity(b)] = kinds
    && a.name == b.name
  {
    return format!("the schema's {} and the built-in {} cannot mix", a.name, b.name);
  } else if kinds.iter().any(|kind| matches!(kind, Type::Maybe(_))) {
    ". One of them can be None: test it first with `is not None`"
  } else if kinds.iter().any(|kind| matches!(kind, Type::Quantity(_))) && kinds.iter().any(|kind| kind.is_number()) {
    let q = if one.is_number() { two } else { one };
    return format!(
      "{} cannot be compared with {}. Give the number a unit, such as mm(300). For zero use {}.zero()",
      one.shown(),
      two.shown(),
      q.shown()
    );
  } else {
    ""
  };
  format!("{} cannot be compared with {}{more}", one.shown(), two.shown())
}

/// Whether one number comes before another, or after it.
pub(super) fn less(kind: &Type, before: bool) -> W<'static> {
  sign_of(if before { "<" } else { ">" }, kind)
}

fn sign_of(sign: &str, kind: &Type) -> W<'static> {
  match (kind, sign) {
    (Type::Int, "==") => W::I64Eq,
    (Type::Int, "!=") => W::I64Ne,
    (Type::Int, "<") => W::I64LtS,
    (Type::Int, "<=") => W::I64LeS,
    (Type::Int, ">") => W::I64GtS,
    (Type::Int, _) => W::I64GeS,
    (Type::Bool | Type::Text, "==") => W::I32Eq,
    (Type::Bool | Type::Text, "!=") => W::I32Ne,
    (Type::Bool | Type::Text, "<") => W::I32LtU,
    (Type::Bool | Type::Text, "<=") => W::I32LeU,
    (Type::Bool | Type::Text, ">") => W::I32GtU,
    (Type::Bool | Type::Text, _) => W::I32GeU,
    (_, "==") => W::F64Eq,
    (_, "!=") => W::F64Ne,
    (_, "<") => W::F64Lt,
    (_, "<=") => W::F64Le,
    (_, ">") => W::F64Gt,
    _ => W::F64Ge,
  }
}

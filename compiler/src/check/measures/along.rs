//! Profiles and readings are opaque numbers, as places are. No copying of
//! their stretches into the rule, even for a section of a long line.

mod swings;

use super::{Body, Done, Expr, Fault, Op, Problem, Source, Span, Type, ValType, W, float, get, int, raw, set};
use crate::code::STEPS_LEFT;
use crate::types::LINE;

impl Body<'_, '_> {
  pub(in crate::check) fn profile(
    &mut self,
    name: &str,
    values: &[Expr],
    named: &[(String, Expr)],
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    let field = match name {
      "paired_gap" => 0,
      "nearest_gap" => 3,
      "height_above" => 1,
      _ => 2,
    };
    let count = if field == 2 { 1 } else { 2 };
    if !named.is_empty() || values.len() != count {
      return Err(Problem::new(
        at,
        format!("write `{name}({})`", if count == 1 { "line" } else { "left, right" }),
      ));
    }
    let mut sides = Vec::new();
    // Evaluate both arguments before reading either list.
    for value in values {
      let kind = self.value(value, out)?;
      let (slot, of) = match kind {
        Type::List(of) | Type::Links(of) => (self.keep(&Type::Place, out)[0], *of),
        Type::Tuple(kinds) => self.gather(&kinds, value.at, out)?,
        one => self.gather(&[one], value.at, out)?,
      };
      if matches!(field, 1 | 2)
        && let Type::Thing(kinds) = &of
      {
        let has_survey = self.shared.world.properties.iter().any(|p| {
          kinds.is(p.owner)
            && matches!(
              p.holds,
              crate::world::Holds::Value(Type::Geometry("GeoLineZ" | "GeoLineMaybeZ"))
            )
        });
        // A generic Line can carry samples copied by line_through.
        if kinds.number() != LINE && !has_survey {
          return Err(Problem::new(value.at, "height profiles require a surveyed line"));
        }
      }
      sides.push(Source::List(slot, of));
    }
    let line = Type::Thing(self.shared.world.kinds[LINE].kinds.clone());
    out.push(int(field));
    for (value, side) in values.iter().zip(sides) {
      let list = self.list_out(&line, &side, value, "a side takes", out)?;
      out.push(get(list));
    }
    if count == 1 {
      out.push(int(-1));
    }
    self.along_result("along_open", Type::Profile, at, out)
  }

  // A width and a height have the same type. Only follow names with
  // one unshadowed definition, as we do for drawings.
  pub(in crate::check) fn is_width(&self, value: &Expr) -> bool {
    use crate::ast::Kind;
    use crate::world::Item;

    match &value.kind {
      Kind::Name(name) => self.widths.contains(name),
      Kind::Call(function, _, _) => match &function.kind {
        Kind::Name(name) => matches!(self.item(name), Some(Item::Known("paired_gap" | "nearest_gap"))),
        Kind::Attribute(owner, word) if matches!(word.as_str(), "first" | "trim" | "between" | "up_to") => {
          self.is_width(owner)
        }
        _ => false,
      },
      _ => false,
    }
  }

  pub(in crate::check) fn on_profile(
    &mut self,
    owner: &Expr,
    name: &str,
    values: &[Expr],
    named: &[(String, Expr)],
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    if name == "change_over" {
      let example = if self.shared.world.is_script {
        "heights(line).changeOver(meters(5))"
      } else {
        "heights(line).change_over(m(5))"
      };
      if self.is_width(owner) {
        return Err(Problem::new(
          at,
          format!("a width has no height change. Write `{example}`"),
        ));
      }
      let hint = format!("give one positive finite length with a unit, as in `{example}`");
      let ([over], []) = (values, named) else {
        return Err(Problem::new(at, hint));
      };
      // Scaling the count to micrometres can fail before along_change.
      let outer = std::mem::replace(&mut self.in_window, true);
      let kind = self.value(over, out);
      self.in_window = outer;
      if kind? != Type::length() || self.invalid_window(over) {
        return Err(Problem::new(over.at, hint));
      }
      return self.along_result("along_change", Type::Profile, at, out);
    }
    if name == "swings" {
      let limit = match (values, named) {
        ([one], []) => one,
        ([], [(key, one)]) if key == "at_least" => one,
        _ => return Err(Problem::new(at, "write `profile.swings(at_least=mm(100))`")),
      };
      return self.swings(limit, at, out);
    }
    let (word, how, count, gives) = match name {
      "up_to" => ("along_slice", 3, 1, Type::Profile),
      "first" => ("along_slice", 0, 1, Type::Profile),
      "trim" => ("along_slice", 1, 1, Type::Profile),
      "between" => ("along_slice", 2, 2, Type::Profile),
      "min" => ("along_read", 0, 0, Type::Reading),
      "max" => ("along_read", 1, 0, Type::Reading),
      "at" => ("along_read", 2, 1, Type::Reading),
      "mean" => ("along_stat", 0, 0, Type::length()),
      "max_rate" => ("along_stat", 1, 0, Type::Float),
      "share_below" => ("along_stat", 2, 1, Type::Float),
      "rate_at" => ("along_stat", 3, 1, Type::Float),
      "length" => ("along_stat", 4, 0, Type::length()),
      "readings" => ("along_walk", 0, 0, Type::List(Box::new(Type::Reading))),
      _ => return Err(self.unknown_word(&Type::Profile, name, at)),
    };
    if !named.is_empty() || values.len() != count {
      let what = ["no arguments", "one length", "two lengths"][count];
      return Err(Problem::new(at, format!("`{name}` takes {what}")));
    }
    if word != "along_walk" {
      out.push(int(how));
      for value in values {
        let hint = if name == "share_below" {
          " (for example mm(850))"
        } else {
          ""
        };
        self.fitting(value, &Type::length(), &format!("`{name}`{hint} takes"), out)?;
      }
      let slots = if word == "along_slice" { 2 } else { 1 };
      for _ in count..slots {
        out.push(float(0.));
      }
    }
    self.along_result(word, gives, at, out)
  }

  // Check only literal counts. The run checks computed lengths.
  fn invalid_window(&self, over: &Expr) -> bool {
    use crate::ast::Kind;
    use crate::world::Item;

    if let Kind::Call(function, args, _) = &over.kind
      && let Kind::Name(name) = &function.kind
      && matches!(self.item(name), Some(Item::Unit(..) | Item::Quantity(_)))
      && let Some(count) = args.first()
    {
      return match &count.kind {
        Kind::Int(n) => *n <= 0,
        Kind::Float(n) => *n <= 0. || !n.is_finite(),
        Kind::Minus(n) => matches!(n.kind, Kind::Int(_) | Kind::Float(_)),
        _ => false,
      };
    }
    false
  }

  fn along_result(&mut self, word: &str, gives: Type, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let answer = self.along_answer(word, &gives, at, out);
    self.back(&gives, answer, at, out)?;
    Ok(gives)
  }

  fn along_answer(&mut self, word: &str, gives: &Type, at: Span, out: &mut Vec<Op>) -> u32 {
    if word != "along_slice" {
      out.extend([Op::W(W::GlobalGet(STEPS_LEFT)), Op::W(W::F64ConvertI64U)]);
      Self::word("along_budget", out);
      out.push(Op::W(W::Drop));
    }
    Self::word(word, out);
    let answer = self.local(raw(gives));
    out.push(set(answer));
    if word != "along_slice" {
      Self::word("along_steps", out);
      let steps = self.local(ValType::I64);
      out.extend([Op::W(W::I64ExtendI32U), set(steps)]);
      self.pay_all(steps, at, out);
    }
    let fault = if word == "along_change" {
      Fault::Window
    } else {
      Fault::Measured
    };
    self.unless_known(answer, gives, fault, at, out);
    answer
  }

  pub(in crate::check) fn reading(&mut self, name: &str, at: Span, out: &mut Vec<Op>) -> Done<Type> {
    let (word, which, gives) = match name {
      "value" => ("reading_length", 0, Type::length()),
      "after" => ("reading_length", 1, Type::length()),
      "at" => ("reading_place", 0, Type::Place),
      "beside" => ("reading_place", 1, Type::Place),
      _ => return Err(self.unknown_word(&Type::Reading, name, at)),
    };
    self.shared.used.calls.insert(format!("Reading.{name}"));
    out.push(int(which));
    Self::word(word, out);
    let answer = self.local(raw(&gives));
    out.push(set(answer));
    self.one_back(&gives, answer, at, out);
    Ok(gives)
  }
}

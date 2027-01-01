//! Invert simple comparisons for fuzz without changing their instructions.

use loxodrome_digest::targets::Expression;

use super::Body;
use crate::ast::{Expr, Kind};
use crate::code::Op;
use crate::world::Item;

impl Body<'_, '_> {
  // Both parsers give us the same tree. Only remember straight-line
  // definitions. A later assignment invalidates the old expression.
  pub(super) fn remember(&mut self, target: &Expr, value: &Expr) {
    if let Kind::Name(name) = &target.kind {
      let expression = self.expression(value);
      self.readings.remove(name);
      if self.depth == 0
        && let Some(expression) = expression
      {
        self.readings.insert(name.clone(), expression);
      }
    }
  }

  pub(super) fn guide(&self, a: &Expr, b: &Expr, left: &mut [Op], right: &mut [Op]) {
    let (input, limit, ops, reading, terms) = match (self.expression(a), self.expression(b)) {
      (Some(input @ Expression::Reading(_)), Some(Expression::Number(n))) => (input, n, right, a, left),
      (Some(Expression::Number(n)), Some(input @ Expression::Reading(_))) => (input, n, left, b, right),
      _ => return,
    };
    // Keep the actual site and its units for the coverage mutation.
    // The target describes the map, not a constant to patch in Wasm.
    if let Some(Op::Literal(_, _, units, _, slot)) = ops.iter_mut().find(|op| matches!(op, Op::Literal(..)))
      && let Some(target) = input.target(
        limit,
        units.as_deref().map(|(of, unit, _)| (of.as_str(), unit.as_str())),
      )
      && (target["of"] != "count" || target["count"] != limit || target["step"] != 1.)
    {
      share(reading, terms, &target);
      *slot = Some(Box::new(target));
    }
  }

  fn expression(&self, expr: &Expr) -> Option<Expression> {
    let input = match &expr.kind {
      Kind::Name(name) if self.readings.contains_key(name) => self.readings[name].clone(),
      Kind::Name(name) if matches!(self.item(name), Some(Item::Constant(_))) => {
        Expression::Number(self.folded(expr, self.file)?)
      }
      Kind::Int(n) => Expression::Number(*n as f64),
      Kind::Float(n) => Expression::Number(*n),
      Kind::Minus(v) => self.expression(v)?.math("*", Expression::Number(-1.))?,
      Kind::Math(op, a, b) => self.expression(a)?.math(op, self.expression(b)?)?,
      Kind::Call(function, args, _) => match &function.kind {
        Kind::Attribute(_, name) if name == "count" => {
          let unit = match &args.first()?.kind {
            Kind::Text(symbol) => symbol.as_str(),
            Kind::Name(word) if let Some(Item::Unit(_, symbol, _)) = self.item(word) => symbol,
            _ => return None,
          };
          let mut used = self.shared.used.units.iter().filter(|(_, name, _)| name == unit);
          let (q, _, _) = used.next()?;
          if used.next().is_some() {
            return None;
          }
          Expression::read(&self.shared.world.quantities[*q].name, unit)
        }
        Kind::Attribute(_, name) if matches!(name.as_str(), "length" | "distance_to" | "height_at") => {
          Expression::read("Length", "")
        }
        Kind::Name(name) if matches!(self.item(name), Some(Item::Unit(..))) => self.expression(args.first()?)?,
        Kind::Attribute(_, name) if name == "square_meters" => Expression::read("AreaSize", "m2"),
        Kind::Attribute(_, name) if name == "written" => Expression::count(),
        Kind::Name(name) if name == "len" => Expression::count(),
        Kind::Name(name) if matches!(name.as_str(), "round" | "int" | "float" | "$round") => {
          self.expression(args.first()?)?
        }
        _ => return None,
      },
      Kind::Name(_) | Kind::Attribute(..) => Expression::count(),
      _ => return None,
    };
    Some(input)
  }
}

// A change to the divisor in run / 10 < 80 can be seen around 800.
// Drawing ten rows instead is both expensive and unlikely to show it.
// Stop at calls and subscripts: their inner numbers have other jobs.
fn share(expr: &Expr, ops: &mut [Op], target: &serde_json::Value) {
  match &expr.kind {
    Kind::Math(_, a, b) => {
      share(a, ops, target);
      share(b, ops, target);
    }
    Kind::Minus(v) => share(v, ops, target),
    Kind::Int(_) | Kind::Float(_) => {
      for op in ops {
        if let Op::Literal(at, _, None, _, slot) = op
          && *at == expr.at
        {
          *slot = Some(Box::new(target.clone()));
          break;
        }
      }
    }
    _ => (),
  }
}

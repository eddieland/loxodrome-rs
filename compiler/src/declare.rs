//! What `@rule(…)` says, to compare with what Python says about it, and the
//! type that a rule measures.

use loxodrome_digest::units::{not_held, written};
use serde_json::{Value, json};

use crate::Problem;
use crate::ast::{Expr, Kind, Span};
use crate::check::Measure;
use crate::types::{Kinds, Type};
use crate::words::MEASURE;
use crate::world::{Item, World};

type Done<T> = Result<T, Problem>;

pub struct Rule {
  pub at: Span,
  /// One kind, or both ends of a link.
  pub each: Vec<Type>,
  pub limit_type: Type,
  pub numbers: Vec<Number>,
  /// As the core reads it, without what is only text.
  pub said: Value,
}

pub struct Number {
  pub name: String,
  pub kind: Type,
  pub input: bool,
}

struct Reader<'a> {
  world: &'a World,
  file: usize,
}

/// A value of a quantity, or a number.
struct Amount {
  kind: Type,
  base: f64,
}

/// `whole` of `loxodrome/src/loxodrome/rules/quantities.py`.
pub fn whole(count: f64) -> f64 {
  let near = count.trunc();
  let more = if (count - near).abs() >= 0.5 {
    1_f64.copysign(count)
  } else {
    0.0
  };
  near + more + 0.0
}

impl Reader<'_> {
  fn known(&self, value: &Expr) -> &str {
    match &value.kind {
      Kind::Name(name) => match self.world.item(self.file, name) {
        Some(Item::Known(name)) => name,
        _ => "",
      },
      _ => "",
    }
  }

  /// A limit or input stores only the name of its quantity. Two different
  /// scales under that name would make the same slot mean different things.
  fn declared_quantity(&self, q: usize, at: Span) -> Done<usize> {
    let current = &self.world.quantities[q];
    if crate::units::quantity(&current.name) == Some(q)
      && let Some(file) = self.world.schema
      && let Some(Item::Quantity(own)) = self.world.item(file, &current.name)
      && *own != q
    {
      let units = &self.world.quantities[*own].units;
      if units.len() != current.units.len() || !units.iter().all(|u| current.units.contains(u)) {
        let name = &current.name;
        return Err(Problem::new(
          at,
          format!("the schema's {name} and the built-in {name} cannot mix"),
        ));
      }
    }
    Ok(q)
  }

  /// The value behind a name at the top of the file.
  fn named<'e>(&'e self, value: &'e Expr) -> &'e Expr {
    if let Kind::Name(name) = &value.kind
      && let Some(Item::Constant(number)) = self.world.item(self.file, name)
    {
      return &self.world.constants[*number].1.value;
    }
    value
  }

  fn text(&self, value: &Expr) -> Done<String> {
    match &self.named(value).kind {
      Kind::Text(text) => Ok(text.clone()),
      _ => Err(Problem::new(value.at, "a compiled rule needs a text here")),
    }
  }

  fn number(&self, value: &Expr) -> Done<f64> {
    match &self.named(value).kind {
      Kind::Int(number) => Ok(*number as f64),
      Kind::Float(number) => Ok(*number),
      Kind::Minus(inner) => Ok(-self.number(inner)?),
      _ => Err(Problem::new(value.at, "a compiled rule needs a plain number here")),
    }
  }

  fn amount(&self, value: &Expr) -> Done<Amount> {
    let value = self.named(value);
    let (function, values) = match &value.kind {
      Kind::Call(function, values, _) => (function, values.as_slice()),
      Kind::Math("*", count, unit) => (unit, std::slice::from_ref(count.as_ref())),
      _ => {
        return Ok(Amount {
          kind: if matches!(value.kind, Kind::Float(_)) {
            Type::Float
          } else {
            Type::Int
          },
          base: self.number(value)?,
        });
      }
    };
    let wrong = || Problem::new(value.at, "a compiled rule needs a length such as `mm(300)`");
    let Kind::Name(name) = &function.kind else {
      return Err(wrong());
    };
    let (quantity, unit, direct, new) = match self.world.item(self.file, name) {
      Some(Item::Unit(q, unit, new)) => (*q, (*unit).to_owned(), true, *new),
      Some(Item::Quantity(q)) => (*q, self.text(values.get(1).ok_or_else(wrong)?)?, false, false),
      _ => return Err(wrong()),
    };
    let count = self.number(values.first().ok_or_else(wrong)?)?;
    let units = &self.world.quantities[quantity].units;
    let factor = units.iter().find(|one| one.0 == unit).ok_or_else(wrong)?.1;
    let raw = direct && factor == 1.;
    let base = if raw { count } else { whole(count * factor) };
    // A rule of the first words keeps its reach, as it was rounded before.
    if !raw
      && (self.world.form != crate::plain::Form::Legacy || new)
      && base.abs() < loxodrome_digest::LARGEST
      && let Err(near) = written(count, factor)
    {
      return Err(Problem::new(value.at, not_held(count, &unit, near)));
    }
    if !base.is_finite() || base.abs() >= loxodrome_digest::LARGEST {
      return Err(Problem::new(value.at, loxodrome_digest::module::QUANTITY_RANGE));
    }
    Ok(Amount {
      kind: self.world.quantity_type(quantity),
      base,
    })
  }
}

// Match Python's decimal literal after both parsers have converted it to
// the same float. Python checks the original digits for loss of precision.
fn step_ratio(value: f64) -> Option<(u64, u64)> {
  let decimal = value.to_string();
  let places = decimal.split_once('.').map_or(0, |(_, fraction)| fraction.len());
  let count = decimal.replace('.', "").parse().ok()?;
  loxodrome_digest::module::step_ratio(count, 10u128.checked_pow(places as u32)?)
}

fn argument<'e>(call: &'e Expr, name: &str, place: usize) -> Option<&'e Expr> {
  let Kind::Call(_, values, named) = &call.kind else {
    return None;
  };
  let named = named.iter().find(|one| one.0 == name).map(|one| &one.1);
  named.or_else(|| values.get(place))
}

/// The id in the one `@rule(…)` of the first file, whose `@` are `heads`. The
/// function below it need not compile.
pub fn id(world: &World, heads: &[Expr]) -> Option<String> {
  let read = Reader { world, file: 0 };
  let mut rules = heads
    .iter()
    .filter(|head| matches!(&head.kind, Kind::Call(function, ..) if read.known(function) == "rule"));
  let rule = rules.next().filter(|_| rules.next().is_none())?;
  read.text(argument(rule, "id", 0)?).ok()
}

/// Read `@rule(…)` of the first file.
///
/// # Errors
/// Returns a [`Problem`] if it says something that is not written out.
pub fn rule(world: &World) -> Done<Rule> {
  let read = Reader { world, file: 0 };
  let judge = &world.functions[world.rule()?].function;
  let none = || {
    let text = "has no `@rule(…)` above it, with `from loxodrome.rules import rule` on top";
    Problem::new(judge.at, format!("`{}` {text}", judge.name))
  };
  let rule = judge.decorator.as_ref().ok_or_else(none)?;
  let wants = |name: &str| Problem::new(rule.at, format!("`@rule` needs `{name}`"));
  if !matches!(&rule.kind, Kind::Call(function, ..) if read.known(function) == "rule") {
    return Err(none());
  }
  let id = read.text(argument(rule, "id", 0).ok_or_else(|| wants("id"))?)?;
  let version = read.number(argument(rule, "version", 9).ok_or_else(|| wants("version"))?)?;
  // On a kind, the type of what the function takes says it.
  if let Some(one) = judge.parameters.iter().find(|one| one.only_named) {
    let text = format!("`{}` gets what it judges without a name: leave out the `*`", judge.name);
    return Err(Problem::new(one.at, text));
  }
  let own = judge.parameters.first();
  let said = argument(rule, "each", 9).filter(|each| !matches!(each.kind, Kind::Nothing));
  let each = said.or(own.map(|one| &one.kind)).ok_or_else(|| wants("each"))?;
  let no_each = || match own {
    Some(own) if said.is_none() => {
      let text = "is a kind by its own name, such as `slide: Slide`";
      Problem::new(each.at, format!("the type of `{}` {text}", own.name))
    }
    _ => Problem::new(each.at, "`each` is a kind or a link"),
  };
  let kind_of = |value: &Expr| match &value.kind {
    Kind::Name(name) => match world.item(0, name) {
      Some(Item::Kind(kind)) => Ok(*kind),
      Some(Item::Strange(problem)) => Err(problem.clone()),
      _ => Err(no_each()),
    },
    _ => Err(no_each()),
  };
  let thing = |kind: usize| -> Kinds { world.kinds[kind].kinds.clone() };
  let (kinds, link) = match &each.kind {
    Kind::Attribute(owner, name) => {
      let link = world.property_of(kind_of(owner)?, name).ok_or_else(no_each)?;
      let one = &world.properties[link];
      let crate::world::Holds::Links(to, _) = one.holds else {
        return Err(no_each());
      };
      (vec![one.owner, to], Some(link))
    }
    _ => (vec![kind_of(each)?], None),
  };
  if let Some(pair) = argument(rule, " pair", usize::MAX) {
    let first = &world.kinds[kinds[0]];
    let second = &world.kinds[kind_of(pair)?];
    for kind in [first, second] {
      if ![crate::types::POINT, crate::types::LINE, crate::types::AREA]
        .iter()
        .any(|&base| kind.kinds.is(base))
      {
        return Err(Problem::new(
          pair.at,
          format!(
            "{} has no drawing in the schema. Give pairs a kind with a drawing",
            kind.name
          ),
        ));
      }
    }
    if first.kinds != second.kinds && (first.kinds.is(second.kinds.number()) || second.kinds.is(first.kinds.number())) {
      let parent = if first.kinds.is(second.kinds.number()) {
        second
      } else {
        first
      };
      return Err(Problem::new(
        pair.at,
        format!(
          "{} and {} overlap. Use pairs({}, within=…)",
          first.name, second.name, parent.name
        ),
      ));
    }
  }
  let plain = |amount: &Amount| match &amount.kind {
    Type::Quantity(one) => {
      let quantity = &world.quantities[one.number];
      let smallest = quantity.units.iter().find(|unit| unit.1 == 1.0);
      json!({ "count": amount.base, "unit": smallest.map(|unit| &unit.0), "of": quantity.name })
    }
    _ => json!(amount.base),
  };
  let mut said = json!({
    "id": id,
    "version": version,
    "kind": world.kinds[kinds[0]].table,
    "link": link.map(|link| world.properties[link].name.clone()),
  });
  let comparison = |call: &Expr, limit: &mut Value| -> Done<()> {
    if let Some(value) = argument(call, "exact", usize::MAX) {
      let Kind::Bool(exact) = read.named(value).kind else {
        return Err(Problem::new(value.at, "use exact=True or exact=False on a limit"));
      };
      limit["exact"] = json!(exact);
    }
    if let (Some(step), Some(unit)) = (argument(call, " step", usize::MAX), argument(call, " unit", usize::MAX)) {
      let Some((count, denominator)) = step_ratio(read.number(step)?) else {
        return Err(Problem::new(
          step.at,
          "round_to takes a positive step in the named unit",
        ));
      };
      limit["round_to"] = json!({"count":count, "unit":read.text(unit)?, "ties":"away_from_zero"});
      if denominator != 1 {
        limit["round_to"]["denominator"] = json!(denominator);
      }
    }
    Ok(())
  };
  let limit_type = if world.form != crate::plain::Form::Legacy && argument(rule, "limit", 9).is_none() {
    Type::Nothing
  } else {
    let limit = read.named(argument(rule, "limit", 9).ok_or_else(|| wants("limit"))?);
    let Kind::Call(function, ..) = &limit.kind else {
      return Err(wants("limit"));
    };
    let stricter = match read.known(function) {
      "AtMost" | "Band" | "Below" => 1,
      "AtLeast" | "Above" => -1,
      _ => return Err(wants("limit")),
    };
    let name = read.text(argument(limit, "name", 0).ok_or_else(|| wants("limit"))?)?;
    // The number is in the file beside the rule. The code says what it counts.
    let band = read.known(function) == "Band";
    let of = argument(limit, "of", 1 + usize::from(band)).filter(|value| !matches!(value.kind, Kind::Nothing));
    let of = match of.map(|value| (value.at, &value.kind)) {
      None => None,
      Some((at, Kind::Name(name))) => match world.item(0, name) {
        Some(Item::Quantity(number)) => Some(read.declared_quantity(*number, at)?),
        _ => {
          return Err(Problem::new(
            at,
            "a limit is a quantity, such as `Length`, or a whole number: then leave it out",
          ));
        }
      },
      Some((at, _)) => {
        return Err(Problem::new(
          at,
          "write what the limit is, such as `Length`. The number stands in the file beside the rule",
        ));
      }
    };
    let limit_type = of.map_or(Type::Int, |number| world.quantity_type(number));
    said["limit"] = json!({
        "name":name,"stricter":stricter,"break_at":matches!(read.known(function),"Above"|"Below")
    });
    comparison(limit, &mut said["limit"])?;
    if band {
      said["limit"]["upper"] = json!(read.text(argument(limit, "upper", 1).ok_or_else(|| wants("limit"))?)?);
    }
    if let Some(number) = of {
      said["limit"]["value"] = json!({ "of": world.quantities[number].name });
    }
    limit_type
  };
  let mut numbers = Vec::new();
  let mut declarations = Vec::new();
  if let Some(extra) = argument(rule, "numbers", 9) {
    let Kind::List(list) = &read.named(extra).kind else {
      return Err(Problem::new(
        extra.at,
        "write numbers as a list of Input, Band, Above, Below, AtLeast or AtMost",
      ));
    };
    for one in list {
      let one = read.named(one);
      let Kind::Call(function, ..) = &one.kind else {
        return Err(wants("numbers"));
      };
      let stricter = match read.known(function) {
        "AtMost" | "Band" | "Below" => 1,
        "AtLeast" | "Above" => -1,
        "Input" => 0,
        _ => return Err(wants("numbers")),
      };
      let name = read.text(argument(one, "name", 0).ok_or_else(|| wants("numbers"))?)?;
      let band = read.known(function) == "Band";
      let quantity = match argument(one, "of", 1 + usize::from(band)) {
        None => None,
        Some(value) => match &value.kind {
          Kind::Name(n) => match world.item(0, n) {
            Some(Item::Quantity(q)) => Some(read.declared_quantity(*q, value.at)?),
            _ => return Err(wants("numbers")),
          },
          _ => {
            return Err(Problem::new(
              value.at,
              format!("{name} needs a quantity type or no type for a count"),
            ));
          }
        },
      };
      let mut declared = json!({"name":name,"stricter":stricter,"of":quantity.map(|q|&world.quantities[q].name)});
      declared["break_at"] = json!(matches!(read.known(function), "Above" | "Below"));
      if band {
        declared["upper"] = json!(read.text(argument(one, "upper", 1).ok_or_else(|| wants("numbers"))?)?);
      }
      comparison(one, &mut declared)?;
      declarations.push(declared);
      numbers.push(Number {
        name,
        kind: quantity.map_or(Type::Int, |q| world.quantity_type(q)),
        input: stricter == 0,
      });
    }
  }
  said["numbers"] = json!(declarations);
  if let Some(reach) = argument(rule, "reach", 9).filter(|value| !matches!(value.kind, Kind::Nothing)) {
    let length = read.amount(reach)?;
    if length.kind != Type::length() {
      return Err(Problem::new(reach.at, "`reach` is a length"));
    }
    said["reach"] = plain(&length);
  }
  if let Some(horizon) = argument(rule, "horizon", 9).filter(|v| !matches!(v.kind, Kind::Nothing)) {
    let amount = read.amount(horizon)?;
    if amount.kind != limit_type {
      return Err(Problem::new(
        horizon.at,
        "give the horizon in the same quantity as the limit",
      ));
    }
    said["horizon"] = plain(&amount);
  }
  Ok(Rule {
    at: rule.at,
    limit_type,
    numbers,
    said,
    each: kinds.into_iter().map(|kind| Type::Thing(thing(kind))).collect(),
  })
}

/// The edition of each measurement of the schema that the code asks, as Python
/// says it. Those of the engine have none.
///
/// # Errors
/// Returns a [`Problem`] if Python knows none.
pub fn editions(asked: &[Measure], said: &Value) -> Done<Value> {
  let edition = |one: &Measure| match said.get(&one.name) {
    Some(edition @ Value::String(_)) => Ok((one.name.clone(), edition.clone())),
    _ => {
      let text = format!(
        "Python does not say with which edition of `{}` this rule was made",
        one.name
      );
      Err(Problem::new(one.at, text))
    }
  };
  Ok(Value::Object(
    asked
      .iter()
      .filter(|one| one.from == MEASURE)
      .map(edition)
      .collect::<Done<_>>()?,
  ))
}

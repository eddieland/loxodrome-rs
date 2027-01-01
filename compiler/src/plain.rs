//! Lower checked numeric signatures to the same declarations and operations
//! as a Measured rule. Keep source spans, including for faults inside a check.

use std::collections::BTreeMap;

use crate::Problem;
use crate::ast::{Do, Expr, File, Function, Kind, Parameter, Span, Statement};

type Done<T> = Result<T, Problem>;

fn name(value: &Expr) -> &str {
  if let Kind::Name(key) = &value.kind { key } else { "" }
}

fn id(key: &str, at: Span) -> Expr {
  Expr {
    at,
    kind: Kind::Name(key.into()),
  }
}

fn call(word: &str, args: Vec<Expr>, at: Span) -> Expr {
  Expr {
    at,
    kind: Kind::Call(Box::new(id(word, at)), args, vec![]),
  }
}

fn method(owner: Expr, word: &str, args: Vec<Expr>, named: Vec<(String, Expr)>, at: Span) -> Expr {
  let function = Expr {
    at,
    kind: Kind::Attribute(Box::new(owner), word.into()),
  };
  Expr {
    at,
    kind: Kind::Call(Box::new(function), args, named),
  }
}

fn assign(key: &str, value: Expr) -> Statement {
  let at = value.at;
  Statement {
    at,
    kind: Do::Assign(id(key, at), None, value),
  }
}

fn annotation(arg: &Parameter) -> (&str, &str) {
  match &arg.kind.kind {
    Kind::Index(direction, of) => (name(direction), name(of)),
    _ => ("Input", name(&arg.kind)),
  }
}

/// Settings are read before a rule runs, including when compiling without
/// Python.
pub(crate) fn fixed_number(value: &Expr) -> Done<()> {
  let mut lookup = None;
  value.walk(&mut |part| {
    if matches!(part.kind, Kind::Index(..)) || matches!(&part.kind, Kind::Attribute(_, word) if word == "get") {
      lookup = Some(part.at);
    }
  });
  if let Some(at) = lookup {
    return Err(Problem::new(
      at,
      "write a literal limit or setting in the rule signature or its TOML file. A table is read only when the rule runs",
    ));
  }
  Ok(())
}

fn declaration(arg: &Parameter, height: bool) -> Done<Expr> {
  let (direction, of) = annotation(arg);
  let of = if height { "Length" } else { of };
  let at = arg.at;
  let wrong = || Problem::new(at, format!("write the type and default of {}", arg.name));
  let Some(default) = &arg.default else {
    return Err(wrong());
  };
  fixed_number(default)?;
  let Kind::Call(word, _, options) = &default.kind else {
    return Err(wrong());
  };
  let input = direction == "Input";
  if name(word) != if input { "setting" } else { "limit" } || of.is_empty() {
    return Err(wrong());
  }
  let mut args = vec![Expr {
    at,
    kind: Kind::Text(arg.name.clone()),
  }];
  let mut named = vec![];
  let exact = options.iter().find(|(k, _)| k == "exact");
  let step = options.iter().find(|(k, _)| k == "round_to");
  if of != "int" {
    args.push(id(if height { " Length" } else { of }, at));
  }
  if input || of == "int" {
    if exact.is_some() || step.is_some() {
      return Err(Problem::new(at, "only a limit on a quantity takes exact or round_to"));
    }
  } else {
    let full = match (exact, step) {
      (
        Some((
          _,
          Expr {
            kind: Kind::Bool(true), ..
          },
        )),
        None,
      ) => true,
      (None, Some((_, step))) => {
        let symbol = |word: &Expr| {
          crate::units::unit(name(word))
            .filter(|(q, _)| Some(*q) == crate::units::quantity(of))
            .map(|(_, u)| u)
        };
        let (value, unit) = match &step.kind {
          Kind::Math("*", value, word) => (&**value, symbol(word).ok_or_else(wrong)?),
          Kind::Call(word, args, keys) if keys.is_empty() => match args.as_slice() {
            [value] => (value, symbol(word).ok_or_else(wrong)?),
            [
              value,
              Expr {
                kind: Kind::Text(u), ..
              },
            ] if name(word) == of => (value, u.as_str()),
            _ => return Err(wrong()),
          },
          _ => return Err(wrong()),
        };
        let suffix = format!("_{}", unit.replace('/', "_per_").to_lowercase());
        if !arg.name.ends_with(&suffix) {
          return Err(Problem::new(at, "round_to must use the quantity and unit of the limit"));
        }
        named.push((" step".into(), value.clone()));
        named.push((
          " unit".into(),
          Expr {
            at,
            kind: Kind::Text(unit.into()),
          },
        ));
        false
      }
      _ => {
        return Err(Problem::new(
          at,
          format!(
            "{}: say how it compares: exact=True, or round_to= one step in the unit of its name",
            arg.name
          ),
        ));
      }
    };
    named.push((
      "exact".into(),
      Expr {
        at,
        kind: Kind::Bool(full),
      },
    ));
  }
  let word = if input { " Input" } else { direction };
  Ok(Expr {
    at,
    kind: Kind::Call(Box::new(id(word, at)), args, named),
  })
}

#[derive(Clone, PartialEq)]
struct Limit {
  key: String,
  direction: String,
  of: String,
  height: bool,
}

type Limits = BTreeMap<String, Limit>;

struct Checks {
  primary: String,
  required: Vec<String>,
  // A helper receives the same named limits at each call. This lets
  // compilation erase the handles without passing any threshold values.
  helpers: BTreeMap<String, Vec<Parameter>>,
  scopes: BTreeMap<String, Limits>,
  form: Form,
}

/// Only Pass, Fail and reasoned Skip need the extra status word and ABI.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub(super) enum Form {
  #[default]
  Legacy,
  Numeric,
  Decisions,
}

/// Whether this file has a rule that returns Result. Python works out the
/// constants of such a file without rounding.
pub(super) fn is_new(file: &File) -> bool {
  // Measured imported as Result still declares a legacy rule.
  let result = |(from, word, _, here): &(String, String, _, String)| {
    from == "loxodrome.rules" && word == "Result" && here == "Result"
  };
  file.imports.iter().any(result)
    && file.inside.functions.iter().any(|f| {
      f.returns.as_ref().is_some_and(|e| name(e) == "Result")
        && matches!(&f.decorator, Some(Expr { kind: Kind::Call(word, ..), .. }) if name(word) == "rule")
    })
}

pub(super) fn lower(file: &mut File) -> Done<Form> {
  if !is_new(file) {
    return Ok(Form::Legacy);
  }
  let functions = &mut file.inside.functions;
  let Some(main) = functions
    .iter_mut()
    .find(|f| f.decorator.is_some() && f.returns.as_ref().is_some_and(|e| name(e) == "Result"))
  else {
    return Ok(Form::Legacy);
  };
  let Some(Expr {
    kind: Kind::Call(word, _, options),
    ..
  }) = &mut main.decorator
  else {
    return Ok(Form::Legacy);
  };
  if name(word) != "rule" {
    return Ok(Form::Legacy);
  }
  if options
    .iter()
    .any(|(key, _)| matches!(key.as_str(), "limit" | "numbers"))
  {
    return Err(Problem::new(main.at, "keep all numbers in the signature"));
  }
  let at = main.at;
  let judge = main.name.clone();
  let mut limits = Limits::new();
  let mut numbers = vec![];
  let mut inputs = vec![];
  let mut first = None;
  let mut body = vec![];
  let count = main.parameters.iter().take_while(|arg| arg.default.is_none()).count();
  // Only the built-in Height is erased to a Length at the limit boundary.
  let heights = file
    .imports
    .iter()
    .any(|(from, word, _, here)| from == "loxodrome.rules" && word == "Height" && here == word);
  for arg in main.parameters.drain(count..) {
    let (direction, of) = annotation(&arg);
    let height = heights && of == "Height";
    if height && direction == "Input" {
      let hint = format!(
        "Use Length for a setting. For a height above the datum, write Height({}).",
        arg.name
      );
      return Err(Problem::new(arg.at, hint));
    }
    let declared = declaration(&arg, height)?;
    if direction == "Input" {
      let Kind::Call(_, args, _) = &declared.kind else {
        unreachable!()
      };
      body.push(assign(&arg.name, call(" setting", args.clone(), arg.at)));
      inputs.push(declared);
    } else {
      limits.insert(
        arg.name.clone(),
        Limit {
          key: arg.name.clone(),
          direction: direction.into(),
          of: of.into(),
          height,
        },
      );
      if first.is_none() {
        first = Some(arg.name);
        options.push(("limit".into(), declared));
      } else {
        numbers.push(declared);
      }
    }
  }
  let primary = first.unwrap_or_default();
  numbers.extend(inputs);
  options.push((
    "numbers".into(),
    Expr {
      at,
      kind: Kind::List(numbers),
    },
  ));
  body.append(&mut main.body);
  main.body = body;
  let mut next = vec![main.name.clone()];
  let required = limits.keys().cloned().collect();
  let scopes = BTreeMap::from([(main.name.clone(), limits)]);
  let helpers = functions
    .iter()
    .filter(|f| f.decorator.is_none())
    .map(|f| (f.name.clone(), f.parameters.clone()))
    .collect();
  let mut checks = Checks {
    primary,
    form: Form::Numeric,
    helpers,
    scopes,
    required,
  };
  while let Some(key) = next.pop() {
    let function = functions.iter_mut().find(|f| f.name == key).unwrap();
    let limits = checks.scopes[&key].clone();
    function.parameters.retain(|arg| !limits.contains_key(&arg.name));
    function.returns = Some(id(" Measured", function.at));
    checks.body(&mut function.body, &limits, &mut next)?;
  }
  for word in [
    " decision",
    " gap",
    "Input",
    "setting",
    "Measured",
    "also",
    "NoVerdict",
    "Length",
  ] {
    file.imports.push((
      "loxodrome.rules".into(),
      word.into(),
      at,
      if word.starts_with(' ') {
        word.to_owned()
      } else {
        format!(" {word}")
      },
    ));
  }
  file
    .imports
    .push(("loxodrome.rules".into(), " point".into(), at, " point".into()));
  let main = functions.iter_mut().find(|f| f.name == judge).unwrap();
  if let Some(helper) = lower_pairs(main)? {
    functions.push(helper);
    for word in ["near", "emit"] {
      file
        .imports
        .push(("loxodrome.rules".into(), word.into(), at, format!(" {word}")));
    }
  }
  Ok(checks.form)
}

/// Leave the engine a rule on the first kind. The author's function is a
/// helper so that a return, even inside a loop, finishes just this pair.
fn lower_pairs(main: &mut Function) -> Done<Option<Function>> {
  let Some(Expr {
    kind: Kind::Call(_, _, options),
    ..
  }) = &mut main.decorator
  else {
    return Ok(None);
  };
  let Some((_, each)) = options.iter().find(|(key, _)| key == "each") else {
    return Ok(None);
  };
  let Kind::Call(word, kinds, named) = &each.kind else {
    return Ok(None);
  };
  if name(word) != "pairs" {
    return Ok(None);
  }
  let at = each.at;
  if let [link] = kinds.as_slice()
    && let Kind::Attribute(owner, field) = &link.kind
  {
    return Err(Problem::new(
      at,
      format!("for a link, write each={}.{field}", name(owner)),
    ));
  }
  let [(key, within)] = named.as_slice() else {
    return Err(Problem::new(at, "give pairs a distance, such as within=meters(1)"));
  };
  if key != "within" || !(1..=2).contains(&kinds.len()) {
    return Err(Problem::new(
      at,
      "write pairs(Post, within=meters(1)) or pairs(Post, Slide, within=meters(2))",
    ));
  }
  if options.iter().any(|(k, _)| matches!(k.as_str(), "reach" | "horizon")) {
    return Err(Problem::new(
      at,
      "within sets the search bounds for pairs. Leave out reach and horizon",
    ));
  }
  let [first, second] = main.parameters.as_slice() else {
    return Err(Problem::new(
      main.at,
      "give the rule both members of the pair before the numbers",
    ));
  };
  let partner = kinds.last().unwrap();
  if kinds.len() == 2 && name(&kinds[0]) == name(partner) {
    return Err(Problem::new(partner.at, "give the same kind just once in pairs"));
  }
  for (arg, kind) in [(first, &kinds[0]), (second, partner)] {
    if name(kind).is_empty() || name(&arg.kind) != name(kind) {
      return Err(Problem::new(
        arg.at,
        format!("pairs needs {}: {}", arg.name, name(kind)),
      ));
    }
  }

  let owner = id(" owner", at);
  let other = id(" other", at);
  let once = kinds.len() == 1;
  let mut search = call(" near", vec![partner.clone(), owner.clone(), within.clone()], at);
  if once && let Kind::Call(_, _, named) = &mut search.kind {
    named.push((
      "once_per_pair".into(),
      Expr {
        at,
        kind: Kind::Bool(true),
      },
    ));
  }
  let within = within.clone();
  let partner = partner.clone();
  options.retain(|(key, _)| key != "each");
  // Keep the second kind until declaration, where the schema is available.
  options.push((" pair".into(), partner));
  options.push(("reach".into(), within));

  let helper_name = format!("{} (pair)", main.name);
  let answer = call(&helper_name, vec![owner, other.clone()], main.at);
  let emit = Statement {
    at,
    kind: Do::Expr(call(" emit", vec![other.clone(), answer], at)),
  };
  let body = vec![
    Statement {
      at,
      kind: Do::For(other, search, vec![emit]),
    },
    Statement {
      at,
      kind: Do::Return(Some(method(id(" Measured", at), "nothing", vec![], vec![], at))),
    },
  ];
  let parameter = Parameter {
    name: " owner".into(),
    ..first.clone()
  };
  Ok(Some(Function {
    name: helper_name,
    at: main.at,
    parameters: std::mem::replace(&mut main.parameters, vec![parameter]),
    returns: main.returns.clone(),
    body: std::mem::replace(&mut main.body, body),
    decorator: None,
  }))
}

impl Checks {
  fn body(&mut self, body: &mut Vec<Statement>, limits: &Limits, next: &mut Vec<String>) -> Done<()> {
    for mut statement in std::mem::take(body) {
      match &mut statement.kind {
        Do::If(arms, other) => {
          for (_, arm) in arms {
            self.body(arm, limits, next)?;
          }
          if let Some(arm) = other {
            self.body(arm, limits, next)?;
          }
        }
        Do::While(_, inner) | Do::For(_, _, inner) => self.body(inner, limits, next)?,
        Do::Return(None) => {
          let at = statement.at;
          statement.kind = Do::Return(Some(method(id(" Measured", at), "nothing", vec![], vec![], at)));
        }
        Do::Return(Some(value)) => {
          if matches!(&value.kind, Kind::Call(word,args,named) if name(word)=="Done" && args.is_empty() && named.is_empty())
          {
            let at = value.at;
            *value = method(id(" Measured", at), "nothing", vec![], vec![], at);
          } else {
            self.answer(value, limits, next, Some(body))?;
          }
        }
        Do::Expr(Expr {
          kind: Kind::Call(word, args, named),
          at,
        }) if name(word) == "emit" => {
          if let [(key, place)] = named.as_slice()
            && key == "along"
            && args.len() == 2
          {
            args.push(place.clone());
            named.clear();
          }
          let Some(answer) = args.get_mut(1) else {
            return Err(Problem::new(*at, "emit needs an answer"));
          };
          let answer = match &mut answer.kind {
            Kind::Lambda(_, inner) => inner.as_mut(),
            _ => answer,
          };
          self.answer(answer, limits, next, None)?;
        }
        _ => {}
      }
      body.push(statement);
    }
    Ok(())
  }

  fn answer(
    &mut self,
    value: &mut Expr,
    limits: &Limits,
    next: &mut Vec<String>,
    mut before: Option<&mut Vec<Statement>>,
  ) -> Done<()> {
    let at = value.at;
    if let Kind::Choice(_, one, other) = &mut value.kind {
      self.answer(one, limits, next, None)?;
      return self.answer(other, limits, next, None);
    }
    let Kind::Call(word, args, named) = &mut value.kind else {
      return Err(Problem::new(at, "give a check or a call to a helper"));
    };
    let word = name(word);
    if let Some(params) = self.helpers.get(word) {
      if args.len() != params.len() || !named.is_empty() {
        return Err(Problem::new(
          at,
          "pass each helper argument once in order, including its limits",
        ));
      }
      let mut scope = Limits::new();
      for (arg, param) in std::mem::take(args).into_iter().zip(params) {
        if let Some(limit) = limits.get(name(&arg)) {
          if annotation(param) != (&limit.direction, &limit.of) {
            return Err(Problem::new(
              arg.at,
              format!(
                "{} is {}[{}]. Give {} in {word}(…) that type to pass it on",
                name(&arg),
                limit.direction,
                limit.of,
                param.name
              ),
            ));
          }
          scope.insert(param.name.clone(), limit.clone());
        } else {
          args.push(arg);
        }
      }
      if let Some(old) = self.scopes.get(word) {
        if old != &scope {
          return Err(Problem::new(at, "use a separate helper for each set of limits"));
        }
      } else {
        self.scopes.insert(word.into(), scope);
        next.push(word.into());
      }
      return Ok(());
    }
    if word == "Gap" && args.len() == 2 && named.is_empty() {
      *value = call(" gap", vec![call(" NoVerdict", std::mem::take(args), at)], at);
      return Ok(());
    }
    if matches!(word, "Pass" | "Fail" | "Skip") {
      if word != "Skip" && !self.required.is_empty() {
        return Err(Problem::new(at, "a rule with limits must return check(…)"));
      }
      self.form = Form::Decisions;
      let status = match word {
        "Pass" => 3,
        "Fail" => 4,
        _ => 5,
      };
      if (word == "Pass" && !args.is_empty())
        || (word != "Fail" && !named.is_empty())
        || (word != "Pass"
          && !matches!(&args[..], [Expr{kind:Kind::Text(s),..}] if loxodrome_digest::module::valid_reason(s)))
      {
        return Err(Problem::new(at, format!("give {word} its literal arguments")));
      }
      let mut fields = vec![Expr {
        at,
        kind: Kind::Int(status),
      }];
      fields.append(args);
      let result = call(" decision", fields, at);
      *value = places(result, named, 0, at)?;
      return Ok(());
    }
    if word != "check" {
      return Err(Problem::new(at, "return check(…), Pass(), Fail(…), Skip(…) or Gap(…)"));
    }
    let mut readings = BTreeMap::new();
    let count = args.len();
    for arg in args {
      let (limit, reading) = pair(arg, limits)?;
      // Evaluate once in source order, even if the leading limit is last.
      let reading = if count == 1 {
        reading.clone()
      } else {
        let statements = before.as_mut().ok_or_else(|| {
          Problem::new(
            at,
            "return a check with several readings from a helper before emitting it",
          )
        })?;
        let local = format!(" reading {}", limit.key);
        statements.push(assign(&local, reading.clone()));
        id(&local, reading.at)
      };
      let reading = if limit.height {
        let at = reading.at;
        method(reading, "above_datum", vec![], vec![], at)
      } else {
        reading
      };
      if readings.insert(&limit.key, reading).is_some() {
        return Err(Problem::new(
          at,
          format!("this check compares with {} twice", limit.key),
        ));
      }
    }
    let primary = readings
      .remove(&self.primary)
      .ok_or_else(|| Problem::new(at, format!("this check leaves out {}", self.primary)))?;
    for key in &self.required {
      if *key != self.primary && !readings.contains_key(key) {
        return Err(Problem::new(at, format!("this check leaves out {key}")));
      }
    }
    if let Some(before) = before {
      for (key, reading) in readings {
        let at = reading.at;
        let args = vec![
          Expr {
            at,
            kind: Kind::Text(key.clone()),
          },
          reading,
        ];
        before.push(Statement {
          at,
          kind: Do::Expr(call(" also", args, at)),
        });
      }
    }
    *value = places(call(" Measured", vec![primary], at), named, count, at)?;
    Ok(())
  }
}

fn places(mut result: Expr, named: &[(String, Expr)], count: usize, at: Span) -> Done<Expr> {
  for (label, place) in named {
    if label == "self" {
      return Err(Problem::new(
        place.at,
        "self is reserved in check(…). Use another name for this place, such as beside",
      ));
    }
    if label == "could_grow" {
      let Kind::Call(gap, args, named) = &place.kind else {
        return Err(Problem::new(place.at, "could_grow takes a gap"));
      };
      if count != 1 || name(gap) != "Gap" || !named.is_empty() || args.len() != 2 {
        return Err(Problem::new(place.at, "could_grow needs one comparison and a gap"));
      }
      result = method(result, "lower_bound", args.clone(), vec![], at);
    } else {
      let spot = call(" point", vec![place.clone()], place.at);
      result = if label == "at" {
        method(result, "at", vec![spot], vec![], at)
      } else {
        method(result, "show", vec![], vec![(label.clone(), spot)], at)
      };
    }
  }
  Ok(result)
}

fn pair<'a>(arg: &'a Expr, limits: &'a Limits) -> Done<(&'a Limit, &'a Expr)> {
  let bad = |text| Problem::new(arg.at, text);
  let wrong = || bad("give a comparison with one limit");
  let (left, sign, right, word) = match &arg.kind {
    Kind::Compare(first, rest) => {
      let [(sign, right)] = rest.as_slice() else {
        return Err(bad(
          "two signs in a row. Give check(…) two comparisons: check(low <= x, x <= high)",
        ));
      };
      (first.as_ref(), *sign, right, false)
    }
    Kind::Call(function, values, named) if values.len() == 2 && named.is_empty() => {
      (&values[0], name(function), &values[1], true)
    }
    Kind::All(_) => return Err(bad("`and` would drop a comparison. Give check(…) both, with a comma")),
    Kind::Any(_) => {
      return Err(bad(
        "`or` would drop a comparison, and check(…) needs every comparison to hold",
      ));
    }
    _ => return Err(wrong()),
  };
  let (limit, reading, mirror) = match (limits.get(name(left)), limits.get(name(right))) {
    (None, Some(limit)) => (limit, left, false),
    (Some(limit), None) if !word => (limit, right, true),
    _ => {
      fixed_number(arg)?;
      return Err(wrong());
    }
  };
  let (usual, reversed, spelling) = match limit.direction.as_str() {
    "AtMost" => ("<=", ">=", "at_most"),
    "AtLeast" => (">=", "<=", "at_least"),
    "Below" => ("<", ">", "below"),
    "Above" => (">", "<", "above"),
    _ => return Err(wrong()),
  };
  let want = if word {
    spelling
  } else if mirror {
    reversed
  } else {
    usual
  };
  if sign != want {
    return Err(Problem::new(
      arg.at,
      format!(
        "{} is {}, so compare with {want}, not {sign}",
        limit.key, limit.direction
      ),
    ));
  }
  Ok((limit, reading))
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use crate::{compile, declare, read};

  #[test]
  fn plain_checks_keep_the_first_limit_and_refuse_a_boolean() {
    let source = r#"from loxodrome.rules import AtMost, Below, Result, check, below, limit, rule
from kinds import Post

@rule("post.load", version=1, severity="error")
def load(post: Post, most: AtMost[int] = limit(3, why="steps"), stop: Below[int] = limit(4, why="posts")) -> Result:
    return check(below(4, stop), 3 <= most)
"#;
    let kinds = "from loxodrome.rules import Point\nclass Post(Point):\n    pass\n";
    let mut files = [("rules.load".into(), source.into()), ("kinds".into(), kinds.into())];
    let declared = declare::rule(&read(&files, None).unwrap()).unwrap().said;
    assert_eq!(declared["limit"]["name"], "most");
    assert_eq!(declared["numbers"][0]["break_at"], true);
    let said = json!({"rule":declared, "examples":[], "plain_source":loxodrome_digest::digest(source)});
    wasmparser::validate(&compile(&files, &said, 1).unwrap()).unwrap();
    for op in ["and", "or"] {
      files[0].1 = source.replace("stop), 3", &format!("stop) {op} 3"));
      let error = compile(&files, &said, 1).unwrap_err();
      assert_eq!(error.at.line, 6);
      assert!(error.text.contains("would drop a comparison"));
    }
  }
}

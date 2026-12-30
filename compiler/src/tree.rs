//! The syntax tree of a rule that another reader made, as JSON.
//!
//! The checker gives types to a tree and never looks at the text again, so a
//! language needs a reader of its own and nothing else. `typescript/read.mjs`
//! is one. Each expression and each statement is `[line, column, length, what,
//! …]`, and what the rule says about itself comes beside the tree.

use serde_json::Value;

use crate::ast::{Do, Each, Expr, File, Fold, Function, Kind, Parameter, Span, Statement};
use crate::world::KINDS;

type Made<T> = Result<T, String>;

/// Name of the function that judges.
pub const JUDGE: &str = "judge";
const SIGNS: [&str; 15] = [
  "+", "-", "*", "/", "|", "<", "<=", ">", ">=", "==", "!=", "is", "is not", "in", "not in",
];

/// A file of the tree, with its number among all.
///
/// # Errors
/// Says what is no tree. Whoever wrote the rule cannot mend that.
pub fn file(value: &Value, number: u32) -> Made<File> {
  let read = Reader(number);
  let top = Span {
    file: number,
    ..Span::TOP
  };
  let mut made = File {
    imports: all(&value["imports"], |one| {
      Ok((text(&one[0])?, text(&one[1])?, top, text(&one[2])?))
    })?,
    ..File::default()
  };
  made.inside.functions = all(&value["functions"], |one| read.function(one))?;
  Ok(made)
}

/// Put `@rule(…)` above the function that judges, as a rule in Python has it.
/// `rule` has the class of the kind that is judged, and the place where the
/// rule says what it is.
///
/// # Errors
/// As [`file`].
pub fn decorate(file: &mut File, rule: &Value, said: &Value) -> Made<()> {
  let at = Reader(0).at(list(&rule["at"])?)?;
  let class = &text(&rule["class"])?;
  let plain = |kind: Kind| Expr { at, kind };
  let mut imports = Vec::new();
  let mut name = |from: &str, name: &str| {
    let here = format!("%{name}");
    if !imports.iter().any(|one: &(String, String, Span, String)| one.3 == here) {
      imports.push((from.to_owned(), name.to_owned(), at, here.clone()));
    }
    plain(Kind::Name(here))
  };
  // `Length` stands in `loxodrome.rules`, and the others beside the kinds.
  let from = |name: &str| if name == "Length" { "loxodrome.rules" } else { KINDS };
  let (word, version) = (text(&said["id"])?, said["version"].as_i64().ok_or("no version")?);
  let limit = &said["limit"];
  let declaration = |n: &Value| {
    let mut args = vec![plain(Kind::Text(text(&n["name"])?))];
    let sort = if let Some(high) = n["upper"].as_str() {
      args.push(plain(Kind::Text(high.to_owned())));
      "Band"
    } else {
      match n["stricter"].as_i64() {
        Some(1) if n["break_at"] == true => "Below",
        Some(-1) if n["break_at"] == true => "Above",
        Some(1) => "AtMost",
        Some(-1) => "AtLeast",
        _ => "Input",
      }
    };
    Ok::<_, String>((sort, args))
  };
  let options = |n: &Value| {
    n["exact"]
      .as_bool()
      .map(|b| ("exact".to_owned(), plain(Kind::Bool(b))))
      .into_iter()
      .collect()
  };
  let (sort, mut given) = declaration(limit)?;
  if let Some(of) = limit["value"]["of"].as_str() {
    given.push(name(from(of), of));
  }
  let limit = plain(Kind::Call(
    Box::new(name("loxodrome.rules", sort)),
    given,
    options(limit),
  ));
  let kind = name(KINDS, class);
  let each = match &said["link"] {
    Value::Null => kind,
    link => plain(Kind::Attribute(Box::new(kind), text(link)?)),
  };
  let mut named = vec![
    ("version".to_owned(), plain(Kind::Int(version))),
    ("each".to_owned(), each),
    ("limit".to_owned(), limit),
  ];
  let numbers = said["numbers"]
    .as_array()
    .ok_or("Declare the rule’s numbers as a list.")?;
  let mut all = Vec::new();
  for n in numbers {
    let (sort, mut given) = declaration(n)?;
    if let Some(of) = n["of"].as_str() {
      given.push(name(from(of), of));
    }
    all.push(plain(Kind::Call(
      Box::new(name("loxodrome.rules", sort)),
      given,
      options(n),
    )));
  }
  named.push(("numbers".to_owned(), plain(Kind::List(all))));
  if let Some(count) = said["reach"]["count"].as_f64() {
    let given = vec![
      plain(Kind::Float(count)),
      plain(Kind::Text(text(&said["reach"]["unit"])?)),
    ];
    let length = plain(Kind::Call(Box::new(name("loxodrome.rules", "Length")), given, vec![]));
    named.push(("reach".to_owned(), length));
  }
  let horizon = &said["horizon"];
  if !horizon.is_null() {
    let value = if let Some(of) = horizon["of"].as_str() {
      let count = horizon["count"].as_f64().ok_or("invalid horizon")?;
      let args = vec![plain(Kind::Float(count)), plain(Kind::Text(text(&horizon["unit"])?))];
      plain(Kind::Call(Box::new(name(from(of), of)), args, vec![]))
    } else {
      plain(Kind::Int(horizon.as_i64().ok_or("expected a whole horizon")?))
    };
    named.push(("horizon".into(), value));
  }
  let above = plain(Kind::Call(
    Box::new(name("loxodrome.rules", "rule")),
    vec![plain(Kind::Text(word))],
    named,
  ));
  let judge = file.inside.functions.iter_mut().find(|one| one.name == JUDGE);
  judge.ok_or("no `judge`")?.decorator = Some(above);
  for one in imports {
    if !file.imports.iter().any(|known| known.3 == one.3) {
      file.imports.push(one);
    }
  }
  Ok(())
}

fn list(value: &Value) -> Made<&Vec<Value>> {
  value.as_array().ok_or_else(|| format!("no list: {value}"))
}

pub fn text(value: &Value) -> Made<String> {
  value
    .as_str()
    .map(str::to_owned)
    .ok_or_else(|| format!("no text: {value}"))
}

fn sign(value: &Value) -> Made<&'static str> {
  let found = SIGNS.iter().find(|one| value == **one);
  found.copied().ok_or_else(|| format!("no sign: {value}"))
}

fn all<T>(value: &Value, one: impl Fn(&Value) -> Made<T>) -> Made<Vec<T>> {
  list(value)?.iter().map(one).collect()
}

fn maybe<T>(value: &Value, one: impl Fn(&Value) -> Made<T>) -> Made<Option<T>> {
  if value.is_null() {
    Ok(None)
  } else {
    one(value).map(Some)
  }
}

/// One file. `file` of each place is its number.
struct Reader(u32);

impl Reader {
  fn at(&self, value: &[Value]) -> Made<Span> {
    let number = |at: usize| value.get(at).and_then(Value::as_u64).ok_or("no place");
    Ok(Span {
      line: number(0)? as u32,
      column: number(1)? as u32,
      length: number(2)? as u32,
      file: self.0,
    })
  }

  fn function(&self, one: &Value) -> Made<Function> {
    let parameters = all(&one["parameters"], |one| {
      let parts = list(one)?;
      Ok(Parameter {
        name: text(&parts[0])?,
        at: self.at(&parts[1..])?,
        kind: self.expr(&parts[4])?,
        default: None,
        only_named: false,
      })
    })?;
    Ok(Function {
      name: text(&one["name"])?,
      at: self.at(list(&one["at"])?)?,
      parameters,
      returns: Some(self.expr(&one["returns"])?),
      body: all(&one["body"], |one| self.statement(one))?,
      decorator: None,
    })
  }

  fn boxed(&self, value: &Value) -> Made<Box<Expr>> {
    self.expr(value).map(Box::new)
  }

  fn expr(&self, value: &Value) -> Made<Expr> {
    let at = self.at(list(value)?)?;
    let many = |value: &Value| all(value, |one| self.expr(one));
    let part = |number: usize| &value[4 + number];
    let kind = match value[3].as_str().ok_or("no expression")? {
      "int" => Kind::Int(part(0).as_i64().ok_or("no whole number")?),
      "float" => Kind::Float(part(0).as_f64().ok_or("no number")?),
      "text" => Kind::Text(text(part(0))?),
      "bool" => Kind::Bool(part(0) == true),
      "lambda" => Kind::Lambda(vec![], self.boxed(part(0))?),
      "unary" => Kind::Lambda(vec![(text(part(0))?, at)], self.boxed(part(1))?),
      "nothing" => Kind::Nothing,
      "name" => Kind::Name(text(part(0))?),
      "attribute" => Kind::Attribute(self.boxed(part(0))?, text(part(1))?),
      "call" => Kind::Call(
        self.boxed(part(0))?,
        many(part(1))?,
        all(part(2), |one| Ok((text(&one[0])?, self.expr(&one[1])?)))?,
      ),
      "index" => Kind::Index(self.boxed(part(0))?, self.boxed(part(1))?),
      "slice" => Kind::Slice(
        maybe(part(0), |one| self.boxed(one))?,
        maybe(part(1), |one| self.boxed(one))?,
        part(2) == true,
      ),
      "not" => Kind::Not(self.boxed(part(0))?),
      "minus" => Kind::Minus(self.boxed(part(0))?),
      "math" => Kind::Math(sign(part(0))?, self.boxed(part(1))?, self.boxed(part(2))?),
      "compare" => Kind::Compare(
        self.boxed(part(0))?,
        all(part(1), |one| Ok((sign(&one[0])?, self.expr(&one[1])?)))?,
      ),
      "all" => Kind::All(many(part(0))?),
      "any" => Kind::Any(many(part(0))?),
      "choice" => Kind::Choice(self.boxed(part(0))?, self.boxed(part(1))?, self.boxed(part(2))?),
      "tuple" => Kind::Tuple(many(part(0))?),
      "list" => Kind::List(many(part(0))?),
      "each" => Kind::Each(Box::new(Each {
        value: self.expr(part(0))?,
        target: self.expr(part(1))?,
        list: self.expr(part(2))?,
        condition: maybe(part(3), |one| self.expr(one))?,
      })),
      "fold" => Kind::Fold(Box::new(Fold {
        so_far: text(part(0))?,
        kind: self.expr(part(1))?,
        target: self.expr(part(2))?,
        list: self.expr(part(3))?,
        start: maybe(part(4), |one| self.expr(one))?,
        value: self.expr(part(5))?,
      })),
      other => return Err(format!("no expression: {other}")),
    };
    Ok(Expr { at, kind })
  }

  fn statement(&self, value: &Value) -> Made<Statement> {
    let at = self.at(list(value)?)?;
    let body = |value: &Value| all(value, |one| self.statement(one));
    let part = |number: usize| &value[4 + number];
    let kind = match value[3].as_str().ok_or("no statement")? {
      "assign" => Do::Assign(
        self.expr(part(0))?,
        maybe(part(2), |one| self.expr(one))?,
        self.expr(part(1))?,
      ),
      "set_present" => Do::SetPresent(self.expr(part(0))?, self.expr(part(1))?),
      "do" => Do::Expr(self.expr(part(0))?),
      "if" => Do::If(vec![(self.expr(part(0))?, body(part(1))?)], maybe(part(2), body)?),
      "while" => Do::While(self.expr(part(0))?, body(part(1))?),
      "for" => Do::For(self.expr(part(0))?, self.expr(part(1))?, body(part(2))?),
      "return" => Do::Return(maybe(part(0), |one| self.expr(one))?),
      "raise" => Do::Raise(self.expr(part(0))?),
      "pass" => Do::Pass,
      "break" => Do::Break,
      "continue" => Do::Continue,
      other => return Err(format!("no statement: {other}")),
    };
    Ok(Statement { at, kind })
  }
}

/// What the checker says in the words of Python, and the same for TypeScript.
/// The rest of what it says names no language, or is about lines that no reader
/// of TypeScript lets pass.
const WORDS: [(&str, &str); 12] = [
  (
    "write `is not None`: Python takes no quantity as true or false",
    "ask `pit !== null`: a quantity is neither true nor false",
  ),
  (
    "`round(…)`, `floor(…)` and `int(…)` give",
    "`Math.round(…)` and `Math.floor(…)` give",
  ),
  ("Write `int(…)`", "Write `Number(…)`"),
  (
    "test it first with `if … is not None`",
    "ask first in the same line or an `if`, as in `if (pit !== null) …`",
  ),
  (
    "Test it first with `if … is not None`",
    "Ask first in the same line or an `if`, as in `if (pit !== null) …`",
  ),
  (
    "test it first with `is not None`",
    "ask first in the same line or an `if`, as in `if (pit !== null) …`",
  ),
  (
    "Test it first with `is not None`",
    "Ask first in the same line or an `if`, as in `if (pit !== null) …`",
  ),
  (" | None", " | null"),
  ("None", "`null`"),
  ("`raise`", "`throw`"),
  ("`append`", "`push`"),
  ("In Python", "Here"),
];

/// What the checker says, in the words of TypeScript.
pub fn in_script(text: &str) -> String {
  let mut text = text.to_owned();
  for (python, script) in WORDS {
    text = text.replace(python, script);
  }
  if let Some(at) = text.find(". Start it as a float") {
    text.replace_range(at.., ". Give what comes here a name of its own");
  }
  let text = listed(&text);
  let plain = [
    ("int", "a whole number"),
    ("float", "a number"),
    ("bool", "a boolean"),
    ("str", "a text"),
  ];
  let mut out = String::new();
  for (at, part) in text.split(' ').enumerate() {
    if at > 0 {
      out.push(' ');
    }
    let word = part.trim_end_matches([',', '.', ':']);
    let named = plain.iter().find(|one| one.0 == word);
    out.push_str(&named.map_or_else(|| part.to_owned(), |one| one.1.to_owned() + &part[word.len()..]));
  }
  out
}

/// `Post[]` for `list[Post]` and `Links[Post]`, and `[Post, number]` for
/// `tuple[Post, float]`.
fn listed(text: &str) -> String {
  let begins = ["list[", "Links[", "tuple["]
    .iter()
    .filter_map(|word| text.find(word).map(|at| (at, at + word.len())));
  let Some((at, inside)) = begins.min() else {
    return text.to_owned();
  };
  let mut deep = 1;
  let end = text[inside..].find(|one| {
    deep += i32::from(one == '[') - i32::from(one == ']');
    deep == 0
  });
  let Some(end) = end.map(|end| inside + end) else {
    return text.to_owned();
  };
  let named = |one: &str| match one {
    "int" => "whole number".to_owned(),
    "float" => "number".to_owned(),
    "bool" => "boolean".to_owned(),
    "str" => "string".to_owned(),
    other => other.to_owned(),
  };
  let held = listed(&text[inside..end]);
  let made = if !text[at..].starts_with("tuple[") {
    let one = named(&held);
    if one.contains(" | ") {
      format!("({one})[]")
    } else {
      format!("{one}[]")
    }
  } else {
    format!("[{}]", held.split(", ").map(named).collect::<Vec<_>>().join(", "))
  };
  format!("{}{made}{}", &text[..at], listed(&text[end + 1..]))
}

#[cfg(test)]
mod tests {
  use super::in_script;

  #[test]
  fn speaks_the_language_of_the_rule() {
    for (python, script) in [
      (
        "`plus` takes Length, and this is Length | None. Test it first with `if … is not None`",
        "`plus` takes Length, and this is Length | null. Ask first in the same line or an `if`, as in `if (pit !== null) …`",
      ),
      (
        "one value is list[Post] and the other is int",
        "one value is Post[] and the other is a whole number",
      ),
      (
        "one is list[Post | None], the other Links[Frame] | None or tuple[Post, float]",
        "one is (Post | null)[], the other Frame[] | null or [Post, number]",
      ),
      ("write `print` in a hint", "write `print` in a hint"),
    ] {
      assert_eq!(in_script(python), script);
    }
  }
}

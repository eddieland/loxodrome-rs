//! Reads the words of a file into a tree, and says what it does not know.

use crate::Problem;
use crate::ast::{Block, Class, Constant, Do, Each, Expr, File, Function, Kind, Parameter, Span, Statement};
use crate::lex::{Token, lex};

type Read<T> = Result<T, Problem>;

fn overflow(at: Span) -> Problem {
  Problem::new(at, "this is no number that fits into 64 bits")
}

/// By place, and by name.
type Arguments = (Vec<Expr>, Vec<(String, Expr)>);

/// Functions of Python that can change what a name means.
const CHANGING: [&str; 9] = [
  "exec",
  "eval",
  "setattr",
  "delattr",
  "globals",
  "locals",
  "vars",
  "getattr",
  "__import__",
];

fn changes(words: &[(Token, Span)]) -> bool {
  let calls = |word: &(Token, Span)| matches!(&word.0, Token::Name(name) if CHANGING.contains(&name.as_str()));
  words
    .iter()
    .any(|word| calls(word) || matches!(word.0, Token::Sign(":=")))
}

const KEYWORDS: [&str; 32] = [
  "and", "as", "assert", "async", "await", "break", "class", "continue", "def", "del", "elif", "else", "except",
  "finally", "for", "from", "global", "if", "import", "in", "is", "lambda", "nonlocal", "not", "or", "pass", "raise",
  "return", "try", "while", "with", "yield",
];
/// What a rule cannot use, and what to do instead.
const REFUSED: [(&str, &str); 12] = [
  ("assert", "a rule ends with a value or with `raise NoVerdict(…)`"),
  ("async", "a rule has nothing to wait for"),
  ("await", "a rule has nothing to wait for"),
  ("class", "classes stand at the top of a schema"),
  (
    "del",
    "nothing has to be deleted. For a dict without some entries write `{k: n for k, n in counts.items() if n > 0}`",
  ),
  (
    "global",
    "keep nothing from one thing to the next: the result would depend on their order",
  ),
  ("nonlocal", "give the value to the function and return it"),
  (
    "try",
    "leave errors alone: a missing value ends the rule by itself, with the reason",
  ),
  (
    "except",
    "leave errors alone: a missing value ends the rule by itself, with the reason",
  ),
  (
    "finally",
    "leave errors alone: a missing value ends the rule by itself, with the reason",
  ),
  ("with", "a rule has nothing to open"),
  ("yield", "return a list"),
];
/// How deep expressions and blocks can lie in each other, and how many parts a
/// sum can have. It keeps strange files from filling the stack.
const DEEPEST: usize = 60;
const MOST_PARTS: usize = 200;
/// Both together: a sum in a sum in a sum is as deep as all of their parts.
const DEEPEST_TREE: usize = 250;

/// Functions that can change what another name means.
/// Type of `self`, which nobody can write.
pub const SELF: &str = " self";

struct Parser {
  words: Vec<(Token, Span)>,
  at: usize,
  depth: usize,
}

/// Read a file. What a compiled rule cannot use is kept apart, by its name.
///
/// # Errors
/// Returns the first [`Problem`] that leaves the rest of the file unclear.
pub fn parse(source: &str, number: u32) -> Read<File> {
  let mut parser = Parser {
    words: lex(source, number)?,
    at: 0,
    depth: 0,
  };
  let mut file = File::default();
  while parser.word().0 != Token::End {
    let from = parser.at;
    if let Some(problem) = parser.head_changes() {
      file.inside.runs.push(problem);
    }
    if parser.is_word("class") {
      match parser.class() {
        Ok(class) => file.classes.push(class),
        Err(problem) => parser.pass_over(from, problem, &mut file.inside),
      }
    } else if parser.is_word("from") {
      if let Err(problem) = parser.import(&mut file) {
        parser.pass_over(from, problem, &mut file.inside);
      }
    } else {
      parser.member(&mut file.inside);
    }
  }
  // `global LIMIT` in a function: it can get another value at any time.
  for (at, (word, span)) in parser.words.iter().enumerate() {
    if *word == Token::Name("global".into()) {
      let changed = parser.words[at + 1..].iter().map_while(|one| match &one.0 {
        Token::Name(name) => Some(Some(name)),
        Token::Sign(",") => Some(None),
        _ => None,
      });
      let problem = Problem::new(
        *span,
        "a function changes this value, and a compiled rule remembers nothing",
      );
      let changed = changed.flatten().map(|name| (name.clone(), problem.clone()));
      file.inside.strange.extend(changed);
    }
  }
  Ok(file)
}

impl Parser {
  fn word(&self) -> &(Token, Span) {
    &self.words[self.at]
  }

  fn here(&self) -> Span {
    self.words[self.at].1
  }

  fn before(&self) -> Span {
    self.words[self.at - 1].1
  }

  fn wrong<T>(&self, text: &str) -> Read<T> {
    if let Token::Strange(problem) = &self.word().0 {
      return Err(problem.clone());
    }
    if let Token::Sign(sign) = &self.word().0
      && [":=", "<", ">", "&", "^", "~", "|"].contains(sign)
      && (*sign == ":=" || text.starts_with("a value is missing"))
    {
      // `1 << 2` comes here at its second sign.
      return Err(Problem::new(
        self.here(),
        format!("a compiled rule has no such use of `{sign}`"),
      ));
    }
    Err(Problem::new(
      self.here(),
      format!("{text}. Here is {}", self.word().0.shown()),
    ))
  }

  fn is(&self, sign: &str) -> bool {
    matches!(&self.word().0, Token::Sign(known) if *known == sign)
  }

  /// `|=`, which the lexer gives as two signs.
  fn merges(&self) -> bool {
    self.is("|") && matches!(self.words.get(self.at + 1), Some((Token::Sign("="), _)))
  }

  fn is_word(&self, word: &str) -> bool {
    matches!(&self.word().0, Token::Name(name) if name == word)
  }

  fn takes(&mut self, word: &str) -> bool {
    let there = self.is_word(word) || self.is(word);
    self.at += usize::from(there);
    there
  }

  fn expect(&mut self, sign: &str, text: &str) -> Read<()> {
    if self.takes(sign) {
      return Ok(());
    }
    self.wrong(&format!("`{sign}` is missing: {text}"))
  }

  fn newline(&mut self) -> Read<()> {
    if self.word().0 == Token::Newline {
      self.at += 1;
      return Ok(());
    }
    self.wrong("the line should end here")
  }

  fn name(&mut self, text: &str) -> Read<(String, Span)> {
    let (word, at) = self.word().clone();
    let Token::Name(name) = word else {
      return self.wrong(text);
    };
    if let Some((_, instead)) = REFUSED.iter().find(|refused| refused.0 == name) {
      return Err(Problem::new(at, *instead));
    }
    if KEYWORDS.contains(&name.as_str()) {
      return self.wrong(text);
    }
    self.at += 1;
    Ok((name, at))
  }

  /// Go one level down, and back up afterwards.
  fn deeper<T>(&mut self, read: impl FnOnce(&mut Self) -> Read<T>) -> Read<T> {
    if self.depth == DEEPEST {
      return Err(Problem::new(self.here(), "this is nested too deeply"));
    }
    self.depth += 1;
    let result = read(self);
    self.depth -= 1;
    result
  }

  /// Go to the next line that stands as deep as the one at `from`, which has a
  /// problem. Whoever uses a name that this one could change is told: for
  /// `LIMITS = {}` that is `LIMITS`, and for `Swing.room = other` or
  /// `for kind in kinds:` each name in it.
  fn pass_over(&mut self, from: usize, problem: Problem, into: &mut Block) {
    self.depth = 0;
    self.at = from;
    while self.is("@") {
      self.line();
    }
    let start = self.at;
    self.line();
    let mut open = 0;
    while self.word().0 == Token::Indent || open > 0 {
      match self.word().0 {
        Token::Indent => open += 1,
        Token::Dedent => open -= 1,
        Token::End => break,
        _ => {}
      }
      self.at += 1;
    }
    let words = &self.words[start..self.at];
    let mut names = words.iter().filter_map(|word| match &word.0 {
      Token::Name(name) => Some(name),
      _ => None,
    });
    let sign = |at: usize, sign: &str| matches!(words.get(at), Some((Token::Sign(known), _)) if *known == sign);
    let mut depth = 0;
    let gives = words.iter().filter(|word| {
      match word.0 {
        Token::Sign("(" | "[" | "{") => depth += 1,
        Token::Sign(")" | "]" | "}") => depth -= 1,
        _ => {}
      }
      depth == 0 && word.0 == Token::Sign("=")
    });
    let several = gives.count() > 1;
    let first = names.next().map_or("", String::as_str);
    let defines = ["def", "class", "async"].contains(&first);
    let found: Vec<String> = if defines {
      names.find(|name| *name != "def").into_iter().cloned().collect()
    } else if !KEYWORDS.contains(&first) && (sign(1, ":") || sign(1, "=") && !several) {
      vec![first.to_owned()]
    } else {
      std::iter::once(first)
        .chain(names.map(String::as_str))
        .map(str::to_owned)
        .collect()
    };
    if !defines {
      into.unread.push(problem.clone());
    }
    let all_of_it = first == "from" && words.iter().any(|word| word.0 == Token::Sign("*"));
    // Its imports run for nobody, and whoever uses such a name is told.
    let types_only =
      first == "if" && sign(2, ":") && matches!(&words[1].0, Token::Name(name) if name == "TYPE_CHECKING");
    let known = ["def", "class", "async", "import", "from", "pass"].contains(&first) && !all_of_it;
    let known = known || types_only;
    // `LOW, HIGH = 1, 2`
    let names_only = words.iter().take_while(|word| word.0 != Token::Sign("="));
    let names_only = names_only.enumerate().all(|(at, word)| match &word.0 {
      Token::Name(name) => at % 2 == 0 && !KEYWORDS.contains(&name.as_str()),
      sign => at % 2 == 1 && *sign == Token::Sign(","),
    });
    let gives = !KEYWORDS.contains(&first)
      && (sign(1, ":") || !several && names_only && words.iter().any(|word| word.0 == Token::Sign("=")));
    if !known && (!gives || changes(words)) {
      into.runs.push(problem.clone());
    }
    into
      .strange
      .extend(found.into_iter().map(|name| (name, problem.clone())));
  }

  /// What Python runs of a function or a class before anybody calls it:
  /// decorators, defaults and bases.
  fn head_changes(&mut self) -> Option<Problem> {
    let from = self.at;
    while self.is("@") {
      self.line();
    }
    let defines = ["def", "class", "async"].iter().any(|word| self.is_word(word));
    self.line();
    let words = &self.words[from..self.at];
    self.at = from;
    let text = "this can change what other names mean, and a compiled rule does not follow it";
    (defines && changes(words)).then(|| Problem::new(self.words[from].1, text))
  }

  fn line(&mut self) {
    while !matches!(self.word().0, Token::Newline | Token::End) {
      self.at += 1;
    }
    self.at += usize::from(self.word().0 == Token::Newline);
  }

  /// A function or a value with a name, at the top of a file or in a class.
  fn member(&mut self, into: &mut Block) {
    let from = self.at;
    let next = |at: usize| self.words.get(from + at).map(|word| &word.0);
    if self.is_word("if")
      && matches!(next(1), Some(Token::Name(name)) if name == "__name__")
      && matches!(next(2), Some(Token::Sign("==")))
      && matches!(next(3), Some(Token::Text(text)) if text == "__main__")
      && matches!(next(4), Some(Token::Sign(":")))
    {
      // What only runs if somebody starts the file changes nothing for others.
      let mut nothing = Block::default();
      return self.pass_over(from, Problem::new(self.word().1, ""), &mut nothing);
    }
    if self.is("@") {
      let mut above = Vec::new();
      while self.takes("@") {
        if let Token::Name(name) = &self.word().0 {
          above.push(name.clone());
        }
        self.line();
      }
      if let (true, Some((Token::Name(name), _))) = (self.is_word("def"), self.words.get(self.at + 1)) {
        into.decorated.push((name.clone(), above));
      }
      self.at = from;
    }
    let is_function = self.is_word("def") || self.is("@");
    if let Err(problem) = self.known_member(into) {
      self.pass_over(from, problem, into);
    } else if !is_function && changes(&self.words[from..self.at]) {
      let text = "this can change what other names mean, and a compiled rule does not follow it";
      into.runs.push(Problem::new(self.words[from].1, text));
    }
  }

  fn known_member(&mut self, into: &mut Block) -> Read<()> {
    if matches!(self.word().0, Token::Text(_)) || self.is_word("pass") {
      self.at += 1;
      return self.newline();
    }
    if self.is(".")
      && self.words[self.at..]
        .iter()
        .take(3)
        .all(|word| word.0 == Token::Sign("."))
    {
      self.at += 3;
      return self.newline();
    }
    let mut decorator = None;
    if self.takes("@") {
      if !["rule", "measurement", "engine_word"]
        .iter()
        .any(|one| self.is_word(one))
      {
        return self.wrong("a compiled rule has no decorator but `@rule(…)`");
      }
      let head = self.expression()?;
      into.heads.push(head.clone());
      decorator = Some(head);
      self.newline()?;
      if !self.is_word("def") {
        return self.wrong("a function stands below `@rule(…)` and `@measurement`");
      }
    }
    if self.is_word("import") {
      return self.wrong("write `from … import …`, so that a reader sees where each word comes from");
    }
    if self.takes("def") {
      let function = self.function()?;
      into.functions.push(Function { decorator, ..function });
      return Ok(());
    }
    let (name, at) = self.name("outside of functions a file only gives names to values")?;
    if self.is("[") || self.is(".") {
      return self
        .wrong("at the top of a file give each name its value once. Write a table with all its entries together");
    }
    let kind = if self.takes(":") {
      Some(self.expression()?)
    } else {
      None
    };
    self.expect("=", "outside of functions a file only gives names to values")?;
    let value = self.list()?;
    self.newline()?;
    into.constants.push(Constant { name, at, kind, value });
    Ok(())
  }

  fn class(&mut self) -> Read<Class> {
    self.expect("class", "a kind or a quantity")?;
    let (name, at) = self.name("a class needs a name")?;
    let mut bases = Vec::new();
    if self.takes("(") {
      let (values, named) = self.arguments()?;
      if let Some((_, value)) = named.first() {
        return Err(Problem::new(value.at, "a class has only bases here"));
      }
      bases = values;
    }
    self.expect(":", "a block starts after it")?;
    if self.word().0 != Token::Newline {
      return self.wrong("begin a new line after the colon");
    }
    self.at += 1;
    if self.word().0 != Token::Indent {
      return self.wrong("the block should be indented");
    }
    self.at += 1;
    let begin = self.at;
    let mut inside = Block::default();
    while !matches!(self.word().0, Token::Dedent | Token::End) {
      inside.runs.extend(self.head_changes());
      self.member(&mut inside);
    }
    self.at += usize::from(self.word().0 == Token::Dedent);
    let functions = inside.functions.iter().map(|one| (&one.name, one.at));
    let all = functions.chain(inside.constants.iter().map(|one| (&one.name, one.at)));
    let all: Vec<(String, Span)> = all.map(|(name, at)| (name.clone(), at)).collect();
    for (at, (name, span)) in all.iter().enumerate() {
      if all[..at].iter().any(|one| one.0 == *name) {
        let twice = Problem::new(*span, format!("`{name}` is there already"));
        inside.strange.push((name.clone(), twice));
      }
    }
    // Python looks for the names of a default in the class first.
    let own = inside.functions.iter().map(|one| &one.name);
    let own = own.chain(inside.constants.iter().map(|one| &one.name));
    let own: Vec<&String> = own.chain(inside.strange.iter().map(|one| &one.0)).collect();
    let mut hidden = Vec::new();
    for function in &inside.functions {
      for default in function.parameters.iter().filter_map(|one| one.default.as_ref()) {
        default.walk(&mut |one| {
          if let Kind::Name(name) = &one.kind
            && own.contains(&name)
          {
            let text = format!("here `{name}` is the one of the class. Write its value");
            hidden.push((function.name.clone(), Problem::new(one.at, text)));
          }
        });
      }
    }
    inside.strange.extend(hidden);
    let other =
      |word: &&(Token, Span)| matches!(&word.0, Token::Name(name) if name.starts_with("__") && !name.ends_with("__"));
    if let Some((_, at)) = self.words[begin..self.at].iter().find(other) {
      let text = "in a class Python gives another name to what begins with two underscores. Use one";
      inside.runs.push(Problem::new(*at, text));
    }
    Ok(Class {
      name,
      at,
      bases,
      inside,
    })
  }

  /// `from example.playground.schema import Swing, draw_swing`
  fn import(&mut self, file: &mut File) -> Read<()> {
    self.expect("from", "`from … import …`")?;
    let mut from = self.name("the name of a file")?.0;
    while self.takes(".") {
      from.push('.');
      from.push_str(&self.name("the name of a file")?.0);
    }
    self.expect("import", "`from … import …`")?;
    if self.is("*") {
      return self.wrong("name what the file uses, so that a reader sees where each word comes from");
    }
    let wrapped = self.takes("(");
    loop {
      let (name, at) = self.name("a name to import")?;
      let here = if self.takes("as") {
        self.name("a new name")?.0
      } else {
        name.clone()
      };
      file.imports.push((from.clone(), name, at, here));
      let more = self.takes(",");
      if wrapped && self.takes(")") {
        break;
      }
      if !more {
        if wrapped {
          self.expect(")", "after the last name")?;
        }
        break;
      }
    }
    self.newline()
  }

  fn function(&mut self) -> Read<Function> {
    let (name, at) = self.name("a function needs a name")?;
    self.expect("(", "its parameters")?;
    let mut parameters: Vec<Parameter> = Vec::new();
    let mut only_named = false;
    while !self.takes(")") {
      if self.is("**") {
        return self.wrong("a compiled rule has no `**`: name each argument");
      }
      if self.takes("*") {
        if !self.is(",") {
          return self.wrong("a compiled rule takes no `*` with a name: name each argument");
        }
        self.at += 1;
        only_named = true;
        continue;
      }
      let (name, at) = self.name("the name of a parameter")?;
      let own = parameters.is_empty() && name == "self";
      let kind = if self.takes(":") {
        self.expression()?
      } else if own {
        Expr {
          at,
          kind: Kind::Name(SELF.into()),
        }
      } else {
        return Err(Problem::new(
          at,
          format!("say what `{name}` is, such as `{name}: Length`"),
        ));
      };
      let default = if self.takes("=") {
        Some(self.expression()?)
      } else {
        None
      };
      if !only_named && default.is_none() && parameters.last().is_some_and(|last| last.default.is_some()) {
        return Err(Problem::new(at, "parameters with a default come last"));
      }
      parameters.push(Parameter {
        name,
        at,
        kind,
        default,
        only_named,
      });
      if !self.is(")") {
        self.expect(",", "between parameters")?;
      }
    }
    let returns = if self.takes("->") {
      Some(self.expression()?)
    } else {
      None
    };
    let body = self.block()?;
    Ok(Function {
      name,
      at,
      parameters,
      returns,
      body,
      decorator: None,
    })
  }

  fn block(&mut self) -> Read<Vec<Statement>> {
    self.expect(":", "a block starts after it")?;
    if self.word().0 != Token::Newline {
      return Ok(vec![self.simple()?]);
    }
    self.at += 1;
    if self.word().0 != Token::Indent {
      return self.wrong("the block should be indented");
    }
    self.at += 1;
    let mut body = Vec::new();
    while self.word().0 != Token::Dedent {
      body.push(self.deeper(Self::statement)?);
    }
    self.at += 1;
    Ok(body)
  }

  fn statement(&mut self) -> Read<Statement> {
    let at = self.here();
    if matches!(self.word().0, Token::Indent) {
      return self.wrong("this line is indented more than the one above");
    }
    if self.is_word("def") {
      return self.wrong("write this function at the top of the file, not inside another one");
    }
    if self.is_word("import") || self.is_word("from") {
      return self.wrong("import at the top of the file");
    }
    let kind = if self.takes("if") {
      let mut cases = vec![(self.expression()?, self.block()?)];
      while self.takes("elif") {
        cases.push((self.expression()?, self.block()?));
        if cases.len() > DEEPEST {
          return Err(Problem::new(at, "this has too many cases"));
        }
      }
      let other = if self.takes("else") { Some(self.block()?) } else { None };
      Do::If(cases, other)
    } else if self.takes("while") {
      let kind = Do::While(self.expression()?, self.block()?);
      self.no_else()?;
      kind
    } else if self.takes("for") {
      let target = self.targets()?;
      let kind = Do::For(target, self.list()?, self.block()?);
      self.no_else()?;
      kind
    } else {
      return self.simple();
    };
    Ok(Statement { at, kind })
  }

  fn no_else(&self) -> Read<()> {
    if self.is_word("else") {
      return self.wrong("a compiled rule has no `else` after a loop: use a variable that says how it ended");
    }
    Ok(())
  }

  /// `a, (b, c) in`
  fn targets(&mut self) -> Read<Expr> {
    let target = self.several_targets()?;
    self.expect("in", "`for name in list`")?;
    Ok(target)
  }

  fn several_targets(&mut self) -> Read<Expr> {
    let at = self.here();
    let mut all = vec![self.target()?];
    let mut several = false;
    while self.takes(",") {
      several = true;
      if self.is(")") || self.is_word("in") {
        break;
      }
      all.push(self.target()?);
    }
    if !several {
      return Ok(all.remove(0));
    }
    Ok(Expr {
      at: at.to(self.before()),
      kind: Kind::Tuple(all),
    })
  }

  fn target(&mut self) -> Read<Expr> {
    if self.takes("(") {
      let inner = self.deeper(Self::several_targets)?;
      self.expect(")", "after the last name")?;
      return Ok(inner);
    }
    let (name, at) = self.name("`for` needs a name for each value")?;
    Ok(Expr {
      at,
      kind: Kind::Name(name),
    })
  }

  fn simple(&mut self) -> Read<Statement> {
    let at = self.here();
    let kind = if self.takes("return") {
      if self.word().0 == Token::Newline {
        Do::Return(None)
      } else {
        Do::Return(Some(self.list()?))
      }
    } else if self.takes("raise") {
      Do::Raise(self.expression()?)
    } else if self.takes("pass") {
      Do::Pass
    } else if self.takes("break") {
      Do::Break
    } else if self.takes("continue") {
      Do::Continue
    } else {
      let target = self.list()?;
      let changes = [
        ("+=", "+"),
        ("-=", "-"),
        ("*=", "*"),
        ("/=", "/"),
        ("//=", "//"),
        ("%=", "%"),
      ];
      if let Some((_, sign)) = changes.into_iter().find(|(change, _)| self.is(change)) {
        self.at += 1;
        Do::Change(target, sign, self.expression()?)
      } else if self.merges() {
        self.at += 2;
        Do::Change(target, "|", self.expression()?)
      } else if self.takes(":") {
        let kind = self.expression()?;
        self.expect("=", "give it a value at once")?;
        Do::Assign(target, Some(kind), self.list()?)
      } else if self.takes("=") {
        let value = self.list()?;
        if self.is("=") {
          return self.wrong("give each name its value in a line of its own");
        }
        Do::Assign(target, None, value)
      } else {
        Do::Expr(target)
      }
    };
    self.newline()?;
    Ok(Statement { at, kind })
  }

  /// One value, or several with commas between them.
  fn list(&mut self) -> Read<Expr> {
    let first = self.maybe_star()?;
    if !self.is(",") {
      return Ok(first);
    }
    let at = first.at;
    let mut all = vec![first];
    while self.takes(",") {
      if self.word().0 == Token::Newline || self.is("=") {
        break;
      }
      all.push(self.maybe_star()?);
    }
    Ok(Expr {
      at: at.to(self.before()),
      kind: Kind::Tuple(all),
    })
  }

  /// `*rest` can stand only among names that get a value: the checks refuse it
  /// elsewhere.
  fn maybe_star(&mut self) -> Read<Expr> {
    let at = self.here();
    if !self.takes("*") {
      return self.expression();
    }
    let (name, name_at) = self.name("a name after `*`")?;
    Ok(Expr {
      at: at.to(name_at),
      kind: Kind::Star(Box::new(Expr {
        at: name_at,
        kind: Kind::Name(name),
      })),
    })
  }

  fn expression(&mut self) -> Read<Expr> {
    self.deeper(Self::choice)
  }

  /// `lambda other: value`
  fn lambda(&mut self) -> Read<Expr> {
    let at = self.before();
    let mut names = Vec::new();
    while !self.takes(":") {
      names.push(self.name("a name, or `:`")?);
      if !self.is(":") {
        self.expect(",", "between names")?;
      }
    }
    let value = self.expression()?;
    Ok(Expr {
      at: at.to(value.at),
      kind: Kind::Lambda(names, Box::new(value)),
    })
  }

  fn choice(&mut self) -> Read<Expr> {
    if self.takes("lambda") {
      return self.lambda();
    }
    let value = self.either()?;
    if !self.takes("if") {
      return Ok(value);
    }
    let condition = self.either()?;
    self.expect("else", "`a if condition else b`")?;
    let other = self.expression()?;
    Ok(Expr {
      at: value.at.to(other.at),
      kind: Kind::Choice(Box::new(condition), Box::new(value), Box::new(other)),
    })
  }

  fn either(&mut self) -> Read<Expr> {
    let value = self.several("or", Self::both, Kind::Any)?;
    if value.depth() > DEEPEST_TREE {
      return Err(Problem::new(value.at, "this is nested too deeply"));
    }
    Ok(value)
  }

  fn both(&mut self) -> Read<Expr> {
    self.several("and", Self::not, Kind::All)
  }

  fn several(&mut self, word: &str, inner: fn(&mut Self) -> Read<Expr>, kind: fn(Vec<Expr>) -> Kind) -> Read<Expr> {
    let first = inner(self)?;
    if !self.is_word(word) {
      return Ok(first);
    }
    let at = first.at;
    let mut all = vec![first];
    while self.takes(word) {
      all.push(inner(self)?);
    }
    Ok(Expr {
      at: at.to(self.before()),
      kind: kind(all),
    })
  }

  fn not(&mut self) -> Read<Expr> {
    let at = self.here();
    if self.takes("not") {
      let value = self.deeper(Self::not)?;
      return Ok(Expr {
        at: at.to(value.at),
        kind: Kind::Not(Box::new(value)),
      });
    }
    let first = self.union()?;
    let mut rest = Vec::new();
    loop {
      let signs = ["==", "!=", "<=", ">=", "<", ">"];
      let sign = if let Some(sign) = signs.into_iter().find(|sign| self.is(sign)) {
        self.at += 1;
        sign
      } else if self.takes("is") {
        if self.takes("not") { "is not" } else { "is" }
      } else if self.takes("in") {
        "in"
      } else if self.takes("not") {
        self.expect("in", "`not in`")?;
        "not in"
      } else {
        break;
      };
      rest.push((sign, self.union()?));
    }
    if rest.is_empty() {
      return Ok(first);
    }
    Ok(Expr {
      at: at.to(self.before()),
      kind: Kind::Compare(Box::new(first), rest),
    })
  }

  /// `Length | None`. Only types have it.
  fn union(&mut self) -> Read<Expr> {
    self.math(&["|"], Self::sum)
  }

  fn sum(&mut self) -> Read<Expr> {
    self.math(&["+", "-"], Self::product)
  }

  fn product(&mut self) -> Read<Expr> {
    self.math(&["*", "/", "//", "%"], Self::minus)
  }

  fn math(&mut self, signs: &[&'static str], inner: fn(&mut Self) -> Read<Expr>) -> Read<Expr> {
    let mut left = inner(self)?;
    let mut parts = 1;
    while let Some(sign) = signs.iter().find(|sign| self.is(sign) && !self.merges()) {
      parts += 1;
      if parts > MOST_PARTS {
        return self.wrong("this has too many parts. Use a list and `sum`");
      }
      self.at += 1;
      let right = inner(self)?;
      left = Expr {
        at: left.at.to(right.at),
        kind: Kind::Math(sign, Box::new(left), Box::new(right)),
      };
    }
    if self.is("**") {
      return self.wrong("a compiled rule has no powers: write `x * x`");
    }
    Ok(left)
  }

  fn minus(&mut self) -> Read<Expr> {
    let at = self.here();
    if self.takes("-") {
      // The magnitude of the smallest signed integer only fits after the minus.
      let start = self.at;
      while self.takes("(") {}
      if self.word().0 == Token::Int(i64::MIN.unsigned_abs()) {
        let brackets = self.at - start;
        self.at += 1;
        for _ in 0..brackets {
          if !self.takes(")") {
            return Err(overflow(at));
          }
        }
        return Ok(Expr {
          at: at.to(self.before()),
          kind: Kind::Int(i64::MIN),
        });
      }
      self.at = start;
      let value = self.deeper(Self::minus)?;
      let kind = match value.kind {
        Kind::Int(value) => Kind::Int(value.checked_neg().ok_or_else(|| overflow(at))?),
        Kind::Float(value) => Kind::Float(-value),
        _ => Kind::Minus(Box::new(value.clone())),
      };
      return Ok(Expr {
        at: at.to(value.at),
        kind,
      });
    }
    self.part()
  }

  /// A value with everything that follows it: calls, names after a dot, `[…]`.
  fn part(&mut self) -> Read<Expr> {
    let mut value = self.atom()?;
    let mut parts = 0;
    loop {
      parts += 1;
      if parts > MOST_PARTS {
        return self.wrong("this has too many parts");
      }
      let start = value.at;
      let kind = if self.takes(".") {
        Kind::Attribute(Box::new(value), self.name("a name after the dot")?.0)
      } else if self.takes("(") {
        let (values, named) = self.arguments()?;
        Kind::Call(Box::new(value), values, named)
      } else if self.takes("[") {
        if matches!(&value.kind, Kind::Name(name) if name == "tuple")
          && let [
            (Token::Name(kind), _),
            (Token::Sign(","), _),
            (Token::Sign("..."), dots),
            ..,
          ] = &self.words[self.at..]
        {
          return Err(Problem::new(
            *dots,
            format!(
              "a compiled rule cannot use `tuple[{kind}, ...]`. For a list of links, import `Links` from `loxodrome.rules` and write `Links[{kind}]`"
            ),
          ));
        }
        let index = self.index()?;
        self.expect("]", "after the position")?;
        Kind::Index(Box::new(value), Box::new(index))
      } else {
        return Ok(value);
      };
      value = Expr {
        at: start.to(self.before()),
        kind,
      };
    }
  }

  /// `i`, `a:b`, `::-1`, or several types.
  fn index(&mut self) -> Read<Expr> {
    let at = self.here();
    let from = if self.is(":") {
      None
    } else {
      Some(Box::new(self.list()?))
    };
    if !self.takes(":") {
      return match from {
        Some(index) => Ok(*index),
        None => self.wrong("a position is missing"),
      };
    }
    let to = if self.is(":") || self.is("]") {
      None
    } else {
      Some(Box::new(self.expression()?))
    };
    let mut turned = false;
    if self.takes(":") && !self.is("]") {
      let step = self.expression()?;
      if !matches!(step.kind, Kind::Int(-1)) || from.is_some() || to.is_some() {
        return Err(Problem::new(step.at, "a compiled rule has only `[a:b]` and `[::-1]`"));
      }
      turned = true;
    }
    Ok(Expr {
      at: at.to(self.before()),
      kind: Kind::Slice(from, to, turned),
    })
  }

  fn arguments(&mut self) -> Read<Arguments> {
    let (mut values, mut named): Arguments = (Vec::new(), Vec::new());
    let mut bare = false;
    while !self.takes(")") {
      if self.is("*") || self.is("**") {
        return self.wrong("write the values one by one");
      }
      let next = self.words.get(self.at + 1).map(|word| &word.0);
      if let (Token::Name(name), Some(Token::Sign("="))) = (self.word().0.clone(), next) {
        if named.iter().any(|known| known.0 == name) {
          return self.wrong("this value is there twice");
        }
        self.at += 2;
        named.push((name, self.expression()?));
      } else {
        if !named.is_empty() {
          return self.wrong("values with a name come last");
        }
        let value = self.expression()?;
        bare |= self.is_word("for");
        values.push(self.each(value)?);
      }
      if !self.is(")") {
        self.expect(",", "between values, or `)` after the last one")?;
      }
      if bare && (!self.is(")") || values.len() + named.len() > 1) {
        return self.wrong("put `… for … in …` in brackets of its own if other values stand beside it");
      }
    }
    Ok((values, named))
  }

  /// `value for name in list if condition`, if it goes on so.
  fn each(&mut self, value: Expr) -> Read<Expr> {
    if !self.takes("for") {
      return Ok(value);
    }
    let at = value.at;
    let each = self.rest_of(value)?;
    Ok(Expr {
      at: at.to(self.before()),
      kind: Kind::Each(Box::new(each)),
    })
  }

  /// What follows `value for`.
  fn rest_of(&mut self, value: Expr) -> Read<Each> {
    let target = self.targets()?;
    let list = self.either()?;
    let condition = if self.takes("if") { Some(self.either()?) } else { None };
    if self.is_word("for") || self.is_word("if") {
      return self.wrong("a compiled rule has one `for` and one `if` in here; write a loop");
    }
    Ok(Each {
      value,
      target,
      list,
      condition,
    })
  }

  /// Values up to a closing bracket. Says whether there was a comma.
  fn all(&mut self, end: &str) -> Read<(Vec<Expr>, bool)> {
    let (mut all, mut comma) = (Vec::new(), false);
    while !self.takes(end) {
      let value = self.expression()?;
      if end == "]" && matches!(value.kind, Kind::Each(_)) {
        let text = "this is a list with one generator in it. Take away the round brackets";
        return Err(Problem::new(value.at, text));
      }
      all.push(self.each(value)?);
      if !self.is(end) {
        self.expect(",", &format!("between values, or `{end}` after the last one"))?;
        comma = true;
      }
    }
    Ok((all, comma))
  }

  fn atom(&mut self) -> Read<Expr> {
    let (word, at) = self.word().clone();
    self.at += 1;
    let kind = match word {
      Token::Int(value) => Kind::Int(i64::try_from(value).map_err(|_| overflow(at))?),
      Token::Float(value) => Kind::Float(value),
      Token::Text(mut text) => {
        // Two texts side by side are one.
        while let Token::Text(more) = &self.word().0 {
          text.push_str(more);
          self.at += 1;
        }
        Kind::Text(text)
      }
      Token::Name(name) if name == "True" || name == "False" => Kind::Bool(name == "True"),
      Token::Name(name) if name == "None" => Kind::Nothing,
      Token::Name(name) if !KEYWORDS.contains(&name.as_str()) => Kind::Name(name),
      Token::Sign("(") => {
        let (mut all, comma) = self.all(")")?;
        if comma || all.is_empty() {
          Kind::Tuple(all)
        } else {
          all.remove(0).kind
        }
      }
      Token::Sign("[") => Kind::List(self.all("]")?.0),
      Token::Sign("{") => {
        let mut all = Vec::new();
        while !self.takes("}") {
          if self.is("**") {
            return self.wrong("write each table entry out in full, without unpacking");
          }
          let name = self.expression()?;
          if !self.is(":") {
            return self.wrong("a set has no order, so use a list");
          }
          self.at += 1;
          let value = self.expression()?;
          if all.is_empty() && self.takes("for") {
            let each = self.rest_of(value)?;
            self.expect("}", "after the comprehension")?;
            return Ok(Expr {
              at: at.to(self.before()),
              kind: Kind::DictEach(Box::new(name), Box::new(each)),
            });
          }
          all.push((name, value));
          if !self.is("}") {
            self.expect(",", "between entries, or `}` after the last one")?;
          }
        }
        Kind::Dict(all)
      }
      _ => {
        self.at -= 1;
        self.name("a value is missing")?;
        return self.wrong("a value is missing");
      }
    };
    Ok(Expr {
      at: at.to(self.before()),
      kind,
    })
  }
}

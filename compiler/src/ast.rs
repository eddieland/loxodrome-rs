//! The syntax tree of a rule or a schema.

use crate::Problem;

/// Location within one input file. File indices start at zero.
/// Line and column start at one for parsed source. A default span
/// has zeros throughout.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub struct Span {
  /// One-based source line. The top of a file is line 1.
  pub line: u32,
  /// Row in the ordinary module before a settings
  /// migration. Zero means to use the physical line, as all diagnostics and
  /// debug builds do.
  pub original_line: u32,
  /// One-based starting column. Python counts Unicode scalar values.
  /// The TypeScript reader supplies its own offsets.
  pub column: u32,
  /// Width on this line in the reader's column units.
  pub length: u32,
  /// Zero-based input index. The rule itself is file zero.
  pub file: u32,
}

impl Span {
  /// First character of the rule file. Parsers can replace the file
  /// number before attributing a diagnostic to an import.
  pub const TOP: Self = Self {
    line: 1,
    original_line: 0,
    column: 1,
    length: 1,
    file: 0,
  };

  /// Ordinary builds embed lines in both runtime fault codes and literal
  /// records.
  pub fn module_line(self) -> u32 {
    if self.original_line == 0 {
      self.line
    } else {
      self.original_line
    }
  }

  /// From the start of one place to the end of another on the same line.
  pub const fn to(self, end: Self) -> Self {
    let length = if end.line == self.line && end.column >= self.column {
      end.column + end.length - self.column
    } else {
      self.length
    };
    Self { length, ..self }
  }
}

#[derive(Debug, Clone)]
pub struct Expr {
  pub at: Span,
  pub kind: Kind,
}

#[derive(Debug, Clone)]
pub enum Kind {
  Int(i64),
  Float(f64),
  Text(String),
  Bool(bool),
  Nothing,
  Name(String),
  Attribute(Box<Expr>, String),
  Call(Box<Expr>, Vec<Expr>, Vec<(String, Expr)>),
  Index(Box<Expr>, Box<Expr>),
  /// `a:b` between square brackets, or `::-1`.
  Slice(Option<Box<Expr>>, Option<Box<Expr>>, bool),
  Not(Box<Expr>),
  Minus(Box<Expr>),
  Math(&'static str, Box<Expr>, Box<Expr>),
  /// `a < b < c` has two comparisons.
  Compare(Box<Expr>, Vec<(&'static str, Expr)>),
  All(Vec<Expr>),
  Any(Vec<Expr>),
  /// Condition, value if it holds, value if not.
  Choice(Box<Expr>, Box<Expr>, Box<Expr>),
  Tuple(Vec<Expr>),
  List(Vec<Expr>),
  Dict(Vec<(Expr, Expr)>),
  Each(Box<Each>),
  /// Only from TypeScript.
  Fold(Box<Fold>),
  /// Names, and the value.
  Lambda(Vec<(String, Span)>, Box<Expr>),
  /// `*rest` among the names on the left of `=`.
  Star(Box<Expr>),
}

/// `value for target in list if condition`
#[derive(Debug, Clone)]
pub struct Each {
  pub value: Expr,
  pub target: Expr,
  pub list: Expr,
  pub condition: Option<Expr>,
}

/// `list.reduce((so_far, target) => value, start)`
#[derive(Debug, Clone)]
pub struct Fold {
  pub so_far: String,
  /// The type of what it gives, and of `so_far`.
  pub kind: Expr,
  pub target: Expr,
  pub list: Expr,
  pub start: Option<Expr>,
  pub value: Expr,
}

#[derive(Debug, Clone)]
pub struct Statement {
  pub at: Span,
  pub kind: Do,
}

#[derive(Debug, Clone)]
pub enum Do {
  /// Target, type if it is written, value.
  Assign(Expr, Option<Expr>, Expr),
  /// A reassignment whose new value TypeScript knows is neither null nor
  /// undefined.
  SetPresent(Expr, Expr),
  Change(Expr, &'static str, Expr),
  Expr(Expr),
  If(Vec<(Expr, Vec<Statement>)>, Option<Vec<Statement>>),
  While(Expr, Vec<Statement>),
  For(Expr, Expr, Vec<Statement>),
  Return(Option<Expr>),
  Raise(Expr),
  Pass,
  Break,
  Continue,
}

#[derive(Debug, Clone)]
pub struct Parameter {
  pub name: String,
  pub at: Span,
  pub kind: Expr,
  pub default: Option<Expr>,
  /// It stands behind a `*`.
  pub only_named: bool,
}

#[derive(Debug, Clone)]
pub struct Function {
  pub name: String,
  pub at: Span,
  pub parameters: Vec<Parameter>,
  pub returns: Option<Expr>,
  pub body: Vec<Statement>,
  /// What stands behind the `@` above it: only a rule has one.
  pub decorator: Option<Expr>,
}

/// `NAME: kind = value`
#[derive(Debug, Clone)]
pub struct Constant {
  pub name: String,
  pub at: Span,
  pub kind: Option<Expr>,
  pub value: Expr,
}

#[derive(Debug, Clone)]
pub struct Class {
  pub name: String,
  pub at: Span,
  pub bases: Vec<Expr>,
  pub inside: Block,
}

/// What stands at the top of a file, or in a class.
#[derive(Debug, Clone, Default)]
pub struct Block {
  pub functions: Vec<Function>,
  pub constants: Vec<Constant>,
  /// Names of the functions with an `@` above them, also of those that nobody
  /// could read.
  pub decorated: Vec<(String, Vec<String>)>,
  /// What a compiled rule cannot use. It is told only to who uses the name:
  /// most of a schema is not for rules.
  pub strange: Vec<(String, Problem)>,
  /// Lines that are no functions and that nobody could read. In a class, each
  /// could be a property.
  pub unread: Vec<Problem>,
  /// Lines that do something and only Python can run. At the top of a file,
  /// each could change what any name means.
  pub runs: Vec<Problem>,
}

#[derive(Debug, Clone, Default)]
pub struct File {
  /// Module, name, place, and name that it has here.
  pub imports: Vec<(String, String, Span, String)>,
  pub classes: Vec<Class>,
  pub inside: Block,
}

impl Expr {
  /// How many expressions lie in each other at most. It needs no recursion, so
  /// it can look at what is too deep.
  pub fn depth(&self) -> usize {
    let (mut open, mut deepest) = (vec![(self, 1)], 0);
    while let Some((value, depth)) = open.pop() {
      deepest = deepest.max(depth);
      value.parts(&mut |part| open.push((part, depth + 1)));
    }
    deepest
  }

  /// Call something with this expression and with all that are part of it.
  pub fn walk(&self, see: &mut dyn FnMut(&Self)) {
    see(self);
    self.parts(&mut |part| part.walk(see));
  }

  /// The expressions right below this one.
  fn parts<'e>(&'e self, see: &mut dyn FnMut(&'e Self)) {
    match &self.kind {
      Kind::Int(_) | Kind::Float(_) | Kind::Text(_) | Kind::Bool(_) | Kind::Nothing | Kind::Name(_) => {}
      Kind::Attribute(one, _) | Kind::Not(one) | Kind::Minus(one) | Kind::Star(one) | Kind::Lambda(_, one) => see(one),
      Kind::Call(function, values, named) => {
        see(function);
        values.iter().for_each(&mut *see);
        named.iter().for_each(|(_, value)| see(value));
      }
      Kind::Index(one, two) | Kind::Math(_, one, two) => {
        see(one);
        see(two);
      }
      Kind::Slice(from, to, _) => [from, to].into_iter().flatten().for_each(|end| see(end)),
      Kind::Compare(first, rest) => {
        see(first);
        rest.iter().for_each(|(_, value)| see(value));
      }
      Kind::Choice(one, two, three) => [one, two, three].into_iter().for_each(|part| see(part)),
      Kind::All(all) | Kind::Any(all) | Kind::Tuple(all) | Kind::List(all) => all.iter().for_each(see),
      Kind::Dict(all) => all.iter().for_each(|(name, value)| {
        see(name);
        see(value);
      }),
      Kind::Each(each) => {
        [&each.list, &each.target, &each.value].into_iter().for_each(&mut *see);
        each.condition.iter().for_each(see);
      }
      Kind::Fold(fold) => {
        [&fold.list, &fold.target, &fold.value].into_iter().for_each(&mut *see);
        fold.start.iter().for_each(see);
      }
    }
  }
}

impl Statement {
  /// Call something with every expression and every statement inside.
  pub fn walk(&self, see: &mut dyn FnMut(&Expr), store: &mut dyn FnMut(&Expr, bool)) {
    let mut each = |body: &[Self], see: &mut dyn FnMut(&Expr)| {
      body.iter().for_each(|statement| statement.walk(see, &mut *store));
    };
    match &self.kind {
      Do::Assign(target, _, value) | Do::Change(target, _, value) | Do::SetPresent(target, value) => {
        store(target, matches!(self.kind, Do::SetPresent(..)));
        target.walk(see);
        value.walk(see);
      }
      Do::Expr(value) | Do::Return(Some(value)) | Do::Raise(value) => value.walk(see),
      Do::If(cases, other) => {
        for (condition, body) in cases {
          condition.walk(see);
          each(body, see);
        }
        other.iter().for_each(|body| each(body, see));
      }
      Do::While(condition, body) => {
        condition.walk(see);
        each(body, see);
      }
      Do::For(target, list, body) => {
        each(body, see);
        store(target, false);
        list.walk(see);
      }
      Do::Return(None) | Do::Pass | Do::Break | Do::Continue => {}
    }
  }
}

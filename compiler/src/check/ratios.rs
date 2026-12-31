//! Python keeps a ratio's identity when selecting or passing a float, but
//! arithmetic makes a fresh number. Trace those transfers before erasing the
//! distinction in Wasm. Join possible writes, callers and list aliases: if
//! any path can hand pct a fraction, the rule must be more explicit.
use super::{Done, Expr, HashMap, HashSet, Kind, Problem, Span, Type};

#[derive(Clone, Hash, PartialEq, Eq)]
enum Node {
  Value(Span),
  Local(usize, String),
  Return(usize),
  Mutation,
}

use Node::*;

#[derive(Default)]
pub(super) struct Ratios {
  edges: HashMap<Node, Vec<Node>>,
  pub sources: Vec<Span>,
  pub percentages: Vec<Span>,
}

impl Ratios {
  fn edge(&mut self, from: Node, to: Node) {
    self.edges.entry(from).or_default().push(to);
  }

  pub fn copy(&mut self, from: Span, to: Span) {
    self.edge(Value(from), Value(to));
  }

  pub fn store(&mut self, at: Span) {
    self.edge(Value(at), Mutation);
  }

  pub fn parameter(&mut self, function: usize, name: &str, at: Span) {
    self.edge(Value(at), Local(function, name.to_owned()));
  }

  pub fn returned(&mut self, function: usize, at: Span) {
    self.edge(Value(at), Return(function));
  }

  pub fn call(&mut self, function: usize, at: Span) {
    self.edge(Return(function), Value(at));
  }

  pub fn assign(&mut self, function: usize, target: &Expr, value: &Expr) {
    // A literal unpacking tells us which position is which. In a loop
    // each target may receive a value from any item of the iterable.
    if let (Kind::Tuple(names), Kind::Tuple(parts)) = (&target.kind, &value.kind)
      && names.len() == parts.len()
    {
      for (name, part) in names.iter().zip(parts) {
        self.assign(function, name, part);
      }
    } else {
      self.bind(function, target, value.at);
    }
  }

  pub fn bind(&mut self, function: usize, target: &Expr, at: Span) {
    match &target.kind {
      Kind::Name(name) => self.parameter(function, name, at),
      Kind::Tuple(names) => {
        for name in names {
          self.bind(function, name, at);
        }
      }
      Kind::Star(inner) => self.bind(function, inner, at),
      Kind::Index(..) => self.store(at),
      _ => {}
    }
  }

  pub fn expression(&mut self, function: usize, expr: &Expr, kind: &Type) {
    if !matches!(kind, Type::Float | Type::List(_) | Type::Tuple(_) | Type::Maybe(_)) {
      return;
    }
    let at = expr.at;
    if matches!(kind, Type::List(_)) {
      self.edge(Mutation, Value(at));
    }
    match &expr.kind {
      Kind::Name(name) => self.edge(Local(function, name.clone()), Value(at)),
      Kind::Math("+", a, b) if matches!(kind, Type::List(_)) => {
        self.copy(a.at, at);
        self.copy(b.at, at);
      }
      Kind::Choice(_, a, b) => {
        self.copy(a.at, at);
        self.copy(b.at, at);
      }
      Kind::Any(parts) | Kind::List(parts) | Kind::Tuple(parts) => {
        for part in parts {
          self.copy(part.at, at);
        }
      }
      Kind::Index(list, _) => self.copy(list.at, at),
      Kind::Call(callee, args, named) if let Kind::Name(name) = &callee.kind => {
        match name.as_str() {
          "min" | "max" | "sorted" | "list" => {
            for arg in args {
              self.copy(arg.at, at);
            }
          }
          "sum" if args.len() == 2 => self.copy(args[1].at, at),
          _ => {}
        }
        for (word, arg) in named {
          if matches!(word.as_str(), "default" | "start") {
            self.copy(arg.at, at);
          }
        }
      }
      _ => {}
    }
  }

  pub fn verify(&self) -> Done {
    if self.percentages.is_empty() {
      return Ok(());
    }
    let mut pending: Vec<_> = self.sources.iter().copied().map(Value).collect();
    let mut reached = HashSet::new();
    while let Some(node) = pending.pop() {
      if reached.insert(node.clone())
        && let Some(next) = self.edges.get(&node)
      {
        pending.extend(next.iter().cloned());
      }
    }
    for &at in &self.percentages {
      if reached.contains(&Value(at)) {
        return Err(Problem::new(
          at,
          "A ratio is already a fraction. For a grade, write slope(mm(60), m(1)).",
        ));
      }
    }
    Ok(())
  }
}

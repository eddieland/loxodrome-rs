//! Read only the Rust supplied beside a rule. Rust's optimizer may
//! combine or erase literals, so these sites have no instruction offsets.

use std::collections::BTreeMap;

use loxodrome_digest::targets::Expression;
use proc_macro2::Span;
use serde_json::{Value, json};
use syn::visit::{self, Visit};
use syn::{BinOp, Expr, Item, Lit, Pat, UnOp};
use wasm_encoder::{CustomSection, Section};

use crate::Layout;

/// Append optional drawing targets to a finished Rust module. Without
/// readable Rust beside the settings, keep the module as it is.
pub fn add_fuzz_targets(layout: &Layout, settings: &std::path::Path, module: &mut Vec<u8>) {
  let file = settings.with_extension("rs");
  let (Some(name), Ok(source)) = (file.file_name(), std::fs::read_to_string(&file)) else {
    return;
  };
  let sites = targets(layout, &format!("rules/{}", name.to_string_lossy()), &source);
  if !sites.is_empty() {
    CustomSection {
      name: "lox.targets".into(),
      data: Value::Array(sites).to_string().into_bytes().into(),
    }
    .append_to(module);
  }
}

fn targets(layout: &Layout, file: &str, source: &str) -> Vec<Value> {
  let Ok(tree) = syn::parse_file(source) else {
    return vec![];
  };
  let mut items = BTreeMap::new();
  let mut reader = Reader {
    layout,
    file,
    sites: vec![],
    pending: vec!["judge".into()],
    constants: BTreeMap::new(),
    locals: BTreeMap::new(),
  };
  for item in &tree.items {
    let name = match item {
      Item::Fn(f) => &f.sig.ident,
      Item::Const(c) => {
        reader.constants.insert(c.ident.to_string(), &*c.expr);
        &c.ident
      }
      _ => continue,
    };
    items.insert(name.to_string(), item);
  }
  // Visit each referenced definition once, even for recursive calls.
  while let Some(name) = reader.pending.pop() {
    if let Some(item) = items.remove(&name) {
      reader.locals.clear();
      reader.visit_item(item);
    }
  }
  reader.sites
}

struct Reader<'a> {
  layout: &'a Layout,
  file: &'a str,
  sites: Vec<Value>,
  pending: Vec<String>,
  constants: BTreeMap<String, &'a Expr>,
  locals: BTreeMap<String, Expression>,
}

fn text(expr: &Expr) -> Option<String> {
  let Expr::Lit(lit) = expr else { return None };
  let Lit::Str(s) = &lit.lit else { return None };
  Some(s.value())
}

fn literal(expr: &Expr) -> Option<(f64, Span, String)> {
  match expr {
    Expr::Lit(v) => match &v.lit {
      Lit::Int(n) => Some((n.base10_parse().ok()?, n.span(), String::new())),
      Lit::Float(n) => Some((n.base10_parse().ok()?, n.span(), String::new())),
      _ => None,
    },
    Expr::Paren(e) => literal(&e.expr),
    Expr::Unary(e) if matches!(e.op, UnOp::Neg(_)) => literal(&e.expr).map(|(n, span, unit)| (-n, span, unit)),
    Expr::Call(call) if let Expr::Path(path) = &*call.func => {
      let unit = match path.path.segments.last()?.ident.to_string().as_str() {
        "meters" => "m".into(),
        "mm" => "mm".into(),
        "new" if call.args.len() == 2 => text(call.args.last()?)?,
        _ => return None,
      };
      let (n, span, _) = literal(call.args.first()?)?;
      Some((n, span, unit))
    }
    _ => None,
  }
}

impl<'a> Reader<'a> {
  fn unit(&self, unit: &str) -> Option<(&str, f64)> {
    let mut found = self
      .layout
      .quantities
      .iter()
      .filter_map(|(of, units)| Some((of.as_str(), *units.get(unit)?)));
    let one = found.next()?;
    found.next().is_none().then_some(one)
  }

  fn expression(&self, expr: &Expr) -> Option<Expression> {
    let read = |e| self.expression(e);
    match expr {
      Expr::Paren(e) => read(&e.expr),
      Expr::Cast(e) => read(&e.expr),
      Expr::Try(e) => read(&e.expr),
      Expr::Path(e) => {
        let name = e.path.get_ident()?.to_string();
        if let Some(local) = self.locals.get(&name) {
          return Some(local.clone());
        }
        Some(Expression::Number(literal(self.constants.get(&name)?)?.0))
      }
      Expr::Binary(e) => {
        let op = match e.op {
          BinOp::Add(_) => "+",
          BinOp::Sub(_) => "-",
          BinOp::Mul(_) => "*",
          BinOp::Div(_) => "/",
          _ => return None,
        };
        read(&e.left)?.math(op, read(&e.right)?)
      }
      Expr::MethodCall(e) => Some(match e.method.to_string().as_str() {
        "count" => {
          let unit = text(e.args.first()?)?;
          Expression::read(self.unit(&unit)?.0, &unit)
        }
        "length" | "distance_to" | "height_at" => Expression::read("Length", ""),
        "square_meters" => Expression::read("AreaSize", "m2"),
        "round" => read(&e.receiver)?,
        _ => Expression::count(),
      }),
      Expr::Field(_) => Some(Expression::count()),
      _ => Some(Expression::Number(literal(expr)?.0)),
    }
  }

  // The limit and arithmetic operands share probes. Stop at arguments and
  // indices.
  fn walk(&mut self, expr: &'a Expr, target: Option<&Value>) {
    if let Some((count, span, unit)) = literal(expr) {
      if count.abs() >= loxodrome_digest::LARGEST {
        return;
      }
      let (of, factor) = if unit.is_empty() {
        (if count.fract() == 0. { "count" } else { "share" }, 1.)
      } else if let Some(pair) = self.unit(&unit) {
        pair
      } else {
        return;
      };
      let pos = span.start();
      let mut site = json!({"file":self.file, "line":pos.line, "column":pos.column+1,
        "of":of,"unit":unit,"count":count,"factor":factor});
      if let Some(t) = target {
        site["target"] = t.clone();
      }
      self.sites.push(site);
      return;
    }
    match expr {
      Expr::Paren(p) if target.is_some() => self.walk(&p.expr, target),
      Expr::Binary(e) if target.is_some() => {
        self.walk(&e.left, target);
        self.walk(&e.right, target);
      }
      Expr::Path(p) if let Some(id) = p.path.get_ident() => self.pending.push(id.to_string()),
      _ => visit::visit_expr(self, expr),
    }
  }
}

impl<'a> Visit<'a> for Reader<'a> {
  fn visit_local(&mut self, local: &'a syn::Local) {
    visit::visit_local(self, local);
    if let Pat::Ident(id) = &local.pat {
      let name = id.ident.to_string();
      let value = local.init.as_ref().and_then(|i| self.expression(&i.expr));
      self.locals.remove(&name);
      if let Some(value) = value {
        self.locals.insert(name, value);
      }
    }
  }

  fn visit_expr(&mut self, expr: &'a Expr) {
    if let Expr::Binary(e) = expr
      && matches!(
        e.op,
        BinOp::Lt(_) | BinOp::Gt(_) | BinOp::Le(_) | BinOp::Ge(_) | BinOp::Eq(_) | BinOp::Ne(_)
      )
    {
      for (input, other) in [(&*e.left, &*e.right), (&*e.right, &*e.left)] {
        let bound = match other {
          Expr::Path(p) => p
            .path
            .get_ident()
            .and_then(|id| self.constants.get(&id.to_string()).copied()),
          _ => Some(other),
        };
        if let Some(bound) = bound
          && let Some((n, _, unit)) = literal(bound)
          && let Some(reading) = self.expression(input)
          && let Some(t) = reading.target(n, self.unit(&unit).map(|(of, _)| (of, unit.as_str())))
        {
          self.walk(input, Some(&t));
          self.walk(bound, Some(&t));
          return;
        }
      }
    }
    self.walk(expr, None);
  }
}

#[test]
fn rust_source_guides_fuzz_without_guessing_instruction_addresses() {
  let mut layout = Layout::default();
  let lengths = loxodrome_digest::units::scales("Length").unwrap();
  layout
    .quantities
    .insert("Length".into(), lengths.iter().map(|&(u, n)| (u.into(), n)).collect());
  let sites = targets(
    &layout,
    "rules/chute.rs",
    r#"
    const LONG: Length = Length::new(120.0, "cm");
    const SHORT: f64 = 80.0;
    const LIMIT: Length = mm(351.0);
    const RULE: Rule = new("chute.probe", 15);
    fn examples() { let _ = meters(18.0); }
    fn unused() { let _ = mm(987.); }
    fn judge(chute: Chute) {
      let length = chute.length();
      if length * 2.0 < mm(820.) || LONG < length * 3.0 {}
      // mm(999.0) and 42
      let _ = "mm(777.0)";
      let run = chute.length().count("mm");
      if SHORT > run / 10.0 || 700_000.0 >= chute.length().count("um") {
        check(chute, LIMIT);
      }
    }
    fn check(chute: Chute, limit: Length) {
      if 2.0 * chute.length().count("mm") < 900.0 {}
    }
  "#,
  );
  let site = |n: f64| sites.iter().find(|site| site["count"] == n).unwrap();
  assert_eq!(site(10.)["target"]["count"], 800.);
  assert_eq!(site(10.)["target"]["step"], 10.);
  assert_eq!(site(820.)["target"]["count"], 410.);
  assert_eq!(site(820.)["unit"], "mm");
  assert_eq!(site(120.)["target"]["count"], 40.);
  assert_eq!(site(120.)["target"]["unit"], "cm");
  assert_eq!(site(80.)["target"]["count"], 800.);
  assert_eq!(site(700000.)["target"]["unit"], "um");
  assert_eq!(site(900.)["target"]["count"], 450.);
  assert_eq!(site(351.)["unit"], "mm");
  assert_eq!(site(351.)["line"], 4);
  assert!(
    sites
      .iter()
      .all(|s| s["file"] == "rules/chute.rs" && s.get("site").is_none())
  );
  for n in [15., 18., 987., 999., 42., 777.] {
    assert!(!sites.iter().any(|s| s["count"] == n));
  }
}

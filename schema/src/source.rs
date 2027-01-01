//! Read only the Rust supplied beside a rule. Rust's optimizer may
//! combine or erase literals, so these sites have no instruction offsets.

use std::collections::{BTreeMap, BTreeSet};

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
  let Some(name) = file.file_name().and_then(|s| s.to_str()) else {
    return;
  };
  let Ok(source) = std::fs::read_to_string(&file) else {
    return;
  };
  let sites = targets(layout, &format!("rules/{name}"), &source);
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
    return Vec::new();
  };
  let mut reader = Reader {
    layout,
    file,
    constants: BTreeMap::new(),
    locals: BTreeMap::new(),
    wanted: BTreeSet::from(["judge".to_owned()]),
    seen: BTreeSet::new(),
    sites: Vec::new(),
  };
  let mut functions = BTreeMap::new();
  for item in &tree.items {
    match item {
      Item::Const(c) => {
        reader.constants.insert(c.ident.to_string(), &*c.expr);
      }
      Item::Fn(f) => {
        functions.insert(f.sig.ident.to_string(), &f.block);
      }
      _ => (),
    }
  }
  while let Some(name) = reader.wanted.pop_first() {
    if let Some(body) = functions.remove(&name) {
      reader.locals.clear();
      reader.visit_block(body);
    }
  }
  reader.sites
}

struct Reader<'a> {
  layout: &'a Layout,
  file: &'a str,
  constants: BTreeMap<String, &'a Expr>,
  locals: BTreeMap<String, Expression>,
  wanted: BTreeSet<String>,
  seen: BTreeSet<String>,
  sites: Vec<Value>,
}

fn number(expr: &Expr) -> Option<(f64, Span)> {
  match expr {
    Expr::Lit(v) => match &v.lit {
      Lit::Int(n) => Some((n.base10_parse().ok()?, n.span())),
      Lit::Float(n) => Some((n.base10_parse().ok()?, n.span())),
      _ => None,
    },
    Expr::Paren(e) => number(&e.expr),
    Expr::Unary(e) if matches!(e.op, UnOp::Neg(_)) => number(&e.expr).map(|(n, span)| (-n, span)),
    _ => None,
  }
}

fn text(expr: &Expr) -> Option<String> {
  if let Expr::Lit(value) = expr
    && let Lit::Str(s) = &value.lit
  {
    return Some(s.value());
  }
  None
}

fn bound(expr: &Expr) -> Option<(f64, Span, String)> {
  if let Some((value, span)) = number(expr) {
    return Some((value, span, String::new()));
  }
  let Expr::Call(call) = expr else { return None };
  let Expr::Path(path) = &*call.func else { return None };
  let unit = match path.path.segments.last()?.ident.to_string().as_str() {
    "meters" => "m".to_owned(),
    "mm" => "mm".to_owned(),
    "new" if call.args.len() == 2 => text(call.args.last()?)?,
    _ => return None,
  };
  let (value, span) = number(call.args.first()?)?;
  Some((value, span, unit))
}

impl<'a> Reader<'a> {
  // Arithmetic literals share the comparison's probes. A number inside
  // an argument or index still gets its own drawing.
  fn reading(&mut self, expr: &'a Expr, target: &Value) {
    if let Some((n, span)) = number(expr) {
      self.record(n, span, "", Some(target.clone()));
      return;
    }
    match expr {
      Expr::Paren(e) => self.reading(&e.expr, target),
      Expr::Binary(e) => {
        self.reading(&e.left, target);
        self.reading(&e.right, target);
      }
      _ => self.visit_expr(expr),
    }
  }

  fn unit(&self, unit: &str) -> Option<(&str, f64)> {
    let mut found = self
      .layout
      .quantities
      .iter()
      .filter_map(|(of, units)| Some((of.as_str(), *units.get(unit)?)));
    let one = found.next()?;
    found.next().is_none().then_some(one)
  }

  fn expression(&self, expr: &Expr, depth: u8) -> Option<Expression> {
    let depth = depth.checked_sub(1)?;
    let read = |e| self.expression(e, depth);
    if let Some((n, _)) = number(expr) {
      return Some(Expression::Number(n));
    }
    match expr {
      Expr::Paren(e) => read(&e.expr),
      Expr::Cast(e) => read(&e.expr),
      Expr::Try(e) => read(&e.expr),
      Expr::Path(e) => {
        let name = e.path.get_ident()?.to_string();
        if let Some(v) = self.locals.get(&name) {
          return Some(v.clone());
        }
        read(self.constants.get(&name)?)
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
      Expr::MethodCall(e) if e.method == "count" && e.args.len() == 1 => {
        let unit = text(e.args.first()?)?;
        Some(Expression::read(self.unit(&unit)?.0, &unit))
      }
      Expr::MethodCall(e) if e.method == "length" || e.method == "distance_to" || e.method == "height_at" => {
        Some(Expression::read("Length", ""))
      }
      Expr::MethodCall(e) if e.method == "square_meters" => Some(Expression::read("AreaSize", "m2")),
      Expr::MethodCall(e) if e.method == "round" => read(&e.receiver),
      Expr::MethodCall(_) | Expr::Field(_) => Some(Expression::count()),
      _ => None,
    }
  }

  fn record(&mut self, count: f64, span: Span, unit: &str, target: Option<Value>) {
    if count.abs() >= loxodrome_digest::LARGEST {
      return;
    }
    let (of, factor) = if unit.is_empty() {
      (if count.fract() == 0. { "count" } else { "share" }, 1.)
    } else if let Some(pair) = self.unit(unit) {
      pair
    } else {
      return;
    };
    let pos = span.start();
    let mut site = json!({"file":self.file, "line":pos.line,"column":pos.column+1,
      "of":of,"unit":unit,"count":count,"factor":factor});
    if let Some(target) = target {
      site["target"] = target;
    }
    self.sites.push(site);
  }
}

impl<'a> Visit<'a> for Reader<'a> {
  fn visit_local(&mut self, local: &'a syn::Local) {
    visit::visit_local(self, local);
    if let Pat::Ident(id) = &local.pat {
      let name = id.ident.to_string();
      self.locals.remove(&name);
      if let Some(init) = &local.init
        && let Some(expr) = self.expression(&init.expr, 20)
      {
        self.locals.insert(name, expr);
      }
    }
  }

  fn visit_expr(&mut self, expr: &'a Expr) {
    if let Some((n, span, unit)) = bound(expr) {
      self.record(n, span, &unit, None);
      return;
    }
    match expr {
      Expr::Binary(e)
        if matches!(
          e.op,
          BinOp::Lt(_) | BinOp::Gt(_) | BinOp::Le(_) | BinOp::Ge(_) | BinOp::Eq(_) | BinOp::Ne(_)
        ) =>
      {
        for (input, other) in [(&e.left, &e.right), (&e.right, &e.left)] {
          let constant = match &**other {
            Expr::Path(p) => p
              .path
              .get_ident()
              .and_then(|id| self.constants.get(&id.to_string()).copied()),
            _ => Some(&**other),
          };
          if let Some((limit, span, unit)) = constant.and_then(bound)
            && let Some(expression) = self.expression(input, 20)
            && let Some(target) = expression.target(limit, self.unit(&unit).map(|(of, _)| (of, unit.as_str())))
          {
            self.reading(input, &target);
            self.record(limit, span, &unit, Some(target));
            return;
          }
        }
      }
      Expr::Call(e) if let Expr::Path(path) = &*e.func => {
        if let Some(seg) = path.path.segments.last() {
          self.wanted.insert(seg.ident.to_string());
        }
      }
      Expr::Path(p) if let Some(name) = p.path.get_ident() => {
        let name = name.to_string();
        if let Some(c) = self.constants.get(&name)
          && self.seen.insert(name)
        {
          self.visit_expr(c);
        }
      }
      _ => (),
    }
    visit::visit_expr(self, expr);
  }
}

#[test]
fn rust_source_guides_fuzz_without_guessing_instruction_addresses() {
  let mut layout = Layout::default();
  layout.quantities.insert(
    "Length".into(),
    [("um".into(), 1.), ("mm".into(), 1000.), ("m".into(), 1e6)].into(),
  );
  let sites = targets(
    &layout,
    "rules/chute.rs",
    r#"
    const SHORT: f64 = 80.0;
    const LIMIT: Length = mm(351.0);
    const RULE: Rule = new("chute.probe", 15);
    fn examples() { let _ = meters(18.0); }
    fn unused() { let _ = mm(987.); }
    fn judge(chute: Chute) {
      // mm(999.0) and 42
      let _ = "mm(777.0)";
      let run = chute.length().count("mm");
      if run / 10.0 < SHORT || 700_000.0 >= chute.length().count("um") {
        check(chute, LIMIT);
      }
    }
    fn check(chute: Chute, limit: Length) {
      if 2.0 * chute.length().count("mm") < 900.0 {}
    }
  "#,
  );
  let site = |n: f64| sites.iter().find(|site| site["count"] == n).unwrap();
  assert_eq!(site(80.)["target"]["count"], 800.);
  assert_eq!(site(700000.)["target"]["unit"], "um");
  assert_eq!(site(900.)["target"]["count"], 450.);
  assert_eq!(site(351.)["unit"], "mm");
  assert_eq!(site(351.)["line"], 3);
  assert!(
    sites
      .iter()
      .all(|s| s["file"] == "rules/chute.rs" && s.get("site").is_none())
  );
  for n in [15., 18., 987., 999., 42., 777.] {
    assert!(!sites.iter().any(|s| s["count"] == n));
  }
}

#[test]
fn rust_lengths_take_the_unit_on_the_comparison() {
  let mut layout = Layout::default();
  layout
    .quantities
    .insert("Length".into(), [("mm".into(), 1000.), ("cm".into(), 10000.)].into());
  let sites = targets(
    &layout,
    "rules/chute.rs",
    r#"
    const LONG: Length = Length::new(120.0, "cm");
    fn judge(chute: Chute) {
      let run = chute.length();
      if run * 2.0 < mm(820.) || LONG < run * 3.0 {}
    }
    "#,
  );
  let site = |n: f64| sites.iter().find(|site| site["count"] == n).unwrap();
  assert_eq!(site(820.)["target"]["count"], 410.);
  assert_eq!(site(820.)["unit"], "mm");
  assert_eq!(site(120.)["target"]["count"], 40.);
  assert_eq!(site(120.)["target"]["unit"], "cm");
}

#[test]
fn rust_scaling_factors_share_the_limit_drawings() {
  let mut layout = Layout::default();
  layout.quantities.insert("Length".into(), [("mm".into(), 1000.)].into());
  let sites = targets(
    &layout,
    "rules/chute.rs",
    r#"
    fn judge(chute: Chute) {
      if 80.0 > chute.length().count("mm") / 10.0 {}
    }"#,
  );
  let factor = sites.iter().find(|s| s["count"] == 10.).unwrap();
  assert_eq!(factor["target"]["count"], 800.);
  assert_eq!(factor["target"]["step"], 10.);
}

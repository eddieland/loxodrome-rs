//! Read Rust before expansion. No name resolution or guesses about macros.
//! Keep immutable locals scoped to the block that introduced them.
use syn::spanned::Spanned;
use syn::visit::{self, Visit};
use syn::{BinOp, Expr, Item, Lit, Pat, Type};

use super::{Check, Fact};

pub(super) fn read(source: &str, check: &mut Check) -> Result<(), String> {
  let file = syn::parse_file(source).map_err(|e| e.to_string())?;
  let mut found = false;
  for item in &file.items {
    match item {
      Item::Const(item) if item.ident == "RULE" => {
        if let Type::Path(ty) = &*item.ty
          && let Some(last) = ty.path.segments.last()
          && let syn::PathArguments::AngleBracketed(args) = &last.arguments
          && let Some(syn::GenericArgument::Type(Type::Path(of))) = args.args.first()
          && of.path.is_ident("Length")
        {
          check.limit = limit(&item.expr, &mut check.exact);
        }
      }
      Item::Fn(f) if f.sig.ident == "judge" => {
        found = true;
        check.visit_block(&f.block);
      }
      _ => {}
    }
  }
  found.then_some(()).ok_or_else(|| "cannot read fn judge".to_owned())
}

fn limit(mut e: &Expr, exact: &mut bool) -> Option<String> {
  while let Expr::MethodCall(m) = e {
    e = &m.receiver;
  }
  let Expr::Call(new) = e else { return None };
  let mut first = new.args.get(2)?;
  while let Expr::MethodCall(m) = first {
    if m.method == "exact" {
      *exact = true;
    }
    first = &m.receiver;
  }
  let Expr::Call(test) = first else { return None };
  let Expr::Lit(name) = test.args.first()? else {
    return None;
  };
  let Lit::Str(name) = &name.lit else { return None };
  Some(name.value())
}

fn line(e: &Expr) -> u32 {
  let span: proc_macro2::Span = e.span();
  span.start().line as u32
}

impl Check<'_> {
  fn rust(&self, e: &Expr) -> Fact {
    let call = |name: &str, owner, args: &syn::punctuated::Punctuated<Expr, syn::Token![,]>| {
      let args = args.iter().map(|x| self.rust(x)).collect::<Vec<_>>();
      Fact::call(name, owner, &args, line(e))
    };
    match e {
      Expr::Paren(v) => self.rust(&v.expr),
      Expr::Try(v) => self.rust(&v.expr),
      Expr::Path(p) => p
        .path
        .get_ident()
        .and_then(|id| self.names.get(&id.to_string()))
        .cloned()
        .unwrap_or_default(),
      Expr::Lit(v) => match &v.lit {
        Lit::Str(s) => Fact::Text(s.value()),
        Lit::Int(n) => n.base10_parse().map(Fact::Number).unwrap_or_default(),
        Lit::Float(n) => n.base10_parse().map(Fact::Number).unwrap_or_default(),
        _ => Fact::Unknown,
      },
      Expr::MethodCall(m) => call(&m.method.to_string(), self.rust(&m.receiver), &m.args),
      Expr::Call(c)
        if let Expr::Path(p) = &*c.func
          && let Some(last) = p.path.segments.last() =>
      {
        call(&last.ident.to_string(), Fact::Unknown, &c.args)
      }
      _ => Fact::Unknown,
    }
  }
}

impl<'ast> Visit<'ast> for Check<'_> {
  fn visit_block(&mut self, block: &'ast syn::Block) {
    let outer = self.names.clone();
    visit::visit_block(self, block);
    self.names = outer;
  }
  fn visit_local(&mut self, local: &'ast syn::Local) {
    visit::visit_local(self, local);
    let pat = match &local.pat {
      Pat::Type(t) => &*t.pat,
      p => p,
    };
    // A successful let Some(length) = ... else { return ... } binds
    // the same reading that Python guards with an explicit None check.
    let pat = match pat {
      Pat::TupleStruct(t) if t.path.is_ident("Some") && t.elems.len() == 1 => &t.elems[0],
      p => p,
    };
    if let Pat::Ident(id) = pat {
      let value = if let Some(init) = &local.init
        && id.mutability.is_none()
      {
        self.rust(&init.expr)
      } else {
        Fact::Unknown
      };
      self.names.insert(id.ident.to_string(), value);
    }
  }
  fn visit_expr(&mut self, e: &'ast Expr) {
    match e {
      Expr::Binary(b)
        if matches!(
          b.op,
          BinOp::Eq(_) | BinOp::Ne(_) | BinOp::Lt(_) | BinOp::Gt(_) | BinOp::Le(_) | BinOp::Ge(_)
        ) =>
      {
        self.compare(
          line(e),
          matches!(b.op, BinOp::Eq(_) | BinOp::Ne(_)),
          self.rust(&b.left),
          self.rust(&b.right),
        );
      }
      Expr::MethodCall(m)
        if m.method == "distance_to"
          && let Some(other) = m.args.first() =>
      {
        self.distance(line(e), self.rust(&m.receiver), self.rust(other));
      }
      _ => {}
    }
    visit::visit_expr(self, e);
  }
}
